"""Owner-only activity. No request arguments, prompts or provider credentials.

Gateway owns these tables in its private grants database so cleanup and changes
of access can fence reads and erase the corresponding material atomically.
"""

import json
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from gateway.auth import Identities
from gateway.policy.mail import Grant

REVIEW_SECONDS = 300
DAY = 86400
METADATA_DAYS = 365


def _iso(seconds):
    if seconds is not None:
        return datetime.fromtimestamp(seconds, UTC).isoformat().replace("+00:00", "Z")


def _settings(grant: Grant):
    return {
        "account_ids": grant.account_ids,
        "tier": grant.tier,
        "summaries": grant.summaries,
        "approval": grant.approval,
        "retention_days": grant.retention_days,
    }


def _guard(grant: Grant, selected: str | None):
    return {
        "settings": _settings(grant),
        "selected": selected,
        "generation": grant.generation,
        "cleanup_versions": grant.cleanup_versions,
        "blocked": sorted(grant.blocked),
    }


def _digest(ref: str):
    return sha256(ref.encode()).digest()


@dataclass(frozen=True)
class Proposal:
    id: str
    guard: dict
    proof: dict
    content: dict

    def matches(self, grant: Grant):
        return self.guard == _guard(grant, self.guard["selected"])


class Disclosure:
    def __init__(self, path: Path):
        self.path = path
        with self._write() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS activity (
                    id TEXT PRIMARY KEY,
                    integration_id TEXT NOT NULL,
                    service TEXT NOT NULL,
                    tool TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    status TEXT NOT NULL,
                    settings TEXT NOT NULL,
                    content TEXT,
                    expires_at REAL,
                    retry_hash BLOB UNIQUE,
                    guard TEXT,
                    proof TEXT
                );
                CREATE INDEX IF NOT EXISTS recent_activity
                    ON activity(integration_id, created_at);
                CREATE INDEX IF NOT EXISTS activity_time ON activity(created_at);
                CREATE INDEX IF NOT EXISTS metadata_expiry ON activity(updated_at);
                CREATE INDEX IF NOT EXISTS expiry ON activity(expires_at)
                    WHERE expires_at IS NOT NULL;
                CREATE TABLE IF NOT EXISTS activity_sources (
                    account_id TEXT NOT NULL,
                    message_id TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    PRIMARY KEY(account_id, message_id, event_id)
                );
                CREATE INDEX IF NOT EXISTS event_sources ON activity_sources(event_id);
                CREATE TRIGGER IF NOT EXISTS clear_sources AFTER UPDATE OF content
                    ON activity WHEN NEW.content IS NULL
                    BEGIN DELETE FROM activity_sources WHERE event_id=OLD.id; END;
            """)
            # A restart in the middle of an ASGI write leaves its outcome
            # unknown. Never resume the proposal or report it as shared.
            db.execute(
                """UPDATE activity SET status='disconnected', content=NULL,
                      expires_at=NULL, retry_hash=NULL, guard=NULL, proof=NULL
                   WHERE status IN ('sending','proposing')"""
            )
            # A crash can interrupt cleanup after Mail commits but before
            # Gateway records the outcome. Leave the inbox fenced for replay.
            for account, ids in db.execute(
                "SELECT account_id, pending_ids FROM mail_cleanup WHERE pending_ids IS NOT NULL"
            ).fetchall():
                self.purge(db, account, json.loads(ids))
        self.sweep()

    @contextmanager
    def _write(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA secure_delete=ON")
            db.execute("PRAGMA temp_store=MEMORY")
            db.execute("BEGIN IMMEDIATE")
            yield db

    @staticmethod
    def _expire(db, now: float):
        db.execute(
            """UPDATE activity SET content=NULL, expires_at=NULL,
                   retry_hash=NULL, guard=NULL, proof=NULL,
                   status=CASE WHEN status='shared' THEN status
                               WHEN status IN ('proposing','sending') THEN 'disconnected'
                               ELSE 'expired' END
               WHERE expires_at <= ?""",
            (now,),
        )
        db.execute(
            "DELETE FROM activity WHERE updated_at <= ? AND content IS NULL",
            (now - METADATA_DAYS * DAY,),
        )

    def sweep(self):
        with self._write() as db:
            self._expire(db, time.time())

    @staticmethod
    def shorten(db: sqlite3.Connection, integration: str, days: int):
        """Never extend a previous disclosure's lifetime."""
        db.execute("PRAGMA secure_delete=ON")
        db.execute(
            """UPDATE activity SET expires_at=min(expires_at,updated_at+?)
               WHERE integration_id=? AND status='shared' AND expires_at IS NOT NULL""",
            (days * DAY, integration),
        )
        Disclosure._expire(db, time.time())

    @staticmethod
    def invalidate(db: sqlite3.Connection, integration: str):
        db.execute("PRAGMA secure_delete=ON")
        db.execute(
            """UPDATE activity SET status='blocked', updated_at=?, content=NULL,
                   expires_at=NULL, retry_hash=NULL, guard=NULL, proof=NULL
               WHERE integration_id=? AND status IN ('awaiting_approval','approved','proposing')""",
            (time.time(), integration),
        )

    @staticmethod
    def fence(db: sqlite3.Connection, account: str):
        # The cleanup generation changed for every pending review whose
        # effective grant included this inbox, even if the result was empty.
        db.execute("PRAGMA secure_delete=ON")
        db.execute(
            """UPDATE activity SET status='blocked', updated_at=?, content=NULL,
                      expires_at=NULL, retry_hash=NULL, guard=NULL, proof=NULL
               WHERE status IN ('awaiting_approval','approved','proposing')
                 AND ? IN (SELECT value FROM json_each(settings, '$.account_ids'))""",
            (time.time(), account),
        )

    @staticmethod
    def purge(db: sqlite3.Connection, account: str, ids: list[str]):
        # Purge the whole snapshot if any included message is forgotten.
        # Removing individual excerpts would misrepresent the original reply.
        db.execute("PRAGMA secure_delete=ON")
        db.execute(
            """UPDATE activity SET
                   status=CASE WHEN status IN ('shared','sending')
                               THEN 'content_removed' ELSE 'blocked' END,
                   content=NULL, expires_at=NULL, retry_hash=NULL, guard=NULL, proof=NULL
               WHERE id IN (SELECT event_id FROM activity_sources
                            WHERE account_id=? AND message_id IN (SELECT value FROM json_each(?)))""",
            (account, json.dumps(ids)),
        )

    def record(
        self,
        grant: Grant,
        tool: str,
        status: str,
        *,
        selected: str | None = None,
        content: dict | None = None,
        proof: dict | None = None,
        ref: str | None = None,
    ):
        """Reserve an event before the transport write. Fail closed on error."""
        event = secrets.token_hex(16)
        now = time.time()
        retain = content is not None and (ref is not None or grant.retention_days > 0)
        if retain and proof is None:
            raise ValueError("A retained response needs source links")
        with self._write() as db:
            db.execute(
                """INSERT INTO activity
                   (id, integration_id, service, tool, created_at, updated_at, status,
                    settings, content, expires_at, retry_hash, guard, proof)
                   VALUES (?,?,'mail',?,?,?,?,?,?,?,?,?,?)""",
                (
                    event,
                    grant.integration_id,
                    tool,
                    now,
                    now,
                    status,
                    json.dumps(_settings(grant)),
                    json.dumps(content, ensure_ascii=False) if retain else None,
                    now + REVIEW_SECONDS if content is not None else None,
                    _digest(ref) if ref else None,
                    json.dumps(_guard(grant, selected)) if ref else None,
                    json.dumps(proof) if ref else None,
                ),
            )
            if retain:
                db.executemany(
                    "INSERT INTO activity_sources VALUES (?,?,?)",
                    [
                        (s["account_id"], s["message_id"], event)
                        for s in proof["sources"]
                    ],
                )
        return event

    def proposal(self, integration: str, tool: str, ref: str) -> Proposal | None:
        with self._write() as db:
            self._expire(db, time.time())
            row = db.execute(
                """SELECT id, guard, proof, content FROM activity
                   WHERE retry_hash=? AND integration_id=? AND tool=? AND status='approved'""",
                (_digest(ref), integration, tool),
            ).fetchone()
            if row:
                return Proposal(
                    row["id"],
                    json.loads(row["guard"]),
                    json.loads(row["proof"]),
                    json.loads(row["content"]),
                )
        return None

    def consume(self, proposal: Proposal):
        # Exactly one caller can reserve this write even if two requests
        # validated the same source concurrently or the owner just revoked.
        with self._write() as db:
            now = time.time()
            self._expire(db, now)
            return bool(
                db.execute(
                    """UPDATE activity SET status='sending', retry_hash=NULL,
                        guard=NULL, proof=NULL,
                        content=CASE WHEN json_extract(settings,'$.retention_days') THEN content END
                   WHERE id=? AND status='approved' AND expires_at>?""",
                    (proposal.id, now),
                ).rowcount
            )

    def abort(self, event: str, status: str, *, expected: str):
        with self._write() as db:
            db.execute(
                """UPDATE activity SET status=?, updated_at=?, content=NULL,
                       expires_at=NULL, retry_hash=NULL, guard=NULL, proof=NULL
                   WHERE id=? AND status=?""",
                (status, time.time(), event, expected),
            )

    def finish(self, event: str, grant: Grant, *, proposed: bool):
        with self._write() as db:
            now = time.time()
            if proposed:
                db.execute(
                    """UPDATE activity SET status='awaiting_approval', updated_at=?
                       WHERE id=? AND status='proposing'""",
                    (now, event),
                )
            else:
                # The socket handoff can yield. An owner shortening retention
                # during that write must still take effect on this response.
                row = db.execute(
                    "SELECT retention_days FROM connections WHERE id=?",
                    (grant.integration_id,),
                ).fetchone()
                days = min(grant.retention_days, row[0]) if row else 0
                db.execute(
                    """UPDATE activity SET status='shared', updated_at=?,
                           content=CASE WHEN ? THEN content END, expires_at=?
                       WHERE id=? AND status='sending'""",
                    (
                        now,
                        days,
                        now + days * DAY if days else None,
                        event,
                    ),
                )

    def routes(self, auth: Identities):
        router = APIRouter(prefix="/admin/activity", dependencies=[Depends(auth.owner)])
        metadata = "id, integration_id, service, tool, status, created_at, updated_at, expires_at"

        def show(row):
            item = dict(row)
            for key in ("created_at", "updated_at", "expires_at"):
                item[key] = _iso(item[key])
            for key in ("settings", "content"):
                if item.get(key):
                    item[key] = json.loads(item[key])
            return item

        @router.get("")
        async def activity(
            integration_id: str | None = None,
            service: str | None = None,
            pending: bool = False,
            limit: int = Query(50, ge=1, le=100),
            offset: int = Query(0, ge=0),
        ):
            where = """WHERE (? IS NULL OR integration_id=?)
                       AND (? IS NULL OR service=?)
                       AND (NOT ? OR status='awaiting_approval')
                       AND status NOT IN ('proposing','sending')"""
            params = (integration_id, integration_id, service, service, pending)
            with self._write() as db:
                self._expire(db, time.time())
                total = db.execute(
                    "SELECT count(*) FROM activity " + where, params
                ).fetchone()[0]
                rows = db.execute(
                    f"""SELECT {metadata} FROM activity {where}
                        ORDER BY created_at DESC, id LIMIT ? OFFSET ?""",
                    (*params, limit, offset),
                )
                return {"activity": [show(r) for r in rows], "total": total}

        def detail(db, event):
            # An in-flight Mail transaction may still reject the whole
            # batch. Withhold the original response until that is known.
            row = db.execute(
                f"""SELECT {metadata}, settings, content,
                       EXISTS(SELECT 1 FROM activity_sources s
                              JOIN mail_cleanup c ON c.account_id=s.account_id
                              WHERE s.event_id=activity.id AND c.pending_ids IS NOT NULL
                                AND s.message_id IN (SELECT value FROM json_each(c.pending_ids)))
                       AS cleanup_pending
                    FROM activity
                    WHERE id=? AND status NOT IN ('proposing','sending')""",
                (event,),
            ).fetchone()
            if not row:
                raise HTTPException(404, "not_found")
            if row["cleanup_pending"]:
                return show({**row, "content": None, "cleanup_pending": True})
            return show({**row, "cleanup_pending": False})

        @router.get("/{event}")
        async def read(event: str):
            with self._write() as db:
                self._expire(db, time.time())
                return detail(db, event)

        @router.post("/{event}/{decision}")
        async def decide(event: str, decision: Literal["approve", "deny"]):
            with self._write() as db:
                now = time.time()
                self._expire(db, now)
                if detail(db, event)["status"] == "awaiting_approval":
                    if decision == "approve":
                        db.execute(
                            "UPDATE activity SET status='approved', updated_at=? WHERE id=?",
                            (now, event),
                        )
                    else:
                        db.execute(
                            """UPDATE activity SET status='denied', updated_at=?, content=NULL,
                                   expires_at=NULL, retry_hash=NULL, guard=NULL, proof=NULL
                               WHERE id=?""",
                            (now, event),
                        )
                    return detail(db, event)
            raise HTTPException(409, "review_closed")

        return router
