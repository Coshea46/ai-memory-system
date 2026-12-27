#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
out=${1:?absolute extracted out directory}
[[ "$out" = /* ]]
export MAIL_MODELS_DIR="${MAIL_MODELS_DIR:-$out}"
bash go omissions.py "$out"
bash go assess_focus.py "$out"
bash go details.py "$out"
bash go summary.py "$out"
