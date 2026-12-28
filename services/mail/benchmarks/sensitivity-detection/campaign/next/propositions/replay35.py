"""Replay synthetic C/H detector responses only, through Mail's real processing boundary."""

import csv
import hashlib
import json
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np
from export_views import Recorder
from mail.processing.records import Span
from run import one

ZIP = "5edd0786c0bc0bdff709330ba8f17b8d37f9af679f22f68e89d44ceed2f17109"


def verify(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != ZIP:
        raise ValueError("wrong development archive")
    with zipfile.ZipFile(path) as archive:
        for line in archive.read("SHA256SUMS").decode().splitlines():
            h, member = line.split("  ")
            assert hashlib.sha256(archive.read(member)).hexdigest() == h


def rows(archive, deck):
    def read(name):
        return map(json.loads, archive.read(name).splitlines())

    for case, record in zip(
        read(f"prep/{deck}-dev.jsonl"), read(f"blend-{deck}/blend.jsonl"), strict=True
    ):
        assert case["id"] == record["id"] and case["split"] == "dev"
        assert case["author_id"] == ("writer-C" if deck == "natural" else "writer-H")
        yield case, record


class IndexStub:
    # One synthetic message per temporary store. No ranking or timing inference.
    def encode(self, text):
        return np.ones(384, dtype=np.float32) / np.sqrt(384)


def replay(case, rec):
    answers = iter(rec["answers"])
    scans = iter(
        (source, spans)
        for scan in rec["scans"]
        for source, spans in zip(scan["sources"], scan["spans"], strict=True)
    )

    def answer(task, sources):
        saved = next(answers)
        assert [s.locator for s in sources] == saved["sources"] and saved[
            "task"
        ] == task
        return saved["answer"]

    def detect(text):
        source, spans = next(scans)
        assert source["text"] == text
        return [Span(**x) for x in spans if x["detector"] == "presidio"]

    processor = Recorder(answer, detect)
    with tempfile.TemporaryDirectory() as home:
        result = one(
            {"id": case["id"], "mime": case["mime"], "gold": []},
            processor,
            IndexStub(),
            Path(home),
        )
    result = json.loads(json.dumps(result))
    assert next(answers, None) is None and next(scans, None) is None
    assert result["status"] == rec["status"] == "complete"
    for key in ("scans", "revision", "views"):
        assert result[key] == rec[key], (case["id"], key)
    for tier, opened in result["opened"].items():
        assert rec["opened"][tier] == opened
    missing = set(rec["opened"]) - set(result["opened"])
    assert missing <= {str(v[0]) for v in rec["separate_opens"]}
    return len(result["opened"]), len(missing)


def main(path, out):
    verify(path)
    out.mkdir(exist_ok=True, parents=True)
    with zipfile.ZipFile(path) as z, (out / "replay.csv").open("x") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            ["deck", "id", "tier_checks", "opened", "separate_opens_archived_only"]
        )
        for deck in ["natural", "secret"]:
            for case, record in rows(z, deck):
                w.writerow([deck, case["id"], 4, *replay(case, record)])
                f.flush()


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
