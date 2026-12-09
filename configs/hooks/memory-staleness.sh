#!/usr/bin/env bash
# memory-staleness.sh — Print anchored memories changed in git (SessionStart).
# exists-for: no incident recorded; stale-memory need identified 2026-11-07, implementation based on e97312e · retire-when: Claude Code natively marks memories stale when their declared anchors change
# Stdout reaches the model beside the auto-loaded MEMORY.md index. The index is
# deliberately read-only: it lives in the multi-host sync store.

set -u
# Every git call goes through clade_git: never the repository's core.fsmonitor helper (lib/clade-git.sh).
# shellcheck source=SCRIPTDIR/lib/clade-git.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib/clade-git.sh" 2>/dev/null
declare -F clade_git >/dev/null || clade_git() { command git -c core.fsmonitor=false "$@"; }


INPUT=$(cat 2>/dev/null || true)

PARSED=$(printf '%s' "$INPUT" | python3 -c '
import json, sys
try:
    data = json.load(sys.stdin)
except (ValueError, TypeError):
    raise SystemExit(1)
transcript = data.get("transcript_path", "")
cwd = data.get("cwd", "")
if not isinstance(transcript, str) or not isinstance(cwd, str):
    raise SystemExit(1)
print(transcript + "\x1f" + cwd)
' 2>/dev/null)
IFS=$'\037' read -r TRANSCRIPT_PATH CWD <<< "$PARSED"
[ -n "$TRANSCRIPT_PATH" ] && [ -n "$CWD" ] || exit 0

# canonical_root DIR — the directory Claude Code keys a project's auto-memory by:
# the git root of DIR, with a linked worktree mapped to its main checkout.
canonical_root() {
  local top common
  top=$(clade_git -C "$1" rev-parse --show-toplevel 2>/dev/null) || return 0
  [ -n "$top" ] || return 0
  common=$(CDPATH= cd "$1" 2>/dev/null && CDPATH= cd "$(clade_git rev-parse --git-common-dir 2>/dev/null)" \
    2>/dev/null && pwd -P) || common=""
  case "$common" in
    */.git) printf '%s' "${common%/.git}" ;;
    *) printf '%s' "$top" ;;
  esac
}

# The transcript sits under the SESSION directory's slug, but Claude Code reads
# memory from <projects>/<slug of the canonical root>/memory: a session started
# in a subdirectory (120 of 463 on the author's host) had read a directory that
# is not the one it loads. The slug is the path with every character outside
# [A-Za-z0-9] replaced by "-"; past 200 characters Claude Code appends a hash
# this hook does not reproduce. The transcript's own directory is the fallback,
# used only when the canonical one does not exist.
TRANSCRIPT_DIR=$(dirname "$TRANSCRIPT_PATH" 2>/dev/null) || exit 0
MEMORY_DIR="$TRANSCRIPT_DIR/memory"
ROOT=$(canonical_root "$CWD")
if [ -n "$ROOT" ]; then
  ALNUM='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789'
  SLUG=${ROOT//[!$ALNUM]/-}
  CANONICAL_DIR="$(dirname "$TRANSCRIPT_DIR")/$SLUG/memory"
  if [ "${#SLUG}" -le 200 ] && [ -d "$CANONICAL_DIR" ]; then
    MEMORY_DIR="$CANONICAL_DIR"
  fi
fi
[ -d "$MEMORY_DIR" ] || exit 0
PROJECT_DIR="$CWD"

SCRIPT="$HOME/.claude/scripts/memory-staleness.py"
if [ ! -f "$SCRIPT" ]; then
  HOOK_DIR=$(CDPATH= cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd)
  SCRIPT="$HOOK_DIR/../scripts/memory-staleness.py"
fi

OUTPUT=$(python3 "$SCRIPT" "$MEMORY_DIR" "$PROJECT_DIR" 2>/dev/null) || exit 0
[ -n "$OUTPUT" ] || exit 0

TOTAL=$(printf '%s\n' "$OUTPUT" | wc -l | tr -d ' ')
printf '## Memory staleness\n'
if [ "$TOTAL" -gt 10 ]; then
  printf '%s\n' "$OUTPUT" | head -n 10
  printf '... and %s more\n' "$((TOTAL - 10))"
else
  printf '%s\n' "$OUTPUT"
fi
exit 0
