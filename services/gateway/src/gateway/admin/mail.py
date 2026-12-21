"""Fixed admin routes. No arbitrary paths, provider URLs or browser headers forwarded."""

import asyncio
import re
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field

from gateway.admin.connections import active, rows, validate_accounts
from gateway.auth import Identities
from gateway.client import CALLBACK_RESULTS, MailClient
from gateway.config import ID_PATTERN
from gateway.policy.mail import Access, AccountId, Policies

Identifier = Annotated[str, Path(pattern=ID_PATTERN)]


class Connect(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    registration: AccountId
    display_name: str | None = Field(default=None, min_length=1, max_length=128)


class Label(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    display_name: str = Field(min_length=1, max_length=128, pattern=r"\S")


class ImportScope(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    mode: Literal["new", "last_30_days", "custom"]
    date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class MessageFilter(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    filter: str = Field(max_length=200)
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)


class Cleanup(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    message_ids: list[AccountId] = Field(min_length=1, max_length=100)


def routes(auth: Identities, mail: MailClient, policies: Policies) -> APIRouter:
    router = APIRouter(prefix="/admin/mail", dependencies=[Depends(auth.owner)])
    Owner = Annotated[str, Depends(auth.owner)]
    base = "/admin/mail/accounts"

    @router.get("/accounts")
    async def accounts(session: Owner):
        reply = await mail.call("GET", base, session=session)
        return {**reply, "pending_cleanups": policies.pending()}

    @router.post("/connect")
    async def connect(data: Connect, session: Owner):
        return await mail.call(
            "POST",
            "/admin/mail/connect",
            session=session,
            body=data.model_dump(exclude_none=True),
        )

    @router.patch("/accounts/{account}")
    async def rename(account: Identifier, data: Label, session: Owner):
        return await mail.call(
            "PATCH", f"{base}/{account}", session=session, body=data.model_dump()
        )

    @router.post("/accounts/{account}/reconnect")
    async def reconnect(account: Identifier, session: Owner):
        return await mail.call(
            "POST", f"{base}/{account}/reconnect", session=session, body={}
        )

    @router.get("/callback")
    async def callback(
        session: Owner,
        state: str = "",
        code: str | None = None,
        error: str | None = None,
        error_description: str | None = None,
    ):
        # An authorization code never belongs in a redirect or a service URL.
        payload = {
            "state": state,
            "code": code,
            "error": error,
            "error_description": error_description,
        }
        account = None
        try:
            data = await mail.call(
                "POST",
                "/admin/mail/callback",
                session=session,
                body={
                    key: value for key, value in payload.items() if value is not None
                },
            )
            result = data.get("result")
            account = data.get("account_id")
        except HTTPException as exc:
            result = exc.detail
        if not isinstance(result, str) or result not in CALLBACK_RESULTS:
            result = "authorization_failed"
        location = f"/?mail={result}"
        if (
            result == "connected"
            and isinstance(account, str)
            and re.fullmatch(ID_PATTERN, account)
        ):
            location += f"&account={account}"
        return RedirectResponse(location, status_code=303)

    # The pending check and pre-upgrade grant removal must precede activation.
    # A delayed duplicate must not clear a grant added after confirmation.
    activation = asyncio.Lock()

    @router.put("/accounts/{account}/import")
    async def select_import(account: Identifier, data: ImportScope, session: Owner):
        async with activation:
            report = await accounts(session)
            if any(
                row["id"] == account and row.get("import_state") == "unselected"
                for row in report["accounts"]
            ):
                policies.remove_pending_access(account)
            return await mail.call(
                "PUT",
                f"{base}/{account}/import",
                session=session,
                body=data.model_dump(exclude_none=True),
            )

    @router.post("/accounts/{account}/sync", status_code=202)
    async def sync(account: Identifier, session: Owner):
        return await mail.call(
            "POST", f"{base}/{account}/sync", session=session, body={}
        )

    @router.get("/accounts/{account}/messages")
    async def messages(
        account: Identifier,
        session: Owner,
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=20, ge=1, le=100),
    ):
        return await mail.call(
            "GET",
            f"{base}/{account}/messages",
            session=session,
            params={"limit": limit, "offset": offset},
        )

    @router.post("/accounts/{account}/messages")
    async def filter_messages(account: Identifier, data: MessageFilter, session: Owner):
        return await mail.call(
            "POST",
            f"{base}/{account}/messages",
            session=session,
            body=data.model_dump(),
        )

    async def run_cleanup(account: str, session: str, ids: list[str] | None):
        batch = policies.begin_cleanup(account, ids)
        if batch is None:
            if ids is None:
                raise HTTPException(404, "no_pending_cleanup")
            raise HTTPException(409, "cleanup_pending")
        generation, selection = batch
        outcome = "uncertain"
        try:
            reply = await mail.call(
                "POST",
                f"{base}/{account}/cleanup",
                session=session,
                body={"message_ids": selection},
            )
            if type(reply.get("removed")) is not int or reply["removed"] != len(
                selection
            ):
                raise HTTPException(503, "cleanup_uncertain")
            outcome = "confirmed"
        except HTTPException as exc:
            # Only a definitive rejection of the exact batch proves rollback.
            # Cancellation, transport errors and ambiguous replies stay fenced.
            if exc.status_code == 404 and exc.detail in {
                "unknown_message",
                "unknown_account",
            }:
                outcome = "rejected"
                raise
            raise HTTPException(503, "cleanup_uncertain") from None
        finally:
            policies.finish_cleanup(account, generation, outcome)
        return {"removed": len(selection)}

    @router.post("/accounts/{account}/cleanup")
    async def cleanup(account: Identifier, session: Owner, data: Cleanup):
        return await run_cleanup(account, session, data.message_ids)

    @router.post("/accounts/{account}/cleanup/reconcile")
    async def reconcile(account: Identifier, session: Owner):
        return await run_cleanup(account, session, None)

    @router.get("/access")
    async def settings():
        return {
            "integrations": [
                policies.get(row["id"]).model_dump()
                for row in rows(policies)
                if not row["revoked"]
            ]
        }

    @router.put("/access/{integration}")
    async def replace(integration: Identifier, data: Access, session: Owner):
        active(policies, integration)
        if data.account_ids:
            previous = policies.get(integration)
            await validate_accounts(mail, session, data)
            active(policies, integration)
            # Account validation crosses the service boundary. Don't overwrite
            # a revocation that arrived while this request waited for Mail.
            if previous != policies.get(integration):
                raise HTTPException(409, "access_changed")
        # Revocation (empty account_ids) must work even when Mail is down.
        policies.put(integration, data)
        return policies.get(integration).model_dump()

    return router
