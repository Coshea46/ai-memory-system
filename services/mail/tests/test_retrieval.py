"""Coverage, privacy and isolation across current and rebuilt search views."""

import secrets

import numpy as np
import pytest
from mail.app import Open, Search
from mail.db import Database, Problem
from mail.policy import DEFAULT, Taxonomy, rebuild_one
from mail.processing import Evidence, Revision, Segment, Span
from mail.providers import Change, Grant, Page
from mail.retrieval import Retrieval
from mail.sync import Scheduler
from mail.worker import Worker


class TestEncoder:
    def encode(self, text):
        assert "neverword" not in text
        v = np.zeros(4, dtype=np.float32)
        if "car" in text or "automobile" in text:
            v[0] = 1
        return v


def test_every_tier_overlap_unknown_and_inheritance():
    policy = Taxonomy.load()
    seg = Segment(
        "body_excerpt",
        "👋 a b c d e",
        (
            Span(2, 11, "deadline", "qwen"),
            Span(4, 9, "name", "presidio"),
            Span(6, 9, "health", "qwen"),
            Span(6, 7, "never", "presidio"),
        ),
    )
    assert [policy.render((seg,), seg, t) for t in range(4)] == [
        "👋 [hidden]",
        "👋 a [hidden] e",
        "👋 a b [hidden] e",
        "👋 a b [hidden] d e",
    ]
    unknown = Segment("subject", "hello world", (Span(0, 1, "unreviewed", "qwen"),))
    assert policy.render((unknown,), unknown, 3) is None
    for link, tier, allowed in [
        (Evidence(0, 2, 3), 1, False),
        (Evidence(0, 2, 3), 2, True),
        (Evidence(0, 6, 7), 3, False),
        (Evidence(0, 8, 9), 2, False),
        (Evidence(0, 0, 99), 3, False),
        (Evidence(2, 0, 1), 3, False),
    ]:
        summary = Segment(
            "summary_statement",
            "summary",
            (Span(0, 1, "email", "presidio"),),
            evidence=(link,),
        )
        assert bool(policy.render((seg, summary), summary, tier)) == allowed
    missing = Segment("summary_statement", "unverified")
    assert not policy.render((missing,), missing, 3)


@pytest.fixture
def inbox(tmp_path):
    store = Database(tmp_path / "test.db")
    path = tmp_path / "taxonomy.yaml"
    path.write_bytes(DEFAULT.read_bytes())
    encoder = TestEncoder()
    worker = Worker(store, None, None, encoder, path)
    sync = Scheduler(store, None)
    access = Retrieval(store, secrets.token_urlsafe(), encoder, path)
    ids = []
    for name in ("primary", "excluded"):
        store.link(
            Grant("gmail", "main", name, name + "@example.org", name, name, None)
        )
        claim = sync.claim()
        uid = claim["id"]
        ids.append(uid)
        store.choose(uid, None)
        page = Page([Change(str(i), "v", store.clock()) for i in range(4)], "ok", False)
        sync.commit(claim, page)
        while job := worker.claim():
            key = job["provider_message_id"]
            text = f"{name} automobile {key} neverword"
            revision = Revision(
                (
                    Segment(
                        "subject", "Plans for clinic", (Span(10, 16, "health", "qwen"),)
                    ),
                    Segment(
                        "sender",
                        "from@example.org",
                        (Span(0, 16, "email", "presidio"),),
                    ),
                    Segment(
                        "sent_at",
                        f"2026-01-0{int(key) + 1}T12:00:00Z",
                        (Span(0, 20, "meeting_time", "metadata"),),
                    ),
                    Segment(
                        "body_excerpt",
                        text,
                        (Span(len(text) - 9, len(text), "never", "presidio"),),
                    ),
                    Segment(
                        "summary_statement",
                        "shortnote",
                        evidence=(Evidence(3, 0, len(name)),),
                    ),
                    Segment(
                        "summary_statement",
                        "confidentialsummary",
                        evidence=(Evidence(0, 10, 16),),
                    ),
                )
            )
            worker.publish(job, revision, Taxonomy.load(path))
    grant = {
        "account_ids": ids[:1],
        "tier": 0,
        "summaries": False,
        "integration_id": "first",
    }
    return store, access, grant, ids, path


