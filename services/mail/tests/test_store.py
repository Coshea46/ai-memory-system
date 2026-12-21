"""Synthetic provider clock and fault injection around each commit boundary."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest
from mail.db import Database, Problem
from mail.policy import Taxonomy
from mail.processing import ProcessingError, Revision, Segment, Span
from mail.providers import Change, Grant, Page, ProviderError
from mail.sync import POLL_LEASE, Scheduler
from mail.worker import ATTEMPTS, LEASE, Worker

START = 1735689600


class Inbox:
    def __init__(self):
        self.now = START
        self.error = None
        self.fetched = []
        self.calls = []
        self.changes = []
        self.history = []

    def poll(self, ref, cursor, since):
        self.calls.append(("poll", ref, cursor, since))
        if self.error and ref == "first":
            raise ProviderError(self.error, 120)
        return Page(self.changes, "latest", False)

    def backfill(self, ref, cursor, since, until):
        self.calls.append(("backfill", ref, since, until))
        return Page(self.history, None, False)

    def fetch(self, ref, mid):
        self.fetched.append(mid)
        if self.error:
            raise ProviderError(self.error)
        return b"Transient MIME"

    def process(self, raw):
        return Revision((Segment("body_excerpt", "published"),))

    def encode(self, text):
        return np.array([1.0], dtype=np.float32)


def add(store, name="first"):
    store.link(
        Grant("gmail", "google", name, name + "@example.org", name, "Label", None)
    )
    with store.transaction() as db:
        return db.execute(
            "SELECT id FROM mail_accounts WHERE provider_account_id=?", (name,)
        ).fetchone()[0]


@pytest.fixture
def system(tmp_path):
    p = Inbox()
    s = Database(tmp_path / "state.sqlite", clock=lambda: p.now)
    uid = add(s)
    return p, s, uid, Scheduler(s, p), Worker(s, p, p, p)


def report(s, uid):
    with s.transaction() as db:
        return s.report(db, uid)


def rows(s, table="processing_jobs"):
    with s.transaction() as db:
        return [dict(r) for r in db.execute("SELECT * FROM " + table)]


def test_confirmation_gate_survives_reconnect_restart_and_double_click(system):
    provider, store, uid, sync, worker = system
    provider.now += 2 * 86400 + 0.5
    assert not sync.step() and not worker.step()
    assert (
        store.link(
            Grant("gmail", "google", "first", "first@example.org", "rotated", None, uid)
        )
        == "first"
    )
    store = Database(store.path, clock=lambda: provider.now)
    sync = Scheduler(store, provider)
    worker = Worker(store, provider, provider, provider)
    state = report(store, uid)
    assert state["sync_phase"] == "pending" and not state["activated_at"]
    assert state["next_sync_at"] is None and state["coverage"] == "unavailable"
    with pytest.raises(Problem, match="setup_required"):
        store.trigger(uid)
    assert not sync.step() and not worker.step()
    assert not provider.calls and not provider.fetched and not rows(store)

    cutoff = provider.now
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda _: store.choose(uid, "new"), range(4)))
    state = report(store, uid)
    assert state["activated_at"] == "2025-01-03T00:00:00.500000Z"
    assert state["sync_phase"] == "checking"
    provider.changes = [
        Change("while-deciding", "v", cutoff - 0.001),
        Change("at-boundary", "v", cutoff),
        Change("after", "v", cutoff + 0.001),
    ]
    provider.now += 1
    assert sync.step() and not sync.step()
    assert provider.calls == [("poll", "rotated", None, cutoff)]
    state = report(store, uid)
    assert state["sync_phase"] == "processing" and state["counts"]["pending"] == 1
    assert not state["counts"]["fetched"] and not state["counts"]["searchable"]

    def processing(_):
        progress = report(store, uid)
        assert progress["sync_phase"] == "processing"
        assert progress["counts"]["fetched"] == progress["counts"]["pending"] == 1
        assert not progress["counts"]["searchable"]
        return Revision((Segment("body_excerpt", "ready"),))

    provider.process = processing
    assert worker.step() and not worker.step() and provider.fetched == ["after"]
    state = report(store, uid)
    assert state["sync_phase"] == "ready" and state["counts"]["searchable"] == 1
    reopened = Database(store.path, clock=lambda: provider.now + 5)
    reopened.choose(uid, "new")
    with pytest.raises(Problem, match="already_selected"):
        reopened.choose(uid, "last_30_days")
    assert report(reopened, uid) == state and not sync.step()


def test_last_30_days_replay_and_rollback(system):
    provider, store, uid, sync, worker = system
    provider.now += 17 * 86400 + 0.25
    cutoff = provider.now
    start = cutoff - 30 * 86400
    with store.transaction(True) as db:
        db.execute("""CREATE TRIGGER fault AFTER UPDATE OF activated_at ON mail_sync_state
                      BEGIN SELECT RAISE(ABORT,'interrupted'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        store.choose(uid, "last_30_days")
    assert report(store, uid)["activated_at"] is None and not sync.step()
    with store.transaction(True) as db:
        db.execute("DROP TRIGGER fault")
    store.choose(uid, "last_30_days")
    provider.now += 10
    store.choose(uid, "last_30_days")
    provider.changes = [
        Change("arrival", "v", cutoff),
        Change("too-old", "v", start - 1),
    ]
    provider.history = [
        Change("ignored", "v", start - 0.001),
        Change("first", "v", start),
        Change("last", "v", cutoff - 0.001),
        Change("not-history", "v", cutoff),
    ]
    assert sync.step() and sync.step() and not sync.step()
    assert provider.calls == [
        ("poll", "first", None, cutoff),
        ("backfill", "first", start, cutoff),
    ]
    while worker.step():
        pass
    assert provider.fetched == ["arrival", "last", "first"]


@pytest.mark.parametrize(
    ("mode", "date"),
    [
        ("custom", None),
        ("custom", "1969-12-31"),
        ("custom", "2024-02-30"),
        ("custom", "2025-01-02"),
        ("custom", "2024-1-1"),
        ("custom", "2024-12-01T00:00:00Z"),
        ("new", "2024-10-01"),
        ("last_30_days", "2024-10-01"),
        ("other", None),
    ],
)
def test_invalid_selection_never_arms_scheduler(system, mode, date):
    provider, store, uid, sync, _ = system
    with pytest.raises(Problem, match="invalid_range"):
        store.choose(uid, mode, date)
    assert report(store, uid)["sync_phase"] == "pending" and not sync.step()
    assert not provider.calls


def test_v2_pending_publication_and_claim_quarantined_until_confirmed(system):
    provider, store, uid, sync, worker = system
    store.choose(uid, "new")
    provider.changes = [
        Change("published", "v", START + 4),
        Change("unfinished", "v", START + 1),
    ]
    assert sync.step() and worker.step()
    old_claim = worker.claim()
    configured = add(store, "configured")
    store.choose(configured, "custom", "2024-12-31")
    assert sync.step() and sync.step() and worker.step() and worker.step()
    with store.transaction(True) as db:
        db.execute("DROP VIEW eligible_messages")
        db.execute("ALTER TABLE mail_sync_state DROP COLUMN activated_at")
        db.execute("ALTER TABLE mail_sync_state DROP COLUMN import_mode")
        db.execute("ALTER TABLE mail_sync_state DROP COLUMN release_since")
        db.execute("PRAGMA user_version=2")
        db.execute(
            """UPDATE mail_sync_state SET import_state='unselected',active='poll',
               requested=1,lease_until=0 WHERE account_id=?""",
            (uid,),
        )
    provider.now += 15
    migrated = Database(store.path, clock=lambda: provider.now)
    state = report(migrated, configured)
    assert (
        state["activated_at"] == state["connected_at"]
        and state["import_mode"] == "legacy"
    )
    assert (
        state["counts"]["searchable"] == 2 and state["since"] == "2024-12-31T00:00:00Z"
    )
    assert report(migrated, uid)["sync_phase"] == "pending"
    assert len(rows(migrated, "message_revisions")) == 3
    assert {r["account_id"] for r in rows(migrated, "eligible_messages")} == {
        configured
    }
    assert not worker.publish(old_claim, provider.process(None), Taxonomy.load())
    sync = Scheduler(migrated, provider)
    assert not sync.step() and not worker.step()
    migrated.choose(uid, "new")
    assert sync.step() and provider.calls[-1] == ("poll", "first", None, provider.now)
    assert not worker.step() and not report(migrated, uid)["counts"]["searchable"]
    with migrated.transaction() as db:
        assert migrated.account(db, configured)["provider_cursor"] == "latest"


def test_schedule_concurrent_manual_and_ordering(system):
    p, s, uid, sync, w = system
    s.choose(uid, "custom", "2024-12-31")
    assert sync.step() and not w.step()
    assert p.calls == [("poll", "first", None, START)]
    with pytest.raises(Problem):
        s.choose(uid, "new")
    p.history = [Change(str(i), "v", START - i) for i in [86401, 86400, 20, 40, 0]]
    assert sync.step() and not sync.step()
    assert p.calls[-1] == ("backfill", "first", START - 86400, START)
    assert w.step() and p.fetched == ["20"]
    p.now += 7 * 60
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(s.trigger, [uid] * 8))
    assert sum(x["accepted"] for x in results) == 1
    assert {x["next_sync_at"] for x in results} == {"2025-01-01T00:17:00Z"}
    claim = sync.claim()
    assert sync.claim() is None and not s.trigger(uid)["accepted"]
    p.now += 45
    sync.commit(claim, Page([Change("new", "v", START + 1)], "next", False))
    assert not sync.step()
    while w.step():
        pass
    assert p.fetched == ["20", "new", "40", "86400"]
    p.now = START + 1019
    assert not sync.step()
    p.now += 1
    assert sync.step() and p.calls[-1] == ("poll", "first", "next", START - 86400)
    assert report(s, uid)["coverage"] == "complete"


