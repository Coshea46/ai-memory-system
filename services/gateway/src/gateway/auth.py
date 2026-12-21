"""Separate integration bearers and browser sessions for the single owner."""

import secrets
import time

from fastapi import HTTPException, Request, Response

from gateway.config import Config

COOKIE = "__Host-admin"
TTL = 3600


def bearer(request: Request) -> str:
    values = request.headers.getlist("authorization")
    if len(values) == 1 and values[0].isascii():
        scheme, _, token = values[0].partition(" ")
        if scheme.lower() == "bearer" and token:
            return token
    raise HTTPException(401, "unauthorized")


class Identities:
    def __init__(self, config: Config):
        self.config = config
        self.sessions: dict[str, tuple[float, str]] = {}

    async def integration(self, request: Request) -> str:
        token = bearer(request)
        for key, secret in self.config.integrations.items():
            if secrets.compare_digest(token, secret):
                return key
        raise HTTPException(401, "unauthorized")

    async def login(self, request: Request) -> Response:
        if not secrets.compare_digest(bearer(request), self.config.owner):
            raise HTTPException(401, "unauthorized")
        self.sessions.pop(request.cookies.get(COOKIE), None)
        now = time.monotonic()
        self.sessions = {
            key: value for key, value in self.sessions.items() if value[0] > now
        }
        if len(self.sessions) >= 128:
            del self.sessions[next(iter(self.sessions))]
        token = secrets.token_urlsafe(32)
        # Mail gets an independent binding ID, never the browser credential.
        self.sessions[token] = (now + TTL, secrets.token_urlsafe(32))
        response = Response(status_code=204)
        response.set_cookie(
            COOKIE, token, max_age=TTL, secure=True, httponly=True, samesite="lax"
        )
        return response

    async def owner(self, request: Request) -> str:
        token = request.cookies.get(COOKIE)
        session = self.sessions.get(token)
        if (
            "authorization" in request.headers
            or not session
            or session[0] <= time.monotonic()
        ):
            raise HTTPException(401, "unauthorized")
        if request.method != "GET" and request.headers.getlist("x-admin") != ["1"]:
            raise HTTPException(403, "forbidden")
        return session[1]

    async def logout(self, request: Request) -> Response:
        await self.owner(request)
        self.sessions.pop(request.cookies[COOKIE])
        response = Response(status_code=204)
        response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="lax")
        return response
