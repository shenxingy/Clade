#!/usr/bin/env bash
# run-tasks-parallel.sh — Execute tasks in parallel using git worktrees
#
# Usage:
#   bash scripts/run-tasks-parallel.sh tasks.txt              # Run tasks in parallel
#   bash scripts/run-tasks-parallel.sh tasks.txt --dry-run     # Preview grouping and execution plan
#   bash scripts/run-tasks-parallel.sh tasks.txt --safe        # Run WITHOUT --dangerously-skip-permissions
#
# Environment:
#   MAX_WORKERS=3     — Max concurrent tasks (default: 3)
#   WORKTREE_BASE=    — Base dir for worktrees (default: ../.worktrees-<repo>)
#
# Features:
#   - Parallel execution via git worktrees (each task gets its own working copy)
#   - Simple conflict detection: tasks touching the same files run serially
#   - One batch per shared Git repository. Exit 75 if busy. Dry runs do not lock.
#   - Auto-merge results back to main branch
#   - Falls back to serial on merge conflicts

set -uo pipefail

if [[ "${BASH_VERSINFO[0]}" -lt 4 ]]; then
  # Try homebrew bash on macOS
  if [[ -x /opt/homebrew/bin/bash ]]; then
    exec /opt/homebrew/bin/bash "$0" "$@"
  elif [[ -x /usr/local/bin/bash ]]; then
    exec /usr/local/bin/bash "$0" "$@"
  else
    echo "ERROR: bash 4+ required. Install with: brew install bash" >&2
    exit 1
  fi
fi

TASK_FILE="${1:?Usage: run-tasks-parallel.sh <task-file> [--dry-run|--safe]}"
MODE="${2:-}"
MAX_WORKERS="${MAX_WORKERS:-3}"
TIMESTAMP=$(date +%Y%m%d-%H%M%S)
LOG_DIR="logs/claude-tasks"
PROGRESS_FILE="$LOG_DIR/${TIMESTAMP}-progress"

DEFAULT_TIMEOUT=1800
DEFAULT_RETRIES=2
VERIFY_TIMEOUT="${VERIFY_TIMEOUT:-600}"   # cap on a task's verify: command

CLAUDE_FLAGS="--dangerously-skip-permissions"
if [[ "$MODE" == "--safe" ]]; then
  CLAUDE_FLAGS=""
fi

if [[ ! -f "$TASK_FILE" ]]; then
  echo "Error: Task file '$TASK_FILE' not found"
  exit 1
fi

if ! git rev-parse --is-inside-work-tree &>/dev/null; then
  echo "Error: Must be in a git repo for parallel execution (needs worktrees)"
  exit 1
fi

# Allow launching claude -p from within a Claude Code session
unset CLAUDECODE 2>/dev/null || true

mkdir -p "$LOG_DIR"

# ─── Shared library ───────────────────────────────────────────────────
# Parsing, timeout diagnostics and the worker runner are shared with
# run-tasks.sh. Sourced AFTER the globals above because it reads TASK_FILE,
# CLAUDE_FLAGS and DEFAULT_RETRIES. Fail hard rather than fall through: these
# run unattended under loop-runner.sh, and a silently missing library
# reproduces exactly the silent-success class run_claude_task's setsid comment
# calls CRITICAL.
_SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ ! -f "$_SELF_DIR/run_tasks_common.sh" ]]; then
  echo "Error: run_tasks_common.sh not found beside $0" >&2
  exit 1
fi
# shellcheck source=run_tasks_common.sh
. "$_SELF_DIR/run_tasks_common.sh"

MAIN_BRANCH=$(git rev-parse --abbrev-ref HEAD)
REPO_ROOT=$(git rev-parse --show-toplevel)
REPO_NAME=$(basename "$REPO_ROOT")
WORKTREE_BASE="${WORKTREE_BASE:-$(dirname "$REPO_ROOT")/.worktrees-${REPO_NAME}}"
# Where the checkpoint hook keeps each task's per-write snapshots, named by task and run
# like the branch: a merge in this run must not remove an earlier run's failed task.
SHADOW_BASE="${CLADE_WORKER_SHADOW_DIR_BASE:-$REPO_ROOT/$LOG_DIR/shadow}"

