"""Only synthetic identities. No provider calls or lasting credentials."""

import asyncio
import json
import secrets
from dataclasses import replace

import httpx
import pytest
from gateway.app import Config, create_app
from gateway.auth import COOKIE

BASE = "/admin/mail"
ADMIN = {"X-Admin": "1"}
GRANT = {"tier": 3, "account_ids": ["a"], "summaries": True}
DENY = {"tier": 0, "account_ids": [], "summaries": False}
SEARCH = {"name": "mail_search", "arguments": {"query": "room"}}
OPEN = {"name": "mail_open", "arguments": {"ref": "opaque"}}


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def config(tmp_path):
    return Config(
        secrets.token_urlsafe(),
        {k: secrets.token_urlsafe() for k in ("first", "second")},
        secrets.token_urlsafe(),
        tmp_path / "gateway.db",
    )


def gateway(config, handler):
    app = create_app(config=config, transport=httpx.MockTransport(handler))
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url=config.origin
    )


async def authorize(client, config):
    response = await client.post("/admin/session", headers=bearer(config.owner))
    assert response.status_code == 204
    cookie = response.headers["set-cookie"].lower()
    assert all(k in cookie for k in ("httponly", "secure", "samesite=lax", "path=/"))
    return client.cookies[COOKIE]


async def put(client, access, integration="first"):
    return await client.put(f"{BASE}/access/{integration}", headers=ADMIN, json=access)


async def rpc(client, config, params, method="tools/call", identity="first"):
    return await client.post(
        "/mcp",
        headers=bearer(config.integrations[identity]),
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
    )


def test_invalid_config_and_secret_separation(config, tmp_path, monkeypatch):
    for invalid in (
        {"owner": config.integrations["first"]},
        {"mail_secret": config.owner},
        {"origin": "http://unsafe"},
        {"origin": "https://host/other-path"},
        {"integrations": {"first": config.owner}},
        {"integrations": {"../unsafe": secrets.token_urlsafe()}},
        {"integrations": {"weak": ""}},
    ):
        with pytest.raises(ValueError):
            replace(config, **invalid)
    authfile, internal = tmp_path / "auth", tmp_path / "internal"
    authfile.write_text(
        json.dumps({"owner": config.owner, "integrations": config.integrations})
    )
    internal.write_text(config.mail_secret)
    monkeypatch.setenv("GATEWAY_AUTH_FILE", str(authfile))
    monkeypatch.setenv("MAIL_SECRET_FILE", str(internal))
    monkeypatch.setenv("GATEWAY_DB", str(config.db))
    monkeypatch.setenv("GATEWAY_ORIGIN", config.origin)
    monkeypatch.setenv("MAIL_URL", config.mail_url)
    assert Config.load() == config


