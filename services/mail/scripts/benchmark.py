"""Local, credential-free search benchmark on a temporary synthetic inbox."""

import argparse
import platform
import secrets
import statistics
import tempfile
import time
from pathlib import Path

from mail.app import Search
from mail.db import Database
from mail.embedding import MiniLM
from mail.policy import Taxonomy, index, prepare
from mail.processing import Evidence, Revision, Segment, Span
from mail.providers import Grant
from mail.retrieval import Retrieval
from mail.worker import save_revision

TOPICS = (
    "Bring your automobile for an inspection at the garage.",
    "Budget proposal for next year's conference and training.",
    "The seminar has moved upstairs to the lecture hall.",
    "Submit the coursework before the end of the week.",
    "The team needs a vegetarian restaurant for dinner.",
    "Concert tickets and theatre bookings are now available.",
    "The weather forecast predicts heavy snow and high winds.",
    "Return overdue books to the library during opening hours.",
    "A new delivery is waiting for collection at reception.",
    "Volunteers are needed to help out at the charity football tournament.",
)
QUERIES = (
    "car",
    "conference",
    "lecture",
    "package",
    "football",
    "coursework",
    "music",
    "books",
    "snow",
    "restaurant",
)


def build(store, encoder, count):
    grant = Grant(
        "gmail", "test", "synthetic", "test@example.org", "unused", "test", None
    )
    store.link(grant)
    store.choose(store.account_id(grant), "new")
    taxonomy = Taxonomy.load()
    with store.transaction(True) as db:
        account = db.execute("SELECT id FROM mail_accounts").fetchone()[0]
        db.execute(
            """UPDATE mail_sync_state SET requested=0,import_state='complete',last_success_at=?""",
            (time.time(),),
        )
        for n in range(count):
            uid = str(n)
            db.execute(
                """INSERT INTO messages(id,account_id,provider_message_id,received_at,current_version)
                VALUES(?,?,?,?,?)""",
                (uid, account, uid, time.time() + n, "1"),
            )
            body = TOPICS[n % len(TOPICS)]
            sender = f"sender{n % 50}@example.org"
            revision = Revision(
                (
                    Segment("subject", f"Notice number {n}"),
                    Segment(
                        "sender", sender, (Span(0, len(sender), "email", "metadata"),)
                    ),
                    Segment("body_excerpt", body),
                    Segment(
                        "summary_statement", body, evidence=(Evidence(2, 0, len(body)),)
                    ),
                )
            )
            job = {"message_id": uid, "requested_revision": "1"}
            rid, ids = save_revision(db, job, revision, store.clock())
            index(db, rid, ids, prepare(revision, taxonomy, encoder), taxonomy.version)
    return account


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("models", type=Path)
    parser.add_argument("--messages", type=int, default=2000)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        store = Database(Path(work) / "mail.db")
        model = MiniLM(args.models)
        account = build(store, model, args.messages)
        retrieval = Retrieval(store, secrets.token_urlsafe(), model)
        samples = []
        for i, query in enumerate(QUERIES * 6):
            request = Search(
                integration_id="demo",
                account_ids=[account],
                tier=2,
                summaries=False,
                arguments={"query": query},
            )
            start = time.perf_counter()
            result = retrieval.search(request)
            elapsed = (time.perf_counter() - start) * 1000
            if i == 0:
                print("semantic-only car matches", result["total"])
            if i >= len(QUERIES):
                samples.append(elapsed)
        print(
            platform.machine(),
            platform.python_version(),
            args.messages,
            "messages",
            round(store.path.stat().st_size / 2**20, 1),
            "MiB",
        )
        print(
            "warm searches",
            len(samples),
            "p50/p95 ms",
            round(statistics.median(samples), 1),
            round(statistics.quantiles(samples, n=20)[18], 1),
        )


if __name__ == "__main__":
    main()
