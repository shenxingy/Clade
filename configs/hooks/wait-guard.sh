#!/usr/bin/env bash
# wait-guard.sh — PreToolUse advice for foreground Bash waits
# exists-for: 5,688 same-target repeats within 15 minutes in the 2026-12-13 replay (#428) · retire-when: native completion notices replace polling and an ablation keeps repeats below 1000 per month
# Always fail open. Only the shared matcher decides what is a poll.
set -u
here=${BASH_SOURCE[0]%/*}
python3 -BES "$here/../scripts/wait-guard.py" 2>/dev/null
exit 0
