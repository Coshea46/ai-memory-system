"""Synthetic, in-process MCP → Gateway → Mail reads and owner reviews."""

import asyncio
import json
import secrets
import sqlite3
import time
from contextlib import closing
from types import SimpleNamespace

import httpx
import numpy as np
import pytest
import pytest_asyncio
from gateway.app import Config, create_app
from gateway.policy.mail import Policies
from mail.app import create_app as mail_app
from mail.db import Database
from mail.policy import DEFAULT, Taxonomy
from mail.processing import Revision, Segment, Span
from mail.providers import Change, Grant, Page, Providers
from mail.sync import Scheduler
from mail.worker import Worker

ADMIN = {"X-Admin": "1"}
FEED = "/admin/activity"
SETTINGS = "/admin/connections/reader/settings"
QUERY = {"query": "notice query-sentinel"}


class Encoder:
    def encode(self, text):
        return np.zeros(4, dtype=np.float32)


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


class Fixture:
    def __init__(self, folder):
        self.config = Config(
            secrets.token_urlsafe(),
            {name: secrets.token_urlsafe() for name in ("reader", "other")},
            secrets.token_urlsafe(),
            folder / "gateway.db",
            mode="test",
        )
        self.store = Database(folder / "mail.db")
        grant = Grant("gmail", "local", "A", "a@example.org", "A", "test", None)
        self.store.link(grant)
        self.account = self.store.account_id(grant)
        self.store.choose(self.account, "new")
        self.taxonomy = folder / "rules.yaml"
        self.taxonomy.write_bytes(DEFAULT.read_bytes())
        self.publish("original")
        self.providers = Providers(folder / "absent", folder / "grants")
        self.mail = mail_app(
            store=self.store,
            secret=self.config.mail_secret,
            providers=self.providers,
            encoder=Encoder(),
            processor=object(),
            background=False,
            taxonomy=self.taxonomy,
        )
        self.validate = None
        self.before_cleanup = None

    def publish(self, version):
        scheduler = Scheduler(self.store, None)
        self.store.trigger(self.account)
        scheduler.commit(
            scheduler.claim(),
            Page([Change("m", version, self.store.clock())], version, False),
        )
        worker = Worker(self.store, None, None, Encoder(), self.taxonomy)
        job = worker.claim()
        self.message = job["message_id"]
        segment = Segment(
            "body_excerpt",
            f"hiddenword notice {version}",
            (Span(0, 10, "never", "presidio"),),
        )
        assert worker.publish(job, Revision((segment,)), Taxonomy.load(self.taxonomy))

    async def start(self):
        async def proxy(request):
            if self.before_cleanup and request.url.path.endswith("/cleanup"):
                await self.before_cleanup()
            if self.validate and request.url.path == "/internal/validate":
                await self.validate()
            return await httpx.ASGITransport(app=self.mail).handle_async_request(
                request
            )

        self.app = create_app(config=self.config, transport=httpx.MockTransport(proxy))
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app),
            base_url=self.config.origin,
        )
        assert (await self.client.get(FEED)).status_code == 401
        assert (
            await self.client.post("/admin/session", headers=bearer(self.config.owner))
        ).status_code == 204

    async def settings(self, approval=True, days=30, tier=0):
        settings = {
            "account_ids": [self.account],
            "tier": tier,
            "approval": approval,
            "retention_days": days,
            "summaries": False,
        }
        response = await self.client.put(SETTINGS, headers=ADMIN, json=settings)
        response.raise_for_status()
        return settings

    async def call(self, args=QUERY, name="mail_search", integration="reader"):
        response = await self.client.post(
            "/mcp",
            headers=bearer(self.config.integrations[integration]),
            json={
                "jsonrpc": "2.0",
                "id": 9,
                "method": "tools/call",
                "params": {
                    "name": name,
                    "arguments": args,
                    "_meta": {"prompt": "pretend-prompt"},
                },
            },
        )
        response.raise_for_status()
        assert all(
            secret not in response.text
            for secret in ("hiddenword", self.message, "_proof")
        )
        return response.json()["result"]

    async def pending(self, args=QUERY, name="mail_search"):
        before = await self.call(args, name)
        assert "notice" not in json.dumps(before)
        opaque = before["structuredContent"]
        assert set(opaque) == {"status", "approval_ref"}
        assert opaque["status"] == "awaiting_approval"
        feed = await self.client.get(FEED, params={"pending": True})
        event = feed.json()["activity"][0]
        assert "notice" not in feed.text
        assert event["status"] == "awaiting_approval" and event["expires_at"]
        return FEED + "/" + event["id"], {"approval_ref": opaque["approval_ref"]}

    async def cleanup(self):
        response = await self.client.post(
            f"/admin/mail/accounts/{self.account}/cleanup",
            headers=ADMIN,
            json={"message_ids": [self.message]},
        )
        assert response.json() == {"removed": 1}


