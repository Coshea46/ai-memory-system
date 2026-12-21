"""Separate integration credentials and browser sessions for the single owner."""

import hashlib
import secrets
import sqlite3
import time
from contextlib import closing
from datetime import UTC, datetime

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


def digest(token: str) -> bytes:
    # Credentials are randomly generated with 256 bits of entropy.
    return hashlib.sha256(token.encode()).digest()


class Identities:
    def __init__(self, config: Config):
        self.config = config
        self.sessions: dict[str, tuple[float, str]] = {}
        # File-backed IDs retain their existing grants. Never adopt a managed
        # identity or enable a revoked one when the file is replaced.
        with closing(sqlite3.connect(config.db)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            for key, token in config.integrations.items():
                existing = db.execute(
                    "SELECT managed, digest, revoked FROM connections WHERE id=?",
                    (key,),
                ).fetchone()
                if existing is None:
                    db.execute(
                        "INSERT INTO connections(id,name,managed,digest) VALUES (?,?,0,?)",
                        (key, key, digest(token)),
                    )
                elif existing[0]:
                    raise ValueError("Integration ID already managed by Gateway")
                elif not existing[2] and existing[1] != digest(token):
                    db.execute(
                        "UPDATE connections SET digest=?, last_seen=NULL WHERE id=?",
                        (digest(token), key),
                    )
                    self.invalidate(db, key)
            for (key,) in db.execute(
                "SELECT id FROM connections WHERE managed=0 AND digest IS NOT NULL"
            ).fetchall():
                if key not in config.integrations:
                    db.execute(
                        "UPDATE connections SET digest=NULL,last_seen=NULL WHERE id=?",
                        (key,),
                    )
                    self.invalidate(db, key)
            for token in (config.owner, config.mail_secret):
                if (
                    token
                    and db.execute(
                        "SELECT 1 FROM connections WHERE digest=?", (digest(token),)
                    ).fetchone()
                ):
                    raise ValueError("Supply unique secrets")

    @staticmethod
    def invalidate(db, key):
        from gateway.disclosure import Disclosure

        db.execute(
            """INSERT INTO mail_access VALUES (?, '[]', 0, 0, 1)
               ON CONFLICT(integration_id) DO UPDATE SET generation=generation+1""",
            (key,),
        )
        Disclosure.invalidate(db, key)

    def current(self, integration: str, credential: bytes) -> bool:
        with closing(sqlite3.connect(self.config.db)) as db:
            return (
                db.execute(
                    "SELECT 1 FROM connections WHERE id=? AND digest=? AND revoked=0",
                    (integration, credential),
                ).fetchone()
                is not None
            )

    async def integration(self, request: Request) -> str:
        request.state.credential = digest(bearer(request))
        with closing(sqlite3.connect(self.config.db)) as db:
            row = db.execute(
                "SELECT id FROM connections WHERE digest=? AND revoked=0",
                (request.state.credential,),
            ).fetchone()
        if row:
            return row[0]
        raise HTTPException(401, "unauthorized")

    def verified(self, integration: str, request: Request):
        # Count a recognized MCP call, never just a saved name or a
        # malformed request. The credential could rotate during body parsing.
        with closing(sqlite3.connect(self.config.db)) as db, db:
            if not db.execute(
                """UPDATE connections SET last_seen=?
                   WHERE id=? AND digest=? AND revoked=0""",
                (
                    datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                    integration,
                    request.state.credential,
                ),
            ).rowcount:
                raise HTTPException(401, "unauthorized")

    async def login(self, request: Request) -> Response:
        if self.config.mode != "test" or not secrets.compare_digest(
            bearer(request), self.config.owner
        ):
            raise HTTPException(401, "unauthorized")
        self.sessions.pop(request.cookies.get(COOKIE), None)
        response = Response(status_code=204)
        self.start_session(request, response)
        return response

    def start_session(self, request: Request, response: Response):
        now = time.monotonic()
        self.sessions = {
            key: value for key, value in self.sessions.items() if value[0] > now
        }
        if request.cookies.get(COOKIE) in self.sessions:
            return
        if len(self.sessions) >= 128:
            del self.sessions[next(iter(self.sessions))]
        token = secrets.token_urlsafe(32)
        # Mail gets an independent binding ID, never the browser credential.
        self.sessions[token] = (now + TTL, secrets.token_urlsafe(32))
        response.set_cookie(
            COOKIE, token, max_age=TTL, secure=True, httponly=True, samesite="lax"
        )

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
