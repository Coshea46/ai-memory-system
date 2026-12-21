"""The private Gateway HTTP and MCP boundary."""

import asyncio
import logging
import os
import sqlite3
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Receive, Scope, Send

from gateway import mcp
from gateway.admin import connections, mail
from gateway.auth import Identities
from gateway.client import MailClient
from gateway.config import ADMIN_PORT, MCP_PORT, Config
from gateway.disclosure import Disclosure
from gateway.policy.mail import Policies


class PrivateHTTP:
    def __init__(self, app: ASGIApp, config: Config):
        self.app = app
        self.config = config

    def allowed(self, scope, headers):
        origin = self.config.origin
        if self.config.mode == "serve":
            # Use the socket, never Host, Forwarded or a URL prefix, to
            # decide which surface this request can see. Proxy headers are
            # disabled in Uvicorn. Only Serve shares our network namespace.
            if not scope.get("client") or scope["client"][0] != "127.0.0.1":
                return False
            server = scope.get("server")
            if server == ("127.0.0.1", MCP_PORT):
                if scope["path"] != "/mcp":
                    return False
                origin = self.config.mcp_origin
            elif server == ("127.0.0.1", ADMIN_PORT):
                if scope["path"] == "/health":
                    return True
                if (
                    scope["path"] == "/mcp"
                    or "authorization" in headers
                    or headers.getlist("tailscale-user-login") != [self.config.login]
                ):
                    return False
            else:
                return False
            if headers.getlist("host") != [urlsplit(origin).netloc]:
                return False
        return headers.getlist("origin") in ([], [origin])

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def private_response(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["Cache-Control"] = "no-store"
                headers["Referrer-Policy"] = "no-referrer"
                headers["X-Content-Type-Options"] = "nosniff"
                headers["Content-Security-Policy"] = (
                    "default-src 'self'; img-src 'self' data: blob:; "
                    "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
                )
            await send(message)

        if not self.allowed(scope, Headers(scope=scope)):
            return await JSONResponse({"error": "forbidden"}, 403)(
                scope, receive, private_response
            )
        return await self.app(scope, receive, private_response)


def create_app(
    *, config: Config | None = None, transport: httpx.AsyncBaseTransport | None = None
) -> FastAPI:
    config = config or Config.load()
    policies = Policies(config.db)
    audit = Disclosure(config.db)
    auth = Identities(config)
    client = MailClient(config, transport)

    async def maintain():
        while True:
            await asyncio.sleep(30)
            try:
                audit.sweep()
            except sqlite3.Error:
                logging.getLogger(__name__).error("Activity maintenance unavailable")

    @asynccontextmanager
    async def lifespan(_):
        audit.sweep()
        task = asyncio.create_task(maintain())
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    app = FastAPI(
        lifespan=lifespan,
        openapi_url=None,
        docs_url=None,
        redoc_url=None,
        redirect_slashes=False,
        max_body_size=96 * 1024,
    )
    app.add_middleware(PrivateHTTP, config=config)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, error: RequestValidationError):
        return JSONResponse({"error": "invalid_request"}, 422)

    @app.exception_handler(HTTPException)
    async def failure(request: Request, error: HTTPException):
        if (
            config.mode == "serve"
            and error.status_code == 401
            and request.url.path == "/admin/mail/callback"
        ):
            # The Serve identity passed but the OAuth session has ended.
            # Discard the query and return to a clean, recoverable setup screen.
            return RedirectResponse("/?mail=invalid_state", status_code=303)
        code = error.detail if isinstance(error.detail, str) else "invalid_request"
        return JSONResponse({"error": code}, error.status_code, headers=error.headers)

    @app.exception_handler(sqlite3.Error)
    async def unavailable(request: Request, error: sqlite3.Error):
        return JSONResponse({"error": "unavailable"}, 503)

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    if config.mode == "test":
        app.add_api_route("/admin/session", auth.login, methods=["POST"])
    app.add_api_route("/admin/session", auth.logout, methods=["DELETE"])
    app.include_router(mail.routes(auth, client, policies))
    app.include_router(connections.routes(auth, client, policies))
    app.include_router(audit.routes(auth))
    app.include_router(mcp.routes(auth, client, policies, audit))

    root = Path(
        os.getenv(
            "GATEWAY_ASSETS", Path(__file__).resolve().parents[4] / "apps/dashboard/src"
        )
    )
    if config.mode == "serve":

        @app.get("/")
        async def dashboard(request: Request):
            response = FileResponse(root / "index.html")
            auth.start_session(request, response)
            return response

        app.mount("/", StaticFiles(directory=root))
    return app
