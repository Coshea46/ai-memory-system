"""Synthetic requests delivered to the real production middleware and handlers."""

import base64
import io
import json
import secrets
from dataclasses import replace
from pathlib import Path

import httpx
import pytest
from gateway.app import Config, create_app
from gateway.config import ADMIN_PORT, MCP_PORT
from gateway.policy.mail import Access, Policies
from PIL import Image

ROOT = "/admin/connections"
HEADERS = {"Tailscale-User-Login": "owner@example.invalid", "X-Admin": "1"}
SETTINGS = {
    "account_ids": ["a"],
    "tier": 2,
    "approval": True,
    "summaries": True,
    "retention_days": 7,
}
LIST = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}


@pytest.fixture
def config(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "GATEWAY_ASSETS",
        str(Path(__file__).resolve().parents[3] / "apps/dashboard/src"),
    )
    return Config(
        secrets.token_urlsafe(),
        {"legacy": secrets.token_urlsafe()},
        secrets.token_urlsafe(),
        tmp_path / "gateway.db",
        origin="https://dashboard.invalid",
        login=HEADERS["Tailscale-User-Login"],
        mcp_origin="https://dashboard.invalid:8443",
    )


def client(app, config, port=ADMIN_PORT, peer="127.0.0.1", headers=None):
    async def bound(scope, receive, send):
        scope["server"] = ("127.0.0.1", port)
        await app(scope, receive, send)

    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=bound, client=(peer, 4567)),
        base_url=config.origin if port == ADMIN_PORT else config.mcp_origin,
        headers=headers,
    )


def auth(token):
    return {"Authorization": "Bearer " + token}


