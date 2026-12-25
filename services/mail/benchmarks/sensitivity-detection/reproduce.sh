#!/usr/bin/env bash
# Reproduction is serial to limit RAM. Models are never downloaded here.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
shared="$here/shared"
mail=$(cd "$here/../.." && pwd)
export PYTHONPATH="$mail/src:$mail/scripts:$shared" PYTHONDONTWRITEBYTECODE=1
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false MAIL_CPU_THREADS=2
: "${MAIL_MODELS_DIR:?Set MAIL_MODELS_DIR to a verified model directory}"
out=$(mktemp -d "${1:-.}/sensitivity-XXXXXXXX")
echo "Writing synthetic traces to $out"
python "$shared/fixture.py" > "$out/fixture.jsonl"
python -m pytest -q "$mail/tests" "$shared/test_benchmark.py"
python "$shared/offline.py" "$mail/scripts/offline_publication.py" "$MAIL_MODELS_DIR" > "$out/original.txt"
bash "$here/baseline/run.sh" --split test --limit 22 > "$out/baseline.jsonl"
MAIL_CPU_THREADS=4 bash "$here/optimised/run.sh" --split test --limit 8 > "$out/optimised.jsonl"
MAIL_CPU_THREADS=2 bash "$here/optimised/run.sh" --split test --start 8 --limit 14 > "$out/optimised2.jsonl"
python "$shared/offline.py" "$shared/rank.py" "$MAIL_MODELS_DIR" test 22 > "$out/ranks.jsonl"
for arm in small base; do
  bash "$here/zero-shot/run.sh" "$arm" --split test --limit 22 --ranks "$out/ranks.jsonl" > "$out/$arm-paired.jsonl"
  bash "$here/zero-shot/run.sh" "$arm" --split confirm --limit 3 > "$out/$arm-confirm.jsonl"
done
MAIL_CPU_THREADS=4 bash "$here/optimised/run.sh" --split confirm --limit 3 > "$out/ids-confirm.jsonl"
bash "$here/baseline/run.sh" --split confirm --limit 3 > "$out/main-confirm.jsonl"
python "$shared/aggregate.py" "$out" "$out/tables"
python "$shared/spans.py" "$out" "$out/spans"