# ─── Task parsing (shared with run-tasks.sh via run_tasks_common.sh) ─
# is_new_format, get_task_field, get_task_model, get_task_retries,
# get_task_prompt_new and get_task_name come from run_tasks_common.sh.

count_tasks() {
  if is_new_format; then
    # Count only tasks with non-empty body (skip trailing ===TASK=== with no content)
    awk '
      /^===TASK===$/ { if (has_body) valid++; has_body=0; in_meta=1; next }
      in_meta && /^---$/ { in_meta=0; next }
      !in_meta && NF { has_body=1 }
      END { if (has_body) valid++; print valid+0 }
    ' "$TASK_FILE"
  else
    grep -cvE '^[[:space:]]*(#|$)' "$TASK_FILE"
  fi
}

# Format dispatch stays here: get_task_name (run_tasks_common.sh) resolves
# this name in the caller at call time, so each runner keeps its own legacy
# path. `grep -c` prints a COUNT, not lines — the -c here fed a worker the
# literal task count as its prompt for every legacy-format file.
get_task_prompt() {
  local n="$1"
  if is_new_format; then
    get_task_prompt_new "$n"
  else
    grep -vE '^[[:space:]]*(#|$)' "$TASK_FILE" | sed -n "${n}p"
  fi
}

# Model-aware per-task timeout. Deliberately NOT shared: run-tasks.sh's
# get_task_timeout is the flat $DEFAULT_TIMEOUT, and unifying the two is a
# timeout decision with a real consequence, not part of a de-duplication move.
get_task_timeout() {
  local explicit
  explicit=$(get_task_field "$1" "timeout" "")
  if [[ -n "$explicit" ]]; then
    echo "$explicit"
    return
  fi
  # Model-aware defaults: haiku=15min, sonnet=30min, opus=60min
  case "$(get_task_model "$1")" in
    haiku)  echo 900  ;;
    opus)   echo 3600 ;;
    *)      echo 1800 ;;
  esac
}

# ─── Conflict detection ──────────────────────────────────────────────
# Default: parallel. Only serialize on explicit depends_on: or OWN_FILES: overlap.
# The worktree merge-conflict → serial-retry mechanism handles rare actual conflicts.

extract_own_files() {
  # Only match explicit OWN_FILES: declarations, not file-like strings in prose
  local task_idx="$1"
  get_task_field "$task_idx" "OWN_FILES" "" | tr ',' '\n' | sed 's/^[[:space:]]*//;s/[[:space:]]*$//' | grep -v '^$' | sort -u
}

get_task_depends_on() {
  get_task_field "$1" "depends_on" ""
}

detect_conflicts() {
  local total
  total=$(count_tasks)

  # Collect OWN_FILES and depends_on for each task
  unset TASK_OWN_FILES TASK_DEPS
  declare -gA TASK_OWN_FILES=()
  declare -gA TASK_DEPS=()

  for i in $(seq 1 "$total"); do
    TASK_OWN_FILES[$i]=$(extract_own_files "$i")
    TASK_DEPS[$i]=$(get_task_depends_on "$i")
  done

  # Build conflict groups: only serialize on explicit depends_on or OWN_FILES overlap
  unset GROUPS ASSIGNED
  declare -ga GROUPS=()
  declare -gA ASSIGNED=()

  local group_idx=0

  for i in $(seq 1 "$total"); do
    if [[ -n "${ASSIGNED[$i]:-}" ]]; then continue; fi

    local group="$i"
    ASSIGNED[$i]=$group_idx

    for j in $(seq $((i + 1)) "$total"); do
      if [[ -n "${ASSIGNED[$j]:-}" ]]; then continue; fi

      local conflict=false

      # Source 1: explicit depends_on declaration
      local deps_j="${TASK_DEPS[$j]:-}"
      if [[ -n "$deps_j" ]]; then
        for dep in $deps_j; do
          if [[ "$dep" == "$i" ]]; then
            conflict=true
            break
          fi
        done
      fi

      # Source 2: OWN_FILES overlap (both tasks must declare OWN_FILES)
      if ! $conflict; then
        local files_i="${TASK_OWN_FILES[$i]:-}"
        local files_j="${TASK_OWN_FILES[$j]:-}"
        if [[ -n "$files_i" && -n "$files_j" ]]; then
          while IFS= read -r f; do
            [[ -z "$f" ]] && continue
            if grep -qF -- "$f" <<<"$files_j"; then
              conflict=true
              break
            fi
          done <<< "$files_i"
        fi
      fi

      if $conflict; then
        group="$group $j"
        ASSIGNED[$j]=$group_idx
      fi
    done

    GROUPS+=("$group")
    group_idx=$((group_idx + 1))
  done
}

