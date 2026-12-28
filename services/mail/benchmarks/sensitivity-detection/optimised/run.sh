#!/usr/bin/env bash
set -euo pipefail
# SD-02. Keep two separate sensitivity calls on messages with summaries.
export MAIL_CPU_THREADS="${MAIL_CPU_THREADS:-4}"
exec bash "$(dirname "$0")/../shared/execute.sh" ids --think 32 --ctx 4096 "$@"
