"""Private Mail API. Only Gateway has the service credential."""

import hmac
import logging
import os
import sqlite3
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, FastAPI, Header, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from .db import Database, Problem
from .embedding import MiniLM
from .policy import DEFAULT, Taxonomy
from .processing import SetupError
from .providers import ProviderError, Providers
from .retrieval import Retrieval, owner_messages
from .sync import Scheduler
from .worker import Worker

logger = logging.getLogger(__name__)


class Payload(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Start(Payload):
    registration: str
    display_name: str | None = Field(None, max_length=128)


class Label(Payload):
    display_name: str = Field(min_length=1, max_length=128, pattern=r"\S")


class Callback(Payload):
    state: str
    code: str | None = None
    error: str | None = None
    error_description: str | None = None


class Scope(Payload):
    mode: Literal["new", "last_30_days", "custom"]
    date: str | None = Field(default=None, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


class MessageFilter(Payload):
    filter: str = Field(max_length=200)
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)


class Selection(Payload):
    message_ids: list[str] = Field(min_length=1, max_length=100)


class Grant(Payload):
    integration_id: str
    account_ids: list[str]
    tier: int = Field(ge=0, le=3)
    summaries: bool


class Criteria(Payload):
    query: str = Field(min_length=1, max_length=500)
    account_id: str | None = None
    sender: str | None = None
    after: str | None = None
    before: str | None = None
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=100)


class Reference(Payload):
    ref: str = Field(max_length=2048)


class Search(Grant):
    arguments: Criteria


class Open(Grant):
    arguments: Reference


class Source(Payload):
    account_id: str
    message_id: str
    revision_id: int
    source_state: str
    version_digest: str = Field(pattern=r"^[0-9a-f]{64}$")


class Proof(Payload):
    taxonomy: str
    sources: list[Source] = Field(max_length=100)


