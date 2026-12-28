#!/usr/bin/env bash
set -euo pipefail
# SD-01. No changes to the pinned model, prompts, context or generation.
export MAIL_CPU_THREADS=2
exec bash "$(dirname "$0")/../shared/execute.sh" main "$@"
