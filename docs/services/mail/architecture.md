# Mail service

Mail ingests messages from Gmail and Outlook and prepares searchable excerpts and summaries. It retains processed records on the Raspberry Pi. Raw MIME is used during processing and is not retained or exposed through the Mail API.

See the [Mail setup guide](../../../services/mail/README.md) for prerequisites and [owner and assistant contracts](api.md) for the HTTP and MCP interfaces. See the [logical schema](schema.md) for storage details and the [benchmark index](benchmarks/README.md) for evaluation reports. Automated checks use synthetic provider responses.

## Connecting inboxes

A fresh installation has no connected inboxes. The owner connects Gmail or Outlook through the private dashboard. The dashboard calls Gateway's owner-only HTTP API; Mail handles provider access and protected credential storage. The owner signs in on the provider's consent page. Connecting an inbox does not grant an assistant access to it.

Mail supports multiple inboxes per provider. Each has its own verified provider identity, credentials, sync state and schedule. Reconnecting must renew the same account without resetting its sync position. A Microsoft registration configured for a single tenant is restricted to that tenant; the restriction does not apply to other registrations or to Mail's account model.

OAuth stores a verified identity and credential reference. A pending inbox waits for the owner to choose an import range and press **start sync**. Leaving setup, restarting, reconnecting or requesting a manual check cannot bypass this gate. Until confirmation, Mail will neither list mail nor consult a cursor, fetch a message, process work, publish a result or permit an assistant read from that inbox.

The owner chooses one range per inbox. Mail measures receipt times against the server clock during confirmation. **New mail only** excludes everything received at or before that instant. **Last 30 days** includes the preceding 30 × 24 hours. **Custom date** starts at midnight UTC on the chosen date. Mail saves the activation time, range and first poll request in a single transaction. Retrying the same selection preserves the original time and interval. A different choice is rejected. Each new inbox repeats just this account setup.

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

After the first immediate check, Mail checks activated inboxes on a configurable 5–10 minute interval. The owner can trigger a check through **sync now** in the dashboard. A manual check resets the polling interval from the time of the trigger. If the interval is ten minutes and the owner triggers a check after seven minutes, the next scheduled check is ten minutes after that trigger.