@pytest_asyncio.fixture
async def f(tmp_path):
    fixture = Fixture(tmp_path)
    await fixture.start()
    try:
        yield fixture
    finally:
        await fixture.client.aclose()
        fixture.providers.close()


@pytest.mark.asyncio
async def test_automatic_history_retention_and_cleanup(f, caplog):
    settings = await f.settings(approval=False)
    reply = await f.call()
    data = reply["structuredContent"]
    assert data["results"][0]["preview"] == "[hidden] notice original"
    assert json.loads(reply["content"][0]["text"]) == data
    feed = await f.client.get(
        FEED, params={"integration_id": "reader", "service": "mail"}
    )
    assert "notice" not in feed.text
    event = FEED + "/" + feed.json()["activity"][0]["id"]
    detail = (await f.client.get(event)).json()
    assert detail["status"] == "shared" and detail["content"] == data
    assert detail["settings"] == settings and detail["expires_at"]
    assert (await f.client.get(FEED, params={"integration_id": "other"})).json()[
        "total"
    ] == 0
    assert (await f.client.get(FEED, params={"service": "other"})).json()["total"] == 0

    with f.store.transaction(True) as db:
        db.execute("UPDATE messages SET source_state='removed'")
    assert (await f.client.get(event)).json()["content"] == data
    opened = await f.call({"ref": data["results"][0]["ref"]}, "mail_open")
    assert opened["structuredContent"]["source_state"] == "removed"
    await f.cleanup()
    for item in (await f.client.get(FEED)).json()["activity"]:
        detail = (await f.client.get(FEED + "/" + item["id"])).json()
        assert detail["status"] == "content_removed" and detail["content"] is None
    persisted = f.config.db.read_bytes() + caplog.text.encode()
    for field in (
        "hiddenword",
        "query-sentinel",
        "pretend-prompt",
        "notice original",
        f.message,
    ):
        assert field.encode() not in persisted


@pytest.mark.asyncio
async def test_metadata_only_and_shortening(f, monkeypatch):
    await f.settings(approval=False)
    await f.call()
    first = FEED + "/" + (await f.client.get(FEED)).json()["activity"][0]["id"]
    await f.settings(approval=False, days=1)
    assert (await f.client.get(first)).json()["content"] is not None
    await f.settings(approval=False, days=30)
    future = time.time() + 2 * 86400
    monkeypatch.setattr("gateway.disclosure.time", SimpleNamespace(time=lambda: future))
    expired = (await f.client.get(first)).json()
    assert expired["status"] == "shared" and expired["content"] is None
    await f.call()
    await f.settings(approval=False, days=0)
    assert "notice" in str(await f.call())
    assert b"notice original" not in f.config.db.read_bytes()
    with closing(sqlite3.connect(f.config.db)) as db:
        assert db.execute("SELECT count(*) FROM activity_sources").fetchone()[0] == 0
    monkeypatch.setattr(
        "gateway.disclosure.time", SimpleNamespace(time=lambda: future + 366 * 86400)
    )
    assert (await f.client.get(FEED)).json()["total"] == 0


