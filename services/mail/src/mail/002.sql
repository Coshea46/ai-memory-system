-- Proof of an exact completed batch for lost-response retries. The digest
-- covers the account and the set of immutable internal message IDs.
CREATE TABLE cleanup_receipts (
    digest BLOB PRIMARY KEY
) WITHOUT ROWID;
