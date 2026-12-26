#!/usr/bin/env bash
set -eu
here=$(cd "$(dirname "$0")" && pwd)
mail=$(cd "$here/../../.." && pwd)
export PYTHONPATH="$mail/src:$mail/scripts:$here:$here/../shared:$here/../few-shot:$here/../calibration"
if [[ ${2:-} = gli-* ]]; then export PYTHONPATH="${GLI_LIB:?GLiClass overlay required}:$PYTHONPATH"; fi
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 MAIL_CPU_THREADS=2 TOKENIZERS_PARALLELISM=false PYTHONDONTWRITEBYTECODE=1
exec python "$here/../shared/offline.py" "$here/$@"