@pytest.mark.asyncio
async def test_http_authentication_boundaries(config):
    async with gateway(config, pytest.fail) as client:
        assert (await client.get("/health")).status_code == 200
        for token in (config.integrations["first"], config.mail_secret):
            credentials = bearer(token)
            assert (
                await client.post("/admin/session", headers=credentials)
            ).status_code == 401
            assert (
                await client.post(
                    f"{BASE}/accounts/a/sync", headers=credentials | ADMIN
                )
            ).status_code == 401
            assert (
                await client.get(f"{BASE}/callback", headers=credentials)
            ).status_code == 401
        assert (await client.get(f"{BASE}/accounts")).status_code == 401
        assert (await client.get(f"{BASE}/access")).status_code == 401
        cross = {"Origin": "https://elsewhere.invalid"}
        response = await client.post(
            "/admin/session", headers=cross | bearer(config.owner)
        )
        assert response.status_code == 403
        await authorize(client, config)
        assert (await client.get(f"{BASE}/accounts", headers=cross)).status_code == 403
        assert (
            await client.post(f"{BASE}/connect", json={"registration": "gmail"})
        ).status_code == 403
        assert (
            await client.post(f"{BASE}/accounts/a/sync", headers=credentials | ADMIN)
        ).status_code == 401
        assert (
            await client.post("/mcp", headers=bearer(config.owner))
        ).status_code == 401
        assert (await client.post("/mcp")).status_code == 401
        assert (
            await client.post("/mcp", headers=cross | credentials)
        ).status_code == 403
        assert (await client.delete("/admin/session", headers=ADMIN)).status_code == 204
        assert (await client.get(f"{BASE}/access")).status_code == 401


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "outcome", ["connected", "unsupported_tenant", "identity_mismatch", "untrusted"]
)
async def test_session_binding_and_safe_callback(config, outcome):
    sessions = []
    code = secrets.token_urlsafe()

    async def handler(request):
        assert (
            request.headers["authorization"]
            == bearer(config.mail_secret)["Authorization"]
        )
        assert "cookie" not in request.headers
        sessions.append(request.headers["x-owner-session"])
        if request.url.path == f"{BASE}/connect":
            assert json.loads(request.content) == {"registration": "reg"}
            return httpx.Response(
                200, json={"authorization_url": "https://provider.invalid"}
            )
        assert request.method == "POST" and request.url.path == f"{BASE}/callback"
        assert not request.url.query
        assert json.loads(request.content) == {"state": "bound", "code": code}
        return httpx.Response(
            200, json={"result": code if outcome == "untrusted" else outcome}
        )

    async with gateway(config, handler) as client:
        for _ in range(2):
            cookie = await authorize(client, config)
            response = await client.post(
                f"{BASE}/connect", json={"registration": "reg"}, headers=ADMIN
            )
            assert response.status_code == 200
            callback = await client.get(
                f"{BASE}/callback",
                params={"state": "bound", "code": code, "other": "ignored"},
            )
            assert callback.status_code == 303
            successor = outcome if outcome != "untrusted" else "authorization_failed"
            assert callback.headers["location"] == f"/?mail={successor}"
            assert callback.headers["referrer-policy"] == "no-referrer"
            assert callback.headers["cache-control"] == "no-store"
            assert cookie not in sessions
    assert sessions[0] == sessions[1] != sessions[2] == sessions[3]


@pytest.mark.asyncio
async def test_grants_are_explicit_strict_and_restart_safe(config):
    def handler(request):
        assert request.url.path == f"{BASE}/accounts"
        return httpx.Response(200, json={"accounts": [{"id": "a"}, {"id": "b"}]})

    async with gateway(config, handler) as client:
        original_cookie = await authorize(client, config)
        assert (await put(client, GRANT, integration="missing")).status_code == 404
        assert (
            await put(client, GRANT | {"account_ids": ["unknown"]})
        ).status_code == 404
        for invalid in (
            {"tier": True},
            {"tier": 4},
            {"tier": -1},
            {"summaries": 1},
            {"summaries": "true"},
            {"account_ids": ["a", "a"]},
            {"account_ids": ["*"]},
            {"role": "owner"},
        ):
            assert (await put(client, GRANT | invalid)).status_code == 422
        assert (await put(client, GRANT)).json() == {"integration_id": "first", **GRANT}
    assert config.owner.encode() not in config.db.read_bytes()
    async with gateway(config, pytest.fail) as client:
        client.cookies.set(COOKIE, original_cookie)
        assert (await client.get(f"{BASE}/access")).status_code == 401
        client.cookies.clear()
        await authorize(client, config)
        settings = (await client.get(f"{BASE}/access")).json()["integrations"]
        assert settings == [
            {"integration_id": "first", **GRANT},
            {"integration_id": "second", **DENY},
        ]
        assert (await put(client, DENY)).status_code == 200


