# Gateway Activity and approval

Activity records requests that reach the Gateway disclosure boundary. The connection ID identifies the caller. A display name, icon, request ID or model name grants no access. Gateway sees individual tool calls. It ignores unverified client metadata, including claims about an original prompt or conversation. It does not save the lookup text, filters, HTTP headers, raw MIME, hidden spans or external chat.

## Owner API

Use the [same private Gateway session and mutation header as Mail](mail/api.md#owner). The MCP listener has no owner routes. Responses use JSON and UTC timestamps ending in `Z`.

| Request | Result |
| --- | --- |
| `GET /admin/activity` | `{activity: [...], total}`, newest requests first. Filter with `integration_id`, `service` or `pending=true` for requests awaiting an owner decision. `limit` defaults to 50 and accepts 1–100. `offset` defaults to 0. |
| `GET /admin/activity/{id}` | One event including its effective settings and any retained response or proposal. |
| `POST /admin/activity/{id}/approve` | Approve this exact proposal for one retry. No body. Returns the updated event. |
| `POST /admin/activity/{id}/deny` | Close this proposal and erase the review material. No body. Returns the updated event. |

Each list entry includes `id`, `integration_id`, `service`, `tool`, `created_at`, `updated_at`, `status` and nullable `expires_at` for the material. The list never includes excerpts. Detail adds `settings` with the effective `account_ids`, `tier`, `summaries`, `approval` and `retention_days`, plus `content` or null and a `cleanup_pending` flag. Treat every response string as untrusted plain text. A missing event returns 404. A repeated decision or closed review returns 409 `review_closed`.

| Status | Meaning |
| --- | --- |
| `awaiting_approval` | Only the owner can inspect the proposed response. |
| `approved` | Approved, awaiting retry by the same connection. No response content has gone to that client yet. |
| `shared` | Gateway handed the checked response to its HTTP server. This cannot establish what an external model received or used. |
| `denied` | The owner declined the proposal. |
| `expired` | The five-minute approval window elapsed before use. |
| `blocked` | The request could not pass the checks, or a proposal became invalid. |
| `disconnected` | The transport closed or completion could not be confirmed. A retry of this approval cannot send content. |
| `content_removed` | An explicit local cleanup purged the shared response. |

**What was shared** is the exact Mail object in `result.structuredContent`, also serialized into `result.content[0].text`. It includes permitted metadata and opaque Mail references. An expired or disabled history entry remains `shared` with null content. Gateway never reruns retrieval to reconstruct a historical response.

## Client behaviour

Ordinary reads proceed automatically under current grants. Turning on `approval` for a connection adds a one-time decision to each eligible read. Gateway returns a JSON object with `status` set to `awaiting_approval` and an opaque `approval_ref`. There is no Mail result in this reply. Keep the reference in client memory. A compatible client waits for the owner's decision and explicitly invokes **the same tool** with **only** `approval_ref` in its arguments, using the original authenticated connection. Never put a reference or bearer in a URL.

The five-minute window starts when Gateway prepares the review. Approval does not extend it. The retry must pass all checks, including current credentials, permissions, policy generation, cutoff, cleanup fence, source publication, taxonomy and expiry. A successful reservation consumes the reference atomically. A missing, premature, expired, denied, stale, mismatched or reused approval produces a tool error without Mail content. Sending the original query again starts an independent lookup. No hosted chat automatically resumes. A client that cannot issue the explicit retry cannot complete this mode.

Gateway checks for disconnects during the final validation and records completion only after handing off the body. A disconnect cannot recall bytes already handed off. A process interruption during a write leaves delivery uncertain. On restart Gateway closes those attempts and discards their material.

## Storage and cleanup

The local Gateway database contains dedicated Activity tables. They are inaccessible to Mail retrieval and absent from application logs and settings search. Keep the database, volume and backups private. Gateway checks expiration on owner reads and retry, at startup and every 30 seconds while running.

- The provisional default retains shared responses for 30 days. Each connection can choose 0–365 days. Zero keeps metadata only after disclosure. Decreasing the duration also shortens prior retained responses, including immediate removal at zero. Increasing it applies only to future reads.
- An approval still needs a short-lived proposal when shared-response retention is zero. Denial, expiry, invalidation and successful use clear the review material. Shared content follows the current retention setting.
- The provisional limit for event metadata is 365 days from the last event update. The row contains only the fields described above once content expires. Expiry and cleanup also erase the mapping to source messages.

Before dispatching an explicit local cleanup, Gateway fences the inbox and invalidates reviews that relied on its previous permissions and cleanup generation. A shared response containing any selected record is temporarily hidden from owner detail (`cleanup_pending: true`, `content: null`).

- If Mail definitively rejects the entire selection, the original shared response becomes visible again within its retention window. Cancelled approvals stay closed.
- On confirmed deletion, Gateway erases the whole linked response across all connections, even when the response also contained other messages.
- A timeout, cancellation, ambiguous reply or restart with outstanding cleanup may mean that Mail already committed. Gateway erases the same linked snapshots and keeps the inbox fenced. Reconcile the original selection using the [Mail cleanup endpoint](mail/api.md#owner). A subsequent rejection cannot restore text erased during uncertainty.

Provider-side deletion alone leaves published Mail records and past disclosures intact. Nothing here deletes an external copy or recalls a prior disclosure.

## Private Mail contract

Only Gateway calls these routes with the internal service credential. The existing `/internal/search` and `/internal/open` replies include a private `_proof` object. It contains the taxonomy version in `taxonomy` and one entry in `sources` per returned row, in order. Each entry contains `account_id`, `message_id`, `revision_id`, `source_state` and `version_digest`, the SHA-256 digest of the currently observed source version. Gateway strips this object before preparing the response and requires all source links to match the returned accounts.

After sending HTTP headers and before releasing any content, Gateway posts the proof to `/internal/validate`. Mail checks that each immutable publication still belongs to the same eligible inbox and message, the source state and observed version match, and the taxonomy is current. This closes a stale review even if Mail has detected a new version and has yet to publish it. Only `{"current":true}` allows Gateway to proceed to its final local checks. Validation does not repeat a search, fetch a provider message or generate fresh references.

Run `python -m pytest -q tests/integration/test_disclosure.py` from the project root with both services' test dependencies installed. These tests use synthetic inboxes and two in-process HTTP applications.