# ─── Timeout + cleanup helpers ───────────────────────────────────────
# record_task_start_state, cleanup_escaped_processes, collect_diagnostics,
# analyze_timeout and run_claude_task live in run_tasks_common.sh, sourced
# above — they were byte-identical copies of run-tasks.sh's.

# ─── Progress tracking (atomic with flock) ────────────────────────────

update_progress() {
  local status="$1" current="${2:-0}" total="${3:-0}" success="${4:-0}" failed="${5:-0}"
  local _lock_file="$PROGRESS_FILE.held"
  (
    # Cross-platform file locking
    if command -v flock &>/dev/null; then
      flock -x 200
    else
      # No flock (macOS): spin on an O_EXCL create (see the worktree lock).
      until ( set -C; : > "$_lock_file" ) 2>/dev/null; do sleep 0.1; done
      trap "rm -f '$_lock_file'" EXIT
    fi
    cat > "$PROGRESS_FILE" <<EOF
TIMESTAMP=$TIMESTAMP
CURRENT=$current
TOTAL=$total
SUCCESS=$success
FAILED=$failed
SKIPPED=0
STATUS=$status
MODE=parallel
MAX_WORKERS=$MAX_WORKERS
TASK_FILE=$TASK_FILE
LOG_DIR=$LOG_DIR
EOF
  ) 200>"$PROGRESS_FILE.lock"
}

# ─── Worktree env bootstrap ───────────────────────────────────────────
# Heavy env dirs (.venv, node_modules) are gitignored, so a fresh worktree
# lacks them — a worker there cannot run `.venv/bin/python -m pytest` at all.
# Order: the project's optional 'Env bootstrap:' command (from CLAUDE.md)
# runs first, then any env dir the worktree still lacks is symlinked from
# the main checkout (absolute paths). Every step warns and continues on
# failure — a worker without env is the pre-bootstrap status quo, so env
# setup must never fail the task spawn.

get_env_bootstrap_cmd() {
  # Optional '- Env bootstrap: <command>' line in the project CLAUDE.md.
  # Template placeholders ([...]) and N/A are treated as absent.
  local claude_md="$REPO_ROOT/CLAUDE.md" cmd
  [[ -f "$claude_md" ]] || return 0
  cmd=$(sed -n 's/^[-*[:space:]]*Env bootstrap:[[:space:]]*//p' "$claude_md" | head -1)
  case "$cmd" in
    ""|"N/A"|"["*) return 0 ;;
  esac
  echo "$cmd"
}

# Symlinks created in the current worktree. They MUST be removed before the
# post-task auto-commit: gitignore patterns with trailing slashes (`.venv/`,
# `node_modules/` — the common style) match directories only, NOT symlinks,
# so `git add -A` would commit the links and the merge would replace the main
# checkout's real env dir with a symlink pointing at itself.
_ENV_LINKS_CREATED=""

