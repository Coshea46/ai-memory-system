"""Browser → private Gateway assets/API → Mail, with all external I/O intercepted.

Install the optional dependencies from requirements.txt, Chromium and Firefox. The
simulated Serve and browser provider page are confined to this test.
"""

import html
import io
import json
import os
import secrets
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
import pytest
from gateway.app import Config, create_app
from gateway.config import ADMIN_PORT, MCP_PORT
from mail.app import create_app as mail_app
from mail.db import Database
from mail.processing import Processor
from mail.providers import Providers
from mail.sync import Scheduler
from mail.worker import Worker
from PIL import Image
from test_mail_api import START, Encoder, GmailHTTP, qwen

browser_api = pytest.importorskip("playwright.async_api")
expect = browser_api.expect


class Installation:
    def __init__(self, folder):
        self.folder = folder
        self.config = Config(
            None,
            {},
            secrets.token_urlsafe(),
            folder / "gateway.db",
            origin="https://memory.invalid",
            login="owner@example.invalid",
            mcp_origin="https://memory.invalid:8443",
        )
        self.secret = secrets.token_urlsafe()
        self.registration = folder / "registration.json"
        self.registration.write_text(
            json.dumps(
                {
                    "redirect_uri": self.config.origin + "/admin/mail/callback",
                    "registrations": [
                        {
                            "id": "home",
                            "provider": "gmail",
                            "client_id": "synthetic",
                            "client_secret": self.secret,
                        }
                    ],
                }
            )
        )
        self.gmail = GmailHTTP()
        self.now = START
        self.cleanups = []
        self.requests = []
        self.assets = []
        self.restart()

    def restart(self):
        self.store = Database(self.folder / "mail.db", clock=lambda: self.now)
        self.providers = Providers(
            self.registration,
            self.folder / "private",
            client=httpx.Client(transport=httpx.MockTransport(self.gmail)),
        )
        processor = Processor(qwen, lambda _: [])
        encoder = Encoder()
        self.scheduler = Scheduler(self.store, self.providers)
        self.worker = Worker(self.store, self.providers, processor, encoder)
        self.mail = httpx.ASGITransport(
            app=mail_app(
                store=self.store,
                secret=self.config.mail_secret,
                providers=self.providers,
                processor=processor,
                encoder=encoder,
                background=False,
            )
        )
        self.app = create_app(
            config=self.config, transport=httpx.MockTransport(self.internal)
        )

    async def internal(self, request):
        response = await self.mail.handle_async_request(request)
        if request.url.path.endswith("/cleanup"):
            self.cleanups.append(request.content)
            if len(self.cleanups) == 1:
                raise httpx.ReadTimeout("simulated lost acknowledgement")
        return response

    async def serve(self, scope, receive, send):
        scope["server"] = (
            "127.0.0.1",
            ADMIN_PORT if scope["path"] != "/mcp" else MCP_PORT,
        )
        if scope["server"][1] == ADMIN_PORT:
            scope["headers"].append(
                (b"tailscale-user-login", self.config.login.encode())
            )
        await self.app(scope, receive, send)

    async def intercept(self, route):
        req = route.request
        url = urlsplit(req.url)
        self.requests.append(req.url)
        if url.hostname == "accounts.google.com":
            state = parse_qs(url.query)["state"][0]
            link = (
                self.config.origin
                + "/admin/mail/callback?"
                + urlencode({"code": secrets.token_urlsafe(), "state": state})
            )
            return await route.fulfill(
                content_type="text/html",
                body=f'<a href="{html.escape(link)}">Synthetic consent</a>',
            )
        if url.hostname != "memory.invalid" or url.port or url.scheme != "https":
            return await route.abort()
        headers = await req.all_headers()
        # Use only the browser's cookies. No implicit HTTPX cookie jar.
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.serve)
        ) as client:
            response = await client.request(
                req.method, req.url, headers=headers, content=req.post_data_buffer
            )
        if response.status_code == 303:
            # Playwright routes only the first request of a redirect chain.
            # Follow the actual Gateway Location as a new, intercepted navigation.
            target = response.headers["location"]
            assert target.startswith("/?mail=connected&account=")
            return await route.fulfill(
                content_type="text/html",
                headers={"Referrer-Policy": "no-referrer"},
                body=f'<meta http-equiv="refresh" content="0; URL={html.escape(target)}">',
            )
        if req.resource_type in ["script", "stylesheet", "document"]:
            self.assets.append(response.content)
        assert (
            b"purplemark" not in response.content
            and self.secret.encode() not in response.content
        )
        await route.fulfill(
            status=response.status_code,
            headers=dict(response.headers),
            body=response.content,
        )

    async def mcp(self, token, query=None):
        payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        if query:
            payload.update(
                method="tools/call", params={"name": "mail_search", "arguments": query}
            )
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.serve)
        ) as client:
            response = await client.post(
                self.config.mcp_origin + "/mcp",
                json=payload,
                headers={"Authorization": "Bearer " + token},
            )
        return response.raise_for_status().json()["result"]


