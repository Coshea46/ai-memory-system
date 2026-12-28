#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
out=$(realpath "$1")
bash launch.sh answers.py "$out" qprobe.jsonl slots.dev.jsonl slots.fresh.jsonl qfresh.jsonl
bash launch.sh assess.py "$out" dev pool legacy fresh
bash launch.sh audit.py "$out"/*.worker
bash launch.sh paired.py "$out"
bash launch.sh common.py "$out"
bash launch.sh verify.py "$out"
bash launch.sh stress.py "$out"