@pytest.mark.asyncio
async def test_exact_approval_bound_to_connection_tool_and_single_use(f):
    await f.settings()
    path, retry = await f.pending()
    detail = (await f.client.get(path)).json()
    assert "notice original" in str(detail["content"]) and "hiddenword" not in str(
        detail
    )
    for endpoint in [FEED, path]:
        assert (
            await f.client.get(
                endpoint, headers=bearer(f.config.integrations["reader"])
            )
        ).status_code == 401
    assert (await f.client.post(path + "/approve")).status_code == 403
    assert (await f.call(retry))["isError"]
    response = await f.client.post(path + "/approve", headers=ADMIN)
    assert response.json()["status"] == "approved"
    assert (await f.client.post(path + "/approve", headers=ADMIN)).status_code == 409
    assert (await f.call(retry, integration="other"))["isError"]
    assert (await f.call(retry, name="mail_open"))["isError"]
    await f.client.aclose()
    await f.start()
    responses = await asyncio.gather(f.call(retry), f.call(retry))
    assert sorted(r["isError"] for r in responses) == [False, True]
    shared = next(r for r in responses if not r["isError"])
    assert shared["structuredContent"] == detail["content"]
    assert (await f.call(retry))["isError"]
    assert (await f.client.get(path)).json()["status"] == "shared"

    await f.settings(days=0)
    args = {"ref": detail["content"]["results"][0]["ref"]}
    path, retry = await f.pending(args, "mail_open")
    proposed = (await f.client.get(path)).json()["content"]
    assert (await f.client.post(path + "/approve", headers=ADMIN)).is_success
    assert (await f.call(retry, "mail_open"))["structuredContent"] == proposed
    assert (await f.client.get(path)).json()["content"] is None
    assert b"notice original" not in f.config.db.read_bytes()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change",
    [
        "deny",
        "expire",
        "timeout",
        "policy",
        "taxonomy",
        "revision",
        "queued",
        "cleanup",
    ],
)
async def test_stale_or_denied_proposal_never_sent(f, change, monkeypatch):
    await f.settings()
    path, retry = await f.pending()
    if change == "expire":
        later = time.time() + 301
        monkeypatch.setattr(
            "gateway.disclosure.time", SimpleNamespace(time=lambda: later)
        )
        assert (
            await f.client.post(path + "/approve", headers=ADMIN)
        ).status_code == 409
    elif change == "deny":
        assert (await f.client.post(path + "/deny", headers=ADMIN)).is_success
    else:
        assert (await f.client.post(path + "/approve", headers=ADMIN)).is_success
    if change == "policy":
        await f.settings(tier=1)
        await f.settings(tier=0)
    if change == "taxonomy":
        f.taxonomy.write_text(DEFAULT.read_text().replace("health: 3", "health: 2"))
    if change == "revision":
        f.publish("replacement")
    if change == "queued":
        with f.store.transaction(True) as db:
            db.execute("UPDATE messages SET current_version='replacement'")
    if change == "cleanup":
        await f.cleanup()
    if change == "timeout":

        async def expire_in_flight():
            later = time.time() + 301
            monkeypatch.setattr(
                "gateway.disclosure.time", SimpleNamespace(time=lambda: later)
            )

        f.validate = expire_in_flight

    assert (await f.call(retry))["isError"]
    assert (await f.call(retry))["isError"]
    detail = (await f.client.get(path)).json()
    assert detail["status"] == {
        "deny": "denied",
        "expire": "expired",
        "timeout": "expired",
    }.get(change, "blocked")
    assert (
        detail["content"] is None and b"notice original" not in f.config.db.read_bytes()
    )


@pytest.mark.asyncio
async def test_disconnect_at_headers_prevents_retry(f):
    await f.settings()
    path, retry = await f.pending()
    assert (await f.client.post(path + "/approve", headers=ADMIN)).is_success
    body = json.dumps(
        {
            "jsonrpc": "2.0",
            "method": "tools/call",
            "id": 1,
            "params": {"name": "mail_search", "arguments": retry},
        }
    ).encode()
    headers = httpx.Headers(
        bearer(f.config.integrations["reader"]) | {"Content-Type": "application/json"}
    )
    started = asyncio.Event()
    sent = []

    async def receive():
        if not started.is_set():
            return {"type": "http.request", "body": body}
        return {"type": "http.disconnect"}

    async def send(message):
        if message["type"] == "http.response.start":
            started.set()
        else:
            sent.append(message["body"])

    await f.app(
        {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.4"},
            "http_version": "1.1",
            "scheme": "https",
            "path": "/mcp",
            "query_string": b"",
            "method": "POST",
            "headers": [(k.lower(), v) for k, v in headers.raw],
        },
        receive,
        send,
    )
    assert not sent
    assert (await f.call(retry))["isError"]
    assert (await f.client.get(path)).json()["status"] == "disconnected"