@pytest.mark.asyncio
async def test_mcp_handshake_and_scope_spoofing(config):
    async with gateway(config, pytest.fail) as client:
        init = await rpc(
            client, config, {"protocolVersion": "2025-11-25"}, "initialize"
        )
        assert init.json()["result"]["protocolVersion"] == "2025-11-25"
        ready = await client.post(
            "/mcp",
            headers=bearer(config.integrations["first"]),
            json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        )
        assert ready.status_code == 202 and not ready.content
        listing = await rpc(client, config, {}, "tools/list")
        assert {tool["name"] for tool in listing.json()["result"]["tools"]} == {
            "mail_open",
            "mail_search",
        }
        for invalid in (
            SEARCH | {"tier": 3},
            {"name": "mail_cleanup"},
            {"name": "mail_connect"},
            {"name": "mail_search", "arguments": {"query": "a", "limit": 101}},
            {"name": "mail_search", "arguments": {"query": "a", "account_ids": ["a"]}},
            {"name": "mail_search", "arguments": {"query": "a", "tier": 3}},
            {"name": "mail_open", "arguments": {"ref": "x", "summaries": True}},
            {
                "name": "mail_open",
                "arguments": {"ref": "x", "integration_id": "second"},
            },
        ):
            response = await rpc(client, config, invalid)
            assert response.json()["error"]["code"] == -32602
        assert (
            await rpc(
                client,
                config,
                {
                    "name": "mail_search",
                    "arguments": {"query": "room", "account_id": "a"},
                },
            )
        ).json()["result"]["isError"]


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", [OPEN, SEARCH])
@pytest.mark.parametrize("change", ["downgrade", "revoke", "cleanup", "repeated"])
async def test_change_while_mail_is_busy(config, operation, change):
    release, waiting = asyncio.Event(), asyncio.Event()
    calls = []

    async def handler(request):
        if request.url.path == f"{BASE}/accounts":
            return httpx.Response(200, json={"accounts": [{"id": "a"}]})
        if request.url.path.endswith("/cleanup"):
            return httpx.Response(200, json={"removed": 1})
        assert "x-owner-session" not in request.headers
        claims = json.loads(request.content)
        assert claims["integration_id"] == "first"
        calls.append(claims)
        if len(calls) == 1:
            waiting.set()
            await asyncio.wait_for(release.wait(), 5)
            text = "Private"
        else:
            if change == "repeated":
                assert (await put(client, DENY)).status_code == 200
            if change in {"revoke", "cleanup"}:
                return httpx.Response(404, json={"error": "not_found"})
            text = "Public"
        if operation is SEARCH:
            data = {"results": [{"account_id": "a", "preview": text}]}
        else:
            data = {"account_id": "a", "excerpts": [text]}
            if claims["summaries"]:
                data["summaries"] = ["Generated"]
        return httpx.Response(200, json=data)

    async with gateway(config, handler) as client:
        await authorize(client, config)
        assert (await put(client, GRANT)).status_code == 200
        call = asyncio.create_task(rpc(client, config, operation))
        await asyncio.wait_for(waiting.wait(), 5)
        if change == "cleanup":
            response = await client.post(
                f"{BASE}/accounts/a/cleanup", headers=ADMIN, json={"message_ids": ["m"]}
            )
        else:
            response = await put(
                client, DENY if change == "revoke" else DENY | {"account_ids": ["a"]}
            )
        assert response.status_code == 200
        release.set()
        result = await call
        assert "Private" not in result.text and "Generated" not in result.text
        assert len(calls) == 2
        if change == "downgrade":
            assert calls[1]["tier"] == 0 and calls[1]["summaries"] is False
            assert "Public" in result.text
        else:
            assert result.json()["result"]["isError"]


@pytest.mark.asyncio
async def test_outage_and_invalid_reply_are_safe_errors(config):
    async def handler(request):
        if request.url.path == "/internal/open":
            return httpx.Response(
                200, json={"account_id": "outside", "excerpts": ["unpermitted"]}
            )
        if request.url.path == "/internal/search":
            raise httpx.ReadTimeout("unpermitted")
        return httpx.Response(409, json={"error": "unpermitted"})

    async with gateway(config, handler) as client:
        await authorize(client, config)
        assert (await client.post(f"{BASE}/accounts/a/sync", headers=ADMIN)).json() == {
            "error": "invalid_request"
        }
        for operation in (SEARCH, OPEN):
            response = await rpc(client, config, operation)
            assert response.json()["result"]["isError"]
            assert "unpermitted" not in response.text


@pytest.mark.asyncio
async def test_slow_grant_cannot_overwrite_a_newer_revocation(config):
    waiting, release = asyncio.Event(), asyncio.Event()

    async def handler(request):
        assert request.url.path == BASE + "/accounts"
        waiting.set()
        await asyncio.wait_for(release.wait(), 5)
        return httpx.Response(200, json={"accounts": [{"id": "a"}]})

    async with gateway(config, handler) as client:
        await authorize(client, config)
        older = asyncio.create_task(put(client, GRANT))
        await asyncio.wait_for(waiting.wait(), 5)
        assert (await put(client, DENY)).status_code == 200
        release.set()
        assert (await older).status_code == 409
        current = (await client.get(BASE + "/access")).json()["integrations"][0]
        assert current == {"integration_id": "first", **DENY}


