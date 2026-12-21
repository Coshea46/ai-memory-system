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

    def get(self, integration: str) -> Grant:
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                "SELECT account_ids, tier, summaries, generation "
                "FROM mail_access WHERE integration_id = ?",
                (integration,),
            ).fetchone()
        accounts, tier, summaries, generation = row or ("[]", 0, 0, 0)
        return Grant(
            integration_id=integration,
            account_ids=json.loads(accounts),
            tier=tier,
            summaries=bool(summaries),
            generation=generation,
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

    def invalidate(self, account: str):
        """Fence responses already in flight when the owner forgot a message."""
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                """UPDATE mail_access SET generation=generation+1
                   WHERE ? IN (SELECT value FROM json_each(account_ids))""",
                (account,),
            )
