#!/usr/bin/env bash
# handoff-nudge.sh — suggest a fresh session at a main-thread delivery boundary.
# exists-for: four handoffs in the 2026-12-13 harness replay (#428) despite long sessions · retire-when: fewer than 6% compact eleven times without the nudge
set -u
[[ -z "${CLADE_WORKER_TASK_ID:-}${CLADE_FAST_RUN_TASK:-}" ]] || exit 0
mode=${1:-land}
input=$(cat 2>/dev/null) || exit 0
# Most PostToolUse messages are unrelated. Avoid starting Python for them.
if [[ "$mode" == land && "$input" != *land-pr.py* && "$input" != *merge* ]]; then exit 0; fi
here=${BASH_SOURCE[0]%/*}
# shellcheck source=lib/runtime-dir.sh
. "$here/lib/runtime-dir.sh" 2>/dev/null || exit 0
root=$(clade_runtime_dir 2>/dev/null) || exit 0
[[ "$root" == /* ]] || exit 0
python3 -BIS "$here/../scripts/handoff-nudge.py" "$mode" "$root" <<<"$input" 2>/dev/null
exit 0