bootstrap_worktree_env() {
  local task_idx="$1" wt_dir="$2" log_file="$3"
  _ENV_LINKS_CREATED=""

  # 1. Project-defined bootstrap first; dirs it creates are left untouched
  #    by the symlink pass below (so it can replace the symlinks entirely).
  local bootstrap_cmd
  bootstrap_cmd=$(get_env_bootstrap_cmd)
  if [[ -n "$bootstrap_cmd" ]]; then
    echo "[$task_idx] Env bootstrap: $bootstrap_cmd"
    if ! (cd "$wt_dir" && _timeout 300 bash -c "$bootstrap_cmd") >> "$log_file" 2>&1; then
      echo "[$task_idx] WARNING: Env bootstrap failed (continuing without it — see log)"
    fi
  fi

  # 2. Symlink heavy env dirs from the main checkout, at repo root and one
  #    level down (e.g. orchestrator/.venv). Skip anything the worktree
  #    already has — never clobber a bootstrap-created or checked-in dir.
  local src rel target
  while IFS= read -r src; do
    [[ -z "$src" ]] && continue
    rel="${src#"$REPO_ROOT"/}"
    target="$wt_dir/$rel"
    if [[ -e "$target" || -L "$target" ]]; then
      continue
    fi
    mkdir -p "$(dirname "$target")" 2>/dev/null || true
    if ln -s "$src" "$target" 2>/dev/null; then
      echo "[$task_idx] Linked env: $rel → main checkout"
      _ENV_LINKS_CREATED+="$target"$'\n'
    else
      echo "[$task_idx] WARNING: could not symlink $rel into worktree (continuing)"
    fi
  done < <(find "$REPO_ROOT" -maxdepth 2 -name .git -prune -o \
             -type d \( -name .venv -o -name node_modules \) -prune -print 2>/dev/null)

  return 0
}

remove_env_links() {
  # Drop bootstrap-created symlinks so the auto-commit can't pick them up.
  local link
  while IFS= read -r link; do
    [[ -n "$link" && -L "$link" ]] && rm -f "$link"
  done <<< "$_ENV_LINKS_CREATED"
  _ENV_LINKS_CREATED=""
  return 0
}

# ─── Verify-after-timeout ────────────────────────────────────────────
# A worker that wrote a passing change and then overran its timeout used to
# lose it: the retry ran `git checkout . && git clean -fd`, and after the last
# attempt the task was PERMANENTLY FAILED without the worktree ever being
# looked at, although a run cancelled at its wall-clock ceiling can already
# hold a passing patch (TODO.md cites field data on this, arXiv:2609.11987).
# So a task may name `verify: <command>`; on a timeout it runs in the worktree
# before any reset, and only its exit status decides whether the work is kept.

get_task_verify() {
  local v
  v=$(get_task_field "$1" "verify" "")
  [[ -n "$v" ]] || v=$(get_task_field "$1" "VERIFY" "")
  echo "$v"
}

# True when the worktree holds work: commits past the branch point, or any
# tracked/untracked change other than the env symlinks bootstrap created.
worktree_has_work() {
  local wt_dir="$1" line path link skip ahead
  ahead=$(git -C "$wt_dir" rev-list --count "$MAIN_BRANCH..HEAD" 2>/dev/null)
  [[ "${ahead:-0}" -gt 0 ]] && return 0
  while IFS= read -r line; do
    [[ -z "$line" ]] && continue
    path="${line:3}"; path="${path%/}"
    skip=false
    while IFS= read -r link; do
      [[ -n "$link" && "$path" == "${link#"$wt_dir"/}" ]] && { skip=true; break; }
    done <<< "$_ENV_LINKS_CREATED"
    $skip || return 0
  done < <(git -C "$wt_dir" status --porcelain 2>/dev/null)
  return 1
}

# Runs the task's verify command in its worktree. Returns 0 only when the
# task names one, the worktree holds work, and the command exits 0.
verify_after_timeout() {
  local task_idx="$1" wt_dir="$2" log_file="$3" verify_cmd rc=0
  verify_cmd=$(get_task_verify "$task_idx")
  [[ -n "$verify_cmd" ]] || return 1
  if ! worktree_has_work "$wt_dir"; then
    echo "[$task_idx] Timed out with no changes in the worktree — nothing to verify"
    return 1
  fi
  echo "[$task_idx] Timed out with changes — running verify before any reset: $verify_cmd"
  echo "=== Verify after timeout: $verify_cmd ===" >> "$log_file"
  (cd "$wt_dir" && _timeout "$VERIFY_TIMEOUT" bash -c "$verify_cmd") < /dev/null >> "$log_file" 2>&1 || rc=$?
  echo "=== Verify exit: $rc ===" >> "$log_file"
  if [[ $rc -ne 0 ]]; then
    echo "[$task_idx] Verify failed after timeout (exit $rc) — discarding as before"
    return 1
  fi
  return 0
}

