"""Both ASGI applications, real OAuth, Gmail, MIME, publication and retrieval code.

Only the upstream HTTPS transport, clock and local inference functions are synthetic.
"""

import base64
import json
import secrets
from urllib.parse import parse_qs, urlsplit

import httpx
import numpy as np
import pytest
from gateway.app import Config, create_app
from mail.app import create_app as mail_app
from mail.db import Database
from mail.processing import Processor
from mail.providers import Providers
from mail.sync import Scheduler
from mail.worker import Worker

ADMIN = {"X-Admin": "1"}
BASE = "/admin/mail"
START = 1700000000
RAW = (
    b"Received: via routing-only-sentinel\r\n"
    b"From: tutor@example.org\r\n"
    b"Subject: Exam notice purplemark\r\n"
    b"Date: Tue, 14 Nov 2023 22:13:21 +0000\r\n"
    b"Content-Type: text/plain; charset=utf-8\r\n\r\n"
    b"The exam room is upstairs.\r\n"
)


class GmailHTTP:
    def __init__(self):
        self.profile = "primary"
        self.refresh = secrets.token_urlsafe()
        self.token = secrets.token_urlsafe()
        self.calls = []
        self.deleted = False

    def __call__(self, request):
        self.calls.append(request.url.path)
        route = request.url.path.rsplit("/", 1)[-1]
        if route == "token":
            response = {
                "access_token": self.token,
                "refresh_token": self.refresh,
                "expires_in": 3600,
            }
        elif route == "userinfo":
            response = {
                "email_verified": True,
                "sub": self.profile,
                "email": self.profile + "@example.org",
            }
        elif route == "profile":
            response = {"historyId": "1"}
        elif route == "messages":
            response = {"messages": [{"id": "msg"}]}
        elif route == "history":
            event = "messagesDeleted" if self.deleted else "messagesAdded"
            response = {
                "historyId": str(int(request.url.params["startHistoryId"]) + 1),
                "history": [{event: [{"message": {"id": "msg"}}]}],
            }
        elif route == "msg" and request.url.params["format"] == "full":
            response = {
                "id": "msg",
                "labelIds": ["INBOX"],
                "internalDate": str((START + 1) * 1000),
            }
        elif route == "msg" and request.url.params["format"] == "raw":
            response = {"raw": base64.urlsafe_b64encode(RAW).decode()}
        else:
            pytest.fail("Unexpected Gmail request")
        return httpx.Response(200, json=response)


def qwen(task, sources):
    result = []
    for i, source in enumerate(sources):
        assert "routing-only-sentinel" not in source.text
        if task == "sensitivity":
            if source.kind == "subject":
                result.append({"source": i, "quote": "purplemark", "category": "never"})
            elif source.kind == "sender":
                result.append({"source": i, "quote": source.text, "category": "email"})
        elif source.kind == "body_excerpt":
            result.append({"source": i, "quote": source.text.strip()})
    return result


class Encoder:
    def encode(self, text):
        assert "purplemark" not in text
        vector = np.zeros(384, dtype=np.float32)
        vector[int("exam" in text.lower())] = 1
        return vector


class Boundary(httpx.ASGITransport):
    """Allow a policy edit after real Mail serialization but before Gateway returns."""

    downgrade = None

    async def handle_async_request(self, request):
        reply = await super().handle_async_request(request)
        if self.downgrade and request.url.path == "/internal/open":
            change, self.downgrade = self.downgrade, None
            await change(0)
        return reply


async def call(client, config, name, **arguments):
    response = await client.post(
        "/mcp",
        headers={"Authorization": f"Bearer {config.integrations['reader']}"},
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        },
    )
    response.raise_for_status()
    assert (
        "purplemark" not in response.text
        and "routing-only-sentinel" not in response.text
    )
    return response.json()["result"]


