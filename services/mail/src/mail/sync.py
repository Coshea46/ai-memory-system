"""One durable page at a time. No provider calls inside SQLite transactions."""

import uuid

from .db import suppression
from .providers import ProviderError

POLL_LEASE = 300


def discover(db, account, change, now, historical):
    boundary = account["activated_at"]
    if boundary is None:
        return
    account_id, key = account["id"], change.message_id
    if db.execute(
        "SELECT 1 FROM suppressed WHERE account_id=? AND digest=?",
        (account_id, suppression(account_id, key)),
    ).fetchone():
        return
    old = db.execute(
        "SELECT * FROM messages WHERE account_id=? AND provider_message_id=?",
        (account_id, key),
    ).fetchone()
    if change.removed:
        if old:
            remove_source(db, old["id"])
        return
    floor = account["since"] if account["since"] is not None else boundary
    if change.received_at < floor or (historical and change.received_at >= boundary):
        return
    if account["import_mode"] == "new" and change.received_at <= boundary:
        return
    if (
        not historical
        and change.received_at < boundary
        and account["last_success_at"] is None
    ):
        return
    uid = old["id"] if old else uuid.uuid4().hex
    if old:
        db.execute("UPDATE messages SET source_state='available' WHERE id=?", (uid,))
        if (
            old["current_version"] == change.revision
            and old["processing_status"] != "removed"
        ):
            return
        # An older delivery must not supersede a newer revision already seen.
        prior = db.execute(
            "SELECT status FROM processing_jobs WHERE message_id=? AND requested_revision=?",
            (uid, change.revision),
        ).fetchone()
        if prior and prior[0] != "removed":
            return
        db.execute(
            """UPDATE processing_jobs SET status='superseded',fence=fence+1
                      WHERE message_id=? AND status IN ('queued','processing','retry')""",
            (uid,),
        )
        db.execute(
            "UPDATE messages SET current_version=?, processing_status='queued' WHERE id=?",
            (change.revision, uid),
        )
    else:
        db.execute(
            """INSERT INTO messages(id,account_id,provider_message_id,received_at,current_version)
                      VALUES (?,?,?,?,?)""",
            (uid, account_id, key, change.received_at, change.revision),
        )
    db.execute(
        """INSERT INTO processing_jobs(message_id,requested_revision,priority,queued_at,next_attempt_at)
                  VALUES(?,?,?,?,?) ON CONFLICT(message_id,requested_revision) DO UPDATE SET
                  status='queued',attempts=0,next_attempt_at=excluded.next_attempt_at,last_error_code=NULL""",
        (
            uid,
            change.revision,
            int(change.received_at >= boundary),
            now,
            now,
        ),
    )


def remove_source(db, uid):
    db.execute(
        """UPDATE messages SET source_state='removed', processing_status=CASE
        WHEN processing_status IN ('queued','retry','processing') THEN 'removed'
        ELSE processing_status END WHERE id=?""",
        (uid,),
    )
    db.execute(
        """UPDATE processing_jobs SET status='removed',fence=fence+1,lease_expires_at=NULL
        WHERE message_id=? AND status IN ('queued','processing','retry')""",
        (uid,),
    )


