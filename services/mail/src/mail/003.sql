ALTER TABLE mail_sync_state ADD COLUMN activated_at REAL;
ALTER TABLE mail_sync_state ADD COLUMN import_mode TEXT;
ALTER TABLE mail_sync_state ADD COLUMN release_since REAL;

-- Only a saved import choice proves consent on an old installation. Keep
-- existing bounds, checkpoints, publications and work for those accounts.
UPDATE mail_sync_state
SET activated_at=(SELECT connected_at FROM mail_accounts WHERE id=account_id),
    import_mode='legacy'
WHERE import_state IN ('pending','running','complete','failed');

-- A v2 poll could already have run during onboarding. Fence its lease and
-- clear the old baseline so a later confirmation starts a new window.
UPDATE mail_sync_state
SET requested=0, active=NULL, lease_until=NULL, fence=fence+1,
    provider_cursor=NULL, import_cursor=NULL, since=NULL, delta_since=NULL,
    last_success_at=NULL, last_checked_at=NULL, poll_error=NULL,
    status=CASE WHEN status='reconnect_required' THEN status ELSE 'ready' END,
    last_error_code=CASE WHEN status='reconnect_required' THEN status END
WHERE activated_at IS NULL;

UPDATE processing_jobs
SET fence=fence+1, status='retry', lease_expires_at=NULL, attempts=max(0,attempts-1)
WHERE status='processing' AND message_id IN (
    SELECT m.id FROM messages m JOIN mail_sync_state s ON s.account_id=m.account_id
    WHERE s.activated_at IS NULL
);

-- Preserve any records from an old unconfirmed account for owner cleanup.
-- No indexing, inference or retrieval outside the confirmed receipt range.
CREATE VIEW eligible_messages AS
SELECT m.* FROM messages m JOIN mail_sync_state s ON m.account_id=s.account_id
WHERE s.activated_at IS NOT NULL
  AND m.received_at >= coalesce(s.since,s.activated_at)
  AND (s.import_mode!='new' OR m.received_at>s.activated_at);
