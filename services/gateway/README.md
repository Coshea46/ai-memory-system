# Gateway and the private owner dashboard

Gateway serves the [dashboard](../../apps/dashboard/) and [owner API](../../docs/services/mail/api.md) on one private HTTPS origin. The [MCP client endpoint](#connect-an-mcp-client) has a different listener and origin. Mail owns the provider registrations, grants, processing queue and saved messages. Only Gateway can call its internal API. The current service registry contains Mail.

## First run on a new machine

Use a 64-bit Linux host with Docker Engine, Compose v2 and Python 3.12. Work from the repository root. The [synthetic checks](#synthetic-verification) need no tailnet, inboxes, personal credentials or model files. The following setup is for the owner deploying on their own hardware.

1. Run `python3 services/mail/scripts/initialize.py`. The script creates private ignored files under `secrets/` without overwriting anything. A fresh configuration has empty registrations and integrations. Give only the owner and the container UID 1000 access to these files. Use mode 0700 on the directory and 0600 on the files, or a narrowly scoped ACL. Keep the Docker daemon and host private.
2. Follow the [Mail runtime and model instructions](../mail/MODELS.md#first-run-without-accounts) to install and verify the pinned assets. Models live in `data/models/` or the directory specified by `MAIL_MODELS_DIR`. The UI works before the assets are installed. Check worker readiness before importing. Start with `MAIL_CPU_THREADS=1`, `MAIL_OMP_THREADS=1` and `MAIL_BLAS_THREADS=1` on a small host. Tune against synthetic mail. `MAIL_INTERVAL` accepts 300–600 seconds. See [limits and recovery](../mail/README.md).
3. Use your own tailnet with MagicDNS and HTTPS enabled. Restrict access in the tailnet policy to the owner's devices on port 443 and the intended clients on 8443. Use an untagged, signed-in owner device. Do not share the node, enable Funnel, publish host ports or attach another application to Gateway's network namespace. [Serve supplies identity headers](https://tailscale.com/docs/features/tailscale-serve#identity-headers) on private traffic and removes incoming copies. The proxy and its private loopback path are the trust boundary. The example uses an isolated userspace Tailscale sidecar, with its state persisted in the private `tailnet` volume.
4. Create an ignored `.env` with restrictive permissions. Set `GATEWAY_OWNER_LOGIN` to the owner's exact ASCII Tailscale login. For the initial boot, use the reserved origins below until you have the node's real MagicDNS name. This deliberately prevents access on a different host.

```dotenv
GATEWAY_OWNER_LOGIN=owner@example.invalid
GATEWAY_ORIGIN=https://setup.invalid
GATEWAY_MCP_ORIGIN=https://setup.invalid:8443
```

5. Start both services and the sidecar. Sign the new node into your own tailnet interactively. Use a private terminal and keep the sign-in link out of shared logs.

```sh
export COMPOSE_FILE=compose.yaml:compose.serve.yaml
docker compose config -q
docker compose up -d --build --wait
docker compose exec tailscale tailscale up --hostname=memory-system
docker compose exec tailscale tailscale status --json | python3 -c 'import sys,json; print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))'
```

6. Replace `setup.invalid` in both origins with the reported fully qualified name. Omit any trailing slash. Keep port 8443 on the MCP origin only. Recreate Gateway and its dependent sidecar, retaining all named volumes. Keep the same Compose file selection for subsequent operations. Route each HTTPS origin to its own loopback port using [Serve's HTTPS proxy](https://tailscale.com/docs/reference/tailscale-cli/serve#use-https-and-http-servers).

```sh
docker compose up -d --force-recreate --wait gateway tailscale
docker compose exec tailscale tailscale serve --bg --https=443 http://127.0.0.1:8000
docker compose exec tailscale tailscale serve --bg --https=8443 http://127.0.0.1:8001
docker compose exec tailscale tailscale serve status
```

7. Check that both entries are private to the tailnet and that 8443 cannot serve the dashboard. Open `GATEWAY_ORIGIN` as the owner. The dashboard should start at Overview. Unauthorised identities must be refused. If access fails, verify the exact login, host, tailnet policy, namespace and proxy routing. Keep header, query, body and callback logs disabled. Separate browser passwords are unsupported.
8. Configure only approved [Mail registrations](../mail/PROVIDERS.md). Each provider redirect and the shared `redirect_uri` must be exactly `GATEWAY_ORIGIN` followed by `/admin/mail/callback`. Keep secrets in the ignored registration file. Run `docker compose up -d --force-recreate --wait mail` when replacing its secret file. Connect each inbox independently under **Services → Mail**. Returning from sign-in leaves it pending until **start sync**. No client gains permission from setup.

### How the listeners stay separate

`python -m gateway.server` binds 127.0.0.1 on ports 8000 and 8001 inside Gateway's network namespace. Neither the base Compose file nor the Serve overlay publishes any port. Run exactly one Gateway process. The [Serve TCP proxy](https://github.com/tailscale/tailscale/blob/main/ipn/ipnlocal/serve.go) passes the original Host to the listener. The two sockets share one event loop so the last policy recheck and response handoff are ordered with owner edits. Forwarded headers cannot choose a listener or override the peer. Each HTTP request must arrive from loopback on the expected socket, with the configured Host and, when supplied, matching Origin.

- Port 8000 requires exactly one matching `Tailscale-User-Login` on the dashboard, assets and admin API. The only exception is the content-free health check. Bearer authentication is refused. Opening the dashboard creates a Secure, HTTP-only, SameSite=Lax browser session bound to a separate opaque Mail session ID. The cookie expires after one hour. Reload to establish a new session. A restart cancels in-progress consent attempts. A verified pending inbox survives.
- Port 8001 accepts only `/mcp`. A Tailscale identity header or browser cookie grants nothing here. Authentication uses a connection-specific bearer. The dashboard never calls this listener.
- The legacy password exchange exists only when synthetic Python fixtures explicitly inject a `Config` with `mode="test"`. Environment configuration cannot select this mode. Missing deployment values fail startup. Keep other local processes, network peers and shared proxies away from the trusted loopback listeners.

### Persistent configuration

| Setting | Purpose |
| --- | --- |
| `GATEWAY_DB` | Defaults to `/data/gateway.sqlite3` on `gateway-data`. Contains connection names, icons, token digests, grants, cleanup fences and separate private [Activity tables](../../docs/services/disclosure.md). |
| `GATEWAY_AUTH_FILE` | Defaults to `/run/secrets/gateway_auth`, mounted from `secrets/gateway_auth.json`. Existing permanent IDs in `integrations` keep their grants. A legacy owner bearer cannot authenticate in deployment. |
| `MAIL_SECRET_FILE` | Defaults to `/run/secrets/mail_secret`. Only Gateway and Mail share this random credential. |
| `MAIL_URL` | Private service origin, default `http://mail:8000`. Never use it in a browser. |
| `GATEWAY_ASSETS` | Built into the Gateway image at `/app/dashboard`. Browser modules are served directly, without a Node runtime. |

Back up the volumes and ignored files together, privately and under encryption. See the [Mail recovery procedure](../mail/README.md#recovery). Treat the tailnet volume like a device credential. Restoring stale state can reinstate forgotten data, old tokens and broader grants. Review revocations and suppression records before allowing reads. Never use `down -v` to upgrade. Stop the old services before replacing them together. Migration retains existing configured inboxes. Earlier unconfirmed inboxes stay pending, with pre-confirmation grants cleared on activation. Old mixed versions of Mail and Gateway are unsupported.

## Connect an MCP client

In **AI Access**, choose **add LLM**, name the connection and save its one-time credential in the client's protected secret store. Use the displayed private URL ending in `/mcp`, Streamable HTTP and the HTTP Authorization header with the Bearer scheme. Never put credentials into URLs, command arguments, prompts, repository configuration or logs. The optional client setup notes appear under **Setup Help**. A client needs a route to the tailnet and support for this transport and authentication. Hosting admin publicly is never a workaround.

The initial connection has no inbox grants unless the owner deliberately copies settings. Initialize and list tools to verify access without retrieving messages. **check connection** looks for an authenticated accepted MCP request. It cannot verify the identity of the model behind the client. Rotate a managed credential from the connection menu. Rotation invalidates the old credential and pending approvals. Revocation permanently disables the identity and clears grants. Existing file-configured clients rotate by replacing their unique secret under the same ID and recreating Gateway and the sidecar. Never repurpose an ID for a different caller.

Supported protocol versions are 2025-11-25, 2025-06-18 and 2025-03-26. Use JSON replies over [Streamable HTTP](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports), `Content-Type: application/json`, `Accept: application/json, text/event-stream` and the negotiated `MCP-Protocol-Version` after initialization. Notifications return HTTP 202. GET returns 405. The only tools are [mail_search and mail_open](../../docs/services/mail/api.md#assistants). Automatic checked reads are the default. Optional [approval](../../docs/services/disclosure.md) needs a same-client retry within five minutes. Clients unable to retry cannot use approval mode.

## Synthetic verification

Run from a clean clone with Python 3.12 and Node 22 or newer. No provider configuration or personal credentials are required.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install './services/mail[test]' './services/gateway[test]' -r tests/integration/requirements.txt
.venv/bin/python -m playwright install chromium
npm --prefix apps/dashboard test
.venv/bin/python -m pytest -q
.venv/bin/python -m pytest -q tests/integration/test_mcp_sdk.py
.venv/bin/python -m pytest -q tests/integration/test_dashboard.py
docker compose config -q
tests/integration/compose_smoke.sh
```

The optional requirements enable the independent MCP Python client and Playwright tests. Chromium needs the usual Linux browser libraries. The browser test intercepts every request, simulates Serve and Google consent, and runs Gateway, Mail, the scheduler, worker, policy checks and cleanup against disposable databases. It uses fake inference and tests both desktop and narrow screens. Set `DASHBOARD_SCREENSHOTS` to a private temporary directory to capture synthetic pages. The SDK test drives the real Streamable HTTP transport through in-process HTTPX without the dashboard. The separate Compose test starts real containers, simulates trusted requests from inside the private namespace and recreates them. It validates both Compose definitions without starting Tailscale or authenticating to a tailnet.