def create_app(
    *,
    store=None,
    secret=None,
    providers=None,
    encoder=None,
    processor=None,
    background=True,
    taxonomy=None,
):
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    if secret is None:
        secret = (
            Path(os.getenv("MAIL_SECRET_FILE", "/run/secrets/mail_secret"))
            .read_text()
            .strip()
        )
    if len(secret) < 32 or not secret.isascii():
        raise ValueError("Invalid service credential")
    store = store or Database(
        Path(os.getenv("MAIL_DB", "/data/mail.sqlite3")),
        int(os.getenv("MAIL_INTERVAL", "600")),
    )
    providers = providers or Providers(
        Path(os.getenv("MAIL_REGISTRATIONS_FILE", "/run/secrets/registrations")),
        Path(os.getenv("MAIL_GRANTS", "/grants")),
    )
    taxonomy = taxonomy or Path(os.getenv("MAIL_TAXONOMY", DEFAULT))
    models = Path(os.getenv("MAIL_MODELS", "/models"))
    retrieval = Retrieval(store, secret, encoder, taxonomy)
    scheduler = Scheduler(store, providers)
    stop = threading.Event()
    ready = threading.Event()
    if encoder and processor:
        ready.set()

    def run(step):
        while not stop.is_set():
            try:
                if not step():
                    stop.wait(1)
            except SetupError:
                raise
            except Exception:  # noqa: BLE001 - keep upstream and model diagnostics private
                logger.error("Mail background step unavailable")
                stop.wait(10)

    def process():
        try:
            from .processing import Processor

            retrieval.encoder = encoder or MiniLM(models)
            instance = processor or Processor.load(models)
            worker = Worker(store, providers, instance, retrieval.encoder, taxonomy)
            ready.set()
            run(worker.step)
        except Exception:  # noqa: BLE001 - native runtime errors may include private paths
            ready.clear()
            logger.error(
                "Mail worker setup_required. Check model assets and runtime, then restart."
            )

    @asynccontextmanager
    async def lifespan(app):
        threads = []
        if background:
            threads = [
                threading.Thread(target=run, args=(scheduler.step,), daemon=True)
                for _ in range(2)
            ]
            threads.append(threading.Thread(target=process, daemon=True))
            for thread in threads:
                thread.start()
        yield
        stop.set()
        for thread in threads:
            thread.join(timeout=2)
        if background:
            providers.close()

    app = FastAPI(
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        max_body_size=65536,
    )

    @app.exception_handler(Problem)
    async def problem(request, exc):
        return JSONResponse({"error": exc.code}, exc.status)

    @app.exception_handler(ProviderError)
    async def provider_error(request, exc):
        return JSONResponse({"error": exc.code}, 400)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse({"error": "invalid_request"}, 422)

    @app.exception_handler(sqlite3.Error)
    async def unavailable(request, exc):
        return JSONResponse({"error": "unavailable"}, 503)

    def authenticate(authorization: str = Header("")):
        if not hmac.compare_digest(authorization.encode(), f"Bearer {secret}".encode()):
            raise Problem(401, "unauthorized")

    def owner(x_owner_session: str = Header("")):
        if not x_owner_session:
            raise Problem(403, "forbidden")
        return x_owner_session

    admin = APIRouter(
        prefix="/admin/mail", dependencies=[Depends(authenticate), Depends(owner)]
    )
    session = Annotated[str, Depends(owner)]

    def active_version():
        try:
            return Taxonomy.load(taxonomy).version
        except Problem:
            return "invalid"

    @app.get("/health")
    def health():
        return {
            "status": "ok",
            "worker": "ready"
            if ready.is_set() and active_version() != "invalid"
            else "setup_required",
        }

    @admin.get("/accounts")
    def accounts():
        version = active_version()
        with store.transaction() as db:
            data = [
                store.report(db, r[0], version=version)
                for r in db.execute(
                    "SELECT id FROM mail_accounts ORDER BY connected_at"
                )
            ]
        return {
            "accounts": data,
            "registrations": providers.registrations,
            "worker": health()["worker"],
        }

    @admin.post("/connect")
    def connect(data: Start, identity: session):
        return {
            "authorization_url": providers.start(
                identity, data.registration, data.display_name
            )
        }

    @admin.patch("/accounts/{uid}")
    def rename(uid: str, data: Label):
        with store.transaction(True) as db:
            db.execute(
                "UPDATE mail_accounts SET display_name=? WHERE id=?",
                (data.display_name, uid),
            )
            return store.report(db, uid, version=active_version())

    @admin.post("/accounts/{uid}/reconnect")
    def reconnect(uid: str, identity: session):
        with store.transaction() as db:
            row = store.account(db, uid)
        return {
            "authorization_url": providers.start(
                identity,
                row["registration"],
                account_id=uid,
                expected_identity=row["provider_account_id"],
            )
        }

    @admin.post("/callback")
    def callback(data: Callback, identity: session):
        grant = providers.finish(identity, **data.model_dump())
        try:
            old = store.link(grant)
        except Exception:
            providers.discard(grant.credential_ref)
            raise
        if old:
            providers.discard(old)
        return {"result": "connected", "account_id": store.account_id(grant)}

    @admin.put("/accounts/{uid}/import")
    def choose(uid: str, data: Scope):
        store.choose(uid, data.mode, data.date)
        with store.transaction() as db:
            return store.report(db, uid, version=active_version())

    @admin.post("/accounts/{uid}/sync", status_code=202)
    def trigger(uid: str):
        return store.trigger(uid)

    @admin.get("/accounts/{uid}/messages")
    def messages(
        uid: str, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)
    ):
        return owner_messages(store, uid, offset, limit, taxonomy)

    @admin.post("/accounts/{uid}/messages")
    def filtered_messages(uid: str, data: MessageFilter):
        return owner_messages(
            store, uid, data.offset, data.limit, taxonomy, data.filter
        )

    @admin.post("/accounts/{uid}/cleanup")
    def cleanup(uid: str, data: Selection):
        return store.cleanup(uid, data.message_ids)

    app.include_router(admin)

    @app.post("/internal/search", dependencies=[Depends(authenticate)])
    def search(data: Search):
        return retrieval.search(data)

    @app.post("/internal/open", dependencies=[Depends(authenticate)])
    def open_result(data: Open):
        return retrieval.open(data)

    @app.post("/internal/validate", dependencies=[Depends(authenticate)])
    def validate(data: Proof):
        return {"current": retrieval.current(data)}

    return app