# ─── Worker: execute one task in a worktree ───────────────────────────

run_task_in_worktree() {
  local task_idx="$1"
  local task_name task_prompt model task_timeout max_retries
  task_name=$(get_task_name "$task_idx")
  task_prompt=$(get_task_prompt "$task_idx")
  model=$(get_task_model "$task_idx")
  task_timeout=$(get_task_timeout "$task_idx")
  max_retries=$(get_task_retries "$task_idx")
  max_attempts=$((max_retries + 1))

  local wt_dir="$WORKTREE_BASE/task-${task_idx}"
  local log_file="$REPO_ROOT/$LOG_DIR/${TIMESTAMP}-task-${task_idx}.log"

  echo "[$task_idx] Starting: $task_name [$model]"

  # Keep the lock out of bootstraps and workers that can detach long jobs.
  # Give the worker a usable env (symlinked .venv/node_modules, optional
  # project bootstrap). Best-effort by design — never blocks the spawn.
  bootstrap_worktree_env "$task_idx" "$wt_dir" "$log_file" 9>&-

  # Arm the per-attempt checkpoint. worker-checkpoint.sh has existed and been
  # tested since it was written, and it was INERT everywhere that matters: its
  # only setter was orchestrator/worker.py, in the layer docs/layers.json marks
  # dormant. So the terminal path — the one actually used — kept no record of a
  # worker's intermediate states, and "correct at call 14, wrong at 15" was
  # unrecoverable because the worktree is force-removed below. The shadow repo
  # lives OUTSIDE the worktree so its index never contends with the worker's own
  # commits, and it survives cleanup_worktree; a clean merge removes it.
  export_worker_task_id "$task_idx"
  export CLADE_WORKER_WORKTREE="$wt_dir"
  export CLADE_WORKER_SHADOW_DIR="$SHADOW_BASE/task-${task_idx}-${TIMESTAMP}.git"

  local succeeded=false verified_after_timeout=false
  for attempt in $(seq 1 "$max_attempts"); do
    if [[ $attempt -gt 1 ]]; then
      # Exponential backoff on timeout (like TCP congestion control)
      task_timeout=$(( task_timeout * 3 / 2 ))
      echo "[$task_idx] Retry $attempt/$max_attempts (timeout: ${task_timeout}s)..."
      # Reset worktree on retry (git clean -fd also strips the env symlinks —
      # they're untracked, not ignored — so bootstrap again afterwards)
      (cd "$wt_dir" && git checkout . && git clean -fd) 2>/dev/null
      bootstrap_worktree_env "$task_idx" "$wt_dir" "$log_file" 9>&-
    fi

    record_task_start_state

    local exit_code=0
    echo "$task_prompt" | run_claude_task "$model" "$task_timeout" "$log_file" "$wt_dir" 9>&- || exit_code=$?

    if [[ $exit_code -eq 124 ]]; then
      echo "[$task_idx] Timed out (attempt $attempt/$max_attempts)"
      cleanup_escaped_processes "$task_name"
      # Before analyze_timeout, the next attempt's reset or PERMANENTLY FAILED:
      # a passing verify turns this timeout into a success with the work kept.
      if verify_after_timeout "$task_idx" "$wt_dir" "$log_file" 9>&-; then
        verified_after_timeout=true
        echo "[$task_idx] Verified after timeout — keeping the work"
        echo "=== Verified after timeout: work kept ===" >> "$log_file"
        exit_code=0
      else
        analyze_timeout "$task_name" "$task_timeout" "$log_file"
      fi
    fi

    if [[ $exit_code -eq 0 ]]; then
      succeeded=true
      # Commit changes in worktree (env symlinks removed first — trailing-slash
      # gitignore patterns don't cover symlinks, so add -A would stage them)
      remove_env_links
      (cd "$wt_dir" && git add -A && git diff --cached --quiet) 2>/dev/null
      if [[ $? -ne 0 ]]; then
        (cd "$wt_dir" && git commit -m "batch: $task_name" --no-verify) 2>/dev/null
      fi
      break
    elif [[ $exit_code -eq 124 ]]; then
      :  # timed out, verify absent or failed: reported above; retry resets
    else
      echo "[$task_idx] Failed with exit $exit_code (attempt $attempt/$max_attempts)"
    fi
  done

  if $succeeded; then
    if $verified_after_timeout; then
      echo "[$task_idx] SUCCESS (verified after timeout): $task_name"
    else
      echo "[$task_idx] SUCCESS: $task_name"
    fi
    return 0
  else
    echo "[$task_idx] PERMANENTLY FAILED: $task_name"
    return 1
  fi
}

