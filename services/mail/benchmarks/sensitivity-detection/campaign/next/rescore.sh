#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
out=${1:?absolute path to extracted out folder}
[[ "$out" = /* ]]
export MAIL_MODELS_DIR="${MAIL_MODELS_DIR:-$out}"
bash go report.py "$out"/*.worker
bash go verify.py "$out"
bash go appendix.py "$out"
