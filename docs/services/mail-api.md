# Mail API v1

See the [installation and recovery guide](../../services/mail/README.md) for startup, configuration and tests. The dashboard uses the private HTTPS origin of Gateway. All requests and responses use JSON except browser redirects and 204. No cross-origin access. UTC times are RFC 3339 strings ending in Z. IDs are opaque strings. Never save credentials or callback URLs in browser storage, telemetry or logs.

## Owner

Exchange the separately provisioned owner bearer secret once with `POST /admin/session` (no body). A 204 sets a secure, HTTP-only, SameSite=Lax session cookie. Use same-origin credentials and `X-Admin: 1` on all subsequent mutations. `DELETE /admin/session` ends that session (204). Assistant bearer credentials have no admin access.

| Method and path | Input | Success |
| --- | --- | --- |
| GET /admin/mail/accounts | none | 200 with `accounts` (empty on first start), `registrations` array of {id,provider,tenant}, and `worker` (ready or setup_required) |
| POST /admin/mail/connect | {"registration":"google-home","display_name":"Personal"} | 200 with `authorization_url`. Label is optional. |
| PATCH /admin/mail/accounts/{id} | {"display_name":"Work"} | 200 with account. Changes only the owner label (1–128 characters). |
| POST /admin/mail/accounts/{id}/reconnect | {} | 200 with `authorization_url` for the same identity and registration |
| GET /admin/mail/callback | OAuth redirect with state and code or error | 303 to `/?mail=connected` or `/?mail=<error_code>` |
| PUT /admin/mail/accounts/{id}/import | {"since":"2026-01-01T00:00:00Z"} or {"since":null} | 200 with account. One-time choice. Inclusive receipt time until connection, null for new mail only. |
| POST /admin/mail/accounts/{id}/sync | {} | 202 with {"accepted":true,"next_sync_at":"2026-12-21T10:17:00Z"}. Already queued or running returns 202 with accepted false and unchanged schedule. |
| GET /admin/mail/accounts/{id}/messages?offset=0&limit=20 | optional offset >= 0 and limit 1–100 | 200 with `messages` array of {id,subject,sent_at,source_state,processing_status} and `total`. Subject and date use the tier 3 view. |
| POST /admin/mail/accounts/{id}/cleanup | {"message_ids":["m1","m2"]} | 200 with {"removed":2}. Select 1–100 message IDs from that account. Irreversible within Mail, including pending work. No effect on provider mail, saved memories or previous disclosures. |
| POST /admin/mail/accounts/{id}/cleanup/reconcile | No body | 200 with the original removed count after retrying the exact pending selection. Returns 404 `no_pending_cleanup` if none remains. |
| GET /admin/mail/access | none | 200 with `integrations` array of settings, initially no inbox grants |
| PUT /admin/mail/access/{integration_id} | {"account_ids":["a1"],"tier":1,"summaries":false} | 200 with replaced settings including `integration_id`. Use [] to revoke. Tiers 0–3 are cumulative. |

Cleanup blocks assistant reads from that inbox before Gateway contacts Mail. Searches spanning other inboxes can still return results from those inboxes with incomplete coverage. Owner settings stay unchanged. A 503 `cleanup_uncertain` or lost connection can mean the deletion already committed. Retry the same selection or call the owner-only reconcile route, which can complete the deletion if the first attempt never reached Mail. A different selection returns 409 `cleanup_pending` until the earlier one is resolved. The restriction survives Gateway restarts. A confirmed 404 `unknown_message` or `unknown_account` rejects the whole batch.

For example, start **Add account** with the selected registration, then navigate the current browser tab. Do not fetch the consent URL with JavaScript.

```js
const options = {method: "POST", headers: {"Content-Type":"application/json","X-Admin":"1"}}
const result = await fetch("/admin/mail/connect", {...options, body: JSON.stringify({registration:"google-home"})})
if (result.ok) location.assign((await result.json()).authorization_url)
```

Choose the account on the provider page. On return, refresh the account list, show the verified address separately from the editable label supplied at connection and ask for the import range when import_state is unselected. Use Add account to switch identities. Reconnect preserves the saved position. A single-tenant Microsoft registration only supports its configured tenant. Callback codes include identity_mismatch, unsupported_tenant, authorization_failed and invalid_state. Adding a connected account again reports already_connected. Each account has this shape.

```json
{
  "id":"a1","provider":"gmail","registration":"google-home",
  "address":"owner@example.org","display_name":"Personal",
  "connected_at":"2026-12-21T10:00:00Z","import_state":"unselected","since":null,
  "status":"ready","last_checked_at":"2026-12-21T10:07:00Z",
  "last_success_at":"2026-12-21T10:07:00Z","next_sync_at":"2026-12-21T10:17:00Z",
  "error_code":null,"coverage":"partial",
  "counts":{"discovered":4,"fetched":3,"searchable":2,"pending":2,"failed":0,"partial":0}
}
```

Poll GET accounts for progress. Provider status is ready, syncing, reconnect_required, resync_required or failed. Check times can be null. A successful check records discoveries. Fetched counts messages whose MIME has been obtained at least once. Searchable counts compatible indexed revisions, including retained missing sources. A taxonomy change can temporarily reduce this count during rebuilding. Counts can overlap during replacement. Import state is unselected, pending, running, complete or failed. Coverage is complete for the selected scope, partial for unfinished or incomplete work, stale after a missed or failed check, or unavailable before the first successful check without retained results. Sources are available, removed or unconfirmed. Processing is queued, processing, retry, complete, partial, failed or removed.

Errors use `{"error":"code"}`. Expect 400 for invalid requests or state, 401 for missing or invalid credentials, 403 for forbidden actions, 404 for unknown or inaccessible resources, 409 for conflicts (including an existing import choice or reconnect required), 422 for field validation, and 503 for unavailable services. No provider diagnostics.

## Assistants

Use Streamable HTTP JSON-RPC at `POST /mcp` with the integration bearer secret. Use initialize, notifications/initialized, tools/list and tools/call. Only the following read tools exist. The model cannot supply identity, tier, account grants or summaries settings. A reference only locates a result for its issuing integration. Account grants and disclosure settings are reapplied on every call.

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

## Client sequence

Use an in-memory owner credential only to establish the browser session. Do not include it again on cookie-authenticated calls. The following illustrates a new-mail-only setup with an explicit, independent grant. The dashboard should submit the last request only when the owner saves that setting.

```js
async function signIn(ownerCredential) {
  const response = await fetch("/admin/session", {
    method: "POST", headers: {Authorization: "Bearer " + ownerCredential}
  })
  if (!response.ok) throw new Error("Owner login failed")
}

async function mailRequest(method, path, value) {
  const response = await fetch("/admin/mail" + path, {
    method,
    headers: method === "GET" ? {} : {"Content-Type":"application/json","X-Admin":"1"},
    body: value === undefined ? undefined : JSON.stringify(value)
  })
  const result = await response.json()
  if (!response.ok) throw new Error(result.error)
  return result
}

const listAccounts = () => mailRequest("GET", "/accounts")
const chooseNewOnly = id => mailRequest("PUT", "/accounts/" + id + "/import", {since:null})
const syncNow = id => mailRequest("POST", "/accounts/" + id + "/sync", {})
const grantReader = id => mailRequest("PUT", "/access/reader", {
  account_ids:[id], tier:1, summaries:false
})
```

After an expired session, sign in again. Restart a pending consent flow if its initiating session was lost. Render every label, subject, excerpt and other mail-derived string as plain text. Do not execute markup, follow embedded instructions or reconstruct provider links from IDs.