# Sets MERGE_RESULT to what the merge carried — `changed` or `unchanged` — for
# record_task_outcome. A branch with commits but no content difference from
# the merge base (an empty commit) is unchanged: it did nothing.
merge_worktree() {
  local task_idx="$1"
  local branch_name="batch/task-${task_idx}-${TIMESTAMP}"
  local wt_dir="$WORKTREE_BASE/task-${task_idx}"
  MERGE_RESULT=unchanged

  # Check if branch has commits ahead of main
  local ahead
  ahead=$(git rev-list --count "$MAIN_BRANCH".."$branch_name" 2>/dev/null)
  if [[ "${ahead:-0}" -eq 0 ]]; then
    cleanup_worktree "$task_idx"
    return 0
  fi
  if ! git diff --quiet "$MAIN_BRANCH...$branch_name" 2>/dev/null; then
    MERGE_RESULT=changed
  fi

  echo "Merging task $task_idx..."
  if git merge --no-edit "$branch_name" 2>/dev/null; then
    echo "Merged task $task_idx successfully"
    cleanup_worktree "$task_idx"
    # Merged work needs no answer to "when did it go wrong". Every other task keeps its checkpoints.
    local shadow="$SHADOW_BASE/task-${task_idx}-${TIMESTAMP}.git"
    [[ -d "$shadow" ]] && rm -rf -- "$shadow"
    return 0
  else
    echo "MERGE CONFLICT for task $task_idx — aborting merge, running serially"
    git merge --abort 2>/dev/null
    cleanup_worktree "$task_idx" conflict
    return 1
  fi
}

# `keep` as the second argument preserves the branch under clade/kept/ instead of
# deleting it. The failure, conflict and unknown paths all used to call this with
# no argument, so a merge conflict or a failed task left NOTHING: the worktree was
# force-removed and the branch -D'd in the same breath, and the only artefact a
# post-mortem could have used was gone before anyone knew there was a post-mortem.
# Deleting the record of the runs that went wrong, and keeping only the ones that
# went right, is the exact shape of survivorship bias.
cleanup_worktree() {
  local task_idx="$1"
  local keep="${2:-}"
  local wt_dir="$WORKTREE_BASE/task-${task_idx}"
  local branch_name="batch/task-${task_idx}-${TIMESTAMP}"

  if [[ -n "$keep" ]]; then
    # Commit whatever the attempt left behind before the worktree goes away.
    if [[ -d "$wt_dir" ]] && ! (cd "$wt_dir" && git diff --quiet && git diff --cached --quiet) 2>/dev/null; then
      (cd "$wt_dir" && git add -A && git -c core.hooksPath=/dev/null commit -q \
         -m "wip(task-${task_idx}): uncommitted state preserved by ${keep}") 2>/dev/null || true
    fi
    git worktree remove "$wt_dir" --force 2>/dev/null
    git branch -m "$branch_name" "clade/kept/${TIMESTAMP}-task-${task_idx}-${keep}" 2>/dev/null \
      || git branch -D "$branch_name" 2>/dev/null
    echo "[$task_idx] kept as clade/kept/${TIMESTAMP}-task-${task_idx}-${keep}" >&2
    return 0
  fi

  git worktree remove "$wt_dir" --force 2>/dev/null
  git branch -D "$branch_name" 2>/dev/null
}

