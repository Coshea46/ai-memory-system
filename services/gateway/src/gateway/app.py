"""The private Gateway HTTP and MCP boundary."""

import sqlite3

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Receive, Scope, Send

from gateway import mcp
from gateway.admin import mail
from gateway.auth import Identities
from gateway.client import MailClient
from gateway.config import Config
from gateway.policy.mail import Policies


class PrivateHTTP:
    def __init__(self, app: ASGIApp, origin: str):
        self.app = app
        self.origin = origin

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def private_response(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["Cache-Control"] = "no-store"
                headers["Referrer-Policy"] = "no-referrer"
                headers["X-Content-Type-Options"] = "nosniff"
            await send(message)

        origins = Headers(scope=scope).getlist("origin")
        if origins and origins != [self.origin]:
            return await JSONResponse({"error": "forbidden"}, 403)(
                scope, receive, private_response
            )
        return await self.app(scope, receive, private_response)


def create_app(
    *, config: Config | None = None, transport: httpx.AsyncBaseTransport | None = None
) -> FastAPI:
    config = config or Config.load()
    auth = Identities(config)
    client = MailClient(config, transport)
    policies = Policies(config.db)
    app = FastAPI(
        openapi_url=None,
        docs_url=None,
        redoc_url=None,
        redirect_slashes=False,
        max_body_size=64 * 1024,
    )
    app.add_middleware(PrivateHTTP, origin=config.origin)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, error: RequestValidationError):
        return JSONResponse({"error": "invalid_request"}, 422)

    @app.exception_handler(HTTPException)
    async def failure(request: Request, error: HTTPException):
        code = error.detail if isinstance(error.detail, str) else "invalid_request"
        return JSONResponse({"error": code}, error.status_code, headers=error.headers)

    @app.exception_handler(sqlite3.Error)
    async def unavailable(request: Request, error: sqlite3.Error):
        return JSONResponse({"error": "unavailable"}, 503)

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    app.add_api_route("/admin/session", auth.login, methods=["POST"])
    app.add_api_route("/admin/session", auth.logout, methods=["DELETE"])
    app.include_router(mail.routes(auth, client, policies))
    app.include_router(mcp.routes(auth, client, policies))
    return app
