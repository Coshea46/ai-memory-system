#!/usr/bin/env bash
# Activate the venv and set MAIL_MODELS_DIR plus GLI_LIB first. Use a new output directory.
set -euo pipefail
cd "$(dirname "$0")"
out=$(realpath -m "$1")
mkdir "$out"
bash launch.sh corpus.py > "$out/fixture.jsonl"
bash launch.sh locks.py > "$out/locks.jsonl"
bash launch.sh transfer.py > "$out/transfer.jsonl"
bash launch.sh qprobe.py dev legacy > "$out/qprobe.jsonl"
bash launch.sh qslots.py dev zero fixed random retrieve > "$out/slots.dev.jsonl"
for arm in fixed small base; do
  bash launch.sh spans_control.py "$arm" dev fresh legacy > "$out/$arm.spans"
done
all=(mini gli-base gli-edge gliner-base gliner-small nli-small nli-xsmall)
for m in "${all[@]}"; do bash launch.sh models.py "$m" dev > "$out/$m.dev"; done
bash launch.sh fit.py "$out"
cmp frozen.json "$out/frozen.json"
bash launch.sh passgate.py "$out" > "$out/gate.json"
cmp gate.json "$out/gate.json"
bash launch.sh gatecheck.py "$out"
bash screen.sh "$out" "${all[@]}"
bash launch.sh qprobe.py fresh > "$out/qfresh.jsonl"
bash launch.sh retry.py "$out/qfresh.jsonl" > "$out/retry.jsonl"
bash launch.sh qslots.py fresh random retrieve > "$out/slots.fresh.jsonl"
bash launch.sh select_mail.py "$MAIL_MODELS_DIR" fresh legacy > "$out/ranks.jsonl"
bash launch.sh select_mail.py "$MAIL_MODELS_DIR" locks > "$out/locks.rank"
bash launch.sh select_mail.py "$MAIL_MODELS_DIR" transfer > "$out/transfer.rank"
bash worker.sh "$out" fresh replay fixed access mini mini+access gliner-base+access mini+gliner-base+access nli-xsmall+access gli-base+access mini+gliner-base+entities+access
bash worker.sh "$out" legacy replay fixed mini+access mini+gliner-base+access
bash worker.sh "$out" locks replay fixed broad access gate gate+access
bash worker.sh "$out" transfer replay fixed mini+access mini+standard+access mini+gliner-base+access mini+gliner-base+entities+access
bash launch.sh faults.py "$out/ranks.jsonl" > "$out/faults.jsonl"
bash worker.sh "$out" fresh live fixed mini+access mini+gliner-base+access mini+gliner-base+entities+access
bash launch.sh mismatch.py > "$out/boundary.jsonl"
bash launch.sh select_mail.py "$MAIL_MODELS_DIR" boundary > "$out/boundary.rank"
bash worker.sh "$out" locks replay gate+oracle_only gate+oracle gate+oracle+access
bash worker.sh "$out" boundary replay fixed mini+access mini+regroup+access mini+gliner-base+access mini+gliner-base+regroup+access
bash rescore.sh "$out"