# ─── Main ──────────────────────────────────────────────────────────────

TOTAL=$(count_tasks)
echo "Parallel batch runner — $TOTAL tasks, max $MAX_WORKERS workers"
echo "Worktree base: $WORKTREE_BASE"
echo "Progress file: $PROGRESS_FILE"
echo ""

# Detect conflicts and build execution groups
detect_conflicts
echo "Execution groups (tasks within a group run serially, groups can overlap):"
for g in "${!GROUPS[@]}"; do
  echo "  Group $((g + 1)): tasks [${GROUPS[$g]}]"
done
echo ""

if [[ "$MODE" == "--dry-run" ]]; then
  echo "[DRY RUN] Would execute $TOTAL tasks in ${#GROUPS[@]} groups with max $MAX_WORKERS workers"
  for i in $(seq 1 "$TOTAL"); do
    echo "  [$i] [$(get_task_model "$i")] $(get_task_name "$i")"
  done
  exit 0
fi

# The workers run their own Git commands that walk .git/worktrees. A
# process-local lock around adds cannot protect those readers or other
# batches in linked checkouts. Keep one kernel lock through the last merge.
# The file persists, but a dead holder needs no stale-file timeout. Never
# unlink it, since a second inode would permit two simultaneous holders.
common_dir=$(git rev-parse --git-common-dir) || exit 1
exec 9>>"$common_dir/clade-parallel.lock" || exit 1
if command -v flock >/dev/null 2>&1; then
  flock -n -E 75 9
  lock_rc=$?
else
  # macOS has flock(2) but does not ship the Linux command-line tool.
  python3 -c 'import fcntl, sys
