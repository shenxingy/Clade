#!/usr/bin/env bash
# pre-compact.sh — Saves a repository snapshot before Claude Code compacts the context.
# exists-for: no incident recorded (added 2026-03-30 in 08cca1e); need: save the active task state before compaction so it can be reloaded · retire-when: an ablation over compacted sessions shows Claude Code's own summary keeps the task goal; post-compact-reinject.sh retires with it
# Triggered by: PreCompact hook event
# Purpose: After compaction, the session can reload .claude/compact-state.md to remember
#          where the repository stood.
#
# It records a TASK only when .claude/current-task.md exists, and in practice
# nothing writes that file: every post-compaction restore on the author's
# machine (25 of 25, 2026-09-18 → 10-26) said so, and 19 of them carried open
# TODO items. Those items are backlog. The snapshot says both things in its own
# words, because post-compact-reinject.sh and session-context.sh frame it by
# whether a task was recorded (they look for "(none recorded", or the older
# "(no current-task.md found)" a not-yet-updated install still writes).

set -euo pipefail
# Every git call goes through clade_git: never the repository's core.fsmonitor helper (lib/clade-git.sh).
# shellcheck source=SCRIPTDIR/lib/clade-git.sh
set +e
source "$(dirname "${BASH_SOURCE[0]}")/lib/clade-git.sh" 2>/dev/null
set -e
declare -F clade_git >/dev/null || clade_git() { command git -c core.fsmonitor=false "$@"; }


INPUT=$(cat 2>/dev/null || true)

# ─── A subagent compacting is not the project's state ────────────────
# Claude Code fires PreCompact for a subagent's compaction too. Writing the
# snapshot then refreshes compact-state.md's mtime, which keeps
# session-context.sh's two-hour window open for new sessions on a snapshot no
# main-thread compaction wrote. A subagent is recognised the way
# post-compact-reinject.sh recognises one: agent_id (Claude Code 2.1.323+), or
# a transcript under subagents/. Without jq nothing is known, and it writes as
# before.
_main=false
if command -v jq >/dev/null 2>&1 && [ -n "$INPUT" ]; then
  _agent=$(printf '%s' "$INPUT" | jq -r '.agent_id // empty' 2>/dev/null || true)
  _transcript=$(printf '%s' "$INPUT" | jq -r '.transcript_path // empty' 2>/dev/null || true)
  case "$_transcript" in
    */subagents/agent-*.jsonl|*/subagents/*/agent-*.jsonl) _agent=${_agent:-subagent} ;;
  esac
  [ -z "$_agent" ] || exit 0
  if printf '%s' "$INPUT" | jq -e 'type == "object"' >/dev/null 2>&1; then _main=true; fi
fi

PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$(pwd)}"
CLAUDE_DIR="$PROJECT_DIR/.claude"
mkdir -p "$CLAUDE_DIR"

# The project snapshot may enter Git. User quotations must never enter it.
if [ "$_main" = true ]; then
  python3 -I "${BASH_SOURCE[0]%/*}/../scripts/compact_reminder.py" save <<<"$INPUT" 2>/dev/null || :
fi

STATE_FILE="$CLAUDE_DIR/compact-state.md"

{
  echo "# Pre-compact State: $(date '+%Y-%m-%d %H:%M')"
  echo ""
  echo "## Current Task"
  if [ -f "$CLAUDE_DIR/current-task.md" ]; then
    cat "$CLAUDE_DIR/current-task.md"
  else
    echo "(none recorded — this snapshot carries no task; the conversation says what you are doing)"
  fi
  echo ""
  echo "## Recent Commits"
  clade_git -C "$PROJECT_DIR" log --oneline -8 2>/dev/null || echo "(git unavailable)"
  echo ""
  echo "## Uncommitted Changes"
  clade_git -C "$PROJECT_DIR" status -sb 2>/dev/null || echo "(git unavailable)"
  echo ""
  # docs/NOW.md (or NOW.md at the root) is the repository's pointer file for
  # what is in flight. session-context.sh injects it at session start, and the
  # snapshot carries the same file through a compaction. It replaced the first
  # ten open TODO.md items in file order. Measured 2026-11-28: those were the ten
  # OLDEST items of a 4,689-line file, four of them in a layer marked dormant,
  # and a session's post-compaction context opened on exactly that list. Under
  # pipefail, `grep | head -10 || echo "(none found)"` also ended it with a false
  # "(none found)" whenever head closed the pipe first (3 of 5 runs).
  echo "## Current Work"
  _root=$(clade_git -C "$PROJECT_DIR" rev-parse --show-toplevel 2>/dev/null || echo "$PROJECT_DIR")
  _now=""
  for _rel in docs/NOW.md NOW.md; do
    if [ -f "$_root/$_rel" ]; then _now="$_rel"; break; fi
  done
  if [ -n "$_now" ]; then
    # The same byte budget, and the same knob, as session-context.sh.
    _budget="${CLADE_NOW_BUDGET_BYTES:-2000}"
    case "$_budget" in ''|*[!0-9]*) _budget=2000 ;; esac
    echo "From $_now — what is in flight; everything else is reference, roadmap or history:"
    head -c "$_budget" "$_root/$_now"
    _size=$(wc -c < "$_root/$_now" | tr -d ' ')
    [ "${_size:-0}" -le "$_budget" ] || printf '\n… [truncated: %s of %s bytes shown]\n' "$_budget" "$_size"
  else
    echo "(no docs/NOW.md — the conversation says what you are doing)"
  fi
  if [ -f "$PROJECT_DIR/TODO.md" ]; then
    echo ""
    echo "Backlog: TODO.md. Its open items are backlog, not the current task."
  fi
} > "$STATE_FILE"

# Only static instructions reach the summarizer. Without a parseable event
# the snapshot above still works, but we cannot rule out a subagent.
if $_main; then
  bash "${BASH_SOURCE[0]%/*}/handoff-nudge.sh" count <<<"$INPUT" >/dev/null 2>&1 || :
  echo "Compaction instructions from Clade (main thread).
Keep, in the user's own words where possible:
- the current goal and its acceptance criteria;
- every decision the user made or approved, with its reason, and every correction;
- numbers with their population and scope;
- delivery state: repository or directory, branch, PR number, merged or not,
  deployed or not, and what is still untested;
- paths of files created or changed, and the next step.
Drop command output, poll and status-check results, and file contents that are
on disk (name the path instead). Keep a failed approach as one line: what
failed and why. Work the user has not asked for in this session is out of scope."
fi
