"""Hold replies on the private HTTP boundary, without sleeps or provider calls."""

import asyncio
import json
import secrets

import httpx
import numpy as np
import pytest
from gateway.app import Config, create_app
from mail.app import create_app as mail_app
from mail.db import Database
from mail.policy import Taxonomy
from mail.processing import Revision, Segment
from mail.providers import Change, Grant, Page, Providers
from mail.sync import Scheduler
from mail.worker import Worker

ADMIN = {"X-Admin": "1"}
BASE = "/admin/mail"


class Encoder:
    def encode(self, text):
        return np.zeros(4, dtype=np.float32)


def seed(store, name):
    grant = Grant("gmail", "test", name, f"{name}@example.org", name, name, None)
    store.link(grant)
    store.choose(store.account_id(grant), "new")
    scheduler = Scheduler(store, None)
    poll = scheduler.claim()
    account = poll["id"]
    scheduler.commit(poll, Page([Change("m", "v", store.clock())], "seen", False))
    worker = Worker(store, None, None, Encoder())
    job = worker.claim()
    revision = Revision((Segment("body_excerpt", f"notice {name}"),))
    assert worker.publish(job, revision, Taxonomy.load())
    return account, job["message_id"]


@pytest.mark.asyncio
@pytest.mark.parametrize("lose_reply", [False, True])
async def test_cleanup_fences_snapshot_until_confirmed(tmp_path, lose_reply):
    config = Config(
        secrets.token_urlsafe(),
        {"reader": secrets.token_urlsafe()},
        secrets.token_urlsafe(),
        tmp_path / "gateway.db",
        mode="test",
    )
    store = Database(tmp_path / "mail.db")
    affected, uid = seed(store, "forgotten")
    other, _ = seed(store, "unaffected")
    providers = Providers(tmp_path / "absent", tmp_path / "grants")
    backend = httpx.ASGITransport(
        app=mail_app(
            store=store,
            secret=config.mail_secret,
            providers=providers,
            encoder=Encoder(),
            processor=object(),
            background=False,
        )
    )
    cleanup = f"{BASE}/accounts/{affected}/cleanup"
    started, commit, committed, acknowledge = (asyncio.Event() for _ in range(4))
    held = {path: asyncio.Event() for path in ("/internal/search", "/internal/open")}
    release = asyncio.Event()
    hold = False
    batches = []

    async def proxy(request):
        path = request.url.path
        if path == cleanup:
            batches.append(json.loads(request.content))
            if len(batches) == 1:
                started.set()
                await commit.wait()
                reply = await backend.handle_async_request(request)
                assert reply.status_code == 200
                committed.set()
                await acknowledge.wait()
                if lose_reply:
                    raise httpx.ReadTimeout("lost cleanup acknowledgement")
                return reply
        if path in held and started.is_set() and not acknowledge.is_set():
            assert json.loads(request.content)["account_ids"] == [other]
        reply = await backend.handle_async_request(request)
        if path in held and hold and not held[path].is_set():
            assert b"notice forgotten" in await reply.aread()
            held[path].set()
            await release.wait()
        return reply

    def client():
        app = create_app(config=config, transport=httpx.MockTransport(proxy))
        return httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=config.origin
        )

    async def login(browser):
        response = await browser.post(
            "/admin/session", headers={"Authorization": f"Bearer {config.owner}"}
        )
        assert response.status_code == 204

    async def read(browser, **arguments):
        name = "mail_open" if "ref" in arguments else "mail_search"
        response = await browser.post(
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
        return response.json()["result"]

    async def check_blocked(browser):
        assert (await read(browser, query="notice", account_id=affected))["isError"]
        assert (await read(browser, ref=refs[affected]))["isError"]
        assert (await read(browser, ref=refs[other]))["structuredContent"][
            "excerpts"
        ] == ["notice unaffected"]
        page = (await read(browser, query="notice"))["structuredContent"]
        assert page["coverage"] == "partial" and page["total"] == 1
        assert page["results"][0]["account_id"] == other

    async with asyncio.timeout(10), client() as browser:
        await login(browser)
        access = {"account_ids": [affected, other], "tier": 3, "summaries": True}
        assert (
            await browser.put(BASE + "/access/reader", headers=ADMIN, json=access)
        ).status_code == 200
        first = (await read(browser, query="notice"))["structuredContent"]
        refs = {r["account_id"]: r["ref"] for r in first["results"]}
        hold = True
        search = asyncio.create_task(read(browser, query="notice"))
        opened = asyncio.create_task(read(browser, ref=refs[affected]))
        for event in held.values():
            await event.wait()
        cleanup_task = asyncio.create_task(
            browser.post(cleanup, headers=ADMIN, json={"message_ids": [uid]})
        )
        await started.wait()
        # Mail has not deleted anything yet. The original grant remains visible to the owner.
        await check_blocked(browser)
        assert (await browser.get(BASE + "/access")).json()["integrations"][0][
            "account_ids"
        ] == [affected, other]
        commit.set()
        await committed.wait()
        release.set()
        # Return both old, already serialized snapshots before the cleanup acknowledgement.
        results = await asyncio.gather(search, opened)
        assert "notice forgotten" not in json.dumps(results)
        assert results[0]["structuredContent"]["total"] == 1 and results[1]["isError"]
        await check_blocked(browser)
        acknowledge.set()
        reply = await cleanup_task
        if lose_reply:
            assert reply.status_code == 503 and reply.json() == {
                "error": "cleanup_uncertain"
            }
        else:
            assert reply.json() == {"removed": 1}

    async with client() as restarted:
        await login(restarted)
        if lose_reply:
            await check_blocked(restarted)
            conflict = await restarted.post(
                cleanup, headers=ADMIN, json={"message_ids": ["different"]}
            )
            assert conflict.status_code == 409
            retry = await restarted.post(cleanup + "/reconcile", headers=ADMIN)
            assert retry.json() == {"removed": 1}
            assert batches == [{"message_ids": [uid]}] * 2
        page = (await read(restarted, query="notice", account_id=affected))[
            "structuredContent"
        ]
        assert page["total"] == 0 and page["coverage"] == "complete"
        assert (await read(restarted, ref=refs[affected]))["isError"]
        assert (await read(restarted, query="notice"))["structuredContent"][
            "total"
        ] == 1
    providers.close()
