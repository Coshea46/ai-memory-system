#!/usr/bin/env bash
# Run from the verified Mail benchmark environment. Never reads user mail.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
mail=$(cd "$here/../../.." && pwd)
export PYTHONPATH="$mail/src:$mail/scripts:$here/../shared:$here/../few-shot:$here"
export PYTHONDONTWRITEBYTECODE=1 MAIL_CPU_THREADS=2 OMP_NUM_THREADS=2
export OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
root=${1:?Extracted follow-up evidence directory}
original=${2:?First study annotations JSONL}
out=${3:?New output folder}
mkdir "$out"
if [[ $# == 4 ]]; then
  cp "$4" "$out/choices.jsonl"
else
  : "${MAIL_MODELS_DIR:?Verified model directory required to replay choices}"
  python "$here/../shared/offline.py" "$here/choices.py" "$MAIL_MODELS_DIR" > "$out/choices.jsonl"
fi
python "$here/audit.py" "$root" "$original" "$out/choices.jsonl" "$out"
