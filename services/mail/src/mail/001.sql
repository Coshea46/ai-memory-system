-- Epoch seconds in UTC for clocks, canonical UTC strings for annotated send dates.
CREATE TABLE mail_accounts (
    id TEXT PRIMARY KEY, provider TEXT NOT NULL,
    registration TEXT NOT NULL, provider_account_id TEXT NOT NULL,
    address TEXT NOT NULL, display_name TEXT NOT NULL,
    credential_ref TEXT NOT NULL UNIQUE, connected_at REAL NOT NULL,
    UNIQUE(provider, provider_account_id)
);
CREATE TABLE mail_sync_state (
    account_id TEXT PRIMARY KEY REFERENCES mail_accounts ON DELETE CASCADE,
    provider_cursor TEXT, delta_since REAL, last_checked_at REAL, last_success_at REAL,
    next_sync_at REAL NOT NULL, status TEXT NOT NULL DEFAULT 'ready',
    last_error_code TEXT, poll_error TEXT, requested INTEGER NOT NULL DEFAULT 1,
    import_state TEXT NOT NULL DEFAULT 'unselected', since REAL, import_cursor TEXT,
    active TEXT, fence INTEGER NOT NULL DEFAULT 0, lease_until REAL,
    blocked_until REAL NOT NULL DEFAULT 0, failures INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE suppressed (
    account_id TEXT NOT NULL REFERENCES mail_accounts ON DELETE CASCADE,
    digest BLOB NOT NULL, PRIMARY KEY(account_id, digest)
) WITHOUT ROWID;
CREATE TABLE messages (
    id TEXT PRIMARY KEY, account_id TEXT NOT NULL REFERENCES mail_accounts ON DELETE CASCADE,
    provider_message_id TEXT NOT NULL, provider_thread_id TEXT,
    received_at REAL NOT NULL, sent_at TEXT, fetched_at REAL,
    source_state TEXT NOT NULL DEFAULT 'available',
    processing_status TEXT NOT NULL DEFAULT 'queued',
    current_version TEXT NOT NULL, published_revision_id INTEGER,
    UNIQUE(account_id, provider_message_id),
    FOREIGN KEY(published_revision_id, id) REFERENCES message_revisions(id, message_id)
);
CREATE INDEX published ON messages(published_revision_id);
CREATE TABLE message_revisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, message_id TEXT NOT NULL REFERENCES messages ON DELETE CASCADE,
    source_revision TEXT NOT NULL, pipeline_version TEXT NOT NULL, processed_at REAL NOT NULL,
    partial INTEGER NOT NULL, summary_partial INTEGER NOT NULL, indexed_version TEXT,
    UNIQUE(id,message_id), UNIQUE(message_id,source_revision,pipeline_version)
);
CREATE TABLE processing_jobs (
    id INTEGER PRIMARY KEY, message_id TEXT NOT NULL REFERENCES messages ON DELETE CASCADE,
    requested_revision TEXT NOT NULL, priority INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0,
    queued_at REAL NOT NULL, next_attempt_at REAL NOT NULL,
    lease_expires_at REAL, fence INTEGER NOT NULL DEFAULT 0,
    last_error_code TEXT, UNIQUE(message_id,requested_revision)
);
CREATE INDEX eligible ON processing_jobs(status,next_attempt_at,lease_expires_at);
CREATE TABLE attachments (
    id INTEGER PRIMARY KEY, revision_id INTEGER NOT NULL REFERENCES message_revisions ON DELETE CASCADE,
    provider_attachment_id TEXT, filename TEXT, media_type TEXT NOT NULL, size_bytes INTEGER NOT NULL,
    parse_status TEXT NOT NULL, error_code TEXT, UNIQUE(id,revision_id)
);
CREATE TABLE text_segments (
    id INTEGER PRIMARY KEY, revision_id INTEGER NOT NULL REFERENCES message_revisions ON DELETE CASCADE,
    attachment_id INTEGER, kind TEXT NOT NULL, text TEXT NOT NULL, ordinal INTEGER NOT NULL,
    source_locator TEXT, source_start INTEGER, source_end INTEGER,
    FOREIGN KEY(attachment_id,revision_id) REFERENCES attachments(id,revision_id),
    UNIQUE(revision_id,ordinal)
);
CREATE TABLE sensitivity_spans (
    id INTEGER PRIMARY KEY, segment_id INTEGER NOT NULL REFERENCES text_segments ON DELETE CASCADE,
    start_offset INTEGER NOT NULL CHECK(start_offset >= 0),
    end_offset INTEGER NOT NULL CHECK(end_offset > start_offset),
    category TEXT NOT NULL, detector TEXT NOT NULL
);
CREATE INDEX by_segment ON sensitivity_spans(segment_id);
CREATE TABLE summary_sources (
    summary_segment_id INTEGER NOT NULL REFERENCES text_segments ON DELETE CASCADE,
    source_segment_id INTEGER NOT NULL REFERENCES text_segments ON DELETE CASCADE,
    source_start INTEGER NOT NULL, source_end INTEGER NOT NULL
);
CREATE INDEX by_summary ON summary_sources(summary_segment_id);
CREATE INDEX by_source ON summary_sources(source_segment_id);
CREATE TABLE search_views (
    id INTEGER PRIMARY KEY,
    segment_id INTEGER NOT NULL REFERENCES text_segments ON DELETE CASCADE,
    tier INTEGER NOT NULL CHECK(tier BETWEEN 0 AND 3),
    taxonomy_version TEXT NOT NULL, rendered_text TEXT NOT NULL, embedding BLOB,
    UNIQUE(segment_id,tier)
);
-- Never use corpus-wide FTS ranking/statistics. Only permitted rowids contribute.
CREATE VIRTUAL TABLE mail_fts USING fts5(terms);
CREATE TRIGGER add_terms AFTER INSERT ON search_views BEGIN
    INSERT INTO mail_fts(rowid,terms) VALUES(new.id,replace(new.rendered_text,'[hidden]',' '));
END;
CREATE TRIGGER drop_terms AFTER DELETE ON search_views BEGIN
    DELETE FROM mail_fts WHERE rowid=old.id;
END;