@pytest.mark.asyncio
@pytest.mark.parametrize("review", [True, False])
@pytest.mark.parametrize("change", ["cleanup", "settings", "revoke", "outage"])
async def test_last_check_blocks_in_flight_disclosure(f, change, review):
    """Mutate state after the MCP reply headers, while Mail validation waits."""
    await f.settings(approval=review)
    args = QUERY
    if review:
        path, args = await f.pending()
        assert (await f.client.post(path + "/approve", headers=ADMIN)).is_success

    async def intervene():
        if change == "cleanup":
            await f.cleanup()
        elif change == "settings":
            await f.settings(approval=review, tier=1)
            await f.settings(approval=review, tier=0)
        elif change == "revoke":
            response = await f.client.post(
                "/admin/connections/reader/revoke", headers=ADMIN
            )
            response.raise_for_status()
        else:
            raise httpx.ReadTimeout("private failure")

    f.validate = intervene
    response = await f.call(args)
    assert response["isError"]
    assert "notice" not in str(response) and "private failure" not in str(response)
    activity = (await f.client.get(FEED)).json()["activity"]
    assert len(activity) == 1 and activity[0]["status"] == "blocked"
    assert b"notice original" not in f.config.db.read_bytes()


@pytest.mark.asyncio
async def test_copy_and_new_credentials_cannot_resume_a_proposal(f):
    await f.settings()
    path, args = await f.pending()
    assert (await f.client.post(path + "/approve", headers=ADMIN)).is_success
    result = await f.client.post(
        "/admin/connections/other/copy", json={"copy_from": "reader"}, headers=ADMIN
    )
    assert result.json()["connection"]["approval"]
    assert (await f.client.get(FEED, params={"integration_id": "other"})).json()[
        "total"
    ] == 0
    assert (await f.call(args, integration="other"))["isError"]

    await f.client.aclose()
    f.config.integrations["reader"] = secrets.token_urlsafe()
    await f.start()
    assert (await f.call(args))["isError"]
    closed = (await f.client.get(path)).json()
    assert closed["status"] == "blocked" and closed["content"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize("outcome", ["rejected", "timeout", "cancelled", "restart"])
async def test_cleanup_hides_and_only_restores_on_definitive_rejection(f, outcome):
    await f.settings(approval=False)
    shared = (await f.call())["structuredContent"]
    event = FEED + "/" + (await f.client.get(FEED)).json()["activity"][0]["id"]
    await f.settings(approval=True)
    review, retry = await f.pending()
    assert (await f.client.post(review + "/approve", headers=ADMIN)).is_success
    cleanup = f"/admin/mail/accounts/{f.account}/cleanup"
    ids = [f.message, "zz-missing"] if outcome == "rejected" else [f.message]

    async def inspect_fence():
        hidden = (await f.client.get(event)).json()
        assert hidden["cleanup_pending"] and hidden["status"] == "shared"
        assert hidden["content"] is None
        blocked = (await f.client.get(review)).json()
        assert blocked["status"] == "blocked" and blocked["content"] is None
        if outcome == "timeout":
            raise httpx.ReadTimeout("unknown")
        if outcome == "cancelled":
            raise asyncio.CancelledError

    async def forget():
        return await f.client.post(cleanup, headers=ADMIN, json={"message_ids": ids})

    f.before_cleanup = inspect_fence
    if outcome == "restart":
        # Simulate a crash after dispatch, before the finally block ran.
        assert Policies(f.config.db).begin_cleanup(f.account, ids)
        await inspect_fence()
        await f.client.aclose()
        await f.start()
    elif outcome == "cancelled":
        with pytest.raises(asyncio.CancelledError):
            await forget()
    else:
        reply = await forget()
        assert reply.status_code == (404 if outcome == "rejected" else 503)
    f.before_cleanup = None

    detail = (await f.client.get(event)).json()
    assert not detail["cleanup_pending"]
    if outcome == "rejected":
        assert detail["status"] == "shared" and detail["content"] == shared
        assert (
            await f.client.post(cleanup + "/reconcile", headers=ADMIN)
        ).status_code == 404
        with f.store.transaction() as db:
            assert db.execute("SELECT count(*) FROM messages").fetchone()[0] == 1
    else:
        assert detail["status"] == "content_removed" and detail["content"] is None
        assert b"notice original" not in f.config.db.read_bytes()
        assert (await f.client.post(cleanup + "/reconcile", headers=ADMIN)).json() == {
            "removed": 1
        }
    # A failed batch cannot revive a stale approval.
    assert (await f.call(retry))["isError"]
