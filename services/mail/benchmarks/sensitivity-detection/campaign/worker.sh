#!/usr/bin/env bash
set -eu
out=$1
split=$2
mode=$3
shift 3
ranks=$out/ranks.jsonl
if [[ $split == locks ]]; then ranks=$out/locks.rank; fi
if [[ $split == transfer ]]; then ranks=$out/transfer.rank; fi
if [[ $split == boundary ]]; then ranks=$out/boundary.rank; fi
if [[ $mode == live ]]; then ranks=live; fi
for arm in "$@"; do
  bash launch.sh worker_testbed.py "$arm" "$split" "$ranks" > "$out/$arm.$split.$mode.worker"
done
