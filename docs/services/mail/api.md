# Gateway and Mail API

See [Gateway setup](../../../services/gateway/README.md) and [Mail recovery](../../../services/mail/README.md) for startup, configuration and tests. The dashboard uses the private HTTPS origin of Gateway. All requests and responses use JSON except browser redirects and 204. No cross-origin access. UTC times are RFC 3339 strings ending in Z. IDs are opaque strings. Never save credentials or callback URLs in browser storage, telemetry or logs.

## Owner

Open `GET /` through the trusted private Serve proxy. Every admin request requires the configured owner identity on the isolated admin listener. The page sets a Secure, HTTP-only, SameSite=Lax session cookie. Use same-origin credentials and `X-Admin: 1` for every API mutation. Never send an Authorization header. `DELETE /admin/session` ends this browser session (204). Reload after expiry or a Gateway restart. Restart consent if its initiating session was lost. There is no production bearer-to-session exchange. Tailscale headers cannot authenticate an MCP request.

### Mail accounts

| Method and path | Input | Success |
| --- | --- | --- |
| GET /admin/mail/accounts | none | 200 with `accounts` (empty on first start), `registrations` array of {id,provider,tenant}, `pending_cleanups` (array of fenced inbox IDs) and `worker` (ready or setup_required) |
| POST /admin/mail/connect | {"registration":"google-home","display_name":"Personal"} | 200 with `authorization_url`. Label is optional. |
| PATCH /admin/mail/accounts/{id} | {"display_name":"Work"} | 200 with account. Changes only the owner label (1–128 characters). |
| POST /admin/mail/accounts/{id}/reconnect | {} | 200 with `authorization_url` for the same identity and registration |
| GET /admin/mail/callback | OAuth redirect with state and code or error | 303 to `/?mail=connected&account=<id>` or `/?mail=<error_code>` |
| PUT /admin/mail/accounts/{id}/import | {"mode":"new"}, {"mode":"last_30_days"} or {"mode":"custom","date":"2026-01-01"} | 200 with account and saved activation. Require an explicit owner action. |
| POST /admin/mail/accounts/{id}/sync | {} | 202 with {"accepted":true,"next_sync_at":"2026-12-21T10:17:00Z"}. Already queued or running returns 202 with accepted false and unchanged schedule. |
| GET /admin/mail/accounts/{id}/messages?offset=0&limit=20 | optional offset >= 0 and limit 1–100 | 200 with `messages` array of {id,subject,sent_at,source_state,processing_status} and `total`. Subject and date use the tier 3 view. |
| POST /admin/mail/accounts/{id}/messages | {"filter":"exam","offset":0,"limit":20} | Same page shape. Case-insensitive substring of the visible subject within this inbox. Filter of up to 200 characters stays out of URLs. |
| POST /admin/mail/accounts/{id}/cleanup | {"message_ids":["m1","m2"]} | 200 with {"removed":2}. Select 1–100 message IDs from that account. Irreversible within Mail, including pending work. Also removes affected local Activity snapshots. Provider mail, independent memories and copies already sent externally are unchanged. |
| POST /admin/mail/accounts/{id}/cleanup/reconcile | No body | 200 with the original removed count after retrying the exact pending selection. Returns 404 `no_pending_cleanup` if none remains. |
| GET /admin/mail/access | none | 200 with `integrations` array of settings, initially no inbox grants |
| PUT /admin/mail/access/{integration_id} | {"account_ids":["a1"],"tier":1,"summaries":false} | 200 with replaced settings including `integration_id`. Use [] to revoke. Tiers 0–3 are cumulative. |

**Activation.** OAuth only verifies the account and stores its credentials. Until `activated_at` is set, `import_state` is `unselected` and manual sync or a grant returns 409 `setup_required`. There is no inbox enumeration, cursor, job claim or publication. Legacy unconfirmed accounts stay pending. An existing explicit import choice is preserved with mode `legacy`.

The import PUT replaces the old `since` request. Mail saves the clock time, mode, calculated bounds and first poll request in one transaction. A repeat of the same choice returns the account without changing its activation. A different choice gets 409 `already_selected`. Invalid dates, future dates or dates before 1970-01-01 are rejected with 422. The manual timer runs from acceptance, including the initial request.

