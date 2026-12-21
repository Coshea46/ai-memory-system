"""Mail owns this file. Each read sees one snapshot, each write is serialized."""

import hashlib
import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

SCHEMA_VERSION = 2


class Problem(Exception):
    def __init__(self, status: int, code: str):
        self.status, self.code = status, code


def iso(timestamp):
    if timestamp is not None:
        return datetime.fromtimestamp(timestamp, UTC).isoformat().replace("+00:00", "Z")


def suppression(account_id, provider_id):
    return hashlib.sha256(f"{account_id}\0{provider_id}".encode()).digest()


class Database:
    def __init__(self, path: Path, interval=600, clock=time.time):
        if not 300 <= interval <= 600:
            raise ValueError("poll interval must be 300–600 seconds")
        self.path, self.interval, self.clock = path, interval, clock
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("BEGIN EXCLUSIVE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if not 0 <= version <= SCHEMA_VERSION:
                raise RuntimeError("Unsupported Mail database version")
            for target in range(version + 1, SCHEMA_VERSION + 1):
                # executescript implicitly commits. Execute complete statements instead.
                statement = ""
                migration = Path(__file__).with_name(f"{target:03}.sql")
                for line in migration.read_text().splitlines(True):
                    statement += line
                    if sqlite3.complete_statement(statement):
                        db.execute(statement)
                        statement = ""
                db.execute(f"PRAGMA user_version={target}")

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA secure_delete=ON")
            db.execute("PRAGMA temp_store=MEMORY")
            with db:
                yield db
        finally:
            db.close()

    @contextmanager
    def transaction(self, write=False):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db

    def link(self, grant):
        """Swap a verified grant atomically. Return the superseded file for disposal."""
        with self.transaction(True) as db:
            row = db.execute(
                "SELECT * FROM mail_accounts WHERE provider=? AND provider_account_id=?",
                (grant.provider, grant.identity),
            ).fetchone()
            if grant.account_id is not None:
                if (
                    not row
                    or row["id"] != grant.account_id
                    or row["registration"] != grant.registration
                ):
                    raise Problem(409, "identity_mismatch")
                db.execute(
                    "UPDATE mail_accounts SET address=?, credential_ref=? WHERE id=?",
                    (grant.address, grant.credential_ref, row["id"]),
                )
                db.execute(
                    """UPDATE mail_sync_state SET status='ready', requested=1,
                           blocked_until=0, last_error_code=NULL, failures=0,
                           fence=fence+1, lease_until=NULL, active=NULL WHERE account_id=?""",
                    (row["id"],),
                )
                return row["credential_ref"]
            if row:
                raise Problem(409, "already_connected")
            uid, now = uuid.uuid4().hex, self.clock()
            db.execute(
                "INSERT INTO mail_accounts VALUES (?,?,?,?,?,?,?,?)",
                (
                    uid,
                    grant.provider,
                    grant.registration,
                    grant.identity,
                    grant.address,
                    grant.display_name or grant.address,
                    grant.credential_ref,
                    now,
                ),
            )
            db.execute(
                "INSERT INTO mail_sync_state(account_id,next_sync_at) VALUES (?,?)",
                (uid, now + self.interval),
            )

    @staticmethod
    def account(db, account_id):
        row = db.execute(
            """SELECT * FROM mail_accounts a JOIN mail_sync_state s ON s.account_id=a.id
                            WHERE a.id=?""",
            (account_id,),
        ).fetchone()
        if row is None:
            raise Problem(404, "unknown_account")
        return row

    def choose(self, account_id, since):
        with self.transaction(True) as db:
            row = self.account(db, account_id)
            if row["import_state"] != "unselected":
                raise Problem(409, "already_selected")
            if since is not None and not 0 <= since < row["connected_at"]:
                raise Problem(422, "invalid_range")
            db.execute(
                "UPDATE mail_sync_state SET since=?,import_state=? WHERE account_id=?",
                (since, "complete" if since is None else "pending", account_id),
            )

    def trigger(self, account_id):
        with self.transaction(True) as db:
            row = self.account(db, account_id)
            if row["status"] == "reconnect_required":
                raise Problem(409, "reconnect_required")
            if row["requested"] or row["active"]:
                return {"accepted": False, "next_sync_at": iso(row["next_sync_at"])}
            due = self.clock() + self.interval
            db.execute(
                """UPDATE mail_sync_state SET requested=1,next_sync_at=?,
                          import_state=CASE WHEN import_state='failed' THEN 'pending' ELSE import_state END
                          WHERE account_id=?""",
                (due, account_id),
            )
            return {"accepted": True, "next_sync_at": iso(due)}

    def cleanup(self, account_id, ids):
        selection = sorted(set(ids))
        digest = hashlib.sha256(json.dumps([account_id, selection]).encode()).digest()
        with self.transaction(True) as db:
            self.account(db, account_id)
            # This insert, all deletes and suppression records commit together.
            # A concurrent retry waits for this writer and sees either all or none.
            receipt = db.execute(
                "INSERT INTO cleanup_receipts VALUES (?) ON CONFLICT DO NOTHING",
                (digest,),
            )
            if not receipt.rowcount:
                return {"removed": len(selection)}
            for uid in selection:
                found = db.execute(
                    "DELETE FROM messages WHERE account_id=? AND id=? RETURNING provider_message_id",
                    (account_id, uid),
                ).fetchone()
                if not found:
                    raise Problem(404, "unknown_message")
                db.execute(
                    "INSERT INTO suppressed VALUES(?,?)",
                    (account_id, suppression(account_id, found[0])),
                )
            return {"removed": len(selection)}

    def report(self, db, account_id, summaries=True, version=None):
        row = self.account(db, account_id)
        counts = dict(
            db.execute(
                """SELECT count(*) discovered, count(fetched_at) fetched,
            count(published_revision_id) FILTER (WHERE ? IS NULL OR indexed_version=?) searchable,
            count(published_revision_id) retained,
            count(*) FILTER (WHERE processing_status IN ('queued','processing','retry')) pending,
            count(*) FILTER (WHERE processing_status='failed') failed,
            count(*) FILTER (WHERE r.partial=1 OR (? AND r.summary_partial=1) OR source_state='unconfirmed'
                  OR (source_state='removed' AND published_revision_id IS NULL)) partial
            FROM messages m LEFT JOIN message_revisions r ON r.id=m.published_revision_id
            WHERE m.account_id=?""",
                (version, version, summaries, account_id),
            ).fetchone()
        )
        rebuilding = counts.pop("retained") > counts["searchable"]
        if row["last_success_at"] is None and not counts["searchable"]:
            coverage = "unavailable"
        elif (
            row["poll_error"]
            or row["status"] in ("reconnect_required", "failed", "resync_required")
            or row["last_success_at"] is None
            or self.clock() > row["last_success_at"] + self.interval * 2
        ):
            coverage = "stale"
        elif (
            rebuilding
            or any(counts[k] for k in ("pending", "failed", "partial"))
            or row["import_state"] != "complete"
            or row["active"]
            or row["requested"]
        ):
            coverage = "partial"
        else:
            coverage = "complete"
        result = {
            k: row[k]
            for k in (
                "id",
                "provider",
                "registration",
                "address",
                "display_name",
                "import_state",
                "status",
            )
        }
        for k in (
            "last_checked_at",
            "last_success_at",
            "next_sync_at",
            "connected_at",
            "since",
        ):
            result[k] = iso(row[k])
        return dict(
            result, error_code=row["last_error_code"], counts=counts, coverage=coverage
        )
