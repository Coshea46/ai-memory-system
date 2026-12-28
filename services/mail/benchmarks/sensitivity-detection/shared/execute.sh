#!/usr/bin/env bash
set -euo pipefail
shared=$(cd "$(dirname "$0")" && pwd)
mail=$(cd "$shared/../../.." && pwd)
export PYTHONPATH="$mail/src:$mail/scripts:$shared" PYTHONDONTWRITEBYTECODE=1
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
: "${MAIL_MODELS_DIR:?Set MAIL_MODELS_DIR to a verified model directory}"
exec python "$shared/offline.py" "$shared/run.py" "$MAIL_MODELS_DIR" "$@"