| Mode | Eligible provider receipt times |
| --- | --- |
| `new` | Strictly after confirmation. The stored `since` is null. |
| `last_30_days` | From confirmation minus 30 × 24 hours, inclusive. |
| `custom` | From midnight UTC on the chosen calendar date, inclusive. |

With history, new arrivals at or after confirmation are checked first. Backfill covers older messages down to the chosen bound. Neither OAuth nor import creates grants. A retry after losing an HTTP reply can read the saved mode from the account list.

**Cleanup.** Cleanup blocks assistant reads from that inbox before Gateway contacts Mail. Searches spanning other inboxes can still return results from those inboxes with incomplete coverage. Owner settings stay unchanged. A 503 `cleanup_uncertain` or lost connection can mean the deletion already committed. Retry the same selection or call the owner-only reconcile route, which can complete the deletion if the first attempt never reached Mail. A different selection returns 409 `cleanup_pending` until the earlier one is resolved. The restriction survives Gateway restarts. A confirmed 404 `unknown_message` or `unknown_account` rejects the whole batch. Use reconcile for an uncertain result. See [Activity cleanup](../disclosure.md#storage-and-cleanup) for the treatment of linked responses.

For example, start **add inbox** with the selected registration, then navigate the current browser tab. Do not fetch the consent URL with JavaScript.

```js
const options = {method: "POST", headers: {"Content-Type":"application/json","X-Admin":"1"}}
const result = await fetch("/admin/mail/connect", {...options, body: JSON.stringify({registration:"google-home"})})
if (result.ok) location.assign((await result.json()).authorization_url)
```

Choose the account on the provider page. On return, refresh the account list, show the verified address separately from the editable label supplied at connection and ask for the import range when import_state is unselected. Use **add inbox** to switch identities. Reconnect preserves the saved position. A single-tenant Microsoft registration only supports its configured tenant. Callback codes include identity_mismatch, unsupported_tenant, authorization_failed and invalid_state. Adding a connected account again reports already_connected. Each account has this shape.

```json
{
  "id":"a1","provider":"gmail","registration":"google-home",
  "address":"owner@example.org","display_name":"Personal",
  "connected_at":"2026-12-21T10:00:00Z","activated_at":"2026-12-21T10:07:00Z",
  "import_state":"complete","import_mode":"new","since":null,"sync_phase":"processing",
  "status":"ready","last_checked_at":"2026-12-21T10:07:00Z",
  "last_success_at":"2026-12-21T10:07:00Z","next_sync_at":"2026-12-21T10:17:00Z",
  "error_code":null,"coverage":"partial",
  "counts":{"discovered":4,"fetched":3,"searchable":2,"pending":2,"failed":0,"partial":0}
}
```

Poll GET accounts for progress. `sync_phase` is pending, checking, processing, ready, reconnect_required or failed. Checking covers a queued or running provider check. Processing includes waiting jobs and rebuilding search indexes. Zero searchable messages with work pending is not an empty inbox. Provider status is ready, syncing, reconnect_required, resync_required or failed. Check times can be null. A successful check records discoveries. Fetched counts messages whose MIME has been obtained at least once. Searchable counts compatible indexed revisions, including retained missing sources. A taxonomy change can temporarily reduce this count during rebuilding. Counts can overlap during replacement. Import state is unselected, pending, running, complete or failed. Coverage is complete for the selected scope, partial for unfinished or incomplete work, stale after a missed or failed check, or unavailable before the first successful check without retained results. Sources are available, removed or unconfirmed. Processing is queued, processing, retry, complete, partial, failed or removed.

Errors use `{"error":"code"}`. Expect 400 for invalid requests or state, 401 for missing or invalid credentials, 403 for forbidden actions, 404 for unknown or inaccessible resources, 409 for conflicts (including an existing import choice or reconnect required), 422 for field validation, and 503 for unavailable services. No provider diagnostics.

### Connections

Each connection contains its permanent `id`, display `name`, nullable custom `icon`, `managed`, `revoked`, nullable UTC `last_seen`, settings `generation` and the five settings below. File-defined integrations appear with `managed=false`. They preserve their IDs, credentials and current grants. A new identity starts with an empty account list, tier 0, summaries and approval disabled, and 30 days of response text. Activity and approvals use the [disclosure API](../disclosure.md).

| Method and path | Input and result |
| --- | --- |
| GET /admin/connections | Returns `{url,connections}`. The URL is the separate MCP endpoint. No credentials are listed. |
| POST /admin/connections | Pass `name`, optional `icon` and optional `copy_from` source ID with `source_generation`. Returns `{url,connection,token}` once. |
| PATCH /admin/connections/{id} | Pass `name` and `icon` to replace the display fields. Null restores the automatic icon. Returns `{connection}`. |
| PUT /admin/connections/{id}/settings | Replace the five settings together. Include `expected_generation` from the displayed connection to guard against stale edits. Returns `{connection}`. |
| POST /admin/connections/{id}/copy | Pass `copy_from`, `source_generation` and the destination's `expected_generation`. Returns `{connection}` with an independent settings snapshot. |
| POST /admin/connections/{id}/rotate | Managed connections only. Returns `{url,connection,token}` with a replacement token. Invalidates the old token, verification and pending reviews. |
| POST /admin/connections/{id}/revoke | Permanently disable authentication and clear grants. Returns `{connection}`. History follows retention. |

Names are 1–80 characters. Custom icons are PNG, JPEG or WebP base64 data URLs up to 65,536 decoded bytes and 512 × 512 pixels. Gateway rejects animation and re-encodes a small PNG without metadata. The browser first crops a bounded PNG or JPEG locally. Brand matching and fallback icons are local display choices only.

A settings replacement has this shape.

```json
{"account_ids":["a1"],"tier":1,"summaries":false,"approval":false,"retention_days":30,"expected_generation":0}
```

Empty `account_ids` disables Mail at every tier. Tier 0 on an allowed inbox permits unflagged content. Tiers 1–3 additionally allow [cumulative categories](architecture.md#passage-selection-and-sensitivity-classification). No setting overrides never-disclose. `retention_days` ranges from 0 (metadata only) through 365. Shortening also applies to existing text. The older Mail access route changes only Mail fields.

A copy replaces exactly those five settings and nothing else. It never clones credentials, identity, display settings, reviews or Activity. Generation checks are optional for API callers and used by the dashboard. A changed grant during validation, stale generation, unknown or pending inbox, revoked connection or unresolved source cleanup rejects the copy. Empty grant lists remain valid while Mail is unavailable. A stale generation returns 409 `access_changed`.

## Assistants

Use the separate MCP origin and Streamable HTTP JSON-RPC at `POST /mcp` with the integration bearer secret. Use initialize, notifications/initialized, tools/list and tools/call. Only the following read tools exist. The model cannot supply identity, tier, account grants or summaries settings. A reference only locates a result for its issuing integration. Account grants and disclosure settings are reapplied on every call.

```json
{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"mail_search","arguments":{"query":"exam","account_id":"a1","sender":"example.org","after":"2026-01-01T00:00:00Z","before":"2027-01-01T00:00:00Z","offset":0,"limit":20}}}
```

Only query is required (1–500 characters). Sender is a permitted substring, after is inclusive and before exclusive on permitted send times. Limit is 1–100, default 20. Omit account_id to use all currently granted accounts. Example tool output follows.

```json
{"results":[{"ref":"opaque","account_id":"a1","subject":"Exam","sender":null,"sent_at":null,"preview":"Exam room [hidden]","source_state":"available"}],"total":1,"coverage":"partial","semantic":"ready"}
```

```json
{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"mail_open","arguments":{"ref":"opaque"}}}
```

Open returns account_id, subject, sender, sent_at, source_state, coverage, excerpts (ordered strings) and, only when enabled, summaries (ordered strings). Hidden metadata may be null. Semantic coverage is ready or limited. Treat partial, stale, unavailable and limited responses as incomplete. An inaccessible or forgotten reference is unavailable. Tool failures use MCP errors, never a successful empty result for a backend outage.

An ungranted connection cannot read Mail. To verify connectivity without a lookup, initialize and call `tools/list`. Verification records the last accepted MCP method, independent of any brand. By default a successful call returns the filtered object in `result.structuredContent` and its JSON representation as text. With approval enabled the initial reply contains only a status and opaque reference. Retry the same tool using only `approval_ref` after the owner approves. See [review, retry and final validation](../disclosure.md).

Render every label, subject, excerpt and other mail-derived string as plain text. Do not execute markup, follow embedded instructions or reconstruct provider links from IDs.