@pytest.mark.parametrize("failure", ["rate_limited", "reconnect_required"])
def test_multiple_inboxes_and_reconnect(system, failure):
    p, s, uid, sync, w = system
    other = add(s, "second")
    s.choose(uid, "new")
    s.choose(other, "new")
    p.error = failure
    p.changes = [Change("same", "v", START + 1)]
    assert sync.step() and sync.step() and not sync.step()
    assert report(s, uid)["error_code"] == failure
    assert report(s, other)["last_success_at"]
    p.error = None
    assert w.step()
    p.now += 120
    if failure == "reconnect_required":
        assert not sync.step()
        with pytest.raises(Problem):
            s.trigger(uid)
        assert (
            s.link(
                Grant(
                    "gmail",
                    "google",
                    "first",
                    "first@example.org",
                    "replacement",
                    None,
                    uid,
                )
            )
            == "first"
        )
    assert sync.step() and w.step()
    assert len(rows(s, "messages")) == 2
    assert len({m["account_id"] for m in rows(s, "messages")}) == 2
    assert s.link(
        Grant("gmail", "google", "first", "a@example.org", "renewed", None, uid)
    )
    assert sync.step() and p.calls[-1][2] == "latest"
    assert len(rows(s)) == 2


def test_stale_recovery_and_removed_redelivery(system):
    p, s, uid, sync, w = system
    s.choose(uid, "custom", "2024-12-31")
    p.changes = [Change("existing", "1", START)]
    sync.step()
    sync.step()
    p.error = "stale_cursor"
    s.trigger(uid)
    sync.step()
    assert report(s, uid)["status"] == "resync_required"
    assert rows(s, "messages")[0]["source_state"] == "unconfirmed"
    p.now += 120
    p.error = None
    p.changes = [
        Change("existing", "1", 0, True),
        Change("old", "v", START - 86401),
        Change("eligible", "v", START - 150),
    ]
    sync.step()
    assert p.calls[-1] == ("poll", "first", None, START - 86400)
    assert w.step() and p.fetched == ["eligible"] and not w.step()
    p.changes = [Change("existing", "1", START)]
    s.trigger(uid)
    sync.step()
    assert w.step() and p.fetched[-1] == "existing"


