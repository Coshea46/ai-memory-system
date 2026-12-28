#!/usr/bin/env bash
# Synthetic measurements only, from a clean, already-tested checkout.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
mail=$(cd "$here/../.." && pwd)
root=$(cd "$mail/../.." && pwd)
# Populate only after a new quality report passes every gate. Each row names
# arm, threads, context and thinking budget. Never use this file as a shell.
if ! grep -q '^[a-z]' "$here/shortlist.txt"; then
  echo 'No quality-qualified candidate. No container started.' >&2
  exit 3
fi
[[ "$(uname -m)" == aarch64 ]]
git -C "$root" diff --exit-code 4621c0a8edab522ad924fe157b3a2a223f082b85 -- services/mail/src services/mail/scripts/offline_publication.py
models=$(realpath -e "${MAIL_MODELS_DIR:-$root/data/mail-models-2}")
[[ -f "$models/Qwen3.5-2B-Q4_K_M.gguf" ]]
while read -r arm threads ctx think; do
  [[ -z $arm || $arm == '#'* ]] && continue
  [[ $arm == ids && $threads =~ ^[1-4]$ && $ctx =~ ^(4096|8192)$ && $think =~ ^(32|64|128)$ ]]
  # This runner supports the existing Mail image only. New dependencies need
  # a separately tested ARM image before they can enter the shortlist.
  awk '/MemAvailable/{exit !($2>3350000)}' /proc/meminfo
  timeout --signal=TERM --kill-after=45s 35m docker run --rm --pull=never \
    --platform linux/arm64 --network none --read-only --cgroupns=private \
    --memory=3200m --memory-swap=3200m --cap-drop ALL --security-opt no-new-privileges \
    --tmpfs /tmp:size=640m,mode=1777 -v "$models:/models:ro" \
    -v "$here/shared:/bench:ro" -v "$mail/src:/source:ro" \
    -v "$mail/scripts/offline_publication.py:/benchentry/offline_publication.py:ro" \
    -e PYTHONPATH=/source:/benchentry:/bench -e MAIL_CPU_THREADS="$threads" \
    -e OMP_NUM_THREADS=2 -e OPENBLAS_NUM_THREADS=1 -e TOKENIZERS_PARALLELISM=false \
    astra-mail:local sh -ec '
      python -c "import platform, torch, sys; assert platform.machine()==\"aarch64\" and torch.__version__==\"2.11.0+cpu\" and sys.version_info[:2]==(3,12)"
      python /bench/run.py /models "$1" --split original --limit 4 --ctx "$2" --think "$3" --timing-only
      if test -r /sys/fs/cgroup/memory.peak; then printf "container_peak_bytes="; cat /sys/fs/cgroup/memory.peak; fi
    ' sh "$arm" "$ctx" "$think"
done < "$here/shortlist.txt"
