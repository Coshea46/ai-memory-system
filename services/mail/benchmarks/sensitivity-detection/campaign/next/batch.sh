#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
out=$1; split=$2; mode=$3; shift 3
for arm in "$@"; do
  bash go jobs.py "$out" "$arm" "$split" "$mode" > "$out/$arm.$split.$mode.worker"
done
