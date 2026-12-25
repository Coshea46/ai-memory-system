# Mail database schema

Mail owns a SQLite database for account and sync state, processing jobs, retained text, sensitivity annotations and search data. This document defines the logical schema. It does not prescribe migration tooling or every SQLite column type.

Mail does not store raw MIME, attachment binaries or OAuth token values in these tables. Provider credentials live in protected storage accessible to Mail. Other services use the Mail API; they do not read this database directly.

## Relationships

![Mail database relationships from connected accounts to messages, revisions, retained text and search views](./diagram-images/mail-schema.svg)

<details>
<summary>Mermaid fallback</summary>

```mermaid
flowchart LR
    mail_accounts --> mail_sync_state
    mail_accounts --> messages
    messages --> processing_jobs
    messages --> message_revisions
    message_revisions --> attachments
    message_revisions --> text_segments
    text_segments --> sensitivity_spans
    text_segments -->|"statement and source"| summary_sources
    text_segments -->|"derived"| search_views
```

</details>

Each message has at most one current published revision. An attachment or segment belongs to a particular revision, not to the message independently of that revision.

## `mail_accounts`

A configured provider mailbox.

| Column | Description |
| --- | --- |
| `id` | Internal primary key for the account. |
| `provider` | Connector type, such as Gmail or Outlook. |
| `provider_account_id` | Provider-side identifier for the authorised mailbox. |
| `display_name` | Owner-facing label used in the dashboard. Not automatically returned by assistant tools. |
| `credential_ref` | Reference to the protected credential state. Contains no token. |
| `connected_at` | Time the provider identity was verified. A new inbox has no import rights at this point. |

## `mail_sync_state`

The provider synchronisation position and polling state for one account.

| Column | Description |
| --- | --- |
| `account_id` | Primary key and reference to `mail_accounts.id`. |
| `activated_at` | Null until the owner confirms **start sync**. UTC epoch seconds at confirmation for new accounts. |
| `import_mode` | `new`, `last_30_days`, `custom` or `legacy` for an earlier confirmed choice. Null while awaiting selection. |
| `since` | Inclusive receipt-time boundary for the selected history. Null for new mail only. |
| `import_state` | `unselected` before activation. Historical work may be pending, running, complete or failed. A new-only selection has no historical work. |
| `import_cursor` | Independent provider checkpoint for historical pages. |
| `release_since` | Temporary queue boundary for unordered historical scans. Holds older work until the newer pages are discovered. |
| `provider_cursor` | Provider-specific checkpoint used to request changes. May be absent before initial sync. |
| `last_checked_at` | Time of the latest sync attempt, whether or not it succeeded. |
| `last_success_at` | Time of the most recent successful provider check whose results were recorded. |
| `next_sync_at` | Time at which the next regular poll is due. An accepted manual refresh resets this schedule. |
| `status` | Current provider state, such as ready, syncing, reconnect required, resync required or failed. |
| `last_error_code` | Sanitised identifier for the latest relevant failure. Do not store raw upstream errors or credentials here. |

[Migration 003](../../../services/mail/src/mail/003.sql) keeps the original connection-time boundary and stored range for accounts with an explicit import choice, preserving their cursors and jobs. For previously unconfirmed accounts it fences old claims and clears the polling baseline. It preserves the records for owner cleanup.

The `eligible_messages` view limits worker claims, indexing and assistant retrieval to active inboxes and the confirmed receipt window. Newly selected `new` mode excludes messages received at the exact activation instant. Historical modes include that instant in the new-arrival poll and exclude it from backfill. The owner can still clean up any earlier locally retained records.

Advance the cursor only after the jobs associated with the discovered changes have been recorded. A successful provider check does not mean every discovered message has finished local processing.

## `messages`

The identity and current state of a logical provider message.

| Column | Description |
| --- | --- |
| `id` | Internal primary key for the message. |
| `account_id` | Mailbox that owns the message. |
| `provider_message_id` | Identifier used to find or fetch the message through its connector. Use a stable identifier where the provider supports one. |
| `provider_thread_id` | Optional connector-supplied identifier for the conversation containing the message. |
| `received_at` | Provider receipt time, used for import eligibility and job priority. |
| `sent_at` | Message send time, if available, represented consistently for filtering and ordering. It is not automatically disclosed. |
| `source_state` | Whether the source is available, removed or not currently confirmed. |
| `processing_status` | Current processing state of the message. A new attempt may be in progress while a prior published revision exists. |
| `published_revision_id` | Nullable reference to the revision currently eligible for retrieval. No value means the message has no published processed text. |

The combination of `account_id` and `provider_message_id` is unique. Provider message identifiers alone are not treated as globally unique. A published revision must belong to the same message. Provider removal updates source state without deleting the published revision. Explicit Mail cleanup removes the retained material and requires a durable, content-free suppression marker so replay or pending work cannot restore it. The physical representation of that marker is an implementation detail.

## `message_revisions`

A version of the processed content for one message.