class Scheduler:
    def __init__(self, store, providers):
        self.store, self.providers = store, providers

    def claim(self):
        with self.store.transaction(True) as db:
            now = self.store.clock()
            row = db.execute(
                """SELECT a.*,s.* FROM mail_accounts a JOIN mail_sync_state s ON a.id=s.account_id
                WHERE s.activated_at IS NOT NULL
                  AND s.status!='reconnect_required' AND s.blocked_until<=?
                  AND (s.active IS NULL OR s.lease_until<=?)
                  AND (s.active IS NOT NULL OR s.requested OR s.next_sync_at<=?
                       OR s.import_state IN ('pending','running'))
                ORDER BY (s.requested OR s.next_sync_at<=?) DESC,s.last_checked_at LIMIT 1""",
                (now, now, now, now),
            ).fetchone()
            if not row:
                return None
            task = row["active"] or (
                "poll" if row["requested"] or row["next_sync_at"] <= now else "backfill"
            )
            # The first Graph delta covers only new arrivals. Refresh its
            # baseline on the next poll to track imported sources as well.
            if (
                task == "poll"
                and row["provider"] == "outlook"
                and row["last_success_at"] is not None
                and row["since"] is not None
                and row["delta_since"] is None
            ):
                db.execute(
                    """UPDATE mail_sync_state SET provider_cursor=NULL,delta_since=since
                              WHERE account_id=?""",
                    (row["id"],),
                )
                db.execute(
                    """UPDATE messages SET source_state='unconfirmed'
                              WHERE account_id=? AND source_state='available'""",
                    (row["id"],),
                )
            due = row["next_sync_at"]
            if task == "poll" and not row["requested"] and not row["active"]:
                due = now + self.store.interval
            db.execute(
                """UPDATE mail_sync_state SET status='syncing',active=?,last_checked_at=?,
                next_sync_at=?,lease_until=?,fence=fence+1,requested=0,
                import_state=CASE WHEN ?='backfill' THEN 'running' ELSE import_state END
                WHERE account_id=?""",
                (task, now, due, now + POLL_LEASE, task, row["id"]),
            )
            return self.store.account(db, row["id"])

    def step(self):
        claim = self.claim()
        if claim is None:
            return False
        historical = claim["active"] == "backfill"
        try:
            if historical:
                page = self.providers.backfill(
                    claim["credential_ref"],
                    claim["import_cursor"],
                    claim["since"],
                    claim["activated_at"],
                )
            else:
                floor = claim["activated_at"]
                if claim["last_success_at"] is not None and claim["since"] is not None:
                    floor = claim["since"]
                page = self.providers.poll(
                    claim["credential_ref"], claim["provider_cursor"], floor
                )
            self.commit(claim, page)
        except ProviderError as exc:
            self.fail(claim, exc.code, exc.retry_after)
        except Exception:  # noqa: BLE001 - keep upstream and model diagnostics private
            self.fail(claim, "internal")
        return True

    def valid(self, db, claim):
        current = self.store.account(db, claim["id"])
        return (
            current["activated_at"] is not None
            and current["fence"] == claim["fence"]
            and current["active"]
            and current["lease_until"] > self.store.clock()
        )

    def commit(self, claim, page):
        with self.store.transaction(True) as db:
            if not self.valid(db, claim):
                return
            historical = claim["active"] == "backfill"
            now = self.store.clock()
            for item in page.changes:
                discover(db, claim, item, now, historical)
            if historical:
                db.execute(
                    """UPDATE mail_sync_state SET import_cursor=?,import_state=?,release_since=?
                       WHERE account_id=?""",
                    (
                        page.cursor,
                        "running" if page.more else "complete",
                        page.release_since,
                        claim["id"],
                    ),
                )
            else:
                db.execute(
                    """UPDATE mail_sync_state SET provider_cursor=?,requested=?,
                    poll_error=CASE WHEN ? THEN poll_error ELSE NULL END,
                    last_success_at=CASE WHEN ? THEN last_success_at ELSE ? END WHERE account_id=?""",
                    (page.cursor, page.more, page.more, page.more, now, claim["id"]),
                )
            db.execute(
                """UPDATE mail_sync_state SET status=CASE WHEN poll_error IS NOT NULL AND ? THEN 'failed' ELSE ? END,
                          last_error_code=poll_error,failures=0,
                          active=NULL,lease_until=NULL WHERE account_id=?""",
                (historical, "syncing" if page.more else "ready", claim["id"]),
            )

    def fail(self, claim, code, retry_after=0):
        with self.store.transaction(True) as db:
            if not self.valid(db, claim):
                return
            uid, historical = claim["id"], claim["active"] == "backfill"
            failures = claim["failures"] + 1
            retry = max(retry_after, min(600, 5 * 2 ** min(failures, 7)))
            status, requested = "failed", 0
            if code == "reconnect_required":
                status = "reconnect_required"
            elif code == "stale_cursor":
                status = "resync_required"
                if historical:
                    db.execute(
                        "UPDATE mail_sync_state SET import_cursor=NULL WHERE account_id=?",
                        (uid,),
                    )
                else:
                    db.execute(
                        "UPDATE mail_sync_state SET provider_cursor=NULL WHERE account_id=?",
                        (uid,),
                    )
                    db.execute(
                        "UPDATE messages SET source_state='unconfirmed' WHERE account_id=? AND source_state='available'",
                        (uid,),
                    )
                    requested = 1
            elif historical and (code == "permanent" or failures >= 5):
                db.execute(
                    "UPDATE mail_sync_state SET import_state='failed' WHERE account_id=?",
                    (uid,),
                )
            elif not historical and code != "permanent" and failures < 5:
                requested = 1
            db.execute(
                """UPDATE mail_sync_state SET active=NULL,lease_until=NULL,status=?,requested=?,
                          last_error_code=?,poll_error=CASE WHEN ? THEN poll_error ELSE ? END,blocked_until=?,failures=? WHERE account_id=?""",
                (
                    status,
                    requested,
                    code,
                    historical,
                    code,
                    self.store.clock() + retry,
                    failures,
                    uid,
                ),
            )