def search(access, grant, q="primary", **options):
    return access.search(Search(**grant, arguments={"query": q, **options}))


def test_exact_semantic_metadata_scoping_and_pagination(inbox):
    _, a, g, ids, _ = inbox
    result = search(a, g, "car")
    assert result["total"] == 4 and result["coverage"] == "complete"
    assert {r["account_id"] for r in result["results"]} == {ids[0]}
    assert all(
        r["sender"] is None
        and r["sent_at"] is None
        and r["subject"] == "Plans for [hidden]"
        for r in result["results"]
    )
    assert "neverword" not in str(result)
    assert search(a, g, "excluded")["total"] == 0
    assert search(a, g, "shortnote")["total"] == 0
    assert search(a, g, "clinic")["total"] == 0
    assert search(a, g, sender="from")["total"] == 0
    assert search(a, g, after="2026-01-01T00:00:00Z")["total"] == 0
    with pytest.raises(Problem):
        search(a, g, account_id=ids[1])
    pages = [search(a, g, offset=i, limit=2) for i in (0, 2, 4)]
    assert [len(p["results"]) for p in pages] == [2, 2, 0]
    assert len({r["preview"] for p in pages for r in p["results"]}) == 4
    g["summaries"] = True
    assert search(a, g, "shortnote")["total"] == 4
    assert search(a, g, "confidentialsummary")["total"] == 0
    g["tier"] = 2
    assert (
        search(
            a,
            g,
            sender="FROM",
            after="2026-01-01T12:00:00Z",
            before="2026-01-03T12:00:00Z",
        )["total"]
        == 2
    )
    g["account_ids"] = ids
    assert search(a, g, "car")["total"] == 8
    assert search(a, g, "car", account_id=ids[1])["total"] == 4


def test_open_scope_toggle_taxonomy_rebuild(inbox):
    s, a, g, ids, path = inbox
    g.update(tier=3, summaries=True)
    ref = search(a, g, "clinic")["results"][0]["ref"]

    def read(**settings):
        return a.open(Open(**{**g, **settings}, arguments={"ref": ref}))

    assert read()["summaries"] == ["shortnote", "confidentialsummary"]
    assert "neverword" not in str(read())
    assert "summaries" not in read(summaries=False)
    assert "clinic" not in str(read(tier=0))
    for settings in ({"account_ids": ids[1:]}, {"integration_id": "second"}):
        with pytest.raises(Problem):
            read(**settings)
    path.write_text(path.read_text().replace("health: 3", "health: 1"))
    g["tier"] = 1
    assert "clinic" in read()["subject"]
    before = search(a, g, "clinic")
    assert (
        before["semantic"] == "limited"
        and before["coverage"] == "partial"
        and before["total"] == 0
    )
    policy = Taxonomy.load(path)
    while rebuild_one(s, policy, a.encoder):
        pass
    assert search(a, g, "clinic")["total"] == 4
    path.write_bytes(DEFAULT.read_bytes())
    assert search(a, g, "clinic")["total"] == 0
    assert "clinic" not in str(read())
    for invalid in (
        "health: 1\n",
        DEFAULT.read_text().replace("never: never", "never: 3"),
        DEFAULT.read_text() + "\nemail: 1",
        DEFAULT.read_text().replace("health: 3", "health: false"),
    ):
        path.write_text(invalid)
        with pytest.raises(Problem):
            search(a, g)
        with pytest.raises(Problem):
            read()


def test_coverage(inbox):
    s, a, g, ids, _ = inbox
    with s.transaction(True) as db:
        db.execute(
            "UPDATE mail_sync_state SET status='reconnect_required' WHERE account_id=?",
            (ids[0],),
        )
    assert search(a, g, "noresults")["coverage"] == "stale"
    s.link(Grant("gmail", "main", "empty", "empty@example.org", "empty", "empty", None))
    with s.transaction() as db:
        uid = db.execute(
            "SELECT id FROM mail_accounts WHERE credential_ref='empty'"
        ).fetchone()[0]
    g["account_ids"] = [uid]
    assert search(a, g)["coverage"] == "unavailable"