| Column | Description |
| --- | --- |
| `id` | Internal primary key for the revision. |
| `message_id` | Reference to the parent message. |
| `source_revision` | Provider version marker or internal source revision identifier used for deduplication and provenance. |
| `pipeline_version` | Version of the parsing and annotation pipeline that produced the record. |
| `processed_at` | Time when the processed revision was completed. |

Changing a taxonomy mapping does not, by itself, require a new message revision. Changing the underlying text or its annotations may require reprocessing.

## `attachments`

Processing metadata for attachments on a message revision. The table contains no file payloads.

| Column | Description |
| --- | --- |
| `id` | Internal primary key for the attachment record. |
| `revision_id` | Parent message revision. |
| `provider_attachment_id` | Optional provider reference to the attachment. If only a MIME part reference is available, record provenance on the segments instead. |
| `filename` | Name provided by the source, if available. Treat it as potentially sensitive. |
| `media_type` | Format identified for parsing. The filename is not sufficient to establish the format. |
| `size_bytes` | Known size in bytes, if supplied or measured. |
| `parse_status` | Processing outcome: complete, partial, skipped or failed. |
| `error_code` | Optional sanitised reason for incomplete processing. |

## `text_segments`

Text retained from a message revision. Includes verbatim excerpts and generated summary statements as distinct kinds.

| Column | Description |
| --- | --- |
| `id` | Internal primary key for the segment. |
| `revision_id` | Parent message revision. |
| `attachment_id` | Optional reference to the attachment that supplied the segment. |
| `kind` | `subject`, `sender`, `body_excerpt`, `attachment_excerpt` or `summary_statement`. |
| `text` | Exact retained text for source segments, or the generated statement for summary segments. |
| `ordinal` | Position within the relevant sequence, including ordering of summary statements. |
| `source_locator` | Optional location such as a MIME part, PDF page, or spreadsheet sheet and row. |
| `source_start` | Optional inclusive start offset in the named source text representation. |
| `source_end` | Optional exclusive end offset in the same source representation. |

Subject and sender are annotated like other text. There is one logical summary per revision, represented by ordered `summary_statement` rows. Generated statements do not use source offsets as if the sender wrote them.

## `sensitivity_spans`

A sensitivity annotation over stored segment text.

| Column | Description |
| --- | --- |
| `id` | Internal primary key for the annotation. |
| `segment_id` | Segment whose text the annotation describes. |
| `start_offset` | Inclusive start position in the segment text. |
| `end_offset` | Exclusive end position in the segment text. |
| `category` | Mail taxonomy label, resolved to a tier using the current configuration. |
| `detector` | Origin of the annotation, such as Presidio or the local Qwen sensitivity pass. |

For the proposed Python implementation, offsets count Unicode code points, not UTF-8 bytes or offsets in raw MIME. Validate offsets before publishing. Store overlapping annotations independently; use the strictest applicable restriction in the overlap.

## `summary_sources`

Links a generated summary statement to the retained passages that support it.

| Column | Description |
| --- | --- |
| `summary_segment_id` | Reference to a segment of kind `summary_statement`. |
| `source_segment_id` | Reference to a supporting source segment. |
| `source_start` | Optional start offset in the supporting segment for a narrower evidence reference. |
| `source_end` | Optional exclusive end offset in that supporting segment. |

A statement may have several supporting segments. It inherits the strictest restriction across its evidence and its own annotations. Do not disclose a statement if its supporting source cannot be established reliably.

## `processing_jobs`

The durable work queue. The scheduler writes rows; the worker claims and updates them.

| Column | Description |
| --- | --- |
| `id` | Internal primary key for the job. |
| `message_id` | Message to fetch and process. |
| `requested_revision` | Source revision or equivalent processing key. Used with the message identity to deduplicate jobs. |
| `priority` | Queue ordering value. New arrivals take precedence over pending backfill. |
| `status` | Current job state, such as queued, processing, retry scheduled, complete or failed. |
| `attempts` | Number of processing attempts. |
| `queued_at` | Time the job entered the queue. |
| `next_attempt_at` | Earliest time the job is eligible to run after enqueue or retry. |
| `lease_expires_at` | Time after which an unfinished claim can be recovered. Absent when the job is unclaimed. |
| `last_error_code` | Optional sanitised reason for the latest failure. |

The worker claims one eligible row and marks it processing in the same transaction. Fetching and model inference occur outside that transaction. Publication and job completion commit together. Expired claims can be recovered; a worker with an expired claim must not overwrite the result of a newer claim.

## `search_views`

Rebuildable search material derived from published text. Not a source of truth or a cache of query responses.

| Column | Description |
| --- | --- |
| `segment_id` | Segment used to produce this view. |
| `tier` | Disclosure ceiling used when rendering the view. |
| `taxonomy_version` | Version of the Mail mapping used to produce it. |
| `rendered_text` | Permitted text used by keyword search and as the source of the embedding. |
| `embedding` | Optional locally generated vector for `rendered_text`. |

Search only views for authorised accounts, the current tier and the applicable taxonomy. Exclude summary segments when summary access is disabled. Do not use a more permissive index to select or rank results for a more restrictive caller. Invalidate stale derived views when the taxonomy changes; rebuilding them does not require refetching raw mail.