@pytest.mark.asyncio
async def test_private_listeners(config, monkeypatch):
    app = create_app(config=config, transport=httpx.MockTransport(pytest.fail))
    for login in ("", "a,b", "two logins"):
        with pytest.raises(ValueError):
            replace(config, login=login)
    for name in ("GATEWAY_OWNER_LOGIN", "GATEWAY_ORIGIN", "GATEWAY_MCP_ORIGIN"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GATEWAY_MODE", "test")
    with pytest.raises(RuntimeError):
        Config.load()

    async with client(app, config) as web:
        for extra in (
            {},
            {"Tailscale-User-Login": "other@example.invalid"},
            [("Tailscale-User-Login", config.login)] * 2,
            HEADERS | {"Host": "unknown.invalid"},
            HEADERS | {"Origin": config.mcp_origin},
        ):
            assert (await web.get("/", headers=extra)).status_code == 403
        assert (await web.get("/app.js")).status_code == 403
        assert (
            await web.post("/admin/session", headers=HEADERS | auth(config.owner))
        ).status_code == 403
        assert (await web.get(ROOT, headers=HEADERS)).status_code == 401
        callback = await web.get(
            "/admin/mail/callback",
            params={"code": "expired-synthetic"},
            headers=HEADERS,
        )
        assert (
            callback.status_code == 303
            and callback.headers["location"] == "/?mail=invalid_state"
        )
        page = await web.get("/", headers=HEADERS)
        assert (
            "Memory System" in page.text
            and "default-src 'self'" in page.headers["content-security-policy"]
        )
        assert (await web.get(ROOT, headers=HEADERS)).status_code == 200
        assert (await web.get(ROOT)).status_code == 403
        assert (
            await web.post(
                ROOT,
                headers={"Tailscale-User-Login": config.login},
                json={"name": "no"},
            )
        ).status_code == 403
        assert (
            await web.post(
                "/mcp", headers=HEADERS | auth(config.integrations["legacy"]), json=LIST
            )
        ).status_code == 403
        async with client(app, config, peer="172.19.0.5") as untrusted:
            untrusted.cookies.update(web.cookies)
            assert (
                await untrusted.get(
                    ROOT, headers=HEADERS | {"X-Forwarded-For": "127.0.0.1"}
                )
            ).status_code == 403
        async with client(app, config, MCP_PORT) as mcp:
            mcp.cookies.update(web.cookies)
            for path in (
                "/",
                "/admin/activity",
                "/admin/session",
                ROOT,
                "/admin/mail/accounts",
                "/app.js",
            ):
                assert (await mcp.get(path, headers=HEADERS)).status_code == 403
            assert (
                await mcp.post("/mcp", headers=HEADERS, json=LIST)
            ).status_code == 401
            assert (
                await mcp.post("/mcp", headers=auth(config.owner), json=LIST)
            ).status_code == 401
            assert (
                await mcp.post(
                    "/mcp", headers=auth(config.integrations["legacy"]), json=LIST
                )
            ).status_code == 200


def icon(width=20):
    raw = io.BytesIO()
    Image.new("RGBA", (width, 10), "blue").save(raw, "PNG")
    return "data:image/png;base64," + base64.b64encode(raw.getvalue()).decode()


@pytest.mark.asyncio
async def test_credentials_copy_and_restart(config, caplog):
    accounts = [
        {"id": "a", "activated_at": "2026-01-01T00:00:00Z", "import_state": "complete"}
    ]

    def mail(request):
        assert request.url.path == "/admin/mail/accounts"
        return httpx.Response(200, json={"accounts": accounts})

    def restart():
        return create_app(config=config, transport=httpx.MockTransport(mail))

    app = restart()
    async with (
        client(app, config, headers=HEADERS) as web,
        client(app, config, MCP_PORT) as mcp,
    ):
        await web.get("/")
        for bad in [
            "https://icons.invalid",
            "data:image/svg+xml;base64,AAAA",
            "data:image/png;base64,YQ==",
            icon(513),
        ]:
            assert (
                await web.post(ROOT, json={"name": "bad", "icon": bad})
            ).status_code == 422
        first = (
            (await web.post(ROOT, json={"name": "Atlas", "icon": icon()}))
            .raise_for_status()
            .json()
        )
        a = first["connection"]["id"]
        assert first["url"] == config.mcp_origin + "/mcp"
        assert first["connection"]["icon"].startswith("data:image/png")
        assert (
            first["connection"]["account_ids"] == []
            and not first["connection"]["approval"]
        )
        assert (
            first["connection"]["retention_days"] == 30
            and not first["connection"]["last_seen"]
        )
        assert (
            await mcp.post("/mcp", headers=auth(first["token"]), json=LIST)
        ).status_code == 200
        assert (await web.put(f"{ROOT}/{a}/settings", json=SETTINGS)).status_code == 200
        stale = SETTINGS | {
            "expected_generation": first["connection"]["generation"],
            "tier": 3,
        }
        assert (await web.put(f"{ROOT}/{a}/settings", json=stale)).status_code == 409
        assert (
            await web.post(
                ROOT, json={"name": "stale", "copy_from": a, "source_generation": 0}
            )
        ).status_code == 409
        second = (
            (await web.post(ROOT, json={"name": "Claude", "copy_from": a}))
            .raise_for_status()
            .json()
        )
        b = second["connection"]["id"]
        assert (
            a != b
            and second["token"] != first["token"]
            and not second["connection"]["icon"]
        )
        assert second["connection"]["last_seen"] is None
        assert all(second["connection"][k] == v for k, v in SETTINGS.items())
        assert (
            await web.put(
                f"{ROOT}/{a}/settings", json=SETTINGS | {"tier": 0, "account_ids": []}
            )
        ).status_code == 200
        rows = (await web.get(ROOT)).json()["connections"]
        assert (
            rows[1]["last_seen"]
            and rows[1]["account_ids"] == []
            and rows[2]["account_ids"] == ["a"]
        )
        accounts[0].update(activated_at=None, import_state="unselected")
        assert (
            await web.post(ROOT, json={"name": "invalid", "copy_from": b})
        ).status_code == 409
        assert (
            await web.post(f"{ROOT}/{a}/copy", json={"copy_from": b})
        ).status_code == 409
        assert (await web.put(f"{ROOT}/{a}/settings", json=SETTINGS)).status_code == 409
        assert (await web.get(ROOT)).json()["connections"] == rows
        accounts[0].update(activated_at="2026-01-01T00:00:00Z", import_state="complete")
        copied = (
            (await web.post(f"{ROOT}/{a}/copy", json={"copy_from": b}))
            .raise_for_status()
            .json()["connection"]
        )
        assert (
            all(copied[k] == v for k, v in SETTINGS.items())
            and copied["icon"] == first["connection"]["icon"]
        )
        assert copied["name"] == "Atlas" and copied["last_seen"]
        token = (await web.post(f"{ROOT}/{a}/rotate")).json()["token"]
        assert (
            await mcp.post("/mcp", headers=auth(first["token"]), json=LIST)
        ).status_code == 401
        assert (await web.post(f"{ROOT}/{b}/revoke")).status_code == 200
        assert (await web.post(ROOT + "/legacy/revoke")).status_code == 200

    app = restart()
    async with (
        client(app, config, headers=HEADERS) as web,
        client(app, config, MCP_PORT) as mcp,
    ):
        await web.get("/")
        for key in (config.integrations["legacy"], first["token"], second["token"]):
            assert (
                await mcp.post("/mcp", headers=auth(key), json=LIST)
            ).status_code == 401
        assert (
            await mcp.post("/mcp", headers=auth(token), json=LIST)
        ).status_code == 200
        assert (await web.post(f"{ROOT}/{b}/rotate")).status_code == 404
        response = await web.get(ROOT)
        assert response.json()["connections"][1]["account_ids"] == ["a"]
        assert response.json()["connections"][2]["account_ids"] == []
        assert len(response.json()["connections"]) == 3
        for secret in [
            token,
            first["token"],
            second["token"],
            *config.integrations.values(),
        ]:
            assert (
                secret.encode()
                not in config.db.read_bytes() + response.content + caplog.text.encode()
            )


@pytest.mark.asyncio
async def test_preexisting_pending_grant_never_reactivated(config):
    def mail(request):
        if request.method == "GET":
            return httpx.Response(
                200, json={"accounts": [{"id": "a", "import_state": "unselected"}]}
            )
        assert json.loads(request.content) == {"mode": "new"}
        return httpx.Response(200, json={"id": "a"})

    app = create_app(config=config, transport=httpx.MockTransport(mail))
    policies = Policies(config.db)
    policies.put("legacy", Access(account_ids=["a", "other"], tier=3, summaries=True))
    async with client(app, config, headers=HEADERS) as web:
        await web.get("/")
        response = await web.put("/admin/mail/accounts/a/import", json={"mode": "new"})
        assert response.status_code == 200
        assert policies.get("legacy").account_ids == ["other"]


@pytest.mark.asyncio
async def test_ungranted_search_does_not_contact_mail(config):
    app = create_app(config=config, transport=httpx.MockTransport(pytest.fail))
    async with (
        client(app, config, headers=HEADERS) as web,
        client(app, config, MCP_PORT) as mcp,
    ):
        await web.get("/")
        first = (await web.post(ROOT, json={"name": "Atlas"})).raise_for_status().json()
        token = auth(first["token"])
        assert (
            await mcp.post("/mcp", headers=token, content=b"invalid")
        ).status_code == 415
        assert (await web.get(ROOT)).json()["connections"][-1]["last_seen"] is None
        request = LIST | {
            "method": "tools/call",
            "params": {"name": "mail_search", "arguments": {"query": "hello"}},
        }
        result = await mcp.post("/mcp", headers=token, json=request)
        assert result.json()["result"]["isError"]
        assert (await web.get("/admin/activity")).json()["activity"][0][
            "status"
        ] == "blocked"


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP"])
def test_custom_icons_are_always_reencoded(fmt):
    from gateway.admin.connections import Appearance

    image = io.BytesIO()
    Image.new("RGB", (420, 460), "turquoise").save(image, fmt)
    data = (
        f"data:image/{fmt.lower()};base64,"
        + base64.b64encode(image.getvalue()).decode()
    )
    verified = Appearance(name="Alpha", icon=data).icon
    assert verified.startswith("data:image/png;base64,")
    with Image.open(io.BytesIO(base64.b64decode(verified.split(",")[1]))) as clean:
        assert max(clean.size) <= 128
