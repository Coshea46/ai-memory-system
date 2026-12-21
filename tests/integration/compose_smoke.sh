#!/usr/bin/env bash
# Ephemeral Compose project. No existing database, owner credentials or registrations.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
work=$(mktemp -d)
project="mailcheck$(basename "$work" | tr -dc a-z0-9)"
unset COMPOSE_FILE COMPOSE_PROJECT_NAME MAIL_CONFIG_DIR
export GATEWAY_ORIGIN=https://dashboard.invalid
export GATEWAY_MCP_ORIGIN=https://dashboard.invalid:8443
export GATEWAY_OWNER_LOGIN=synthetic@example.invalid
export MAIL_MODELS_DIR="${MAIL_MODELS_DIR:-$root/data/models}"
mkdir -p "$work/services" "$MAIL_MODELS_DIR"
cp compose.yaml compose.serve.yaml .dockerignore "$work/"
mkdir -p "$work/apps/dashboard"
cp -R apps/dashboard/src "$work/apps/dashboard/"
for service in mail gateway; do
  mkdir -p "$work/services/$service"
  cp -R "services/$service"/{src,Dockerfile,pyproject.toml,.dockerignore} "$work/services/$service"
done
cd "$work"
compose() { docker compose -p "$project" "$@"; }
cleanup() {
  compose down --volumes --remove-orphans
  rm -rf -- "$work"
}
trap cleanup EXIT
python3 "$root/services/mail/scripts/initialize.py"
if [[ $(id -u) == 0 ]]; then
  chown -R 1000:1000 secrets
elif [[ $(id -u) != 1000 ]]; then
  echo "Use UID 1000 or root with a local rootful Docker daemon" >&2
  exit 1
fi
compose -f compose.yaml -f compose.serve.yaml config -q
compose up -d --build --wait --wait-timeout 120
verify_gateway() {
  compose exec -T gateway python - "$1" <<'PY'
import sys
import httpx

# Only the synthetic test process is inside the trusted Serve namespace.
client = httpx.Client(base_url="http://127.0.0.1:8000",trust_env=False)
assert client.get("/admin/mail/accounts").status_code == 403
client.headers.update({"Host":"dashboard.invalid","Tailscale-User-Login":"synthetic@example.invalid"})
page=client.get("/").raise_for_status()
assert "Memory System" in page.text
for path in ("/app.js","/dashboard.css","/icons/claude-color.svg","/inter-latin-wght-normal.woff2"):
    client.get(path).raise_for_status()
assert client.post("/mcp").status_code == 403
client.headers.update({"Cookie":page.headers["set-cookie"].split(";")[0],"X-Admin":"1"})
info=client.get("/admin/mail/accounts").raise_for_status().json()
assert info["accounts"]==[] and info["registrations"]==[]
print("Empty Mail installation, worker",info["worker"])
if sys.argv[1]=="start":
    assert not client.get("/admin/connections").raise_for_status().json()["connections"]
    new=client.post("/admin/connections",json={"name":"Local reader"}).raise_for_status().json()
    key=new["connection"]["id"]
    client.put("/admin/connections/"+key+"/settings",json={"account_ids":[],"tier":2,
      "summaries":False,"approval":True,"retention_days":0}).raise_for_status()
    mcp=httpx.Client(base_url="http://127.0.0.1:8001",trust_env=False,
        headers={"Host":"dashboard.invalid:8443","Authorization":"Bearer "+new["token"]})
    assert mcp.get("/admin/connections",headers={"Tailscale-User-Login":"synthetic@example.invalid"}).status_code==403
    assert mcp.post("/mcp",json={"jsonrpc":"2.0","id":1,"method":"tools/list"}).raise_for_status().json()["result"]["tools"]
row, = client.get("/admin/connections").raise_for_status().json()["connections"]
assert row["tier"]==2 and row["approval"] and row["retention_days"]==0 and row["last_seen"]
PY
}
verify_gateway start
compose exec -T mail python - <<'PY'
from pathlib import Path
import socket
from mail.db import Database
# Other containers must not reach either trusted loopback listener.
for port in (8000,8001):
    with socket.socket() as sock:
        sock.settimeout(3)
        assert sock.connect_ex(("gateway",port)) != 0
db=Database(Path("/data/mail.sqlite3"))
with db.transaction() as connection:
    assert connection.execute("PRAGMA user_version").fetchone()[0]==3
    assert not connection.execute("SELECT * FROM processing_jobs").fetchall()
    connection.execute("PRAGMA application_id=1234")
Path("/grants/synthetic-marker").touch()
PY
compose up -d --force-recreate --wait --wait-timeout 120
verify_gateway restarted
compose exec -T mail python - <<'PY'
from pathlib import Path
from mail.db import Database
with Database(Path("/data/mail.sqlite3")).transaction() as db:
    assert db.execute("PRAGMA application_id").fetchone()[0]==1234
    assert not db.execute("SELECT * FROM processing_jobs").fetchall()
assert Path("/grants/synthetic-marker").exists()
print("Recreation preserved Mail, grants storage and Gateway policy")
PY
