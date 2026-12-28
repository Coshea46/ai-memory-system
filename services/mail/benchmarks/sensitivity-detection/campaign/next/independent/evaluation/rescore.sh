#!/usr/bin/env bash
# Usage: bash rescore.sh /absolute/unpacked-predictions /absolute/gold /absolute/new-out
set -eu
cd "$(dirname "$0")/.."
receipt=921d3008300bf45f5e3d17010ff80aa839223743f5150fb64b11640be18c80de
base=$(realpath "$1")
gold=$(realpath "$2")
dest=$(realpath -m "$3")
mkdir "$dest"
bash go evaluation/align.py "$base" "$gold" "$dest/mapped.jsonl"
bash go grade_locked.py "$base/predictions" "$receipt" "$dest/mapped.jsonl" "$dest/frozen"
bash go evaluation/measure.py "$base" "$dest/mapped.jsonl" "$dest/frozen" "$dest/details"
bash go evaluation/breakdown.py "$base" "$dest/mapped.jsonl" "$dest/details"
bash go evaluation/tables.py "$dest"
cd "$dest"
sha256sum comparison.csv mapped.jsonl details/* frozen/* > SHA256SUMS
