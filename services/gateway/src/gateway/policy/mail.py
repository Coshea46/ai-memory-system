"""Gateway grants are explicit per integration, with no wildcard accounts."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

from gateway.config import ID_PATTERN

AccountId = Annotated[str, Field(pattern=ID_PATTERN)]


class Access(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    account_ids: list[AccountId]
    tier: int = Field(ge=0, le=3)
    summaries: bool

    @field_validator("account_ids")
    @classmethod
    def unique_ids(cls, ids):
        if len(set(ids)) != len(ids):
            raise ValueError("Repeated account")
        return ids


class Grant(Access):
    integration_id: str
    # Keep the generation internal. Even a change back to the original
    # grant invalidates an answer in flight.
    generation: int = Field(exclude=True)
    cleanup_versions: dict[str, int] = Field(default_factory=dict, exclude=True)
    blocked: set[str] = Field(default_factory=set, exclude=True)


class Policies:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.touch(mode=0o600, exist_ok=True)
        with closing(sqlite3.connect(path)) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS mail_access (
                    integration_id TEXT PRIMARY KEY,
                    account_ids TEXT NOT NULL,
                    tier INTEGER NOT NULL CHECK(tier BETWEEN 0 AND 3),
                    summaries INTEGER NOT NULL CHECK(summaries IN (0, 1)),
                    generation INTEGER NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS mail_cleanup (
                    account_id TEXT PRIMARY KEY,
                    generation INTEGER NOT NULL,
                    pending_ids TEXT
                )
            """)

    def get(self, integration: str, *, disclosure=False, selected=None) -> Grant:
        versions, blocked = {}, set()
        with closing(sqlite3.connect(self.path)) as db:
            # Read access and barriers from the same snapshot. The owner's
            # saved grant is independent of any temporary restriction.
            db.execute("BEGIN")
            row = db.execute(
                "SELECT account_ids, tier, summaries, generation "
                "FROM mail_access WHERE integration_id = ?",
                (integration,),
            ).fetchone()
            accounts, tier, summaries, generation = row or ("[]", 0, 0, 0)
            scope = json.loads(accounts)
            if disclosure:
                if selected:
                    scope = [selected] if selected in scope else []
                for account, version, pending in db.execute(
                    """SELECT account_id, generation, pending_ids IS NOT NULL
                       FROM mail_cleanup WHERE account_id IN (SELECT value FROM json_each(?))""",
                    (json.dumps(scope),),
                ):
                    versions[account] = version
                    if pending:
                        blocked.add(account)
        return Grant(
            integration_id=integration,
            account_ids=[a for a in scope if a not in blocked],
            tier=tier,
            summaries=bool(summaries),
            generation=generation,
            cleanup_versions=versions,
            blocked=blocked,
        )

    def put(self, integration: str, access: Access):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                """
                INSERT INTO mail_access VALUES (?, ?, ?, ?, 1)
                ON CONFLICT(integration_id) DO UPDATE SET
                    account_ids=excluded.account_ids, tier=excluded.tier,
                    summaries=excluded.summaries, generation=generation+1
                """,
                (
                    integration,
                    json.dumps(access.account_ids),
                    access.tier,
                    access.summaries,
                ),
            )

    def begin_cleanup(self, account: str, ids: list[str] | None):
        """Persist the fence before dispatch. None resumes an uncertain batch."""
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT generation, pending_ids FROM mail_cleanup WHERE account_id=?",
                (account,),
            ).fetchone()
            selection = sorted(set(ids)) if ids is not None else None
            if row and row[1] is not None:
                pending = json.loads(row[1])
                if selection is not None and selection != pending:
                    return None
                return row[0], pending
            if selection is None:
                return None
            generation = row[0] + 1 if row else 1
            db.execute(
                "INSERT OR REPLACE INTO mail_cleanup VALUES (?, ?, ?)",
                (account, generation, json.dumps(selection)),
            )
            return generation, selection

    def finish_cleanup(self, account: str, generation: int):
        # Keep the epoch after completion. An old read may still be in flight,
        # and a delayed retry must never release a newer cleanup.
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                """UPDATE mail_cleanup SET pending_ids=NULL
                   WHERE account_id=? AND generation=?""",
                (account, generation),
            )