try:
    fcntl.flock(9, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    sys.exit(75)'
  lock_rc=$?
fi
if [[ $lock_rc -eq 75 ]]; then
  echo "Another parallel batch owns this repository. Retry after it exits." >&2
  exit 75
elif [[ $lock_rc -ne 0 ]]; then
  echo "Cannot acquire the repository batch lock." >&2
  exit 1
fi

update_progress "starting" 0 "$TOTAL" 0 0
mkdir -p "$WORKTREE_BASE" || exit 1
RESULTS_DIR=$(mktemp -d /tmp/claude-results-XXXXXX) || exit 1

# Register every sibling before launching even the first worker. Concurrent
# adds and prunes once left half-written commondir entries (#308). Use -b
# so an existing branch or path cannot be deleted on a retry. A setup failure
# has no worktree owned by this run and must never reach cleanup_worktree.
git worktree prune 2>/dev/null || true
for i in $(seq 1 "$TOTAL"); do
  wt="$WORKTREE_BASE/task-$i"
  if [[ -e "$wt" || -L "$wt" ]]; then
    echo "[$i] FAILED: Could not create worktree: worktree path already exists: $wt" >&2
  elif add_err=$(git worktree add -b "batch/task-$i-$TIMESTAMP" "$wt" "$MAIN_BRANCH" 2>&1); then
    continue
  else
    echo "[$i] FAILED: Could not create worktree: ${add_err//$'\n'/ }" >&2
  fi
  echo "unavailable" > "$RESULTS_DIR/task-$i" || exit 1
done

SUCCESS=0
FAILED=0
COMPLETED=0

# Process groups: tasks within a group run serially, but we run multiple groups in parallel
run_group() {
  local group_tasks="$1"
  for task_idx in $group_tasks; do
    [[ -e "$RESULTS_DIR/task-$task_idx" ]] && continue
    if run_task_in_worktree "$task_idx"; then
      echo "success" > "$RESULTS_DIR/task-$task_idx"
    else
      echo "failed" > "$RESULTS_DIR/task-$task_idx"
    fi
  done
}

# Run groups with worker limit using background jobs
ACTIVE_JOBS=0
for group_tasks in "${GROUPS[@]}"; do
  while [[ $ACTIVE_JOBS -ge $MAX_WORKERS ]]; do
    wait -n 2>/dev/null
    ACTIVE_JOBS=$((ACTIVE_JOBS - 1))
  done

  run_group "$group_tasks" &
  ACTIVE_JOBS=$((ACTIVE_JOBS + 1))
done

# Wait for all groups to finish
wait

# Merge results back to main branch
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "All workers done. Merging results..."
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

MERGE_FAILURES=()
for i in $(seq 1 "$TOTAL"); do
  result=$(cat "$RESULTS_DIR/task-$i" 2>/dev/null || echo "unknown")
  if [[ "$result" == "success" ]]; then
    if merge_worktree "$i"; then
      SUCCESS=$((SUCCESS + 1))
      record_task_outcome "$i" "$MERGE_RESULT" "$REPO_ROOT/$LOG_DIR/${TIMESTAMP}-task-${i}.log"
    else
      MERGE_FAILURES+=("$i")   # outcome recorded after the serial re-run below
    fi
  elif [[ "$result" == "unavailable" ]]; then
    FAILED=$((FAILED + 1))
    record_task_outcome "$i" failed "$REPO_ROOT/$LOG_DIR/${TIMESTAMP}-task-${i}.log"
  elif [[ "$result" == "failed" ]]; then
    FAILED=$((FAILED + 1))
    record_task_outcome "$i" failed "$REPO_ROOT/$LOG_DIR/${TIMESTAMP}-task-${i}.log"
    cleanup_worktree "$i" failed
  else
    record_task_outcome "$i" failed "$REPO_ROOT/$LOG_DIR/${TIMESTAMP}-task-${i}.log"
    cleanup_worktree "$i" unknown
  fi
  COMPLETED=$((COMPLETED + 1))
  update_progress "merging" "$COMPLETED" "$TOTAL" "$SUCCESS" "$FAILED"
done

# Handle merge conflicts: re-run serially
if [[ ${#MERGE_FAILURES[@]} -gt 0 ]]; then
  echo ""
  echo "Re-running ${#MERGE_FAILURES[@]} conflicting tasks serially..."
  for task_idx in "${MERGE_FAILURES[@]}"; do
    task_prompt=$(get_task_prompt "$task_idx")
    model=$(get_task_model "$task_idx")
    task_timeout=$(get_task_timeout "$task_idx")
    task_name=$(get_task_name "$task_idx")
    log_file="$LOG_DIR/${TIMESTAMP}-task-${task_idx}-serial.log"

    echo "Running task $task_idx serially: $task_name"
    # Runs in the main checkout, outside every group subshell that exported
    # the id: without this the re-run committed as an interactive session.
    export_worker_task_id "$task_idx"
    record_task_start_state
    fingerprint_before=$(tree_fingerprint)
    exit_code=0
    echo "$task_prompt" | run_claude_task "$model" "$task_timeout" "$log_file" 9>&- || exit_code=$?

    if [[ $exit_code -eq 0 ]]; then
      SUCCESS=$((SUCCESS + 1))
      record_task_outcome "$task_idx" "$(classify_tree_change "$fingerprint_before" "$(tree_fingerprint)")" "$log_file"
    else
      if [[ $exit_code -eq 124 ]]; then
        cleanup_escaped_processes "$task_name"
        analyze_timeout "$task_name" "$task_timeout" "$log_file"
      fi
      FAILED=$((FAILED + 1))
      record_task_outcome "$task_idx" failed "$log_file"
    fi
  done
fi

# Cleanup
rmdir "$WORKTREE_BASE" 2>/dev/null || true
rm -rf "$RESULTS_DIR" 2>/dev/null || true

update_progress "done" "$TOTAL" "$TOTAL" "$SUCCESS" "$FAILED"

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "Done. Total: $TOTAL | Success: $SUCCESS | Failed: $FAILED"
echo "Logs: $LOG_DIR/"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

[[ "$FAILED" -eq 0 ]]
