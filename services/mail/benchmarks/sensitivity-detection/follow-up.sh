#!/usr/bin/env bash
# Start from the verified setup in README.md. Write only new experiment folders.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
mail=$(cd "$here/../.." && pwd)
export PYTHONPATH="$mail/src:$mail/scripts:$here/shared:$here/few-shot"
export PYTHONDONTWRITEBYTECODE=1
: "${MAIL_MODELS_DIR:?Verified weights required}"
out=$(mktemp -d "${1:-.}/mail-quality-XXXXXXXX")
echo "$out"
mkdir "$out"/{sd04,sd05,sd06}
for split in screen challenge; do
    for variant in control examples; do
        bash "$here/few-shot/run.sh" "$variant" "$split" > "$out/sd04/$variant-$split.jsonl"
    done
done
python "$here/few-shot/report.py" "$out/sd04"
for step in fit test; do
    for size in base small; do
        bash "$here/calibration/run.sh" "$out/sd05" "$step" "$size"
    done
done
bash "$here/calibration/run.sh" "$out/sd05" report
bash "$here/decoding/run.sh" "$out/sd06" fit > "$out/sd06/development.jsonl"
bash "$here/decoding/run.sh" "$out/sd06" test > "$out/sd06/tuned-challenge.jsonl"
cp "$out"/sd04/*-challenge.jsonl "$out/sd06/"
bash "$here/decoding/run.sh" "$out/sd06" report
