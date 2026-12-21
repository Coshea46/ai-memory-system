# Mail service

Mail ingests messages from Gmail and Outlook and prepares searchable excerpts and summaries. It retains processed records on the Raspberry Pi. Raw MIME is used during processing and is not retained or exposed through the Mail API.

This document describes the target implementation. A local Microsoft Graph test verified delegated access to message metadata in the owner's university mailbox. It did not verify unattended synchronisation or approval for ongoing ingestion.

## Synchronisation and job scheduling

![Provider sync and initial import feed the persistent priority queue that the Mail worker consumes](./diagram-images/mail-sync-queue.svg)

<details>
<summary>Mermaid fallback</summary>

```mermaid
flowchart LR
    Timer["Scheduled poll"] --> Sync["Check for provider changes"]
    Manual["Dashboard: Sync now"] -->|"Reset poll timer"| Sync
    Backfill["Initial inbox import"] -->|"Newer messages first"| Queue["Persistent priority queue"]
    Sync -->|"New arrivals take priority"| Queue
    Queue --> Worker["Mail worker"]
    Worker --> Process["Process one email"]
    Worker -.->|"Retry interrupted job"| Queue
```

</details>

Mail checks connected inboxes every 5–10 minutes. The owner can trigger a check through **Sync now** in the dashboard. A manual check resets the polling interval from the time of the trigger. If the interval is ten minutes and the owner triggers a check after seven minutes, the next scheduled check is ten minutes after that trigger.

Mail does not run concurrent syncs for the same account. New arrivals take priority over the initial import; historical messages are queued in reverse chronological order. The worker completes its current job before taking a higher-priority job. Queue entries contain provider message references rather than raw message data.

## Message processing

![The Mail worker parses a message, selects and classifies passages, generates a summary, and publishes the annotated record](./diagram-images/mail-message-flow.svg)

<details>
<summary>Mermaid fallback</summary>

```mermaid
flowchart TD
    Fetch["Fetch MIME for this message"] --> Parse["Parse body variants and attachments"]
    Parse --> Clean["Cleaned, uncensored text"]
    Clean --> Select["Qwen: select passages"]
    Clean --> Scan["Presidio and Qwen: flag sensitivity"]
    Clean --> Summary["Qwen: generate summary of email"]
    Summary --> ScanSummary["Scan summary and link claims to source"]
    Select --> Publish["Publish annotated excerpts and summary"]
    Scan --> Publish
    ScanSummary --> Publish
```

</details>

### MIME parsing

The Gmail connector decodes the RAW message response. The Outlook connector obtains the MIME representation from Microsoft Graph. Both connectors pass MIME bytes to the same parser.

The parser uses MIME headers to decode the message. The representation supplied to the local processors contains the subject, sender, sent time and selected body or attachment content. It excludes routing traces and mail-server diagnostics. All retained fields remain subject to the disclosure policy.

Parse `text/plain` and `text/html` parts independently and record which part supplied each passage. Extract visible text from HTML without requesting remote resources. If the body variants disagree on a detail, do not combine them into a single claim.

### Attachments

Attachment parsers produce locally extracted content with source locations. The same passage selection and sensitivity checks apply to body text and attachment content.

| Format | Information to preserve |
| --- | --- |
| Markdown, TXT | Section and line order. |
| HTML | Visible text and document structure. |
| PDF | Page references and text reading order. Record pages without a readable text layer as unprocessed. |
| DOCX | Headings and table structure. |
| XLSX, CSV | Headers associated with their values, with sheet or row references where applicable. |
| ICS | Event identity, start and end times, timezone, and update or cancellation status. |

Validate file types before parsing. Bound the amount of work per file and do not execute embedded content or load external resources. If a portion cannot be read, retain only independently interpretable content and record the result as partial. A failed attachment does not invalidate a successfully parsed body or block other jobs. OCR, nested mail and additional formats are not part of the current support list.

### Passage selection and sensitivity classification

The cleaned message is the common input for passage selection and sensitivity classification. Both operate on the same text revision.

- Qwen selects verbatim passages and any context necessary to interpret them. It does not replace the selected passages with a list of extracted facts.
- Presidio detects sensitive entities. A separate Qwen pass identifies contextual sensitivity that may span a clause or passage.
- Application code resolves the text identified by Qwen against the source. If the source match is ambiguous, do not assign an offset by guesswork.
- Preserve overlapping annotations. Where they overlap, apply the stricter restriction to the shared characters and evaluate the remaining characters independently.

Mail owns a YAML mapping from its categories to the shared privacy tiers. Store category labels with the annotations rather than storing only the resolved tier. Changing a mapping can change disclosure without rerunning message parsing. The never-disclose category cannot be overridden by a routine tier change.

### Summary generation

Generate one summary locally during ingestion using the complete cleaned message. Store the summary as generated text, separate from the original passages. Run sensitivity checks on the generated text and link its statements to their source passages.

A summary statement is subject to its own restrictions and to the strictest restriction on the source content it uses. Exclude it from external results when the source match cannot be established reliably. The owner can enable summaries per assistant connection. Enabling summaries does not increase the connection's privacy tier.

## Storage and recovery

Mail stores account sync state, processing jobs, message references, excerpts, summaries and sensitivity annotations in its own SQLite database. Persist discovered jobs before advancing a provider's sync position. Publish processed text, annotations and completion state together so an interrupted job cannot expose partially classified content. Jobs can retry after a restart without producing duplicate records.

Processing failures are recorded against the affected message or attachment. Unreadable content is not equivalent to a successful read with no relevant content. When a failed or unprocessed source affects completeness, do not present the result as complete. Routine searches do not require manual review.

Provider credentials and sync state are scoped to each account. Restarting Mail does not require a new sign-in while those credentials remain valid. If a provider rejects a grant, the owner reconnects that account in the dashboard. Other connected accounts continue to sync.

Deleting a provider message does not delete a memory independently retained in Chat Records. Its source is marked unavailable. The owner can remove retained memories through the dashboard or an explicit assistant request.

## Search and retrieval

Gateway authenticates the assistant and supplies the current account scope and tier ceiling. Mail applies its taxonomy and returns a permitted view. Gateway rechecks the applicable access before external disclosure.

| Operation | Behaviour |
| --- | --- |
| Search | Accepts a query and optional account, sender and date filters. If no account is specified, searches the inboxes available to the caller. Returns permitted previews and references. |
| Open result | Rechecks the current access scope and returns permitted excerpts, plus summary statements if summaries are enabled. |

Search combines keyword matching and local semantic similarity. Build embeddings from the text permitted at the applicable tier. Restricted content must not affect result membership, ranking, counts or previews. If summary access is disabled, summary text is excluded from matching. A search uses published records; it does not fetch messages from providers or run Qwen.

## Open decisions

- Default range for the initial import and retention of Mail excerpts after provider deletion.
- Exact API field names, database schema and parsing and embedding libraries.

## References

- [Gmail message resource](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages)
- [Microsoft Graph MIME access](https://learn.microsoft.com/en-us/graph/outlook-get-mime-message)
- [Presidio supported entities](https://microsoft.github.io/presidio/supported_entities/)
- [SQLite full-text search](https://www.sqlite.org/fts5.html)
