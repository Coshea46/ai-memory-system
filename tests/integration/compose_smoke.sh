#!/usr/bin/env bash
# Ephemeral Compose project. No existing database, owner credentials or registrations.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
work=$(mktemp -d)
project="mailcheck$(basename "$work" | tr -dc a-z0-9)"
unset COMPOSE_FILE COMPOSE_PROJECT_NAME MAIL_CONFIG_DIR
export GATEWAY_PORT=0
export MAIL_MODELS_DIR="${MAIL_MODELS_DIR:-$root/data/models}"
mkdir -p "$work/services" "$MAIL_MODELS_DIR"
cp compose.yaml "$work/"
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
compose up -d --build --wait --wait-timeout 120
verify_gateway() {
  compose exec -T gateway python - "$1" <<'PY'
import json, sys
from pathlib import Path
import httpx

owner = json.loads(Path("/run/secrets/gateway_auth").read_text())["owner"]
client = httpx.Client(base_url="http://localhost:8000",trust_env=False)
assert client.get("/admin/mail/accounts").status_code == 401
session = client.post("/admin/session",headers={"Authorization":"Bearer "+owner})
assert session.status_code == 204
# This hop stays on loopback inside the test container. Real browsers require HTTPS.
client.headers.update({"Cookie":session.headers["set-cookie"].split(";")[0],"X-Admin":"1"})
info=client.get("/admin/mail/accounts").raise_for_status().json()
assert info["accounts"]==[] and info["registrations"]==[]
print("Empty Mail installation, worker",info["worker"])
if sys.argv[1]=="start":
    client.put("/admin/mail/access/reader",json={"account_ids":[],"tier":2,"summaries":False}).raise_for_status()
assert client.get("/admin/mail/access").raise_for_status().json()["integrations"][0]["tier"]==2
PY
}
verify_gateway start
compose exec -T mail python - <<'PY'
from pathlib import Path
from mail.db import Database
db=Database(Path("/data/mail.sqlite3"))
with db.transaction() as connection:
    assert connection.execute("PRAGMA user_version").fetchone()[0]==1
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
