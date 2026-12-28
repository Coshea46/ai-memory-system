#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
: "${MAIL_MODELS_DIR:?Set absolute directory of verified Mail assets}"
out=${1:?absolute new output directory}
[[ "$out" = /* ]]
mkdir "$out"
bash go deck.py > "$out/deck.jsonl"
for split in repeat probe transfer2; do
    bash go repeat_rank.py freeze "$split" > "$out/$split.jsonl"
done
bash go ranknew.py > "$out/ranks.jsonl"
head -n 104 "$out/ranks.jsonl" > "$out/cal.rank"
for split in repeat probe transfer2; do
    bash go repeat_rank.py rank "$split" > "$out/$split.rank"
done
bash batch.sh "$out" final live qwen
bash go fitnew.py "$out"
bash go valuefit.py "$out" calibrate
bash go refinement.py "$out"
bash go closure.py "$out"
for name in cuts valuecut objects closure; do cmp "$name.json" "$out/$name.json"; done
bash go checkcal.py "$out"
bash batch.sh "$out" calibrate rank fixed balanced conservative strong mini+access
bash go series.py "$out" calibrate rules learned guard scoped category disc
bash go screen.py "$out" final
for split in final repeat probe; do bash go valuefit.py "$out" "$split"; done
bash go series.py "$out" final fixed mini+access mini+regroup+access rules gate12 learned guard precise scoped joined category disc strong balanced
bash go series.py "$out" repeat fixed mini+access conservative 0-learn 1-learn 0-common 1-common 0-hybrid 1-hybrid 1-fallback integrated
bash go series.py "$out" probe fixed mini+access conservative integrated-safe purpose
bash go series.py "$out" transfer2 fixed mini+access conservative envelope closure
for pair in final:conservative repeat:integrated-safe probe:envelope transfer2:anchors; do
    for mode in rank live; do bash batch.sh "$out" "${pair%:*}" "$mode" "${pair#*:}"; done
done
bash go inject.py "$out" > "$out/injections.jsonl"
bash rescore.sh "$out"
