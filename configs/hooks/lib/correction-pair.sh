#!/usr/bin/env bash
# correction-pair.sh — shared helpers for the correction-PAIRING pipeline.
#
# Captures the "AI did X → it got rejected" pair across three hooks so a rule is
# grounded in the real rejected change, not just the user's words:
#
#   edit-shadow-detector (PostToolUse, async) records files Claude writes —
#                         through Edit|Write, or through Bash (a PreToolUse
#                         snapshot, then a diff; see "Bash-side writes" below)
#   revert-detector       (PreToolUse,  async) cross-refs the shadow on git
#                                              revert/reset → records reverted_files
#   correction-detector   (UserPromptSubmit, sync) surfaces those files when the
#                                              user types an EXPLICIT correction
#
# The gate is enforced by the wiring: the two silent-signal hooks are async (their
# output is never fed back to the model), so a bare revert stays DATA ONLY. The
# pair is only injected into context when the user actually says something wrong —
# that path runs through the sync correction-detector.
#
# Session key: prefer the canonical session_id from the hook stdin JSON; fall back
# to $PPID only when absent (older Claude Code). session_id keeps the three hooks
# correlated across event types — $PPID can differ per hook invocation.

# Shadow location: a PER-USER scratch root, never a fixed /tmp path. A fixed
# path is first-writer-wins on a shared host — measured on aries, where
# /tmp/claude-edit-shadows was owned by one account and every other account's
# appends were a silent EACCES, so correction pairing was off for everyone else.
# CP_SHADOW_DIR stays the override name: the test suites and
# session-end-cleanup.sh already read it.
_CP_LIBDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
. "$_CP_LIBDIR/runtime-dir.sh" 2>/dev/null || true
# Every git call goes through clade_git: never the repository's core.fsmonitor helper (lib/clade-git.sh).
# shellcheck source=SCRIPTDIR/clade-git.sh
source "$(dirname "${BASH_SOURCE[0]}")/clade-git.sh" 2>/dev/null
declare -F clade_git >/dev/null || clade_git() { command git -c core.fsmonitor=false "$@"; }
if [[ -z "${CP_SHADOW_DIR:-}" ]]; then
  if declare -f clade_state_dir >/dev/null 2>&1; then
    CP_SHADOW_DIR=$(clade_state_dir claude-edit-shadows 2>/dev/null) || CP_SHADOW_DIR=""
  else
    CP_SHADOW_DIR=""
  fi
fi

# cp_session_key <input_json> — echo a stable, filesystem-safe per-session key.
cp_session_key() {
  local input="$1" sid=""
  if command -v jq >/dev/null 2>&1; then
    sid=$(printf '%s' "$input" | jq -r '.session_id // empty' 2>/dev/null || true)
  fi
  cp_key_for_sid "$sid"
}

# cp_key_for_sid <session_id> — the key for an id a caller already parsed, so a
# hook that reads several fields in one jq call does not spawn a second.
cp_key_for_sid() {
  if [[ -n "$1" ]]; then
    printf '%s' "${1//[^A-Za-z0-9_-]/_}"   # session ids are uuids; sanitize anyway
  else
    printf 'pid-%s' "$PPID"
  fi
}

# cp_shadow_file <session_key> — echo the shadow log path for a session.
# Returns 1 (printing nothing) when no scratch root is available, so a caller
# can never derive "/session-<key>.jsonl" from an empty directory.
cp_shadow_file() {
  [[ -n "${CP_SHADOW_DIR:-}" ]] || return 1
  printf '%s/session-%s.jsonl' "$CP_SHADOW_DIR" "$1"
}

