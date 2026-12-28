#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
: "${MAIL_MODELS_DIR:?absolute path to installed assets}"
out=${1:?new absolute output path}
[[ "$out" = /* ]]
mkdir "$out"
for deck in slots links blind; do bash go fresh.py "$deck" > "$out/$deck.jsonl"; done
bash go roles.py "$out"
cmp model.json "$out/model.json"
if [[ $# == 2 ]]; then
  # To reproduce the historical controls use the archived, digest-verified old.rank.
  cp "$2/old.rank" "$out/old.rank"
else
  bash go rank_blind.py legacy > "$out/old.rank"
fi
bash go omissions.py "$out"
bash go work.py "$out" legacy batch conservative-rank conservative-eligible conservative-all conservative-bounded
for method in bounded rank; do bash go work.py "$out" legacy live "conservative-$method"; done
bash go work.py "$out" slots batch fixed-bounded anchors-bounded rule-bounded gate-bounded wide-bounded scoped-bounded
bash go work.py "$out" links batch fixed-bounded anchors-bounded carry-bounded link-bounded
bash go rank_blind.py blind > "$out/blind.rank"
bash go work.py "$out" blind batch fixed-bounded anchors-bounded joint-bounded
bash go work.py "$out" blind batch joint-rank joint-all joint-eligible
for method in bounded rank; do bash go work.py "$out" blind live "joint-$method"; done
bash go find_notes.py "$out"
bash rescore.sh "$out"
