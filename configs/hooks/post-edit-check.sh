#!/usr/bin/env bash
# post-edit-check.sh — Auto type-check / lint after file edits.
# exists-for: no incident recorded (added 2026-02-18 in 5e9103b); need: type-check or lint the edited file in the background and wake Claude only on findings; since 2026-12-08 also gate scripts, evidence and templates recorded only under /tmp, a scratchpad or ~/Library/Caches and lost at a reboot, in at least 14 mined agent memories · retire-when: an ablation shows sessions leave no more type or lint errors, and no memory or handoff cites an ephemeral path, without it
# Triggered by PostToolUse on Edit|Write, wired asyncRewake (which implies async).
#
# Supported: TypeScript, Python, Rust, Go, Swift, Kotlin/Java, LaTeX
# Also, for any file: a memory, handoff, STATUS or .claude/ record that cites a
# path a reboot or an OS cleanup deletes, and a unit or compose file that binds
# one (lib/ephemeral-path.sh). Warn only, like everything here.
#
# Delivery contract (asyncRewake, Claude Code >=2.1): the check can take up to
# 180s so it must not block the turn, but a background hook has no channel back
# into the turn either — its stdout is discarded, which is why the old
# {"systemMessage": ...} output never reached anyone. asyncRewake bridges both:
# the hook runs in the background and, ONLY on exit code 2, Claude is woken with
# the hook's stderr as a system reminder.
#
# So: findings → stderr + exit 2. Clean → no output, exit 0 (never wake Claude).

LIBDIR="$(cd "$(dirname "$0")" && pwd)/lib"
source "$LIBDIR/typecheck.sh"

INPUT=$(cat)
FILE_PATH=$(echo "$INPUT" | jq -r '.tool_input.file_path // empty')

if [[ -z "$FILE_PATH" ]]; then
  exit 0
fi

# Every finding accumulates into one message: asyncRewake fires a single wake per
# run, so emitting them separately would silently drop whichever came second.
FINDINGS=""

add_finding() {
  FINDINGS="${FINDINGS:+$FINDINGS

}$1"
}

# pe_done — the one way out: silent exit 0 when clean, so asyncRewake does not
# wake Claude, or the findings on stderr and exit 2.
pe_done() {
  [[ -z "$FINDINGS" ]] && exit 0
  printf '%s\n' "$FINDINGS" >&2
  exit 2
}

# ─── A record that cites a path a reboot deletes ──────────────────────
# Before the project check below, on purpose: a memory file lives under
# ~/.claude, outside every project, and is the file this is for. It reads the
# text the tool wrote, never the file, so it needs no containment.
source "$LIBDIR/ephemeral-path.sh" 2>/dev/null
# Every git call goes through clade_git: never the repository's core.fsmonitor helper (lib/clade-git.sh).
# shellcheck source=SCRIPTDIR/lib/clade-git.sh
source "$LIBDIR/clade-git.sh" 2>/dev/null
declare -F clade_git >/dev/null || clade_git() { command git -c core.fsmonitor=false "$@"; }
if declare -F eph_edit_finding >/dev/null; then
  _eph=$(eph_edit_finding "$FILE_PATH" "$INPUT")
  [[ -n "$_eph" ]] && add_finding "$_eph"
fi

PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$(pwd)}"
cd "$PROJECT_DIR" 2>/dev/null || pe_done

# ─── The edit has to be one this project owns ─────────────────────────
# The hook used to type-check whatever `file_path` named, with the PROJECT as
# cwd. A scratch probe written to /tmp that imports a repository module then
# failed on the import every single time, and every failure woke the session
# with a finding about a file the project does not contain. Observed three
# times in one session on 2026-09-08, each one an interruption carrying
# nothing. A nonexistent path was worse than useless: `mypy: can't read file`
# was reported under the heading "Type-check errors after editing", which is a
# false statement about the code.
#
# Same shape as the guardian defect fixed the day before — the input was
# matched and never classified. `pwd -P` rather than `realpath -m`, because
# shipped hooks target bash 3.2 and a BSD userland.
case "$FILE_PATH" in
  /*) _abs="$FILE_PATH" ;;
  *)  _abs="$PROJECT_DIR/$FILE_PATH" ;;
esac
[[ -f "$_abs" ]] || pe_done
_proj_real=$(cd "$PROJECT_DIR" 2>/dev/null && pwd -P) || pe_done
_file_dir=$(cd "$(dirname "$_abs")" 2>/dev/null && pwd -P) || pe_done
case "$_file_dir/" in
  "$_proj_real"/*) : ;;
  *) pe_done ;;
esac

# ─── Check the file from its own checkout ─────────────────────────────
# A git worktree nested in the project (.claude/worktrees/<name>/, where
# Workflow agents work) is another checkout of the same package. Checked from
# the project root, mypy resolved `import <package>` to the project's own copy,
# so a function the worktree had just added read as "Module has no attribute":
# the same five false findings woke one session six times on 2026-11-04 while
# the worktree's code was correct. Run from the file's git toplevel instead;
# the commit reminder below then counts that checkout's edits, which are the
# ones its agent can commit.
_file_top=$(clade_git -C "$_file_dir" rev-parse --show-toplevel 2>/dev/null) || _file_top=""
if [[ -n "$_file_top" ]]; then
  _file_top_real=$(cd "$_file_top" 2>/dev/null && pwd -P) || _file_top_real=""
  if [[ -n "$_file_top_real" && "$_file_top_real" != "$_proj_real" ]]; then
    cd "$_file_top_real" 2>/dev/null || pe_done
    FILE_PATH="$_abs"
  fi
fi

# ─── Type check ───
RESULT=$(run_typecheck_for_file "$FILE_PATH" 2>&1)
EXIT_CODE=$?

if [[ $EXIT_CODE -ne 0 ]] && [[ -n "$RESULT" ]]; then
  add_finding "Type-check errors after editing $FILE_PATH:
$RESULT"
fi

# ─── Commit reminder ───
UNCOMMITTED_COUNT=$(clade_git diff --name-only HEAD 2>/dev/null | wc -l | xargs)
# Outside a git repo `git diff` prints nothing, so wc yields 0 — but default
# anyway: an empty operand makes the [[ -ge ]] below a syntax error, not a skip.
UNCOMMITTED_COUNT=${UNCOMMITTED_COUNT:-0}
# Threshold 2 was survivable when this finding went out as a systemMessage that
# nobody received. On the asyncRewake path every finding INTERRUPTS the turn, and
# ordinary work sits above 2 uncommitted files almost permanently — that would
# wake Claude on literally every edit and train it to ignore the channel. The
# nudge only earns an interruption once the working tree is genuinely sprawling;
# routine "commit small and often" pressure belongs to stop-check.sh, which
# already gates on uncommitted work at Stop with session-scoped attribution.
COMMIT_REMINDER_THRESHOLD=${COMMIT_REMINDER_THRESHOLD:-15}

if [[ "$UNCOMMITTED_COUNT" -ge "$COMMIT_REMINDER_THRESHOLD" ]] && [[ "$UNCOMMITTED_COUNT" -gt 0 ]]; then
  add_finding "⚠ $UNCOMMITTED_COUNT files edited without commit — run: committer \"type: desc\" file1 file2"
fi

pe_done