Mail does not run concurrent syncs for the same account. New arrivals take priority over the initial import; historical messages are queued in reverse chronological order. The worker completes its current job before taking a higher-priority job. Queue entries contain only provider message references. See [provider discovery](../../../services/mail/PROVIDERS.md#discovery-and-retention) for how Gmail handles unordered pages and Graph tracks a larger historical range. The last successful check is recorded only when the final poll page commits. Messages still waiting for fetch or processing count as pending. The searchable count covers published, compatible revisions.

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
- Presidio detects sensitive entities. A separate Qwen pass identifies contextual sensitivity that may span a clause or passage. It can add restrictions but cannot clear a Presidio finding.
- Application code resolves the text identified by Qwen against the source. If the source match is ambiguous, do not assign an offset by guesswork.
- Preserve overlapping annotations. Where they overlap, apply the stricter restriction to the shared characters and evaluate the remaining characters independently. Render denied ranges with placeholders. Withhold passages whose sensitivity or location cannot be resolved reliably.

Mail owns a YAML mapping from its categories to the shared privacy tiers. Store category labels with the annotations rather than storing only the resolved tier. Changing a mapping can change disclosure without rerunning message parsing. The never-disclose category cannot be overridden by a routine tier change. Tiers 1–3 are cumulative ceilings, not grants to an inbox. Context can raise a restriction. Unknown categories or invalid policy configuration must not widen access.

| Level | Accepted Mail defaults |
| --- | --- |
| 0 | Hide all flagged content; this is a request setting, not a sensitive-data category. |
| 1 | Routine details such as deadlines, ordinary meeting times, course codes and public venue names, where context is also low sensitivity. |
| 2 | Names, direct email addresses, phone numbers, private meeting details, application status and student or employee IDs. |
| 3 | Health and medical appointments, financial balances or invoices, home addresses, full dates of birth, government IDs, and legal or disciplinary matters. |
| Never disclose | Passwords, verification/recovery codes, API keys, tokens, full payment card or bank account numbers, and links that grant access by themselves. |

### Summary generation

Generate one summary locally during ingestion using the complete cleaned message. Store the summary as generated text, separate from the original passages. Run sensitivity checks on the generated text and link its statements to their source passages.

A summary statement is subject to its own restrictions and to the strictest restriction on the source content it uses. Exclude it from external results when the source match cannot be established reliably. The owner can enable summaries per assistant connection. Enabling summaries does not increase the connection's privacy tier.

## Storage and recovery

Mail stores account sync state, processing jobs, message references, excerpts, summaries and sensitivity annotations in its own SQLite database. Persist discovered jobs before advancing a provider's sync position. Publish processed text, annotations and completion state together so an interrupted job cannot expose partially classified content. Jobs can retry after a restart without producing duplicate records.

Processing failures are recorded against the affected message or attachment. Unreadable content is not equivalent to a successful read with no relevant content. When a failed or unprocessed source affects completeness, do not present the result as complete. Ordinary reads are automatic. An owner can separately require approval per LLM at Gateway.

Provider credentials and sync state are scoped to each account. Restarting Mail does not require a new sign-in while those credentials remain valid. If a provider rejects a grant, the owner reconnects that account in the dashboard. Other connected accounts continue to sync.

Deleting a provider message marks its source unavailable. Mail retains its published excerpts, summary and existing sensitivity restrictions. This does not delete an independently saved memory in Chat Records.

The owner can explicitly remove Mail’s retained material through the private dashboard. Gateway exposes this as an owner-only action. Remove the selected content and its dependent search entries, and prevent pending work or later sync from restoring it. Gateway also removes linked review and response text from its owner history. Mail cleanup leaves the original provider email and separately saved memories unchanged. It cannot recall content already disclosed to an external client.

## Search and retrieval

Gateway authenticates the assistant and supplies the current account scope and tier ceiling. Mail applies its taxonomy and returns a permitted view. Gateway rechecks the applicable access before external disclosure.

Mail also supplies private source references to Gateway. The final check compares the published revision, a digest of the latest discovered provider version, source state and active taxonomy. A newly queued provider update invalidates an earlier proposal even before the replacement finishes processing. A fresh request may still use the last good publication with partial coverage. The source references are excluded from the MCP reply and the owner's response snapshot.

| Operation | Behaviour |
| --- | --- |
| Search | Accepts a query and optional account, sender and date filters. If no account is specified, searches the inboxes available to the caller. Returns permitted previews and references. |
| Open result | Rechecks the current access scope and returns permitted excerpts, plus summary statements if summaries are enabled. |

Search combines keyword matching and local semantic similarity. Build embeddings from the text permitted at the applicable tier. Restricted content must not affect result membership, ranking, counts or previews. If summary access is disabled, summary text is excluded from matching. Unauthorised inboxes and disabled summaries must not affect results indirectly through candidate selection or shared ranking statistics. Search uses published records; it does not fetch messages from providers or run Qwen.

Invalidate derived views when the taxonomy changes. Use only the current permitted view; if semantic coverage is rebuilding, report limited coverage or use current permitted keyword results. Report stale, partial or unavailable coverage where relevant rather than returning a misleading empty result.

The keyword index and precomputed embeddings are required search data, not a query-result cache. Do not add a result cache or Redis up front. Measure search latency on the Pi and profile any bottleneck before considering a cache.

## References

- [Gmail message resource](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages)
- [Microsoft Graph MIME access](https://learn.microsoft.com/en-us/graph/outlook-get-mime-message)
- [Presidio supported entities](https://microsoft.github.io/presidio/supported_entities/)
- [SQLite full-text search](https://www.sqlite.org/fts5.html)
