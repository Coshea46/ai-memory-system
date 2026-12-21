"""Owner-only connection management. Display names and icons never select grants."""

import base64
import io
import re
import secrets
import sqlite3
from contextlib import closing
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, field_validator

from gateway.auth import Identities, digest
from gateway.client import MailClient
from gateway.config import ID_PATTERN
from gateway.policy.mail import Access, AccountId, Policies, Settings

Identifier = Annotated[str, Path(pattern=ID_PATTERN)]


class Appearance(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=80, pattern=r"^[^\x00-\x1f\x7f]+$")
    icon: str | None = Field(default=None, max_length=87500)

    @field_validator("icon")
    @classmethod
    def safe_icon(cls, value):
        if value is None:
            return None
        header, _, data = value.partition(",")
        if not re.fullmatch("data:image/(png|webp|jpeg);base64", header):
            raise ValueError("Unsupported icon")
        try:
            raw = base64.b64decode(data, validate=True)
            if len(raw) > 65536:
                raise ValueError("Icon too large")
            with Image.open(io.BytesIO(raw), formats=["PNG", "JPEG", "WEBP"]) as im:
                if (
                    max(im.size) > 512
                    or getattr(im, "is_animated", False)
                    or header != f"data:image/{im.format.lower()};base64"
                ):
                    raise ValueError("Unsupported icon")
                clean = im.convert("RGBA")
                clean.thumbnail((120, 120))
                clean.info.clear()
                out = io.BytesIO()
                clean.save(out, "PNG")
            return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()
        except (
            OSError,
            ValueError,
            Image.DecompressionBombError,
            SyntaxError,
            EOFError,
        ):
            raise ValueError("Invalid icon") from None


Generation = Annotated[int, Field(ge=0)]


class Change(Settings):
    expected_generation: Generation | None = None


class Create(Appearance):
    source_generation: Generation | None = None
    copy_from: AccountId | None = None


class Copy(BaseModel):
    expected_generation: Generation | None = None
    source_generation: Generation | None = None
    model_config = ConfigDict(strict=True, extra="forbid")
    copy_from: AccountId


def rows(policies: Policies, key=None):
    with closing(sqlite3.connect(policies.path)) as db:
        db.row_factory = sqlite3.Row
        return db.execute(
            """SELECT id,name,icon,managed,last_seen,revoked FROM connections
               WHERE (managed OR revoked OR digest IS NOT NULL)
               AND (? IS NULL OR id=?) ORDER BY rowid""",
            (key, key),
        ).fetchall()


def active(policies: Policies, key: str):
    result = rows(policies, key)
    if not result or result[0]["revoked"]:
        raise HTTPException(404, "not_found")
    return result[0]


async def validate_accounts(mail: MailClient, session: str, access: Access):
    if not access.account_ids:
        return
    reply = await mail.call("GET", "/admin/mail/accounts", session=session)
    known = {row["id"]: row for row in reply["accounts"]}
    if not known.keys() >= set(access.account_ids):
        raise HTTPException(404, "not_found")
    if any(
        not known[key].get("activated_at")
        or known[key].get("import_state")
        not in {"pending", "running", "complete", "failed"}
        for key in access.account_ids
    ):
        raise HTTPException(409, "setup_required")


def routes(auth: Identities, mail: MailClient, policies: Policies):
    router = APIRouter(prefix="/admin/connections", dependencies=[Depends(auth.owner)])
    owner = Annotated[str, Depends(auth.owner)]
    url = (auth.config.mcp_origin or auth.config.origin) + "/mcp"

    def present(row):
        grant = policies.get(row["id"])
        return {
            **dict(row),
            "managed": bool(row["managed"]),
            "revoked": bool(row["revoked"]),
            "approval": grant.approval,
            "generation": grant.generation,
            "retention_days": grant.retention_days,
            "account_ids": grant.account_ids,
            "tier": grant.tier,
            "summaries": grant.summaries,
        }

    def result(key, token=None):
        reply = {"connection": present(rows(policies, key)[0])}
        if token:
            reply.update(token=token, url=url)
        return reply

    def check_generation(grant, expected):
        if expected is not None and grant.generation != expected:
            raise HTTPException(409, "access_changed")

    async def snapshot(source, session, expected):
        active(policies, source)
        grant = policies.get(source)
        check_generation(grant, expected)
        settings = Settings(
            **{key: getattr(grant, key) for key in Settings.model_fields}
        )
        await validate_accounts(mail, session, settings)
        active(policies, source)
        if grant != policies.get(source) or set(grant.account_ids).intersection(
            policies.pending()
        ):
            raise HTTPException(409, "access_changed")
        return settings

    @router.get("")
    async def connections():
        return {"url": url, "connections": [present(row) for row in rows(policies)]}

    @router.post("")
    async def create(data: Create, session: owner):
        settings = (
            await snapshot(data.copy_from, session, data.source_generation)
            if data.copy_from
            else None
        )
        key = "llm_" + secrets.token_hex(16)
        token = secrets.token_urlsafe(32)
        with closing(sqlite3.connect(policies.path)) as db, db:
            db.execute(
                "INSERT INTO connections(id,name,icon,managed,digest) VALUES (?,?,?,1,?)",
                (key, data.name, data.icon, digest(token)),
            )
            if settings:
                policies.save(db, key, settings)
        return result(key, token)

    @router.patch("/{key}")
    async def update(key: Identifier, data: Appearance):
        active(policies, key)
        with closing(sqlite3.connect(policies.path)) as db, db:
            db.execute(
                "UPDATE connections SET name=?,icon=? WHERE id=?",
                (data.name, data.icon, key),
            )
        return result(key)

    @router.put("/{key}/settings")
    async def replace(key: Identifier, data: Change, session: owner):
        active(policies, key)
        previous = policies.get(key)
        check_generation(previous, data.expected_generation)
        await validate_accounts(mail, session, data)
        active(policies, key)
        if previous != policies.get(key):
            raise HTTPException(409, "access_changed")
        policies.put(key, data)
        return result(key)

    @router.post("/{key}/copy")
    async def copy(key: Identifier, data: Copy, session: owner):
        active(policies, key)
        if key == data.copy_from:
            raise HTTPException(409, "same_connection")
        previous = policies.get(key)
        check_generation(previous, data.expected_generation)
        settings = await snapshot(data.copy_from, session, data.source_generation)
        active(policies, key)
        if previous != policies.get(key):
            raise HTTPException(409, "access_changed")
        policies.put(key, settings)
        return result(key)

    @router.post("/{key}/rotate")
    async def rotate(key: Identifier):
        if not active(policies, key)["managed"]:
            raise HTTPException(409, "file_managed")
        token = secrets.token_urlsafe(32)
        with closing(sqlite3.connect(policies.path)) as db, db:
            db.execute(
                "UPDATE connections SET digest=?,last_seen=NULL WHERE id=?",
                (digest(token), key),
            )
            auth.invalidate(db, key)
        return result(key, token)

    @router.post("/{key}/revoke")
    async def revoke(key: Identifier):
        active(policies, key)
        with closing(sqlite3.connect(policies.path)) as db, db:
            db.execute(
                "UPDATE connections SET revoked=1,digest=NULL WHERE id=?", (key,)
            )
            policies.save(db, key, Access(account_ids=[], tier=0, summaries=False))
        return result(key)

    return router
