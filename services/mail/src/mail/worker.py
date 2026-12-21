"""Bounded, fenced worker. The database never receives MIME or pending text."""

from .policy import DEFAULT, SUMMARY, Taxonomy, index, prepare, rebuild_one
from .processing import PIPELINE_VERSION, ProcessingError, SetupError
from .providers import ProviderError
from .sync import remove_source

LEASE = 1800
ATTEMPTS = 5


def validate(revision):
    if not revision.segments:
        raise ProcessingError()
    for seg in revision.segments:
        if not seg.text or any(
            not 0 <= s.start < s.end <= len(seg.text) for s in seg.spans
        ):
            raise ProcessingError()
        if seg.attachment is not None and seg.attachment not in range(
            len(revision.attachments)
        ):
            raise ProcessingError()
        if seg.source_start is not None and (
            seg.source_start < 0 or seg.source_end != seg.source_start + len(seg.text)
        ):
            raise ProcessingError()
        if (seg.kind == SUMMARY) != bool(seg.evidence):
            raise ProcessingError()
        for link in seg.evidence:
            if link.segment not in range(len(revision.segments)):
                raise ProcessingError()
            source = revision.segments[link.segment]
            if source.kind == SUMMARY or not 0 <= link.start < link.end <= len(
                source.text
            ):
                raise ProcessingError()


def save_revision(db, job, revision, now):
    rid = db.execute(
        """INSERT INTO message_revisions(message_id,source_revision,pipeline_version,processed_at,partial,summary_partial)
            VALUES(?,?,?,?,?,?)""",
        (
            job["message_id"],
            job["requested_revision"],
            PIPELINE_VERSION,
            now,
            revision.partial,
            revision.summary_partial,
        ),
    ).lastrowid
    attachments = [
        db.execute(
            """INSERT INTO attachments(revision_id,media_type,size_bytes,parse_status,error_code)
                      VALUES(?,?,?,?,?)""",
            (rid, a.media_type, a.size_bytes, a.parse_status, a.error_code),
        ).lastrowid
        for a in revision.attachments
    ]
    ids, sent_at = [], None
    for ordinal, s in enumerate(revision.segments):
        if s.kind == "sent_at":
            sent_at = s.text
        uid = db.execute(
            """INSERT INTO text_segments(revision_id,attachment_id,kind,text,ordinal,source_locator,
                source_start,source_end) VALUES(?,?,?,?,?,?,?,?)""",
            (
                rid,
                None if s.attachment is None else attachments[s.attachment],
                s.kind,
                s.text,
                ordinal,
                s.source_locator,
                s.source_start,
                s.source_end,
            ),
        ).lastrowid
        ids.append(uid)
        db.executemany(
            """INSERT INTO sensitivity_spans(segment_id,start_offset,end_offset,category,detector)
                         VALUES(?,?,?,?,?)""",
            ((uid, a.start, a.end, a.category, a.detector) for a in s.spans),
        )
    db.executemany(
        "INSERT INTO summary_sources VALUES(?,?,?,?)",
        (
            (uid, ids[e.segment], e.start, e.end)
            for uid, s in zip(ids, revision.segments)
            for e in s.evidence
        ),
    )
    db.execute(
        """UPDATE messages SET published_revision_id=?,processing_status=?,sent_at=? WHERE id=?""",
        (
            rid,
            "partial" if revision.partial else "complete",
            sent_at,
            job["message_id"],
        ),
    )
    # Drop old search artefacts and superseded derivatives in the same commit.
    db.execute(
        "DELETE FROM message_revisions WHERE message_id=? AND id<>?",
        (job["message_id"], rid),
    )
    return rid, ids