@pytest.mark.asyncio
async def test_uncertain_cleanup_before_commit_stays_closed_until_exact_retry(config):
    path = BASE + "/accounts/a/cleanup"
    batch = {"message_ids": ["one", "two"]}
    attempts = []

    async def handler(request):
        if request.url.path == BASE + "/accounts":
            return httpx.Response(200, json={"accounts": [{"id": "a"}]})
        if request.url.path == path:
            attempts.append(json.loads(request.content))
            if len(attempts) == 1:
                raise httpx.ReadTimeout("unknown outcome")
            if len(attempts) == 2:
                return httpx.Response(202, json={"removed": 2})
            if len(attempts) == 3:
                return httpx.Response(200, json={"removed": 1})
            return httpx.Response(200, json={"removed": 2})
        assert len(attempts) == 4
        return httpx.Response(200, json={"results": [], "total": 0})

    async with gateway(config, handler) as client:
        await authorize(client, config)
        assert (await put(client, GRANT)).status_code == 200
        for _ in range(3):
            reply = await client.post(path, headers=ADMIN, json=batch)
            assert reply.status_code == 503
            # Changing grants cannot clear an outstanding cleanup.
            assert (await put(client, GRANT, "second")).status_code == 200
            for operation in (SEARCH, OPEN):
                assert (await rpc(client, config, operation, identity="second")).json()[
                    "result"
                ]["isError"]
        confirmed = await client.post(
            path, headers=ADMIN, json={"message_ids": ["two", "one"]}
        )
        assert confirmed.json() == {"removed": 2}
        assert attempts == [batch] * 4
        assert not (await rpc(client, config, SEARCH)).json()["result"]["isError"]


@pytest.mark.asyncio
async def test_cleanup_can_start_while_asgi_headers_are_being_sent(config):
    async def handler(request):
        if request.url.path == BASE + "/accounts":
            return httpx.Response(200, json={"accounts": [{"id": "a"}]})
        if request.url.path.endswith("/cleanup"):
            return httpx.Response(200, json={"removed": 1})
        return httpx.Response(200, json={"account_id": "a", "excerpts": ["forgotten"]})

    app = create_app(config=config, transport=httpx.MockTransport(handler))

    async def intercept(scope, receive, send):
        async def forward(message):
            await send(message)
            if scope["path"] == "/mcp" and message["type"] == "http.response.start":
                response = await client.post(
                    BASE + "/accounts/a/cleanup",
                    headers=ADMIN,
                    json={"message_ids": ["m"]},
                )
                assert response.status_code == 200

        await app(scope, receive, forward)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=intercept), base_url=config.origin
    ) as client:
        await authorize(client, config)
        assert (await put(client, GRANT)).status_code == 200
        reply = await rpc(client, config, OPEN)
        assert reply.json()["result"]["isError"]
        assert "forgotten" not in reply.text


@pytest.mark.asyncio
async def test_delayed_ack_cannot_release_a_different_cleanup(config):
    path = BASE + "/accounts/a/cleanup"
    started, delayed = asyncio.Event(), asyncio.Event()

    async def handler(request):
        if request.url.path == BASE + "/accounts":
            return httpx.Response(200, json={"accounts": [{"id": "a"}]})
        if request.url.path == path:
            if json.loads(request.content)["message_ids"] == ["second"]:
                raise httpx.ReadTimeout("uncertain")
            if not started.is_set():
                started.set()
                await delayed.wait()
            return httpx.Response(200, json={"removed": 1})
        pytest.fail("Read reached Mail during unresolved cleanup")

    async with asyncio.timeout(5), gateway(config, handler) as client:
        await authorize(client, config)
        assert (await put(client, GRANT)).status_code == 200
        first = asyncio.create_task(
            client.post(path, headers=ADMIN, json={"message_ids": ["first"]})
        )
        await started.wait()
        assert (
            await client.post(path + "/reconcile", headers=ADMIN)
        ).status_code == 200
        assert (
            await client.post(path, headers=ADMIN, json={"message_ids": ["second"]})
        ).status_code == 503
        delayed.set()
        assert (await first).status_code == 200
        assert (await rpc(client, config, OPEN)).json()["result"]["isError"]