async def authorize_inbox(client, path="/connect"):
    payload = (
        {"registration": "home", "display_name": "Personal"}
        if path == "/connect"
        else {}
    )
    start = await client.post(BASE + path, json=payload, headers=ADMIN)
    start.raise_for_status()
    url = urlsplit(start.json()["authorization_url"])
    assert url.hostname == "accounts.google.com"
    params = parse_qs(url.query)
    assert "select_account" in params["prompt"][0]
    finish = await client.get(
        BASE + "/callback",
        params={"state": params["state"][0], "code": secrets.token_urlsafe()},
    )
    assert finish.status_code == 303
    return finish.headers["location"]


@pytest.mark.asyncio
async def test_mail_dashboard_and_mcp(tmp_path, caplog):
    config = Config(
        secrets.token_urlsafe(),
        {"reader": secrets.token_urlsafe()},
        secrets.token_urlsafe(),
        tmp_path / "gateway.db",
        mode="test",
    )
    secret = secrets.token_urlsafe()
    registration = tmp_path / "registration.json"
    registration.write_text(
        json.dumps(
            {
                "redirect_uri": config.origin + BASE + "/callback",
                "registrations": [
                    {
                        "id": "home",
                        "provider": "gmail",
                        "client_id": "synthetic",
                        "client_secret": secret,
                    }
                ],
            }
        )
    )
    now = START
    store = Database(tmp_path / "mail.db", clock=lambda: now)
    gmail = GmailHTTP()
    providers = Providers(
        registration,
        tmp_path / "private",
        client=httpx.Client(transport=httpx.MockTransport(gmail)),
    )
    processor = Processor(qwen, lambda _: [])
    encoder = Encoder()
    poller = Scheduler(store, providers)
    worker = Worker(store, providers, processor, encoder)
    mail = mail_app(
        store=store,
        secret=config.mail_secret,
        providers=providers,
        encoder=encoder,
        processor=processor,
        background=False,
    )
    internal = Boundary(app=mail)
    async with httpx.AsyncClient(transport=internal, base_url=config.mail_url) as other:
        assert (await other.get(BASE + "/accounts")).status_code == 401
    gateway = create_app(config=config, transport=internal)
    payloads = []

    async def record_response(response):
        payloads.append(await response.aread())

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=gateway),
        base_url=config.origin,
        event_hooks={"response": [record_response]},
    ) as client:
        assert (await client.get(BASE + "/accounts")).status_code == 401
        login = await client.post(
            "/admin/session", headers={"Authorization": f"Bearer {config.owner}"}
        )
        assert login.status_code == 204

        async def accounts():
            response = await client.get(BASE + "/accounts")
            response.raise_for_status()
            return response.json()["accounts"]

        assert await accounts() == []
        assert not poller.step() and not worker.step() and not gmail.calls
        redirect = await authorize_inbox(client)
        assert [path.rsplit("/", 1)[-1] for path in gmail.calls] == [
            "token",
            "userinfo",
        ]
        (inbox,) = await accounts()
        account = inbox["id"]
        assert redirect == f"/?mail=connected&account={account}"
        path = f"{BASE}/accounts/{account}"
        assert inbox["address"] == "primary@example.org"
        assert (
            inbox["display_name"] == "Personal"
            and inbox["import_state"] == "unselected"
        )
        rename = await client.patch(
            path, headers=ADMIN, json={"display_name": "Renamed"}
        )
        assert rename.json() == {**inbox, "display_name": "Renamed"}
        assert (
            await client.patch(
                path,
                headers=ADMIN,
                json={"display_name": "Other", "address": "other@example.org"},
            )
        ).status_code == 422
        settings = await client.get(BASE + "/access")
        assert settings.json()["integrations"][0]["account_ids"] == []

        assert not poller.step() and not worker.step()
        assert (await client.post(path + "/sync", headers=ADMIN)).status_code == 409
        assert (
            await client.put(
                BASE + "/access/reader",
                json={"account_ids": [account], "tier": 0, "summaries": False},
                headers=ADMIN,
            )
        ).status_code == 409
        assert len(gmail.calls) == 2
        now += 0.5
        assert (
            await client.put(path + "/import", json={"mode": "new"}, headers=ADMIN)
        ).status_code == 200
        now += 2
        assert poller.step() and not poller.step()
        (inbox,) = await accounts()
        assert inbox["last_success_at"] and inbox["coverage"] == "partial"
        assert inbox["counts"]["pending"] == 1 and inbox["counts"]["searchable"] == 0
        assert (
            await client.put(path + "/import", json={"mode": "new"}, headers=ADMIN)
        ).status_code == 200
        assert worker.step()
        (inbox,) = await accounts()
        assert inbox["counts"]["fetched"] == inbox["counts"]["searchable"] == 1
        assert inbox["coverage"] == "complete"
        live_db = b"".join(path.read_bytes() for path in tmp_path.glob("*.db*"))
        assert b"upstairs" in live_db
        assert b"purplemark" not in live_db
        blocked = await call(
            client, config, "mail_search", query="exam", account_id=account
        )
        assert blocked["isError"]

        async def allow(level):
            grant = {"account_ids": [account], "tier": level, "summaries": level > 0}
            assert (
                await client.put(BASE + "/access/reader", headers=ADMIN, json=grant)
            ).status_code == 200

        await allow(3)
        read_count = len(gmail.calls)
        invalid = await client.post(
            "/mcp",
            headers={"Authorization": f"Bearer {config.integrations['reader']}"},
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "mail_search",
                    "arguments": {"query": "exam", "after": "2023-13-01T12:00:00Z"},
                },
            },
        )
        assert invalid.json()["error"]["code"] == -32602
        search = (await call(client, config, "mail_search", query="exam"))[
            "structuredContent"
        ]
        assert search["total"] == 1 and search["coverage"] == "complete"
        ref = search["results"][0]["ref"]
        opened = (await call(client, config, "mail_open", ref=ref))["structuredContent"]
        assert opened["summaries"] and opened["sender"] == "tutor@example.org"
        internal.downgrade = allow
        lowered = (await call(client, config, "mail_open", ref=ref))[
            "structuredContent"
        ]
        assert internal.downgrade is None
        assert "summaries" not in lowered and lowered["sender"] is None
        assert "upstairs" in lowered["excerpts"][0] and len(gmail.calls) == read_count

        gmail.profile = "different"
        assert (
            await authorize_inbox(client, f"/accounts/{account}/reconnect")
            == "/?mail=identity_mismatch"
        )
        assert await accounts() == [inbox]
        gmail.deleted = True
        accepted = await client.post(path + "/sync", headers=ADMIN)
        assert accepted.status_code == 202 and accepted.json()["accepted"]
        assert poller.step() and gmail.calls[-1].endswith("/history")
        retained = (await call(client, config, "mail_open", ref=ref))[
            "structuredContent"
        ]
        assert retained["source_state"] == "removed" and retained["excerpts"]

        messages = await client.get(path + "/messages")
        (entry,) = messages.json()["messages"]
        assert "purplemark" not in messages.text
        forgotten = await client.post(
            path + "/cleanup", headers=ADMIN, json={"message_ids": [entry["id"]]}
        )
        assert forgotten.json() == {"removed": 1}
        gmail.deleted = False
        assert (await client.post(path + "/sync", headers=ADMIN)).status_code == 202
        assert poller.step() and not worker.step()
        assert (await call(client, config, "mail_open", ref=ref))["isError"]
        assert (await call(client, config, "mail_search", query="exam"))[
            "structuredContent"
        ]["total"] == 0

    providers.close()
    public_and_stored = (
        b"".join(payloads)
        + live_db
        + config.db.read_bytes()
        + store.path.read_bytes()
        + caplog.text.encode()
    )
    for sensitive in (
        config.owner,
        config.mail_secret,
        config.integrations["reader"],
        secret,
        gmail.refresh,
        gmail.token,
        "routing-only-sentinel",
    ):
        assert sensitive.encode() not in public_and_stored