class Worker:
    def __init__(self, store, providers, processor, encoder, taxonomy=DEFAULT):
        self.store, self.providers = store, providers
        self.processor, self.encoder, self.taxonomy = processor, encoder, taxonomy
        self.rebuild_turn = True

    def claim(self):
        with self.store.transaction(True) as db:
            now = self.store.clock()
            exhausted = db.execute(
                """UPDATE processing_jobs SET status='failed',last_error_code='lease_expired',
                lease_expires_at=NULL WHERE status='processing' AND attempts>=? AND lease_expires_at<=?
                AND EXISTS (SELECT 1 FROM eligible_messages WHERE id=processing_jobs.message_id)
                RETURNING message_id""",
                (ATTEMPTS, now),
            ).fetchall()
            db.executemany(
                "UPDATE messages SET processing_status='failed' WHERE id=?", exhausted
            )
            row = db.execute(
                """SELECT j.id,m.provider_message_id,m.account_id,a.credential_ref
                FROM processing_jobs j JOIN eligible_messages m ON j.message_id=m.id
                JOIN mail_accounts a ON a.id=m.account_id JOIN mail_sync_state s ON a.id=s.account_id
                WHERE ((j.status IN ('queued','retry') AND j.next_attempt_at<=?)
                 OR (j.status='processing' AND j.lease_expires_at<=?))
                 AND s.status!='reconnect_required' AND s.blocked_until<=?
                 AND (s.release_since IS NULL OR m.received_at>=s.release_since OR s.import_state='failed')
                 AND m.current_version=j.requested_revision AND m.source_state!='removed'
                ORDER BY j.priority DESC,m.received_at DESC,j.id LIMIT 1""",
                (now, now, now),
            ).fetchone()
            if not row:
                return None
            job = db.execute(
                """UPDATE processing_jobs SET status='processing',attempts=attempts+1,
                   lease_expires_at=?,fence=fence+1 WHERE id=? RETURNING *""",
                (now + LEASE, row["id"]),
            ).fetchone()
            db.execute(
                "UPDATE messages SET processing_status='processing' WHERE id=?",
                (job["message_id"],),
            )
            return {**row, **job}

    def valid(self, db, job):
        return (
            db.execute(
                """SELECT 1 FROM processing_jobs WHERE id=? AND message_id=? AND fence=?
             AND status='processing' AND lease_expires_at>?
             AND EXISTS (SELECT 1 FROM eligible_messages WHERE id=processing_jobs.message_id)""",
                (job["id"], job["message_id"], job["fence"], self.store.clock()),
            ).fetchone()
            is not None
        )

    def fail(self, job, code, delay=0):
        with self.store.transaction(True) as db:
            if not self.valid(db, job):
                return
            if code == "removed":
                remove_source(db, job["message_id"])
                return
            now = self.store.clock()
            pause = code in ("reconnect_required", "setup_required")
            status = (
                "failed"
                if code in ("permanent", "processing_failed")
                or (not pause and job["attempts"] >= ATTEMPTS)
                else "retry"
            )
            retry = now + (
                0 if pause else max(delay, min(900, 15 * 2 ** (job["attempts"] - 1)))
            )
            if code in ("reconnect_required", "rate_limited"):
                # Don't invalidate a fresh grant after a concurrent reconnect.
                db.execute(
                    """UPDATE mail_sync_state SET status=?,last_error_code=?,fence=fence+1,
                  requested=CASE WHEN active='poll' THEN 1 ELSE requested END,
                  active=NULL,lease_until=NULL,blocked_until=max(blocked_until,?)
                  WHERE account_id=? AND EXISTS(SELECT 1 FROM mail_accounts WHERE id=? AND credential_ref=?)""",
                    (
                        code if pause else "failed",
                        code,
                        retry,
                        job["account_id"],
                        job["account_id"],
                        job["credential_ref"],
                    ),
                )
            db.execute(
                """UPDATE processing_jobs SET status=?,last_error_code=?,next_attempt_at=?,
                       lease_expires_at=NULL,attempts=attempts-? WHERE id=?""",
                (status, code, retry, int(pause), job["id"]),
            )
            db.execute(
                "UPDATE messages SET processing_status=? WHERE id=?",
                (status, job["message_id"]),
            )

    def publish(self, job, revision, taxonomy):
        validate(revision)
        views = prepare(revision, taxonomy, self.encoder)
        with self.store.transaction(True) as db:
            if not self.valid(db, job):
                return False
            rid, ids = save_revision(db, job, revision, self.store.clock())
            index(db, rid, ids, views, taxonomy.version)
            if not self.valid(db, job):
                raise TimeoutError()
            db.execute(
                """UPDATE processing_jobs SET status='complete',lease_expires_at=NULL,
                       last_error_code=NULL WHERE id=?""",
                (job["id"],),
            )
            return True

    def step(self):
        taxonomy = Taxonomy.load(self.taxonomy)
        # Alternate tasks so a long import cannot starve a taxonomy rebuild.
        if self.rebuild_turn and rebuild_one(self.store, taxonomy, self.encoder):
            self.rebuild_turn = False
            return True
        was_rebuild_turn = self.rebuild_turn
        self.rebuild_turn = True
        job = self.claim()
        if not job:
            return not was_rebuild_turn and rebuild_one(
                self.store, taxonomy, self.encoder
            )
        try:
            raw = self.providers.fetch(
                job["credential_ref"], job["provider_message_id"]
            )
            with self.store.transaction(True) as db:
                if not self.valid(db, job):
                    return True
                db.execute(
                    "UPDATE messages SET fetched_at=? WHERE id=?",
                    (self.store.clock(), job["message_id"]),
                )
            self.publish(job, self.processor.process(raw), taxonomy)
        except ProviderError as exc:
            self.fail(job, exc.code, exc.retry_after)
        except ProcessingError:
            self.fail(job, "processing_failed")
        except SetupError:
            self.fail(job, "setup_required")
            raise
        except Exception:  # noqa: BLE001 - keep upstream and model diagnostics private
            self.fail(job, "internal")
        return True
