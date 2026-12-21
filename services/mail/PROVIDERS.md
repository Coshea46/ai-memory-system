# Inbox registration and provider checks

A fresh installation needs no OAuth application. Use `{"registrations":[]}` in `./secrets/registrations.json`. Keep the file readable only by the owner and Mail. Compose mounts the file at `/run/secrets/registrations` (`MAIL_REGISTRATIONS_FILE`) and a separate persistent Mail volume at `/grants` (`MAIL_GRANTS`). Keep private configuration and the grants volume out of Git, images, debug logs and dashboard assets. The grants directory is mode 0700 with mode 0600 files. It relies on private filesystem access and host storage protection. Back it up with the matching Mail database under encryption.

## Configure an approved web application

Use a private HTTPS Gateway origin reachable from the owner's browser. Set the same `GATEWAY_ORIGIN` on Gateway. Configure the exact URL ending in `/admin/mail/callback` as a web redirect URI with each provider. Disable query-string and request-body logging on any intervening proxy. Save only the approved registration entries in the secret file, substituting client identifiers, secrets and tenant GUIDs through a private editor or secrets manager. Remove entries for providers you don't use. Restart Mail after changes.

```json
{
  "redirect_uri": "https://dashboard.example.org/admin/mail/callback",
  "registrations": [
    {
      "id": "google-home",
      "provider": "gmail",
      "client_id": "<Google web client ID>",
      "client_secret": "<Google web client secret>"
    },
    {
      "id": "work",
      "provider": "outlook",
      "tenant": "<Microsoft directory tenant GUID>",
      "client_id": "<Microsoft application ID>",
      "client_secret": "<Microsoft application client secret>"
    }
  ]
}
```

Registration IDs must match `[A-Za-z0-9][A-Za-z0-9_.-]{0,127}` and be unique. Keep each ID tied to its original provider, client and tenant. Add entries with different IDs for additional tenants. A secret rotation can retain the same ID and application. The account key is independent of the registration and editable label.

- **Google** requires the Gmail API and a [web OAuth client](https://developers.google.com/identity/protocols/oauth2/web-server). The request uses offline access, account selection, consent, `openid email` and `https://www.googleapis.com/auth/gmail.readonly`. The verified [UserInfo](https://developers.google.com/identity/openid-connect/openid-connect) subject identifies the account. A verified email address is required.
- **Microsoft** uses [authorization code flow](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow) with delegated `Mail.Read`, `User.Read` for [the signed-in profile](https://learn.microsoft.com/en-us/graph/api/user-get?view=graph-rest-1.0), and `offline_access`. Each entry targets one directory GUID on both endpoints. Mail keys the identity by that tenant and Graph user ID and displays the profile's mail address. Guest accounts and known wrong-directory errors return `unsupported_tenant`. Some accounts can be rejected directly on the Microsoft page before any callback. This build supports organizational tenants on the global Graph endpoint. Get approval for ingestion from the applicable organization before connecting an account.

## Optional owner-run smoke check

Use a dedicated test mailbox containing synthetic data. These steps involve real provider access and are separate from the deterministic suite.

1. Open the [owner API](../../docs/services/mail-api.md) on Gateway using the dashboard session. Verify `GET /admin/mail/accounts` shows the expected registration and worker readiness.
2. Start `POST /admin/mail/connect` with the registration ID. Navigate to the returned authorization URL in the same browser session and select the test account. Complete consent within ten minutes. Mail binds the one-use state and PKCE verifier to that session and application. A missing refresh grant fails authorization.
3. On return, check the verified address. The account stays pending until **start sync**. Check that a reload still shows the pending setup and no scheduled sync. Confirm **New mail only** with `{"mode":"new"}` or choose a historical range in the [owner API](../../docs/services/mail-api.md#owner). Check that no LLM has received access.
4. Deliver a synthetic message. Trigger sync once and check the provider check time, pending work and searchable count. Restart the containers with their volumes attached and repeat after the initial access grant expires to test unattended refresh. Reconnect using the same identity if the provider rejects the grant. Use **add inbox** for a different inbox. Reconnect with a different account is rejected before any stored grant is replaced.

## Discovery and retention

Only the Inbox folder or label is tracked. Moving a message out of this scope can report its source as removed. Permitted derivatives survive. OAuth reads the verified account profile only. The first poll starts after confirmation, before any historical import. Historical discovery uses a separate, owner-selected interval inclusive at the start and exclusive at confirmation. Eligibility uses provider receipt times, independent of the disclosure policy on sent dates.

Gmail records the high water mark before listing IDs and advances using [history pages](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.history/list). Date filtering is rechecked against internalDate using a [field projection](https://developers.google.com/workspace/gmail/api/guides/performance) with just ID, labels and receipt time. Up to ten metadata lookups run per page. Historical discovery works backwards in time, starting with one day. Mail expands the window after a single-page scan and shrinks it after a multi-page scan. It queues references but waits for each window's last page before releasing that window to the worker, so [list pages](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/list) can arrive in any order. New arrivals remain eligible. Only the claimed worker requests RAW.

Microsoft uses [immutable IDs](https://learn.microsoft.com/en-us/graph/outlook-immutable-id), changeKey and [folder delta links](https://learn.microsoft.com/en-us/graph/delta-query-messages). The first delta checks new arrivals. Backfill requests descending receipt time and follows the returned page links. With history enabled, the next poll renews the delta baseline for the full confirmed interval, including future changes to imported sources. At 5,000 filtered changes, Mail restarts reference enumeration without the server date filter to avoid truncation. That fallback can inspect earlier ID, revision and receipt metadata but still excludes out-of-range messages locally before any job, [MIME fetch](https://learn.microsoft.com/en-us/graph/outlook-get-mime-message) or publication. Treat all provider cursors as private.

Expired checkpoints start a scoped rescan. Previously seen sources missing from a rescan remain unconfirmed without evidence of removal. Rate limits delay the affected inbox. Grant refresh and replacement use per-grant file locking and atomic file writes. If a provider invalidates a refresh grant during a crash, a new owner sign-in may be needed.

Run `python -m pytest services/mail/tests/test_providers.py` from the repository root after installing the Mail test dependencies. The suite routes both providers through HTTPX mock transports and creates disposable in-memory values. It does not establish live access, administrator approval or refresh-token longevity.
