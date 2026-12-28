"""Offline experiments only. Receives no account, MIME path or database argument."""

import argparse
import json
import os
import platform
import re
import resource
import secrets
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path
from time import monotonic

from mail.app import Open, Search
from mail.db import Database
from mail.embedding import MiniLM
from mail.processing.smoke import TimedProcessor, _offline
from mail.providers import Change, Grant, Page
from mail.retrieval import Retrieval
from mail.sync import Scheduler
from offline_publication import Input, TimedWorker

from fixture import cases, labels


class Probe(TimedProcessor):
    def ingest(self, document):
        self.doc = document
        return super().ingest(document)

    def _scan(self, sources):
        spans, uncertain = super()._scan(sources)
        self.scans.append(
            {
                "sources": [asdict(s) for s in sources],
                "spans": [[asdict(x) for x in group] for group in spans],
                "blocked": sorted(uncertain),
            }
        )
        return spans, uncertain

    def process(self, raw):
        self.doc = None
        self.scans = []
        self.revision = None
        self.revision = super().process(raw)
        return self.revision


def one(case, processor, encoder, folder):
    db = Database(folder / "test.sqlite")
    g = Grant("gmail", "demo", "synthetic", "test@example.org", "test", "Demo", None)
    db.link(g)
    db.choose(db.account_id(g), "new")
    scheduler = Scheduler(db, None)
    claim = scheduler.claim()
    scheduler.commit(claim, Page([Change("delivery", "1", db.clock())], "seen", False))

    class Fixture:
        def fetch(self, *args):
            return case["mime"].encode()

    worker = TimedWorker(db, Fixture(), processor, encoder)
    processor.seconds.clear()
    start = monotonic()
    assert worker.step()
    result = {
        "id": case["id"],
        "ingest_s": monotonic() - start,
        "stages": dict(processor.seconds),
        "peak_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "scans": processor.scans,
    }
    if processor.doc:
        result["gold"] = labels(case, processor.doc.sources)
        result["conflict"] = processor.doc.conflict
    with db.transaction() as c:
        result["status"] = c.execute("select status from processing_jobs").fetchone()[0]
        assert c.execute("pragma integrity_check").fetchone()[0] == "ok"
        result["views"] = [
            list(x)
            for x in c.execute("""select ordinal,tier,rendered_text from search_views v
        join text_segments s on s.id=v.segment_id order by ordinal,tier""")
        ]
        assert (
            c.execute(
                "select count(*) from search_views where embedding is null"
            ).fetchone()[0]
            == 0
        )
    if result["status"] == "complete":
        result["revision"] = asdict(processor.revision)
        reader = Retrieval(db, secrets.token_urlsafe(), encoder)
        result["opened"] = {}
        started = monotonic()
        for tier in range(4):
            grant = {
                "integration_id": "test",
                "account_ids": [claim["id"]],
                "tier": tier,
                "summaries": True,
            }
            search = reader.search(
                Search(
                    **grant,
                    arguments={
                        "query": "workshop"
                        if case["id"] == "original"
                        else next(
                            (
                                t
                                for _, level, value in result["views"]
                                if tier == level
                                for t in re.findall(r"[^\W_]+", value)
                                if t != "hidden"
                            ),
                            "update",
                        )
                    },
                )
            )
            if search["total"]:
                opened = reader.open(
                    Open(**grant, arguments={"ref": search["results"][0]["ref"]})
                )
                result["opened"][tier] = {
                    k: v
                    for k, v in opened.items()
                    if k in ("summaries", "excerpts", "subject", "sender", "sent_at")
                }
        result["search_open_4tiers_s"] = monotonic() - started
    else:
        assert not result["views"]
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("models", type=Path)
    ap.add_argument("arm", choices=["main", "ids", "small", "base"])
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--timing-only", action="store_true")
    ap.add_argument(
        "--split", choices=["dev", "test", "confirm", "original"], default="dev"
    )
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--limit", type=int, default=8)
    ap.add_argument("--think", type=int, default=128, choices=[32, 64, 128])
    ap.add_argument("--ctx", type=int, default=8192, choices=[4096, 8192])
    ap.add_argument(
        "--ranks", type=Path, help="Quality only, frozen local Qwen selections"
    )
    ap.add_argument("--threshold", type=float, default=0.3)
    ap.add_argument(
        "--schema", type=Path, default=Path(__file__).with_name("labels.json")
    )
    a = ap.parse_args()
    if not __debug__:
        raise RuntimeError("assertions required")
    if a.timing_only and a.split != "original":
        ap.error("timing mode requires the original smoke message")
    if a.arm == "main" and (a.think != 128 or a.ctx != 8192):
        ap.error("main must use defaults")
    sys.addaudithook(_offline)
    start = monotonic()
    encoder = MiniLM(a.models)
    encoded = monotonic()
    if a.arm == "main":
        processor = Probe.load(a.models)
    else:
        from candidates import load

        processor = load(Probe, a)
    if a.pilot:
        if a.arm != "small" or a.ranks or a.split != "test":
            ap.error("pilot requires Small live on test")
        import candidates
        import pilot

        candidates.joint = pilot.joint
    if a.ranks:
        if a.arm not in ("small", "base") or a.split == "original":
            ap.error("only for paired GLiNER quality")
        import candidates
        from rank import digest

        pairs = {
            row["digest"]: row["result"]
            for row in map(json.loads, a.ranks.read_text().splitlines())
        }

        def replay(q, sources):
            found = pairs[digest(sources)]
            allowed = candidates.units(sources)
            if (
                not all(item in allowed for group in found for item in group)
                or found[1] != found[0][:3]
            ):
                raise ValueError("invalid cached selections")
            return found

        candidates.joint = replay
    ready = monotonic()
    print(
        json.dumps(
            {
                "config": vars(a),
                "cpu": platform.machine(),
                "threads": os.getenv("MAIL_CPU_THREADS", "2"),
                "load_s": ready - start,
                "minilm_s": encoded - start,
                "processor_s": ready - encoded,
                "python": platform.python_version(),
            },
            default=str,
        ),
        flush=True,
    )
    batch = (
        list(cases(a.split))
        if a.split != "original"
        else [{"id": "original", "mime": Input.fetch(None, None).decode(), "gold": []}]
        * a.limit
    )
    for case in batch[a.start : a.start + a.limit]:
        with tempfile.TemporaryDirectory() as temp:
            row = one(case, processor, encoder, Path(temp))
            if a.ranks:
                row.pop("ingest_s")
                row["stages"].pop("selection", None)
            if a.timing_only:
                check = row.get("opened", {}).get(3, {})
                safe = {
                    k: row[k]
                    for k in (
                        "id",
                        "status",
                        "ingest_s",
                        "stages",
                        "peak_kib",
                        "search_open_4tiers_s",
                    )
                    if k in row
                }
                print(json.dumps(safe), flush=True)
                if (
                    not (check.get("summaries") and check.get("excerpts"))
                    or row["peak_kib"] >= 3200 * 1024
                    or row["ingest_s"] > 120
                ):
                    raise SystemExit(
                        "Stop: evidence, RAM or 120 second time gate failed"
                    )
            else:
                print(json.dumps(row), flush=True)
            if (
                os.getenv("STOP_AFTER_CASE")
                and Path(os.environ["STOP_AFTER_CASE"]).is_file()
            ):
                break
            if a.split == "original" and (
                row["status"] != "complete" or row["ingest_s"] > 1800
            ):
                break


if __name__ == "__main__":
    main()