# Store the boundary in the same append stream as the edits. Arrival order
# also distinguishes events within a single second. It is observational:
# async shadow writes may arrive late. Never infer intent or suppress a
# correction on this evidence alone. The marker contains no user text.
cp_mark_prompt() {
  local sid file
  [[ -n "${CP_SHADOW_DIR:-}" ]] || return 0
  sid=$(printf '%s' "$1" | jq -er '
    select((.agent_id // "") == "" and (.isMeta // false) == false)
    | .session_id | strings | select(test("^[A-Za-z0-9_-]{1,160}\\z"))') || return 0
  file=$(cp_shadow_file "$sid") || return 0
  mkdir -p "$CP_SHADOW_DIR" || return 0
  printf '%s\n' '{"user_turn":true}' >> "$file"
}

# Count distinct exact path matches observed after the latest prompt in the
# same bounded window as cp_recent_files. A missing marker or corrupt input
# is unknown. Do not silently convert it to a negative observation.
cp_turn_hits() {
  local file
  [[ "$1" =~ ^[A-Za-z0-9_-]{1,160}$ ]] || return 1
  file=$(cp_shadow_file "$1") || return 1
  [[ -f "$file" ]] || return 1
  tail -n 80 "$file" | jq -cs --argjson matched "$2" '
    (map(.user_turn == true) | rindex(true)) as $start
    | if $start == null then null
      else [.[$start+1:][] | .file | strings | select(. as $f | $matched | index($f))] | unique | length end'
}

# cp_recent_files <session_key> [limit] — echo recent DISTINCT files Claude touched
# this session, most-recent last, newline-separated (default limit 10).
cp_recent_files() {
  local key="$1" limit="${2:-10}" f
  f=$(cp_shadow_file "$key")
  [[ -f "$f" ]] || return 0
  command -v jq >/dev/null 2>&1 || return 0
  # last 80 records → file paths → keep last occurrence of each (preserve order) → tail
  tail -n 80 "$f" 2>/dev/null \
    | jq -r '.file // empty' 2>/dev/null \
    | awk 'NF { seen[$0]=NR; line[NR]=$0 } END { for (i=1;i<=NR;i++) if (seen[line[i]]==i) print line[i] }' \
    | tail -n "$limit"
}

# cp_append_history <history_file> <jq_args...> — append one JSON record atomically.
#
# Why this exists: jq flushes stdout in ~4096-byte chunks, so a record larger
# than that becomes several write() calls. Two hooks appending concurrently —
# routine here, parallel sessions are the norm — can interleave between those
# calls and splice one record into another. That corrupts the JSON stream from
# that byte onward, and EVERY reader silently stops there rather than erroring:
# the observed file parsed 818 of 4096 lines and lost months of tail history.
#
# Two defences, because either alone leaves a hole:
#   1. Bound the prompt so a record is one write() even without a lock. Callers
#      pass an already-bounded prompt (see cp_bound_prompt).
#   2. flock when available. macOS ships no flock(1), so it is best-effort.
cp_append_history() {
  local hist="$1"; shift
  command -v jq >/dev/null 2>&1 || return 0
  mkdir -p "$(dirname "$hist")" 2>/dev/null || return 0

  if command -v flock >/dev/null 2>&1; then
    { flock -x 9 2>/dev/null; jq -nc "$@" >&9; } 9>>"$hist" 2>/dev/null
  else
    jq -nc "$@" >> "$hist" 2>/dev/null
  fi
}

# cp_bound_prompt <text> [max_chars] — echo text clipped to a single-write size.
# Correction learning needs the gist, not an 8 KB paste; losing the tail of one
# prompt beats losing every record written after it.
cp_bound_prompt() {
  local text="$1" max="${2:-1800}"
  if [[ ${#text} -le $max ]]; then
    printf '%s' "$text"
  else
    printf '%s… [clipped %d chars]' "${text:0:$max}" "$(( ${#text} - max ))"
  fi
}

# ─── Bash-side writes ────────────────────────────────────────────────
# The shadow used to hear only Edit|Write, so a file rewritten from the shell —
# `sed -i`, `cat > f`, `python3 - <<EOF`, `tee` — never entered it, and every
# consumer (the concrete-signal block, reverted_files, `repeat`, the domain
# classifier) was blind to exactly those files. A PostToolUse Bash hook is not
# told which files a command wrote, so edit-shadow-detector.sh takes the dirty
# state of the repository before the command (PreToolUse, sync) and again after
# it (PostToolUse, async; PostToolUseFailure when the command exited non-zero,
# because Claude Code fires only that event for a failed call), and records the
# paths whose state changed.
#
# What this cannot see, by construction: a write outside the git repository at
# the hook's cwd (`cd /other/repo && sed -i …`, a file under /tmp); a re-write of
# an already-dirty file over CP_BASH_HASH_MAX_BLOCKS (fingerprinted "big", so two
# states compare equal); and a write that ends with the file back at its index
# content (that is a revert, which revert-detector.sh owns). It also skips a main
# checkout with linked worktrees (cp_shared_checkout). It can also credit
# the command with a change another process made to the same repository while
# the command ran, or that the next tool call made before this async hook ran.

# cp_shared_checkout <repo_top> — true for a main checkout that has linked
# worktrees. Sessions start there and work in the worktrees, so a git status diff
# would credit one with another's writes, at two git status runs per Bash call.
# A linked worktree has a .git file, not a directory, so it is recorded. So is a
# submodule or --separate-git-dir checkout, whose .git is a file as well. An
# entry left by a worktree folder deleted by hand counts until `git worktree prune`.
cp_shared_checkout() { [[ -d "$1/.git/worktrees" ]]; }

# cp_snapshot_file <session_key> <tool_use_id> — where a Bash call's pre-state goes.
cp_snapshot_file() {
  [[ -n "${CP_SHADOW_DIR:-}" ]] || return 1
  printf '%s/pre-%s-%s.snap' "$CP_SHADOW_DIR" "$1" "${2//[^A-Za-z0-9_-]/_}"
}

# cp_dirty_state <repo_top> — one "XY<TAB>fingerprint<TAB>absolute path" line per
# path `git status` reports (untracked files included). The fingerprint is the git
# blob id for a regular file of at most CP_BASH_HASH_MAX_BLOCKS 512-byte blocks
# (default 2048, 1 MiB), "-" for a path that no longer exists, and "big" for
# anything else, so a large dirty file is never read on every Bash call. Returns
# 1 when there are more than CP_BASH_DIRTY_MAX (default 500) dirty paths or a
# step fails: an incomplete state must not be diffed, or every path it left out
# would read as changed. --no-optional-locks keeps status from taking index.lock
# under the agent's own concurrent git commands.
cp_dirty_state() {
  local top="$1" max="${CP_BASH_DIRTY_MAX:-500}" blocks="${CP_BASH_HASH_MAX_BLOCKS:-2048}"
  local e n=0 i j=0 fp small_out hash_out
  local -a xy paths small hashes
  while IFS= read -r -d '' e; do
    # A tab or newline in a name would break the line format; skip that path.
    case "$e" in *$'\n'*|*$'\t'*) continue ;; esac
    n=$((n + 1))
    [[ $n -le $max ]] || return 1
    xy[${#xy[@]}]="${e:0:2}"
    e="${e:3}"
    paths[${#paths[@]}]="$top/${e%/}"
  done < <(clade_git -C "$top" --no-optional-locks -c core.quotePath=false status \
             --porcelain=v1 -z --untracked-files=all --no-renames \
             --ignore-submodules=all 2>/dev/null)
  [[ $n -gt 0 ]] || return 0
  # find prints each starting point at most once, in argument order, so the
  # hashable paths come back as an ordered subset of paths[].
  small_out=$(printf '%s\0' "${paths[@]}" \
    | xargs -0 sh -c 'find "$@" -prune -type f -size -"$0" -print 2>/dev/null' "$((blocks + 1))")
  if [[ -n "$small_out" ]]; then
    hash_out=$(printf '%s\n' "$small_out" \
      | clade_git -C "$top" hash-object --no-filters --stdin-paths 2>/dev/null) || return 1
    while IFS= read -r e; do small[${#small[@]}]="$e"; done <<< "$small_out"
    while IFS= read -r e; do hashes[${#hashes[@]}]="$e"; done <<< "$hash_out"
    [[ ${#small[@]} -eq ${#hashes[@]} ]] || return 1
  fi
  for ((i = 0; i < ${#paths[@]}; i++)); do
    if [[ $j -lt ${#small[@]} && "${small[$j]}" == "${paths[$i]}" ]]; then
      fp="${hashes[$j]}"; j=$((j + 1))
    elif [[ -e "${paths[$i]}" || -L "${paths[$i]}" ]]; then
      fp="big"
    else
      fp="-"
    fi
    printf '%s\t%s\t%s\n' "${xy[$i]}" "$fp" "${paths[$i]}"
  done
}

# cp_changed_paths <snapshot_file> — stdin: the cp_dirty_state after the command.
# Prints the paths the command changed: dirty now with a different fingerprint
# than before, or dirty now on the worktree side after being clean before. A
# path that went from dirty to clean is not printed (a commit or a revert), nor
# one whose only change is in the index (`git add`, `git reset --soft`).
cp_changed_paths() {
  awk -F'\t' '
    FNR == NR { if (FNR > 1) { pre[$3] = $2 }; next }
    {
      if (!($3 in pre)) { if (substr($1, 2, 1) != " ") print $3; next }
      if ($2 != pre[$3]) print $3
    }' "$1" -
}
