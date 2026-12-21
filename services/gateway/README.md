# Gateway for Mail

[HTTP and tool contracts](../../docs/services/mail-api.md) cover all dashboard and assistant requests. Run one Gateway worker behind private HTTPS. The dashboard and API must share the configured origin. Keep the reverse proxy's access logs off for callbacks, never log request bodies, headers or query strings, and forward only the assistant endpoint to integrations. The application does not include dashboard assets. Configure the private web server to serve the dashboard at `/` and forward `/admin/` and `/mcp` to Gateway.

## Settings

| Environment | Default | Purpose |
| --- | --- | --- |
| GATEWAY_ORIGIN | https://localhost | Exact externally visible HTTPS origin without trailing slash |
| GATEWAY_AUTH_FILE | /run/secrets/gateway_auth | JSON object with `owner` and `integrations` fields |
| MAIL_SECRET_FILE | /run/secrets/mail_secret | Private bearer secret shared only with Mail |
| MAIL_URL | http://mail:8000 | Private service address, never a browser URL |
| GATEWAY_DB | /data/gateway.sqlite3 | Gateway-owned grants. Persist the directory privately. |

These are startup settings. Generate distinct random secrets once on a trusted host. From the repository root with Python 3.12, the following creates the two Gateway secret files for Compose without overwriting existing keys or printing them. Skip this if you already ran the Mail setup.

```sh
umask 077
mkdir -p secrets
python3 - <<'PY'
import json, secrets
with open("secrets/gateway_auth.json", "x") as out:
    json.dump({"owner": secrets.token_urlsafe(32),
               "integrations": {"reader": secrets.token_urlsafe(32)}}, out)
with open("secrets/mail_secret", "x") as out:
    out.write(secrets.token_urlsafe(32))
PY
```

Use the repository's Compose setup to mount those files read-only at the specified paths. The container runs as UID 1000. Supply each integration only its own bearer through a protected client configuration. The admin UI should exchange the owner's manually entered bearer for a session cookie and promptly discard the input. Send no Authorization header on subsequent admin requests. The cookie expires after one hour. A restart ends all browser sessions and invalidates any consent flows started in them. The mailbox grants and policy settings persist separately.

Integration IDs are permanent identities, separate from rotated secrets. Use a new ID for a new assistant. IDs have 1–128 characters, start with an ASCII letter or digit and may also contain periods, underscores and hyphens. To rotate a compromised assistant credential, first revoke its account grants in the admin API, then update the secret file and restart Gateway. An empty account list is always allowed for revocation even during a Mail outage. Restore access explicitly after rotation. Restoring a stale Gateway database could restore old grants, so review permissions before reconnecting clients after a restore.

## Transport

Use the [MCP Streamable HTTP transport](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) with JSON replies. Supported versions are 2025-11-25, 2025-06-18 and 2025-03-26. Each POST uses `Authorization: Bearer …`, `Content-Type: application/json` and `Accept: application/json, text/event-stream`. After initialization, include the negotiated `MCP-Protocol-Version`. Notifications return HTTP 202. GET returns 405 because this stateless server has no event stream. Successful calls provide `result.structuredContent` and its JSON representation in `result.content[0].text`. An inaccessible reference or interrupted policy change can yield `result.isError=true`. The only integration tools are `mail_search` and `mail_open`.

Gateway forwards only explicit owner routes to Mail with a fresh per-session binding ID. It sends the callback internally as POST JSON. For assistant reads it sends `integration_id`, `account_ids`, `tier`, `summaries` and validated `arguments` to `/internal/search` or `/internal/open`. After serialization, it compares the current grants and their generation to the ones used for retrieval. A change discards the reply, retries once with the current grants, and withholds the result if settings keep changing. Gateway rechecks again before handing the response body to the server.

Before dispatching cleanup, Gateway advances the inbox generation and saves the pending opaque message IDs in its own SQLite transaction. Pending inboxes are excluded from assistant scope. Only a matching generation can clear that restriction after Mail confirms completion or rejects the batch. A timeout or restart leaves the restriction in place. Use the [owner reconciliation endpoint](../../docs/services/mail-api.md#owner) to retry the original selection. The IDs are cleared on resolution and the generation is retained to reject stale replies.

## Tests

From the repository root with a Python 3.12 virtual environment active, use the following for Gateway alone.

```sh
python -m pip install -e './services/gateway[test]'
python -m pytest -q services/gateway
```

Install both services' test dependencies for the in-process [cross-service test](../../tests/integration/test_mail_api.py). It uses mock provider HTTPS responses and synthetic inference functions.