@pytest.fixture
def install(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "GATEWAY_ASSETS",
        str(Path(__file__).resolve().parents[2] / "apps/dashboard/src"),
    )
    installation = Installation(tmp_path)
    try:
        yield installation
    finally:
        installation.providers.close()


@pytest.mark.asyncio
async def test_firefox_add_llm_origin(install):
    async with browser_api.async_playwright() as playwright:
        browser = await playwright.firefox.launch()
        try:
            context = await browser.new_context(service_workers="block")
            await context.route("**/*", install.intercept)
            page = await context.new_page()
            await page.goto(install.config.origin)
            await page.locator("aside").get_by_role("link", name="AI Access").click()
            await page.get_by_role("button", name="add LLM").click()
            await page.get_by_label("Name", exact=True).fill("Claude")
            async with page.expect_response(
                lambda r: (
                    r.url == install.config.origin + "/admin/connections"
                    and r.request.method == "POST"
                )
            ) as submitted:
                await page.get_by_role("button", name="create connection").click()
            response = await submitted.value
            origin = await response.request.header_value("origin")
            assert (origin, response.status) == (install.config.origin, 200)
            await expect(page.get_by_label("Bearer credential")).to_be_visible()
        finally:
            await browser.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("width", [1366, 375])
async def test_owner_dashboard(width, install, caplog):
    errors = []
    async with browser_api.async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        context = await browser.new_context(
            viewport={"width": width, "height": 850},
            reduced_motion="reduce",
            service_workers="block",
        )
        await context.route("**/*", install.intercept)
        page = await context.new_page()
        page.set_default_timeout(7000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on(
            "console",
            lambda msg: (
                errors.append(msg.text)
                if "Content Security Policy" in msg.text
                else None
            ),
        )

        def button(name):
            return page.get_by_role("button", name=name, exact=True)

        def text(name):
            return page.get_by_text(name, exact=True)

        async def nav(name):
            await (
                page.locator("aside").get_by_role("link", name=name, exact=True).click()
            )

        async def check(name):
            await page.evaluate("document.fonts.ready")
            assert not errors
            assert await page.evaluate(
                "document.documentElement.scrollWidth <= innerWidth"
            ), name
            if directory := os.environ.get("DASHBOARD_SCREENSHOTS"):
                await page.screenshot(
                    path=Path(directory) / f"{width}-{name}.png", full_page=True
                )

        async def save():
            async with page.expect_response(
                lambda r: r.url.endswith("/settings") and r.status == 200
            ):
                await button("save changes").click()
            await expect(text("Settings saved for Claude.")).to_be_visible()

        try:
            await page.goto(install.config.origin)
            await expect(text("set up a service")).to_be_visible()
            await check("overview")
            await button("read the guide").click()
            await page.keyboard.press("Escape")
            await expect(page.locator("dialog")).to_have_count(0)
            await text("set up a service").click()
            await expect(text("Mail")).to_be_visible()
            await check("services")
            await text("Mail").click()
            await expect(text("Set up Mail")).to_be_visible()
            await nav("AI Access")
            await button("add LLM").click()
            await page.get_by_label("Name", exact=True).fill("Claude")
            await expect(page.locator("dialog .avatar img")).to_have_attribute(
                "src", "/icons/claude-color.svg"
            )
            await button("create connection").click()
            credential = page.get_by_label("Bearer credential")
            token = await credential.input_value()
            assert len((await install.mcp(token))["tools"]) == 2
            await button("check connection").click()
            await expect(text("Verified")).to_be_visible()
            await button("done").click()
            await text("Mail").click()
            await button("continue with Gmail · home").click()
            await text("Synthetic consent").click()
            await expect(text("Choose what to import")).to_be_visible()
            assert await page.locator("input:checked").count() == 0
            await expect(button("start sync")).to_be_disabled()
            assert len(install.gmail.calls) == 2
            await check("import")
            install.providers.close()
            install.restart()
            await page.reload()
            await expect(text("Choose what to import")).to_be_visible()
            assert (
                not install.scheduler.step()
                and not install.worker.step()
                and len(install.gmail.calls) == 2
            )
            await page.get_by_role("radio", name="New mail only").check()
            await button("start sync").click()
            await expect(text("Mail Access")).to_be_visible()
            await expect(page.locator("#grant")).not_to_be_checked()
            install.now += 2
            assert install.scheduler.step() and install.worker.step()
            await page.locator("#grant").check()
            await page.locator("#tier").select_option("1")
            await check("mail-access")
            await save()
            await nav("Search")
            search = page.get_by_placeholder("Search settings")
            await search.fill("permision")
            await expect(text("Inbox permissions")).to_be_visible()
            await search.fill("how long")
            await expect(text("Response retention")).to_be_visible()
            await search.fill("approv")
            await expect(text("Require approval")).to_be_visible()
            await check("search")
            await page.keyboard.press("Tab")
            await page.keyboard.press("Enter")
            await expect(page.locator("#approval")).to_be_focused()
            await expect(page.locator("#approval")).not_to_be_checked()
            await page.keyboard.press("Space")
            await save()
            await nav("AI Access")
            await button("add LLM").click()
            await page.get_by_label("Name", exact=True).fill("Study assistant")
            await expect(page.locator("dialog .avatar svg")).to_be_visible()
            await text("Custom Icon").click()
            image = io.BytesIO()
            Image.new("RGB", (20, 20), "teal").save(image, "PNG")
            await page.locator("input[type=file]").set_input_files(
                {
                    "name": "safe.png",
                    "mimeType": "image/png",
                    "buffer": image.getvalue(),
                }
            )
            await expect(page.locator("dialog img.custom")).to_be_visible()
            await page.get_by_label("copy settings").select_option(index=1)
            await button("create connection").click()
            second = await credential.input_value()
            assert token != second
            await button("done").click()
            await expect(text("1 inbox allowed")).to_be_visible()
            await nav("AI Access")
            await expect(text("Study assistant")).to_be_visible()
            await expect(page.locator(".llm")).to_have_count(3)
            await check("llms")
            proposed = (await install.mcp(token, {"query": "exam query-sentinel"}))[
                "structuredContent"
            ]
            assert proposed["status"] == "awaiting_approval"
            await nav("Overview")
            await expect(text("Needs Attention")).to_be_visible()
            feed = await page.locator("main").inner_text()
            assert "Exam notice" not in feed and "query-sentinel" not in feed
            await text("review").click()
            await expect(text("Proposed response")).to_be_visible()
            await check("activity")
            await button("approve").click()
            await expect(
                page.get_by_role("heading", name="Approved, awaiting retry")
            ).to_be_visible()
            result = await install.mcp(
                token, {"approval_ref": proposed["approval_ref"]}
            )
            await button("refresh").click()
            await expect(text("What was shared")).to_be_visible()
            await text("exact response").click()
            await expect(page.locator("pre")).to_be_visible()
            assert (
                json.loads(await page.locator("pre").text_content())
                == result["structuredContent"]
            )
            if width < 760:
                await text("back to requests").click()
                await expect(page.locator(".request")).to_be_visible()
            await nav("Services")
            await text("Mail").click()
            await expect(page.get_by_text("1 message")).to_be_visible()
            await check("inboxes")
            await nav("Cleanup")
            await text("Mail").click()
            await page.get_by_placeholder("Filter saved emails").fill("Exam")
            await page.get_by_role("checkbox").check()
            await check("cleanup")
            await button("forget 1 saved email").click()
            await button("confirm removal").click()
            await button("retry cleanup").click()
            await expect(text("No saved emails in this inbox.")).to_be_visible()
            assert (
                len(install.cleanups) == 2
                and install.cleanups[0] == install.cleanups[1]
            )
            await nav("AI Access")
            await text("Claude").click()
            await text("Activity").click()
            await page.locator(".request").first.click()
            await expect(
                page.get_by_role("heading", name="Content removed")
            ).to_be_visible()
            assert not await page.locator("pre").count()
            storage = await page.evaluate(
                "JSON.stringify([localStorage,sessionStorage])"
            )
            public = (
                b"".join(install.assets)
                + (" ".join(install.requests) + storage + caplog.text).encode()
            )
            for value in [
                install.gmail.refresh,
                install.gmail.token,
                install.secret,
                install.config.mail_secret,
                token,
                second,
                "purplemark",
                "query-sentinel",
                "routing-only-sentinel",
            ]:
                assert value.encode() not in public
            assert not errors
        finally:
            await browser.close()
