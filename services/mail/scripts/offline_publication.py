"""Synthetic ingestion and hybrid retrieval. Run inside the Mail image with no network."""

import secrets
import sys
import tempfile
from pathlib import Path

from mail.app import Open, Search
from mail.db import Database
from mail.embedding import MiniLM
from mail.processing import Processor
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
    encoder = MiniLM(models)
    worker = Worker(db, Input(), Processor.load(models), encoder)
    assert worker.step()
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
    result = reader.search(Search(**grant, arguments={"query": "workshop"}))
    assert result["total"] == 1 and result["semantic"] == "ready"
    opened = reader.open(Open(**grant, arguments={"ref": result["results"][0]["ref"]}))
    assert opened["summaries"] and opened["excerpts"]
    assert b"routing-only-marker" not in db.path.read_bytes()
    print("Local ingestion, evidence, FTS5, embeddings, search and open passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        run(Path(sys.argv[1]), Path(temp))
