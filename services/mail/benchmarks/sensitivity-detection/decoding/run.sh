#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
mail=$(cd "$here/../../.." && pwd)
export PYTHONPATH="$mail/src:$mail/scripts:$here/../shared:$here/../few-shot:$here" PYTHONDONTWRITEBYTECODE=1
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false MAIL_CPU_THREADS=2
: "${MAIL_MODELS_DIR:?Verified weights required}"
exec python "$here/../shared/offline.py" "$here/sweep.py" "$MAIL_MODELS_DIR" "$@"