def test_restart_fences_and_replay(system):
    p, s, uid, sync, w = system
    s.choose(uid, "new")
    page = Page([Change("1", "v", START + 0.1)] * 2, "position", False)
    with s.transaction(True) as db:
        db.execute("""CREATE TRIGGER fault BEFORE UPDATE OF provider_cursor ON mail_sync_state
                      BEGIN SELECT RAISE(ABORT,'interrupted'); END""")
    claim = sync.claim()
    with pytest.raises(sqlite3.IntegrityError):
        sync.commit(claim, page)
    assert rows(s) == [] and not rows(s, "mail_sync_state")[0]["provider_cursor"]
    with s.transaction(True) as db:
        db.execute("DROP TRIGGER fault")
    p.now += POLL_LEASE
    s = Database(s.path, clock=lambda: p.now)
    sync = Scheduler(s, p)
    newer = sync.claim()
    sync.commit(claim, Page([], "bad", False))
    assert not rows(s, "mail_sync_state")[0]["provider_cursor"]
    sync.commit(newer, page)
    s = Database(s.path, clock=lambda: p.now)
    assert (
        len(rows(s)) == 1
        and rows(s, "mail_sync_state")[0]["provider_cursor"] == "position"
    )
    s.trigger(uid)
    p.changes = page.changes
    Scheduler(s, p).step()
    assert p.calls[-1][2] == "position" and len(rows(s)) == 1
    with ThreadPoolExecutor(max_workers=4) as pool:
        claims = list(filter(None, pool.map(lambda _: w.claim(), range(4))))
    (first,) = claims
    p.now += LEASE
    current = w.claim()
    assert first["id"] == current["id"] and first["fence"] != current["fence"]
    policy = Taxonomy.load()
    assert not w.publish(first, p.process(None), policy)
    assert not rows(s, "search_views")
    with s.transaction(True) as db:
        db.execute("""CREATE TRIGGER fault BEFORE UPDATE OF status ON processing_jobs
            WHEN new.status='complete' BEGIN SELECT RAISE(ABORT,'interrupted'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        w.publish(current, p.process(None), policy)
    for table in ("text_segments", "message_revisions", "search_views", "mail_fts"):
        assert not rows(s, table)
    with s.transaction(True) as db:
        db.execute("DROP TRIGGER fault")
    assert w.publish(current, p.process(None), policy)
    assert not w.publish(first, p.process(None), policy)
    assert len(rows(s, "mail_fts")) == 4
    assert not w.step()


def test_exhausted_failure_replacement_and_forgotten_claim(system):
    p, s, uid, sync, w = system
    s.choose(uid, "new")
    p.changes = [Change("one", "1", START + 0.1), Change("two", "1", START + 1)]
    sync.step()
    p.error = "transient"
    assert w.step()
    p.error = None
    assert w.step() and not w.step()
    initial = rows(s, "search_views")
    assert initial
    p.error = "transient"
    for i in range(1, ATTEMPTS):
        p.now += 900
        assert w.step()
    assert len(rows(s)) == 2
    assert report(s, uid)["counts"]["failed"] == 1
    p.error = None
    p.changes = [Change("one", "2", START + 0.1)]
    sync.step()
    job = w.claim()
    with pytest.raises(ProcessingError):
        w.publish(
            job,
            Revision(
                (Segment("body_excerpt", "unsafe", (Span(0, 99, "email", "bad"),)),)
            ),
            Taxonomy.load(),
        )
    w.fail(job, "permanent")
    assert rows(s, "search_views") == initial
    p.changes = [Change("one", "3", START + 0.1)]
    s.trigger(uid)
    sync.step()
    job = w.claim()
    assert s.cleanup(uid, [job["message_id"]]) == {"removed": 1}
    assert not w.publish(job, p.process(None), Taxonomy.load())
    assert not rows(s, "search_views") and not rows(s, "mail_fts")
    s.trigger(uid)
    sync.step()
    assert not w.step()
    assert len(rows(s, "suppressed")) == 1


def test_failing_poll_is_not_cleared_by_successful_backfill(system):
    p, s, uid, sync, _ = system
    s.choose(uid, "last_30_days")
    assert sync.step()
    s.trigger(uid)
    p.error = "permanent"
    assert sync.step()
    p.now += 120
    p.error = None
    assert sync.step()
    state = report(s, uid)
    assert state["import_state"] == "complete"
    assert state["coverage"] == "stale" and state["error_code"] == "permanent"


def test_outlook_expands_delta_scope_on_next_poll(system):
    p, s, first, sync, _ = system
    s.choose(first, "new")
    sync.step()
    s.link(
        Grant("outlook", "work", "tenant:user", "work@example.org", "work", None, None)
    )
    with s.transaction() as db:
        uid = db.execute(
            "SELECT id FROM mail_accounts WHERE provider='outlook'"
        ).fetchone()[0]
    s.choose(uid, "last_30_days")
    sync.step()
    sync.step()
    s.trigger(uid)
    sync.step()
    assert p.calls[-1] == ("poll", "work", None, START - 30 * 86400)
    s.trigger(uid)
    sync.step()
    assert p.calls[-1] == ("poll", "work", "latest", START - 30 * 86400)


def test_removed_before_first_publication_after_restart(system):
    provider, store, account, scheduler, old_worker = system
    store.choose(account, "new")
    provider.changes = [Change("vanished", "v", START + 0.1)]
    assert scheduler.step()
    abandoned = old_worker.claim()
    assert abandoned and not rows(store, "message_revisions")

    # Simulate a process dying after claim. The replacement worker recovers
    # the same job, but its provider fetch now reports the message is gone.
    provider.now += LEASE
    provider.error = "removed"
    reopened = Database(store.path, clock=lambda: provider.now)
    worker = Worker(reopened, provider, provider, provider)
    assert worker.step() and provider.fetched == ["vanished"]
    assert not old_worker.publish(abandoned, provider.process(None), Taxonomy.load())
    assert not worker.step()
    (job,) = rows(reopened)
    assert job["id"] == abandoned["id"] and job["attempts"] == 2
    assert job["status"] == "removed" and job["lease_expires_at"] is None
    (message,) = rows(reopened, "messages")
    assert message["source_state"] == message["processing_status"] == "removed"
    assert message["published_revision_id"] is None
    for table in (
        "message_revisions",
        "text_segments",
        "search_views",
        "mail_fts",
        "suppressed",
    ):
        assert not rows(reopened, table)
    # Expiring a lease also missed polls. Even after a fresh successful
    # check, lack of a first publication must not become complete coverage.
    assert report(reopened, account)["coverage"] == "stale"
    provider.error = None
    provider.changes = []
    assert Scheduler(reopened, provider).step()
    status = report(reopened, account)
    assert status["coverage"] == "partial"
    assert status["counts"] == {
        "discovered": 1,
        "pending": 0,
        "partial": 1,
        "failed": 0,
        "fetched": 0,
        "searchable": 0,
    }


def test_cleanup_migration_and_atomic_receipt(system):
    provider, store, account, scheduler, worker = system
    store.choose(account, "new")
    provider.changes = [Change("one", "v", START + 1), Change("two", "v", START + 1)]
    assert scheduler.step() and worker.step() and worker.step()
    ids = [row["id"] for row in rows(store, "messages")]
    with store.transaction(True) as db:
        db.execute("DROP VIEW eligible_messages")
        db.execute("ALTER TABLE mail_sync_state DROP COLUMN activated_at")
        db.execute("ALTER TABLE mail_sync_state DROP COLUMN import_mode")
        db.execute("ALTER TABLE mail_sync_state DROP COLUMN release_since")
        db.execute("DROP TABLE cleanup_receipts")
        db.execute("PRAGMA user_version=1")
    migrated = Database(store.path)
    with pytest.raises(Problem, match="unknown_message"):
        migrated.cleanup(account, [*ids, "unknown"])
    assert not rows(migrated, "cleanup_receipts") and not rows(migrated, "suppressed")
    assert len(rows(migrated, "messages")) == 2
    assert migrated.cleanup(account, ids) == {"removed": 2}
    reopened = Database(store.path)
    assert reopened.cleanup(account, [ids[1], *ids]) == {"removed": 2}
    assert len(rows(reopened, "cleanup_receipts")) == 1
    assert len(rows(reopened, "suppressed")) == 2
    assert not rows(reopened, "mail_fts")
