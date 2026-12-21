# Running Mail and Gateway

Start with the [dashboard and MCP contract](../../docs/services/mail-api.md), [provider configuration](PROVIDERS.md) and [model setup](MODELS.md). The implementation follows the [Mail service](../../docs/services/mail.md) and [logical schema](../../docs/services/mail-schema.md). Commands below run from the repository root. Use a 64-bit Linux host, Docker Engine with Compose v2 and Python 3.12. The tested host is x86-64. ARM64 Raspberry Pi builds and performance are unverified.

## First start

1. On a private host, run `python3 services/mail/scripts/initialize.py` as the owner. This creates ignored files in `secrets/` without printing credentials or replacing existing files. The owner, the default `reader` integration and the internal service each get a separate random credential. The provider list starts empty. Adding an integration requires a new permanent ID and unique random bearer in the `integrations` object. The service secret is never an assistant credential.
2. The images use UID 1000. On a local rootful Docker installation, the secret files must be readable by that UID. Keep the directory mode 0700, the files mode 0600 and use a private owner or a narrowly scoped ACL. Protect the Docker daemon and storage. Never put credentials in an image, Compose environment, dashboard build, Git or command history.
3. Follow [First run without accounts](MODELS.md#first-run-without-accounts) to build the image, install the three pinned models and check Qwen and Presidio offline. This is the only step that downloads weights. Keep models outside the application image and Git. To also exercise publication and retrieval offline, use the same image and model path.

```sh
docker run --rm -i --network none --read-only --tmpfs /tmp:size=192m,mode=1777 \
  -v "$MAIL_MODELS_DIR:/models:ro" astra-mail:local \
  python - /models < services/mail/scripts/offline_publication.py
```

4. Set `GATEWAY_ORIGIN` in an ignored `.env` to the private HTTPS origin of the dashboard, without a trailing slash. The default is `https://localhost`. Place the [Gateway routes](../gateway/README.md) behind a trusted private HTTPS reverse proxy. Only Gateway binds to the host, on loopback port 8080 by default. Keep admin paths private. Disable proxy logging of query strings, headers and bodies. Mail needs outbound HTTPS only for configured providers. There is no dashboard implementation in this change.
5. Start both services and inspect health. The first startup applies the migration automatically. The API can start without model assets for setup and status reporting. Wait for worker readiness before connecting an inbox. Missing or incompatible models produce `setup_required` and no jobs will be claimed. Repair the assets and restart Mail. An invalid taxonomy also blocks disclosures.

```sh
docker compose config -q
docker compose up -d --build --wait
docker compose ps
docker compose exec -T mail python -c 'import urllib.request; print(urllib.request.urlopen("http://localhost:8000/health").read().decode())'
```

6. Check the owner account list. With empty registrations it returns no inboxes and schedules no provider calls. Configure only independently approved provider registrations using [the setup guide](PROVIDERS.md), then run `docker compose up -d --force-recreate --wait` so replaced secret files are mounted. Use the dashboard session to add a dedicated test account, verify the provider address and make a one-time choice for that inbox's initial import. Set any integration grants separately.

| Runtime location or setting | Contents |
|---|---|
| `gateway-data:/data` | Gateway grants in gateway.sqlite3. Owner sessions expire after an hour and end on restart. |
| `mail-data:/data` | Mail's mail.sqlite3 and SQLite sidecars. Only Mail mounts this volume. |
| `mail-grants:/grants` | Private Mail-only OAuth files and pending one-use authorisations. |
| `secrets/gateway_auth.json`, `secrets/mail_secret`, `secrets/registrations.json` | Read-only Compose secrets. Gateway sees its auth file and service secret. Mail sees its registration file and service secret. |
| `MAIL_MODELS_DIR` | Host directory, default `./data/models`, mounted read-only at /models in Mail. |
| `MAIL_CONFIG_DIR` | Host directory with taxonomy.yaml, default `./services/mail/src/mail/config`. Directory binding at /config permits atomic replacement. |
| `MAIL_INTERVAL` | Poll interval in seconds, 300 to 600 inclusive. Default 600. |
| `GATEWAY_PORT` | Host loopback port, default 8080. |

## Persistence and operation

[001.sql](src/mail/001.sql) is the initial schema. Mail opens local SQLite in WAL mode with foreign keys enabled, applies migrations in order under an exclusive transaction and sets user_version to 2. [002.sql](src/mail/002.sql) adds cleanup receipts to existing version 1 databases. Each receipt is a digest of the account and sorted unique internal message IDs. It commits with deletion and suppression so an exact retry returns the original count even after a lost reply. Unknown versions stop startup. Avoid network filesystems. The container launches one API process, two polling threads and one local processing thread. Do not scale API processes independently of the worker.

- Accounts have random IDs, a provider identity, registration ID, verified address, label, connection timestamp and replaceable credential-file reference. UTC instants use epoch seconds internally. A second connection for a known identity returns `already_connected`. Reconnect updates the grant and address in place.
- Provider checks and initial import have independent cursor fields. A poll covers arrivals from connection, then incremental changes and scoped stale recovery. A non-null import choice sets the receipt-time interval up to connection. Null declines older mail. A Graph delta link bound to the initial window is renewed for the wider scope after selection. On stale checkpoints, unchecked sources become unconfirmed. Absence alone does not prove deletion.
- A manual acceptance persists a request and resets next_sync_at immediately. Polling claims last 300 seconds. Pages store reference jobs and the next checkpoint in one transaction. The latest successful check is recorded only at the final poll page. A failed import can be retried by Sync now. Rate limiting and reconnect states apply to one inbox. Credentials may still require manual renewal.
- New work precedes older imports. Each claim runs outside the discovery transaction with a 30-minute lease, incrementing fence and attempt count. Retry delays start at 15 seconds and respect provider backoff. Five failures or a permanent error stop a job. Auth pauses wait for reconnection. Expired jobs can be reclaimed. Slow processing beyond the lease cannot publish. The API distinguishes discovery, MIME fetched at least once, pending, failed, partial and compatible published revisions. Summary-only failures count toward coverage only when summaries are in scope.
- A message can reference only its own current revision. Publication stores segments, spans, attachment metadata, evidence, permitted views, job completion and the revision pointer together. A failed replacement leaves the old publication. Send time is an additional annotated segment. Ordered source locators and half-open offsets refer to the cleaned input. Filenames are deliberately omitted. See [processing limits](MODELS.md#resource-limits).
- Deletion or removal from the provider Inbox preserves published derivatives. Cleanup operates on whole selected Mail messages. Foreign keys and FTS triggers remove dependants and pending jobs. An account-scoped SHA-256 digest of the provider message key prevents rediscovery. Previously shared content, the provider mailbox and independent memories are outside this operation. Deletion removes records from use. It does not guarantee forensic erasure of SQLite pages, flash storage or backups.

## Search policy

Use the keys in [taxonomy.yaml](src/mail/config/taxonomy.yaml) exactly once. Assign each an integer 1 through 3 except the mandatory, immutable `never: never`. Tier 0 has no flagged access. Invalid mappings block search and open. Unknown labels withhold the passage. A denied span is replaced by a placeholder and excluded from matching and vector input. Sender and send time are omitted entirely when restricted. A summary statement requires all its own and supporting annotations to be permitted.

Search material is keyed by the mapping digest, embedding revision and render version. Change taxonomy.yaml by atomically replacing the file in the mounted directory. Mail alternates ingestion with index repair from the retained annotations. Searches skip outdated rows and report partial, limited coverage while rebuilding. Open immediately rerenders the current published revision. The opaque reference is bound to the issuing integration. Rotating the service secret invalidates references. Grant and summary changes require no model rerun.

The SQL candidate set contains only the current tier, permitted accounts and allowed segment kinds. FTS5 matches any query term against those row IDs without corpus-dependent scores. Local MiniLM embeddings pool across 256-token windows of each permitted segment. Exact term hits take priority, then literal query containment and cosine similarity. Semantic-only matches require cosine of at least 0.42. Results are grouped by message, filtered on visible metadata and ordered with an opaque stable tie-break before paging. No remote generation or provider contact occurs during reads. If the encoder cannot load, existing compatible keyword views remain usable with limited semantics.

## Recovery

A restart with the original volumes resumes polling, cursors, grants, queue and policy. A process interrupted during inference can leave its claim pending until lease expiry. Keep normal shutdowns distinct from `docker compose down -v`, which destroys named volumes. For disk-loss protection stop both containers, take a consistent private encrypted backup of both databases with sidecars, the grants volume, secret files, taxonomy and suppression state, and restrict access to the owner. Keep a tested restore procedure outside Git. Restore the matching set before bringing up the private interfaces. Check permissions, current grants, pending cleanup and provider validity. A stale backup can reinstate deleted content or broader access. Keep retrieval offline until subsequent revocations and suppression records are reconciled. Reinstall verified model assets separately.

## Verification

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install './services/mail[test]' './services/gateway[test]'
.venv/bin/python -m pytest -q
tests/integration/compose_smoke.sh
OPENBLAS_NUM_THREADS=1 .venv/bin/python services/mail/scripts/benchmark.py data/models --messages 2000
```

The deterministic CI suite uses disposable databases, controlled HTTP responses through the production Google and Microsoft clients and synthetic classifiers. The Compose test uses a separate temporary project, random host port, generated test credentials and clean named volumes. It checks the empty owner API and recreates both containers, verifies a policy setting and markers in both Mail volumes, then removes only that test project. Run separately from a live service with enough free memory to load the worker. The optional live test belongs to the owner and requires separate authorisation.

The benchmark builds a temporary database with 2,000 synthetic notices, four segments per revision, tier-specific views and real embeddings. It runs ten warm-up queries then 50 searches at tier 2 with summaries disabled. It measures the local retrieval method including query encoding, SQLite, ranking and reference creation. It excludes HTTP and ingestion. On an Intel Core i7-11850H running x86-64 Linux and Python 3.12.3 the database occupied 58.7 MiB. The first run took 158 ms median and 189 ms p95. Profiling showed SQLite execution dominated. Avoiding individual FTS row-ID seeks while intersecting the permitted set reduced the median to 53 ms and p95 to 56 ms. The semantic-only query “car” matched 200 automobile passages. Vector scoring still scans permitted segments linearly. Rerun on the target Pi before relying on these timings.

### Local verification record

- The original 64 deterministic tests passed from the source tree and again using installed service packages in a clean Python 3.12 environment. This includes simulated OAuth, token refresh and provider paging, Gateway policy changes during reads, transaction interruption, lease recovery, eight attachment formats and deletion replay. The GitHub Actions job is configured. These results are local.
- Docker Compose 2.40.3 on a disposable x86-64 Ubuntu VM with five virtual CPUs and 6 GiB of memory reported both services healthy and the empty worker ready. Recreating both containers preserved the Gateway policy, Mail database and private grant volume markers. The test used no mailbox credentials. A separate installed-package startup with missing weights returned an empty account list, zero jobs and `setup_required`.
- The synthetic Qwen and Presidio smoke test in a read-only container with Docker networking disabled took 3.60 seconds to load and check the models and 20.70 seconds to process one short notice, with 2,199,376 KiB peak process RSS. A repeat after the build finished took 2.40 seconds to load and 14.20 seconds to process, with 2,200,864 KiB peak RSS. A separate network-disabled run passed the real MIME, model, SQLite publication, MiniLM, search and open path. These smoke tests check the wiring and one controlled example. They do not measure classifier accuracy on a real mailbox.
- After enabling pooling across long passages, the same search benchmark measured 48.5 ms median and 57.4 ms p95. Setup and ingestion are excluded. No live account, provider consent, long-term token durability, private HTTPS proxy, remote CI or Raspberry Pi was tested.