def test_summary_only_failure_does_not_change_source_coverage(inbox):
    store, reader, grant, _ids, _ = inbox
    with store.transaction(True) as db:
        db.execute("UPDATE message_revisions SET summary_partial=1")
    assert search(reader, grant)["coverage"] == "complete"
    assert search(reader, dict(grant, summaries=True))["coverage"] == "partial"


def test_taxonomy_rebuild_advances_during_import(inbox):
    store, reader, _grant, ids, path = inbox
    path.write_text(DEFAULT.read_text().replace("email: 2", "email: 3"))
    version = Taxonomy.load(path).version
    with store.transaction() as db:
        account = store.report(db, ids[0], version=version)
    assert account["counts"]["searchable"] == 0 and account["coverage"] == "partial"
    store.trigger(ids[0])
    scheduler = Scheduler(store, None)
    scheduler.commit(
        scheduler.claim(), Page([Change("waiting", "1", store.clock())], "newer", False)
    )
    worker = Worker(store, None, None, reader.encoder, path)
    assert worker.step()
    with store.transaction() as db:
        assert (
            db.execute(
                "SELECT count(*) FROM message_revisions WHERE indexed_version=?",
                (version,),
            ).fetchone()[0]
            == 1
        )
        assert (
            db.execute(
                "SELECT count(*) FROM processing_jobs WHERE status='queued'"
            ).fetchone()[0]
            == 1
        )


@pytest.mark.parametrize("addition", ["excluded_account", "disabled_summaries"])
def test_search_order_and_counts_are_independent_of_excluded_material(
    tmp_path, addition
):
    store = Database(tmp_path / "mail.db")
    scheduler = Scheduler(store, None)
    encoder = TestEncoder()
    worker = Worker(store, None, None, encoder)
    reader = Retrieval(store, secrets.token_urlsafe(), encoder)
    policy = Taxonomy.load()

    def connect(name):
        store.link(
            Grant("gmail", "main", name, name + "@example.org", name, name, None)
        )
        claim = scheduler.claim()
        store.choose(claim["id"], None)
        return claim

    def publish(claim, version, texts, summaries=False):
        changes = [Change(str(i), version, store.clock()) for i in range(len(texts))]
        scheduler.commit(claim, Page(changes, version, False))
        while job := worker.claim():
            text = texts[int(job["provider_message_id"])]
            parts = [Segment("body_excerpt", text)]
            if summaries:
                parts.append(
                    Segment(
                        "summary_statement",
                        "car car car",
                        evidence=(Evidence(0, 0, len(text)),),
                    )
                )
            assert worker.publish(job, Revision(tuple(parts)), policy)

    main = connect("primary")
    texts = ["car inspection", "automobile service", "weather"]
    publish(main, "one", texts)
    grant = {
        "account_ids": [main["id"]],
        "tier": 0,
        "summaries": False,
        "integration_id": "reader",
    }

    def snapshot():
        # References are randomized. Compare permitted previews, order and totals
        # across page boundaries, including the empty page.
        pages = []
        for offset in range(3):
            page = search(reader, grant, "car", offset=offset, limit=1)
            pages.append((page["total"], [row["preview"] for row in page["results"]]))
        return pages

    before = snapshot()
    assert before == [(2, ["car inspection"]), (2, ["automobile service"]), (2, [])]
    if addition == "excluded_account":
        extra = connect("ungranted")
        publish(extra, "one", ["car car car"] * 10)
        expanded = grant | {"account_ids": [main["id"], extra["id"]]}
    else:
        store.trigger(main["id"])
        publish(scheduler.claim(), "two", texts, summaries=True)
        expanded = grant | {"summaries": True}
    assert search(reader, expanded, "car")["total"] > 2
    assert snapshot() == before
