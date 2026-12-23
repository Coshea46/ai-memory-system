"""Synthetic ingestion and hybrid retrieval. Run inside the Mail image with no network."""

import resource
import secrets
import sys
import tempfile
import time
from pathlib import Path

from mail.app import Open, Search
from mail.db import Database
from mail.embedding import MiniLM
from mail.processing.smoke import TimedProcessor, _offline, check_presidio
from mail.providers import Change, Grant, Page
from mail.retrieval import Retrieval
from mail.sync import Scheduler
from mail.worker import Worker


class Input:
    @staticmethod
    def fetch(ref, message_id):
        return (
            b"Received: routing-only-marker\r\n"
            b"Subject: Programming\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n"
            b"The workshop starts at noon. Please bring a raincoat."
        )


class TimedWorker(Worker):
    def publish(self, job, revision, taxonomy):
        with self.processor.measure("embed_publish"):
            return super().publish(job, revision, taxonomy)


def run(models, folder):
    db = Database(folder / "synthetic.sqlite")
    grant = Grant(
        "gmail", "demo", "synthetic", "test@example.org", "test", "Demo", None
    )
    db.link(grant)
    db.choose(db.account_id(grant), "new")
    discovery = Scheduler(db, None)
    claim = discovery.claim()
    discovery.commit(claim, Page([Change("delivery", "1", db.clock())], "seen", False))
    started = time.monotonic()
    encoder = MiniLM(models)
    encoder_ready = time.monotonic()
    worker = TimedWorker(db, Input(), TimedProcessor.load(models), encoder)
    loaded = time.monotonic()
    if not worker.step():
        raise SystemExit("No synthetic job processed")
    published = time.monotonic()
    with db.transaction() as conn:
        assert db.report(conn, claim["id"])["counts"]["searchable"] == 1
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    reader = Retrieval(db, secrets.token_urlsafe(), encoder)
    grant = {
        "integration_id": "test",
        "account_ids": [claim["id"]],
        "tier": 3,
        "summaries": True,
    }
    searching = time.monotonic()
    result = reader.search(Search(**grant, arguments={"query": "workshop"}))
    searched = time.monotonic()
    assert result["total"] == 1 and result["semantic"] == "ready"
    opened = reader.open(Open(**grant, arguments={"ref": result["results"][0]["ref"]}))
    finished = time.monotonic()
    assert opened["summaries"] and opened["excerpts"]
    assert b"routing-only-marker" not in db.path.read_bytes()
    print("Local ingestion, evidence, FTS5, embeddings, search and open passed")
    worker.processor.report()
    print(
        f"minilm_load_s={encoder_ready - started:.3f} processor_load_s={loaded - encoder_ready:.3f} "
        f"search_s={searched - searching:.3f} open_s={finished - searched:.3f}"
    )
    print(
        f"load_s={loaded - started:.2f} ingest_publish_s={published - loaded:.2f} "
        f"search_open_s={finished - searching:.2f} elapsed_s={finished - started:.2f} "
        f"max_rss_KiB={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}"
    )
    # Reuse the loaded transformer without including the extra probe in timings.
    check_presidio(worker.processor.detector)


if __name__ == "__main__":
    sys.addaudithook(_offline)
    with tempfile.TemporaryDirectory() as temp:
        run(Path(sys.argv[1]), Path(temp))
