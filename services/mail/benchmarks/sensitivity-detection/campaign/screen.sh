#!/usr/bin/env bash
set -eu
out=$1
shift
for model in "$@"; do
  winner=$(python -c 'import json,sys;print(json.load(open(sys.argv[1]))[sys.argv[2]]["winner"])' "$out/frozen.json" "$model")
  bash launch.sh models.py "$model" fresh > "$out/$model.fresh"
  bash launch.sh models.py "$model" legacy "$winner" > "$out/$model.legacy"
  if [[ $model == mini ]]; then bash launch.sh models.py mini pool > "$out/mini.pool"; fi
done
