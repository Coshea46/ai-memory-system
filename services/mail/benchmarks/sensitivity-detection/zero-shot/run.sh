#!/usr/bin/env bash
set -euo pipefail
# SD-03. The checkpoint is chosen explicitly. No automatic model fallback.
case "${1:-}" in small|base) arm=$1; shift;; *) echo 'Specify small or base' >&2; exit 2;; esac
export MAIL_CPU_THREADS=2
exec bash "$(dirname "$0")/../shared/execute.sh" "$arm" --threshold .30 "$@"
