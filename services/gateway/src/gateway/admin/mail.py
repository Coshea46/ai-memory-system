"""Fixed admin routes. No arbitrary paths, provider URLs or browser headers forwarded."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict, Field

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
    since: str | None = Field(max_length=32, pattern=r"Z$")


class Cleanup(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    message_ids: list[AccountId] = Field(min_length=1, max_length=100)


def routes(auth: Identities, mail: MailClient, policies: Policies) -> APIRouter:
    router = APIRouter(prefix="/admin/mail", dependencies=[Depends(auth.owner)])
    Owner = Annotated[str, Depends(auth.owner)]
    base = "/admin/mail/accounts"

    @router.get("/accounts")
    async def accounts(session: Owner):
        return await mail.call("GET", base, session=session)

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
        except HTTPException as exc:
            result = exc.detail
        if not isinstance(result, str) or result not in CALLBACK_RESULTS:
            result = "authorization_failed"
        return RedirectResponse(f"/?mail={result}", status_code=303)

    @router.put("/accounts/{account}/import")
    async def select_import(account: Identifier, data: ImportScope, session: Owner):
        return await mail.call(
            "PUT", f"{base}/{account}/import", session=session, body=data.model_dump()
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

    async def run_cleanup(account: str, session: str, ids: list[str] | None):
        batch = policies.begin_cleanup(account, ids)
        if batch is None:
            if ids is None:
                raise HTTPException(404, "no_pending_cleanup")
            raise HTTPException(409, "cleanup_pending")
        generation, selection = batch
        try:
            reply = await mail.call(
                "POST",
                f"{base}/{account}/cleanup",
                session=session,
                body={"message_ids": selection},
            )
        except HTTPException as exc:
            # Only a definitive rejection of the exact batch proves rollback.
            # Cancellation, transport errors and ambiguous replies stay fenced.
            if exc.status_code == 404 and exc.detail in {
                "unknown_message",
                "unknown_account",
            }:
                policies.finish_cleanup(account, generation)
                raise
            raise HTTPException(503, "cleanup_uncertain") from None
        if type(reply.get("removed")) is not int or reply["removed"] != len(selection):
            raise HTTPException(503, "cleanup_uncertain")
        policies.finish_cleanup(account, generation)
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
                policies.get(key).model_dump() for key in auth.config.integrations
            ]
        }

    @router.put("/access/{integration}")
    async def replace(integration: Identifier, data: Access, session: Owner):
        if integration not in auth.config.integrations:
            raise HTTPException(404, "not_found")
        if data.account_ids:
            previous = policies.get(integration)
            known = {row["id"] for row in (await accounts(session))["accounts"]}
            if not known.issuperset(data.account_ids):
                raise HTTPException(404, "not_found")
            # Account validation crosses the service boundary. Don't overwrite
            # a revocation that arrived while this request waited for Mail.
            if previous != policies.get(integration):
                raise HTTPException(409, "access_changed")
        # Revocation (empty account_ids) must work even when Mail is down.
        policies.put(integration, data)
        return policies.get(integration).model_dump()

    return router
