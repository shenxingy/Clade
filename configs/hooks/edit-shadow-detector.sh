#!/usr/bin/env bash
# edit-shadow-detector.sh — Track files Claude edits, for correction PAIRING.
# exists-for: no incident recorded (added 2026-02-25 in 2e9b184); need: a per-session log of the files Claude wrote, so a revert or correction can be paired with the files behind it · retire-when: revert-detector.sh and correction-detector.sh both stop reading the shadow (lib/correction-pair.sh)
# Triggered by PostToolUse on Edit|Write (async — data only, output unused),
# and on Bash: PreToolUse (sync, so the snapshot exists before the command
# runs), then PostToolUse or, for a command that exited non-zero,
# PostToolUseFailure (both async; Claude Code fires only the second for a failed
# call, so `sed -i f && make test` with a red test still wrote f). A Bash hook is not told which files the
# command wrote, so the Pre run saves the repository's dirty state and the Post
# run records the paths whose state changed (lib/correction-pair.sh, "Bash-side
# writes", for what that can and cannot see).
#
# Records each file Claude writes to a session-scoped shadow log. revert-detector
# and correction-detector read this log to recover the "AI did X → it got
# rejected" pair (which files a git revert threw away / which files the user is
# correcting). See lib/correction-pair.sh for the shared helpers and the gate.
#
# Fail-open: errors are silently ignored.

INPUT=$(cat)
FILE_PATH=$(echo "$INPUT" | jq -r '.tool_input.file_path // empty' 2>/dev/null)
TOOL=""
if [[ -z "$FILE_PATH" ]]; then
  # One jq for every field the Bash branch needs: its PreToolUse run is sync.
  # \x1f, not a tab: IFS whitespace would merge an empty field away.
  IFS=$'\x1f' read -r TOOL EVENT TOOL_USE_ID HOOK_CWD SID < <(printf '%s' "$INPUT" \
    | jq -r '[.tool_name, .hook_event_name, .tool_use_id, .cwd, .session_id]
             | map(. // "" | tostring) | join("\u001f")' 2>/dev/null)
  [[ "$TOOL" == "Bash" ]] || exit 0
fi

LIBDIR="$(cd "$(dirname "$0")" && pwd)/lib"
source "$LIBDIR/correction-pair.sh" 2>/dev/null || true
# Every git call goes through clade_git: never the repository's core.fsmonitor helper (lib/clade-git.sh).
# shellcheck source=SCRIPTDIR/lib/clade-git.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib/clade-git.sh" 2>/dev/null
declare -F clade_git >/dev/null || clade_git() { command git -c core.fsmonitor=false "$@"; }

# lib/correction-pair.sh derives this from lib/runtime-dir.sh: a per-user
# scratch root, not a fixed /tmp path another account can own. Empty means no
# usable root — record nothing rather than write somewhere unowned.
SHADOW_DIR="${CP_SHADOW_DIR:-}"
[[ -z "$SHADOW_DIR" ]] && exit 0
mkdir -p "$SHADOW_DIR" 2>/dev/null

# Session-scoped key: canonical session_id (correlates across hook types), with a
# $PPID fallback for older Claude Code that doesn't pass session_id.
if declare -f cp_session_key >/dev/null 2>&1; then
  if [[ "$TOOL" == "Bash" ]]; then
    SESSION_KEY=$(cp_key_for_sid "$SID")
  else
    SESSION_KEY=$(cp_session_key "$INPUT")
  fi
  SHADOW_FILE=$(cp_shadow_file "$SESSION_KEY")
else
  SHADOW_FILE="$SHADOW_DIR/session-pid-$PPID.jsonl"
fi

TIMESTAMP=$(date -u +%Y-%m-%dT%H:%M:%SZ)
if [[ "$TOOL" == "Bash" ]]; then
  declare -f cp_dirty_state >/dev/null 2>&1 || exit 0
  # Without an id, concurrent Bash calls would share one snapshot; "noid" still
  # pairs a serial Pre with its Post.
  SNAP=$(cp_snapshot_file "$SESSION_KEY" "${TOOL_USE_ID:-noid}") || exit 0
  case "$EVENT" in
    PreToolUse)
      rm -f "$SNAP" 2>/dev/null
      TOP=$(clade_git -C "${HOOK_CWD:-${CLAUDE_PROJECT_DIR:-$PWD}}" rev-parse --show-toplevel 2>/dev/null) || exit 0
      [[ -n "$TOP" ]] || exit 0
      # A main checkout with linked worktrees is one several sessions start in
      # and write to: the diff would credit their writes to this one, and git
      # status runs twice per Bash call for it. A linked worktree has a .git
      # file, not a directory, so its writes are still recorded.
      [[ -d "$TOP/.git/worktrees" ]] && exit 0
      # An incomplete state writes no snapshot, so the Post run records nothing.
      STATE=$(cp_dirty_state "$TOP") || exit 0
      { printf 'top\t%s\n' "$TOP"; if [[ -n "$STATE" ]]; then printf '%s\n' "$STATE"; fi; } \
        > "$SNAP.$$" 2>/dev/null && mv -f "$SNAP.$$" "$SNAP" 2>/dev/null
      rm -f "$SNAP.$$" 2>/dev/null
      exit 0
      ;;
    PostToolUse|PostToolUseFailure)
      [[ -f "$SNAP" ]] || exit 0
      TOP=$(head -n 1 "$SNAP" 2>/dev/null); TOP="${TOP#top	}"
      if [[ -n "$TOP" ]] && STATE=$(cp_dirty_state "$TOP"); then
        CHANGED=$(printf '%s\n' "$STATE" | cp_changed_paths "$SNAP" | awk 'NF')
      else
        CHANGED=""
      fi
      rm -f "$SNAP" 2>/dev/null
      # One command that changes more paths than this (a formatter, codegen, an
      # install) is not a targeted write, and it would push every Edit|Write
      # record out of the window the readers take (cp_recent_files reads the
      # last 80 records).
      if [[ -n "$CHANGED" && $(printf '%s\n' "$CHANGED" | wc -l) -le ${CP_BASH_SHADOW_MAX:-20} ]]; then
        printf '%s\n' "$CHANGED" | jq -Rc --arg ts "$TIMESTAMP" \
          '{timestamp: $ts, file: ., via: "bash"}' >> "$SHADOW_FILE" 2>/dev/null
      fi
      ;;
    *) exit 0 ;;
  esac
else
  jq -nc \
    --arg ts "$TIMESTAMP" \
    --arg file "$FILE_PATH" \
    '{timestamp: $ts, file: $file}' >> "$SHADOW_FILE" 2>/dev/null
fi

# Clean up shadow files older than 8 hours, and the snapshot of any Bash call
# that never reached PostToolUse (refused by a guard, or interrupted).
find "$SHADOW_DIR" -maxdepth 1 \( -name "session-*.jsonl" -o -name "pre-*.snap" \) \
  -mmin +480 -delete 2>/dev/null

# One-time sweep of the pre-2026-09 fixed path, so shadows written before the
# move to a per-user root do not linger forever. `-user` keeps this to our own
# leftovers — the sticky bit on /tmp would refuse anything else anyway.
_LEGACY_SHADOWS="/tmp/claude-edit-shadows"
if [[ "$SHADOW_DIR" != "$_LEGACY_SHADOWS" && -d "$_LEGACY_SHADOWS" ]]; then
  find "$_LEGACY_SHADOWS" -maxdepth 1 -user "${EUID:-$(id -u)}" \
    -name "session-*.jsonl" -mmin +480 -delete 2>/dev/null
fi

exit 0
