#!/usr/bin/env bash
# loop-runner.sh — Blueprint Loop: deterministic + LLM hybrid state machine
# Architecture inspired by Stripe Minions blueprints
#
# Each iteration flows through deterministic (DET) and LLM nodes:
#   [DET] pre_flight        — goal file exists, syntax check
#   [DET] hydrate_context   — git log + status → .claude/loop-context.md
#   [LLM] supervisor        — plans tasks OR returns CONVERGED
#   [DET] score_and_write   — skips low-score tasks, writes task file
#   [LLM] workers (par)     — executes planned tasks in parallel
#   [DET] syntax_check      — validates all changed .py/.sh/.ts files
#   [LLM] fix_syntax        — one attempt to fix failures; else revert
#   [DET] test_sample       — runs CLAUDE.md verify_cmd if present
#   [LLM] verify            — explicit final-state pass
#   [DET] holdout           — --holdout scenarios outside the repository
#   [DET] reconcile_goal    — coordinator ticks task-bound goal items
#   [DET] commit_changes    — commits worker output (never logs, node_modules, nested repos)
#   [DET] convergence_check — CONVERGED? max_iter? 3x no-commits?
#
# Usage:
#   loop-runner.sh GOAL_FILE [options]
#   loop-runner.sh --status
#   loop-runner.sh --stop
#   loop-runner.sh --help
#
# Options:
#   --model MODEL         supervisor model (default: $MODEL_SONNET from models.env)
#   --worker-model MODEL  worker model (default: same as supervisor)
#   --max-iter N          max iterations (default: 10)
#   --max-workers N       max parallel workers (default: 4)
#   --supervisor-timeout N  supervisor LLM timeout in seconds (default: 300;
#                           raise further for very large goals)
#   --context FILE        pre-generated context file (passed to supervisor)
#   --state FILE          state file (default: .claude/loop-state.json)
#   --log-dir DIR         log directory (default: logs/loop)
#   --holdout DIR         acceptance scenarios outside the repository (loop_holdout.sh)
#   --dry-run             preview plan, no claude calls (see run_dry_run_preview)
#   --resume              resume an identity-matched interrupted run

set -euo pipefail

# Allow nested claude calls from within a Claude Code session
unset CLAUDECODE 2>/dev/null || true
# ─── CROSS-PLATFORM HELPERS ─────────────────────────────────────────
# Resolve a companion script (run-tasks.sh etc.) next to THIS copy of
# loop-runner.sh first — repo checkouts and CI have no deployed
# ~/.claude/scripts, and a repo-run loop must not silently execute a stale
# deployed runner (deploy-gap). Falls back to the deployed location.
_SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_sibling_script() {
  if [ -f "$_SELF_DIR/$1" ]; then
    echo "$_SELF_DIR/$1"
  else
    echo "$HOME/.claude/scripts/$1"
  fi
}

# macOS lacks GNU timeout; use gtimeout (brew install coreutils) or fallback
_timeout() {
  if command -v gtimeout &>/dev/null; then
    gtimeout "$@"
  elif command -v timeout &>/dev/null; then
    timeout "$@"
  else
    shift  # remove the timeout duration arg
    "$@"
  fi
}
# ────────────────────────────────────────────────────────────────────
# ─── PURE-JUDGE CONTAINMENT ─────────────────────────────────────
# Nested `claude -p` calls whose stdout is PARSED (supervisor JSON task
# array, verify JSON, fix-task JSON) must NOT load user settings: a
# prompt-type Stop hook in ~/.claude/settings.json prints its own
# {"ok":true} decision as the -p result, so the supervisor extracts 0
# tasks and verify parses garbage (see commits 386a862 / a6d076a).
# WORKER invocations (node_run_workers → run-tasks*.sh) and the syntax
# FIXER (node_fix_syntax — edits files, commits) deliberately KEEP full
# user settings: commit-discipline hooks are core value.
readonly PURE_JUDGE_FLAGS=(--setting-sources "" --disallowed-tools Edit,Write,Bash)
# ────────────────────────────────────────────────────────────────
# ─── BLUEPRINT HARD LIMITS ──────────────────────────────────────
readonly MAX_CONSECUTIVE_NO_COMMITS=3   # consecutive empty iters → force stop
# NOT readonly: overridden by --max-consecutive-failures N, the same way
# SUPERVISOR_TIMEOUT below is. It WAS readonly, so passing the documented flag
# aborted the run with "readonly variable" instead of raising the ceiling.
MAX_CONSECUTIVE_FAILURES=3     # consecutive worker failures (ran but no commits) → force stop
readonly SYNTAX_CHECK_TIMEOUT=30        # syntax check timeout (seconds)
readonly TEST_SAMPLE_TIMEOUT=120        # verify_cmd timeout (seconds)
# Per --holdout scenario timeout (seconds). Overridable the way
# LOOP_START_EPOCH is, so the timeout branch is testable without a test that
# waits two minutes; loop_holdout.sh refuses a value that is not a bound.
HOLDOUT_TIMEOUT="${CLADE_LOOP_HOLDOUT_TIMEOUT:-120}"
readonly HOLDOUT_TIMEOUT
# NOT readonly: override with --supervisor-timeout N. 120s was the default
# through two stuck runs (align-elites 3×120s; a 10-requirement goal died
# supervisor_failed on iter 1). Planning cost scales with goal size — a measured
# 10KB prompt takes ~76s on sonnet — so 120s had no headroom. The flag existed
# both times and solved neither; the default is the fix.
SUPERVISOR_TIMEOUT=300                  # supervisor LLM call timeout (seconds)
readonly WORKER_TIMEOUT=600             # per-worker timeout (seconds)
readonly MAX_FIX_ATTEMPTS=1             # syntax fix: max 1 LLM call per iter
# A goal item gets this many attempts that do not land, then it is parked in
# .claude/skipped.md and no task bound to it is run again (loop_attempts.py).
# 3 = one attempt plus two refinement rounds, ScientistTwo's engineering budget
# (arXiv:2609.19644, appendix A.2) before it prunes an idea.
readonly MAX_ITEM_ATTEMPTS=3
# ────────────────────────────────────────────────────────────────

# ─── DEFAULTS ───────────────────────────────────────────────────
# models.env says "source this file instead of hardcoding" — and until
# 2026-08-29 install.sh was its only consumer, while the loop that actually
# runs pinned claude-sonnet-4-6 here. That left the shell layer two model
# generations behind orchestrator/config.py with nothing comparing them.
# One path covers both layouts: ~/.claude/scripts/.. and <repo>/configs/scripts/..
# both resolve to the directory holding models.env. The literal fallback below
# keeps a detached copy of this script starting.
# shellcheck source=/dev/null
[ -f "$_SELF_DIR/../models.env" ] && . "$_SELF_DIR/../models.env"
GOAL_FILE=""
SUPERVISOR_MODEL="${MODEL_SONNET:-claude-sonnet-5}"
WORKER_MODEL="${MODEL_SONNET:-claude-sonnet-5}"
MAX_ITER=10
MAX_WORKERS=4
# Wall-clock bound. Iteration count is NOT a time bound — a single iteration
# runs until its workers finish, and worker work is unbounded, so `--max-iter 10`
# happily becomes an overnight run. `/start` exists to run unattended, which is
# exactly when nobody is watching the spend. 0 disables.
MAX_RUNTIME_MIN=480
# Spend ceiling in USD, summed from the CLI's own reported cost. 0 disables.
# Time is not a proxy for money: a cheap model can run all night for pennies
# while an expensive one burns the budget in an hour.
MAX_COST_USD=0
# Overridable so the wall-clock branch is testable without a test that sleeps a
# minute, and so a caller resuming a run can choose to carry the ORIGINAL start
# time forward rather than silently granting a fresh 8 hours on every --resume.
LOOP_START_EPOCH="${LOOP_START_EPOCH:-$(date +%s)}"
MAX_CONSECUTIVE_FAILURESOverride=""
CONTEXT_FILE=""
STATE_FILE=".claude/loop-state.json"
LOG_DIR="logs/loop"
INTERRUPT_STATE_FILE=".claude/interrupt-state.json"
ITERATION=0
ITERATION_START_COMMIT=""
DRY_RUN=false
RESUME=false
FREEFORM=false   # --freeform: run a goal file with no checklist items
HOLDOUT_DIR=""   # --holdout DIR; validated and resolved by loop_holdout.sh
ATTEMPTS_FILE=""  # set from STATE_FILE in run_blueprint_loop (loop_attempts.py)
# ────────────────────────────────────────────────────────────────

# ─── LOGGING ────────────────────────────────────────────────────
# Console copies go to STDERR (like log_error): several node functions return
# values via stdout command substitution — tasks_json=$(node_supervisor ...),
# task_file=$(node_score_and_write ...), new_commits=$(node_commit_changes) —
# and stdout log lines were captured into those values, corrupting the JSON
# task pipeline (supervisor tasks never parsed → every iteration "no tasks").
log_info()    { echo "[$(date '+%H:%M:%S')] [INFO]  $*" | tee -a "$LOG_DIR/loop.log" >&2; }
log_success() { echo "[$(date '+%H:%M:%S')] [OK]    $*" | tee -a "$LOG_DIR/loop.log" >&2; }
log_warn()    { echo "[$(date '+%H:%M:%S')] [WARN]  $*" | tee -a "$LOG_DIR/loop.log" >&2; }
log_error()   { echo "[$(date '+%H:%M:%S')] [ERROR] $*" | tee -a "$LOG_DIR/loop.log" >&2; }
# ────────────────────────────────────────────────────────────────
# ─── PARSE ARGS ─────────────────────────────────────────────────
# parse_args + print_usage live in loop_args.sh (this file sits at the
# 1500-line ceiling from CLAUDE.md Code Rules). Sourced, so they set the
# same globals here as when they were inline.
# shellcheck source=loop_args.sh
. "$(_sibling_script loop_args.sh)"
# shellcheck source=loop_bounds.sh
. "$(_sibling_script loop_bounds.sh)"
# shellcheck source=loop_score.sh
. "$(_sibling_script loop_score.sh)"
# loop_verify.sh must be sourced BELOW _timeout and the log_* helpers, which it
# calls — it now asserts that at source time and refuses to load otherwise, so
# moving this line above them fails the run here with a message naming the
# missing helper rather than mid-iteration hours later. It carries its own
# verify state (LOOP_VERIFY_*, reached only through its accessors) and assigns
# nothing else into this namespace, so nothing in this file may read it.
# shellcheck source=loop_verify.sh
. "$(_sibling_script loop_verify.sh)"
# loop_holdout.sh needs loop_verify.sh's _read_verify_cmd as well as the
# helpers above, and asserts all of them when sourced. Its state is LOOP_HOLDOUT_*.
# shellcheck source=loop_holdout.sh
. "$(_sibling_script loop_holdout.sh)"

# ────────────────────────────────────────────────────────────────

# ─── STOP SENTINEL ──────────────────────────────────────────────
write_stop_sentinel() {
  mkdir -p "$(dirname "$STATE_FILE")"
  echo '{"stop":true}' > "$STATE_FILE"
  echo "[INFO] Stop sentinel written to $STATE_FILE"
  echo "[INFO] Loop will exit after current iteration completes."
}

check_stop_sentinel() {
  if [ -f "$STATE_FILE" ]; then
    if python3 -c "
import json, sys
try:
    d = json.load(open('$STATE_FILE'))
    sys.exit(0 if d.get('stop') else 1)
except Exception:
    sys.exit(1)
" 2>/dev/null; then
      log_info "Stop sentinel detected — exiting gracefully"
      return 0
    fi
  fi
  return 1
}

check_interrupt() {
  if [ -f "$INTERRUPT_STATE_FILE" ]; then
    if python3 -c "
import json, sys
try:
    d = json.load(open('$INTERRUPT_STATE_FILE'))
    sys.exit(0 if d.get('interrupted') else 1)
except Exception:
    sys.exit(1)
" 2>/dev/null; then
      log_warn "Interrupt detected — pausing for human review"
      # Wait for interrupt state to be cleared (resume signal)
      while [ -f "$INTERRUPT_STATE_FILE" ]; do
        if python3 -c "
import json, sys
try:
    d = json.load(open('$INTERRUPT_STATE_FILE'))
    if not d.get('interrupted'):
        sys.exit(0)
except Exception:
    pass
sys.exit(1)
" 2>/dev/null; then
          log_success "Resume signal detected — continuing"
          rm -f "$INTERRUPT_STATE_FILE"
          return 0
        fi
        sleep 2
      done
      return 0
    fi
  fi
  return 1
}

show_status() {
  local progress_file
  progress_file=$(ls -t "$LOG_DIR"/last-progress 2>/dev/null | head -1 || true)
  if [ -n "$progress_file" ] && [ -f "$progress_file" ]; then
    cat "$progress_file"
  elif [ -f "$STATE_FILE" ]; then
    python3 -c "
import json, sys
try:
    d = json.load(open('$STATE_FILE'))
    print('Loop state:', json.dumps(d, indent=2))
except Exception:
    print('State file unreadable: $STATE_FILE')
" 2>/dev/null || echo "State file unreadable."
  else
    echo "No loop status found. Is a loop running?"
  fi
}
# ────────────────────────────────────────────────────────────────

# ─── [DET] NODE: PRE-FLIGHT ─────────────────────────────────────
# Validates goal file exists, checks for blocker file. No LLM calls.
node_pre_flight() {
  log_info "[DET] pre_flight"

  # Validate goal file
  if [ ! -f "$GOAL_FILE" ]; then
    log_error "Goal file not found: $GOAL_FILE"
    return 1
  fi

  # Check for Tier 3 blocker written by a previous worker
  if [ -f ".claude/blockers.md" ]; then
    log_error "Blocker detected (.claude/blockers.md exists). Stopping loop."
    log_error "Resolve the blocker and delete .claude/blockers.md to continue."
    return 1
  fi

  local identity_tsv
  identity_tsv=$(python3 "$(_sibling_script git_identity.py)" check --repo . --format tsv 2>&1) || { log_error "$identity_tsv"; return 1; }
  IFS=$'\t' read -r GIT_AUTHOR_NAME GIT_AUTHOR_EMAIL <<< "$identity_tsv"
  export GIT_AUTHOR_NAME GIT_AUTHOR_EMAIL GIT_COMMITTER_NAME="$GIT_AUTHOR_NAME" GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"
  # The visible gate as this run found it. A worker can edit CLAUDE.md, and
  # node_test_sample re-reads it, so later reads are compared against this one.
  verify_state_snapshot_cmd
  log_success "Pre-flight OK"
}
# ────────────────────────────────────────────────────────────────

# ─── [DET] NODE: HYDRATE CONTEXT ────────────────────────────────
# Generates .claude/loop-context.md with git log + relevant files. No LLM calls.
# `git status` is the one section a dirty tree grows without bound: a converge
# run with 13,094 status lines produced a supervisor prompt exec refused (TODO,
# 2026-09-18). Untracked directories collapse to one line whatever
# status.showUntrackedFiles says, and the list stops at
# CONTEXT_STATUS_MAX_LINES with a count of what was left out. awk reads every
# line, so git never takes a SIGPIPE that pipefail would turn into "none".
readonly CONTEXT_STATUS_MAX_LINES=200
_context_git_status() {
  git status -sb --untracked-files=normal 2>/dev/null \
    | awk -v max="$CONTEXT_STATUS_MAX_LINES" 'NR <= max { print }
        END { if (NR > max) printf "... %d more line(s) not shown (git status -s lists them)\n", NR - max }'
}
node_hydrate_context() {
  log_info "[DET] hydrate_context → .claude/loop-context.md"
  mkdir -p .claude

  {
    # Surface a failing baseline first so the supervisor repairs before adding work.
    if [ -f .claude/health-warning.md ]; then
      cat .claude/health-warning.md
      echo ""
    fi
    # What earlier iterations tried and why it did not land (loop_attempts.py).
    python3 "$(_sibling_script loop_attempts.py)" context --ledger "$ATTEMPTS_FILE" \
      --goal "$GOAL_FILE" --max-attempts "$MAX_ITEM_ATTEMPTS" 2>/dev/null || true
    echo "# Loop Context: $(date '+%Y-%m-%d %H:%M')"
    echo "## Goal File: $GOAL_FILE"
    echo ""
    echo "## Recent Git History"
    git log --oneline -20 2>/dev/null || echo "(no git history)"
    echo ""
    echo "## Changed Files (last 5 commits)"
    git diff --stat HEAD~5..HEAD 2>/dev/null || true
    echo ""
    echo "## Current Branch"
    git branch --show-current 2>/dev/null || echo "unknown"
    echo ""
    echo "## Uncommitted Changes"
    _context_git_status || echo "none"

    # Counts only — loop_holdout.sh keeps scenario names and paths out of it.
    holdout_context_block

    # Include pre-generated context if provided.
    # The whole block redirects into .claude/loop-context.md, so a CONTEXT_FILE
    # pointing at that same path makes cat read its own output target: cat exits
    # non-zero, and under `set -e` the loop dies before the supervisor ever runs.
    # The skill's own documented invocation passes exactly that path, so compare
    # resolved paths and skip the self-include instead of trusting the caller.
    if [ -n "$CONTEXT_FILE" ] && [ -f "$CONTEXT_FILE" ] \
       && [ "$(readlink -f "$CONTEXT_FILE")" != "$(readlink -f .claude/loop-context.md)" ]; then
      echo ""
      echo "## Additional Context"
      cat "$CONTEXT_FILE"
    fi
  } > .claude/loop-context.md

  log_success "Context hydrated ($(wc -l < .claude/loop-context.md) lines)"
}
# ────────────────────────────────────────────────────────────────

# ─── [DET] NODE: PARSE TODO ──────────────────────────────────────
# Extracts all unchecked TODO items from goal file for supervisor context.
# Each item is annotated with _From: section-link (Kiro provenance pattern).
node_parse_todo() {
  log_info "[DET] parse_todo"

  if [ ! -f "$GOAL_FILE" ]; then
    log_warn "Goal file not found: $GOAL_FILE"
    return
  fi

  local open_items
  open_items=$(grep -c '^\- \[ \]' "$GOAL_FILE" 2>/dev/null || true)
  open_items=${open_items:-0}
  local total_items
  total_items=$(grep -c '^\- \[' "$GOAL_FILE" 2>/dev/null || true)
  total_items=${total_items:-0}

  log_info "Goal: $open_items open / $total_items total items"

  # Append to context with provenance tracking (Kiro pattern)
  {
    echo ""
    echo "## Goal TODO Items (from goal file)"
    echo "Open: $open_items / Total: $total_items"
    echo ""
    python3 - "$GOAL_FILE" <<'PYEOF'
import re, sys

goal_file = sys.argv[1] if len(sys.argv) > 1 else None
if not goal_file:
    sys.exit(0)

try:
    content = open(goal_file).read()
except Exception:
    print("(could not read goal file)")
    sys.exit(0)

current_section = "Uncategorized"
items = []

for line_no, line in enumerate(content.splitlines(), 1):
    stripped = line.strip()
    # Track section headers (## Section Name or # Section Name)
    section_match = re.match(r'^(#{1,3})\s+(.+)$', stripped)
    if section_match:
        current_section = section_match.group(2).strip()
        continue
    # Track TODO items: - [ ] or - [x] or - [X]
    todo_match = re.match(r'^(\s*)-\s+\[([ xX])\]\s+(.+)$', stripped)
    if todo_match:
        indent = todo_match.group(1)
        checked = todo_match.group(2).lower() == "x"
        text = todo_match.group(3).strip()
        # Create a section slug for the _From link
        section_slug = re.sub(r"[^a-zA-Z0-9]+", "-", current_section.lower()).strip("-")
        items.append({
            "checked": checked,
            "line": line_no,
            "text": text,
            "section": current_section,
            "from": f"_From: {goal_file} §{section_slug}",
        })

# Output unchecked items first with provenance
for item in items:
    marker = "[x]" if item["checked"] else "[ ]"
    print(f"- {marker} {item['text']}  _Line: {item['line']}  {item['from']}")

if not items:
    print("(no TODO items)")
PYEOF
  } >> .claude/loop-context.md
}
# ────────────────────────────────────────────────────────────────────# ────────────────────────────────────────────────────────────────

# ─── [LLM] NODE: SUPERVISOR ─────────────────────────────────────
# Plans tasks for this iteration. Returns JSON array or CONVERGED signal.
node_supervisor() {
  local iteration="$1"
  log_info "[LLM] supervisor (iter $iteration)"

  local goal_content
  goal_content=$(cat "$GOAL_FILE")

  local context_content
  context_content=$(cat .claude/loop-context.md 2>/dev/null || echo "no context")

  local state_content
  state_content=$(cat "$STATE_FILE" 2>/dev/null || echo "none")

  # Use unquoted heredoc: $var/$(cmd) expand, but literal ``` must be \`\`\`
  # and inner " do NOT toggle string boundaries (heredoc, not double-quoted string).
  # Prior double-quoted form collapsed to "" because of literal ``` + inner "
  # being parsed as bash command substitution + string-boundary toggle.
  local supervisor_prompt
  supervisor_prompt=$(cat <<EOF
You are the supervisor for iteration $iteration of an autonomous improvement loop.
Read the goal and context, then plan at most $MAX_WORKERS tasks for this iteration.

## GOAL FILE: $GOAL_FILE
$goal_content

## CONTEXT
$context_content

## ITERATION HISTORY
$state_content

## 3-Tier Issue Handling (for workers)

Each task description MUST include these rules:

**Tier 1 — Uncertainty (pick a default, keep going):**
When unsure about a minor choice, pick the reversible default and log to .claude/decisions.md:
  ## [timestamp] Decision: [what]
  Context: [why unsure] / Choice: [what and why]

**Tier 2 — Task failure (skip, log, continue):**
If task fails after reasonable attempts, log to .claude/skipped.md:
  ## [timestamp] Skipped: [task]
  Reason: [what failed] / Attempted: [what tried]
Commit any partial work, then stop. Do NOT loop retrying.

**Tier 3 — True blocker (stop everything):**
Only for: destructive ops, needs secrets you don't have, mutually exclusive directions.
Write to .claude/blockers.md, then stop immediately.

## Output format

Output ONLY this format — a JSON array of tasks to execute:

\`\`\`json
[
  {
    "description": "One sentence task with exact file paths and what to do. Include: which file, which function, what to implement, how to verify, commit with committer script.",
    "model": "haiku|sonnet|opus",
    "files": ["path/to/file.py"],
    "goal_items": [{"line": 12, "text": "exact unchecked goal item this task fully satisfies"}]
  }
]
\`\`\`

## Convergence is determined by the loop script — not by you

After workers complete, the script checks:
1. How many unchecked items remain in the goal file
2. Whether workers committed changes

You output tasks. The script decides convergence. Do NOT output CONVERGED.

## Rules
- Max $MAX_WORKERS tasks — pick the highest-value ones
- Tasks must be INDEPENDENT (no dependency between tasks in same iteration)
- Model: haiku=mechanical/trivial (<30 lines, rename, delete), sonnet=standard, opus=complex architecture
- Bind only goal items the task fully satisfies, using the exact _Line and text from context; use [] for supporting work
- Never repeat a task already in recent commits
- For a goal item under "Prior attempts that did not land", change the approach using the recorded reason, or plan other work; tasks bound to a PARKED item are dropped by the loop
- Workers commit via: committer "type: msg" file1 file2 (NEVER git add .)
- If .claude/blockers.md exists, output an empty tasks array []
EOF
)

  # The prompt goes in on stdin, never argv. It carries the whole goal file and
  # the hydrated context, and Linux refuses any one exec argument over 128 KiB
  # (MAX_ARG_STRLEN): exit 126, "Argument list too long", before claude starts.
  # Bounding git status above does not settle it: a large goal file alone overflows.
  local result supervisor_rc=0 detail
  result=$(_timeout "$SUPERVISOR_TIMEOUT" claude --model "$SUPERVISOR_MODEL" \
    "${PURE_JUDGE_FLAGS[@]}" --tools "" -p <<< "$supervisor_prompt" 2>&1) || supervisor_rc=$?
  printf '%s\n' "$result" > "$LOG_DIR/iter-${iteration}-supervisor.raw.txt"
  if [ "$supervisor_rc" -ne 0 ]; then
    detail=$(printf '%s\n' "$result" | tail -n 1)
    # 124 = timeout(1)'s kill code. Unnamed, this printed "exit 124: Execution
    # error" — the CLI's last line, which never mentions a timeout and sends you
    # debugging the model instead of the budget.
    if [ "$supervisor_rc" -eq 124 ]; then
      log_error "Supervisor timed out after ${SUPERVISOR_TIMEOUT}s while planning (no plan produced)."
      log_error "  Planning cost scales with goal size. Retry with a larger budget:"
      log_error "    --supervisor-timeout $((SUPERVISOR_TIMEOUT * 2))"
      log_error "  or split the goal into fewer requirements. CLI said: ${detail:-none}"
    else
      log_error "Supervisor call failed (exit $supervisor_rc): ${detail:-no output}"
    fi
    echo "[]"
    return "$supervisor_rc"
  fi

  # Extract JSON from result (supervisor may include preamble text).
  echo "$result" \
    | python3 "$(_sibling_script loop_json.py)" --max-tasks "$MAX_WORKERS" \
      2>/dev/null \
    || echo "[]"
}
# node_score_and_write lives in loop_score.sh (sourced above).
# ────────────────────────────────────────────────────────────────

# ─── [LLM-PAR] NODE: RUN WORKERS ────────────────────────────────
# Runs tasks in parallel using run-tasks-parallel.sh or run-tasks.sh
# Per-task outcomes (changed/unchanged/failed) land beside the task file; goal
# reconciliation reads them, so a worker that exited 0 having changed nothing
# cannot check off its goal item.
_task_outcomes_file() { printf '%s-outcomes.tsv' "${1%.txt}"; }

node_run_workers() {
  local task_file="$1"
  WORKERS_SUCCEEDED=false
  log_info "[LLM-PAR] workers (task_file=$task_file)"

  if [ ! -f "$task_file" ] || [ ! -s "$task_file" ]; then
    log_warn "Task file empty or missing: $task_file"
    return
  fi
  local outcomes_file
  outcomes_file=$(_task_outcomes_file "$task_file")
  : > "$outcomes_file"

  local task_count
  task_count=$(grep -c '===TASK===' "$task_file" 2>/dev/null || true)
  log_info "Executing $task_count task(s) with up to $MAX_WORKERS workers"

  # Clean up leftover worktrees from previous iterations
  git worktree prune 2>/dev/null || true

  local worker_total_timeout=$(( WORKER_TIMEOUT * task_count + 60 ))

  # CLADE_WORKER_TASK_ID → committer.sh appends an X-Clade-Task traceability
  # trailer so loop commits segment as agent-authored without a co-author claim.
  # Workers keep user hooks deliberately; pure judges drop them — see PURE_JUDGE_FLAGS.
  if [ "$MAX_WORKERS" -gt 1 ]; then
    if CLADE_WORKER_TASK_ID="loop-iter${ITERATION}" MAX_WORKERS="$MAX_WORKERS" \
      CLADE_TASK_OUTCOMES="$outcomes_file" \
      _timeout "$worker_total_timeout" \
      bash "$(_sibling_script run-tasks-parallel.sh)" "$task_file" 2>&1 \
      | tee -a "$LOG_DIR/loop.log"; then WORKERS_SUCCEEDED=true
    else log_warn "Workers returned non-zero exit (some tasks may have failed)"; fi
  else
    # --keep-logs: run-tasks.sh's success auto-cleanup otherwise deletes the
    # caller-owned iter task file + worker logs (the loop's audit trail, and
    # what tests/test-loop-real.sh asserts). run-tasks-parallel.sh never
    # garbage-collects them — keep both paths consistent.
    if CLADE_WORKER_TASK_ID="loop-iter${ITERATION}" \
      CLADE_TASK_OUTCOMES="$outcomes_file" \
      _timeout "$worker_total_timeout" \
      bash "$(_sibling_script run-tasks.sh)" "$task_file" --keep-logs 2>&1 \
      | tee -a "$LOG_DIR/loop.log"; then WORKERS_SUCCEEDED=true
    else log_warn "Worker returned non-zero exit"; fi
  fi
}
# ────────────────────────────────────────────────────────────────

# ─── [DET] NODE: RECONCILE GOAL ─────────────────────────────────
node_reconcile_goal() {
  local marked withheld_log line rc=0
  withheld_log=$(mktemp "${TMPDIR:-/tmp}/clade-loop-withheld-XXXXXX")
  marked=$(python3 "$(_sibling_script loop_goal.py)" --goal "$GOAL_FILE" \
    --task-file "$1" --outcomes "$(_task_outcomes_file "$1")" 2>"$withheld_log") || rc=$?
  while IFS= read -r line; do
    [ -n "$line" ] && log_warn "$line"
  done < "$withheld_log"
  rm -f "$withheld_log"
  if [ "$rc" -ne 0 ]; then
    log_warn "Goal reconciliation refused; leaving checklist unchanged"
    return 1
  fi
  log_success "Coordinator reconciled $marked goal item(s)"
}
# ────────────────────────────────────────────────────────────────────

# ─── [DET] NODE: ATTEMPT LEDGER ─────────────────────────────────
# Records what each task tried and whether it landed, so the next supervisor
# sees failures with the worker's own last message, and drops tasks bound to a
# goal item that has used MAX_ITEM_ATTEMPTS. Fresh runs start an empty ledger;
# --resume keeps it (run_blueprint_loop).
_log_stderr_lines() {
  local line
  while IFS= read -r line; do
    [ -n "$line" ] && log_warn "$line"
  done < "$1"
}

node_drop_parked_tasks() {
  local tasks_json="$1" err filtered
  err=$(mktemp "${TMPDIR:-/tmp}/clade-loop-parked-XXXXXX")
  if filtered=$(printf '%s' "$tasks_json" | python3 "$(_sibling_script loop_attempts.py)" filter \
       --ledger "$ATTEMPTS_FILE" --goal "$GOAL_FILE" --max-attempts "$MAX_ITEM_ATTEMPTS" 2>"$err"); then
    _log_stderr_lines "$err"
    printf '%s' "$filtered"
  else
    # Parking saves iterations; it is not a correctness gate. A broken ledger
    # must not stop the loop from running the plan it has.
    log_warn "attempt ledger filter failed; running the supervisor's plan unfiltered"
    printf '%s' "$tasks_json"
  fi
  rm -f "$err"
}

node_record_attempts() {
  local task_file="$1" iteration="$2" workers_ok="$3" syntax="$4" test_rc="$5" verify="$6" holdout_rc="$7"
  [ -s "$task_file" ] || return 0
  local gates="" err
  [ "$workers_ok" = "true" ] || gates="${gates:+$gates, }a worker failed"
  [ -z "$syntax" ] || gates="${gates:+$gates, }syntax check failed"
  [ "$test_rc" -eq 0 ] || gates="${gates:+$gates, }test_sample failed"
  _verify_passed "$verify" || gates="${gates:+$gates, }final verify did not pass"
  [ "$holdout_rc" -eq 0 ] || gates="${gates:+$gates, }holdout failed"
  err=$(mktemp "${TMPDIR:-/tmp}/clade-loop-attempts-XXXXXX")
  python3 "$(_sibling_script loop_attempts.py)" record --ledger "$ATTEMPTS_FILE" \
    --goal "$GOAL_FILE" --task-file "$task_file" --outcomes "$(_task_outcomes_file "$task_file")" \
    --iteration "$iteration" --gates "$gates" --skipped .claude/skipped.md \
    --max-attempts "$MAX_ITEM_ATTEMPTS" 2>"$err" \
    || log_warn "attempt ledger could not record iteration $iteration"
  _log_stderr_lines "$err"
  rm -f "$err"
}
# ────────────────────────────────────────────────────────────────────

# ─── [DET] NODE: COMMIT CHANGES ─────────────────────────────────
# _nested_git_root PATH → 0, with NESTED_GIT_ROOT set, when the repo-relative
# PATH is or lies inside another git repository: a directory holding a .git
# entry (a clone, a submodule, a worktree) or a bare git dir (HEAD, objects/
# and refs/, the shape of worker-checkpoint.sh's shadow repos). Checks PATH's
# own directories up to, not including, the checkout root. No subshell: the
# sweep calls it once per porcelain line, and one shadow repo is thousands.
_nested_git_root() {
  local d="${1%/}"
  if [ ! -d "$d" ]; then
    case "$d" in */*) d="${d%/*}" ;; *) return 1 ;; esac
  fi
  while :; do
    if [ -e "$d/.git" ] || { [ -f "$d/HEAD" ] && [ -d "$d/objects" ] && [ -d "$d/refs" ]; }; then
      NESTED_GIT_ROOT="$d"
      return 0
    fi
    case "$d" in */*) d="${d%/*}" ;; *) return 1 ;; esac
  done
}

# Commits the workers' uncommitted changes via committer script. No LLM calls.
# Echoes the number of commits created by workers or the sweep.
node_commit_changes() {
  log_info "[DET] commit_changes"
  local committed=0
  if [ -n "${ITERATION_START_COMMIT:-}" ] && git merge-base --is-ancestor "$ITERATION_START_COMMIT" HEAD 2>/dev/null; then
    committed=$(git rev-list --count "$ITERATION_START_COMMIT"..HEAD 2>/dev/null || echo 0)
  fi

  # git status --porcelain sees modified, staged AND worker-CREATED untracked
  # files (git diff --name-only missed untracked entirely, so new files were
  # never swept). .gitignore is respected by porcelain. -uall lists untracked
  # files individually — without it an entirely-untracked directory collapses
  # to "dir/" and the per-file exclusions below cannot match. The loop's own
  # bookkeeping ($STATE_FILE, $LOG_DIR, .claude/) is excluded: update_state
  # dirties $STATE_FILE every iteration, so sweeping it would make every
  # iteration "commit something" and defeat the consecutive-no-commit stuck
  # detection. cut strips the 2-char status + space; sed handles renames
  # ("old -> new" keeps new) and strips porcelain quoting.
  # What workers leave that is not work is never swept either: run-tasks*.sh's
  # own log dir (logs/claude-tasks, which holds the shadow checkpoint repos),
  # node_modules trees, and any git repository nested in the checkout. The
  # sweep once committed 13,053 shadow-repo files into a project's main and
  # pushed them (TODO.md, business e03bb70c, reverted by fa81f743).
  local changed_files="" f nested="" skipped=0
  local uncommitted=0
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    case "$f" in
      "${LOG_DIR%/}"/*|"$STATE_FILE"|.claude/*) continue ;;
      logs/claude-tasks/*|node_modules/*|*/node_modules/*)
        skipped=$((skipped + 1)); continue ;;
    esac
    if [ -n "$nested" ]; then
      case "$f" in "$nested"/*) skipped=$((skipped + 1)); continue ;; esac
    fi
    if _nested_git_root "$f"; then
      nested=$NESTED_GIT_ROOT
      log_warn "Not sweeping $nested/: a nested git repository is left uncommitted"
      skipped=$((skipped + 1))
      continue
    fi
    # Skip staged-then-deleted transients (run-tasks.sh checkpoints via
    # `git add -A`, cleanup then rm's the files — porcelain still lists the
    # phantom index entry and `git add` on the dead pathspec would abort the
    # whole commit). A path is real if it exists on disk, or is tracked in
    # HEAD (a genuine worker deletion, which git add stages correctly).
    if [ ! -e "$f" ] && ! git cat-file -e "HEAD:$f" 2>/dev/null; then
      continue
    fi
    changed_files="${changed_files}${f} "
    uncommitted=$((uncommitted + 1))
  done < <(git status --porcelain -uall 2>/dev/null | cut -c4- | sed -e 's/.* -> //' -e 's/^"\(.*\)"$/\1/')
  [ "$skipped" -eq 0 ] || log_info "Sweep skipped $skipped path(s): worker logs, node_modules, nested git repositories"

  if [ "$uncommitted" -eq 0 ]; then
    log_info "No uncommitted changes"
    echo "$committed"
    return
  fi

  local files_to_commit
  files_to_commit="$changed_files"

  # Conventional-commit subject — committer's checks.sh CONVENTIONAL_RE rejects
  # a "loop:" type, which made every leftover commit fall into the log_warn
  # path. Loop context goes in the body instead.
  local commit_msg="chore: commit loop iteration $ITERATION leftover changes

Swept by loop-runner node_commit_changes: changes left uncommitted by
workers during iteration $ITERATION of goal $GOAL_FILE."

  if command -v committer &>/dev/null; then
    # --no-push: the loop never publishes. Worker and syntax-fixer commits run
    # under CLADE_WORKER_TASK_ID, which committer never pushes, and the fallback
    # below only commits; this sweep runs outside any worker, so committer
    # pushed it, and with it every worker commit of the run. A rejected push
    # exits 3 AFTER the commit, which the || below read as "uncommitted".
    # A non-zero exit can still follow a commit (committer's FATAL attribution
    # check on the new HEAD), so the warning says which; the run stops either way.
    local head_before
    head_before=$(git rev-parse HEAD 2>/dev/null || true)
    # shellcheck disable=SC2086
    # tee to stderr — this function's stdout is captured (new_commits=$(...))
    committer "$commit_msg" --no-push $files_to_commit 2>&1 | tee -a "$LOG_DIR/loop.log" >&2 || {
      local rc=$?
      if [ "$(git rev-parse HEAD 2>/dev/null || true)" != "$head_before" ]; then
        log_warn "committer failed (exit $rc) after committing — inspect HEAD before delivering it"
      else
        log_warn "committer failed (exit $rc) — changes remain uncommitted"
      fi
      return 1
    }
  else
    # Fallback: direct git commit. Mirror committer.sh semantics: clear any
    # pre-staged index first (run-tasks.sh checkpoints via `git add -A`, and
    # `git commit` would otherwise sweep that whole index in), then stage
    # ONLY the filtered file list.
    git restore --staged :/ 2>/dev/null || true
    # shellcheck disable=SC2086
    git add $files_to_commit
    git commit -m "$commit_msg" 2>&1 | tee -a "$LOG_DIR/loop.log" >&2 || {
      log_warn "git commit failed"
      return 1
    }
  fi

  committed=$(git rev-list --count "$ITERATION_START_COMMIT"..HEAD 2>/dev/null || echo 0)
  log_success "Committed $uncommitted file(s); iteration total is $committed commit(s)"
  echo "$committed"
}
# ────────────────────────────────────────────────────────────────

# ─── [DET] UPDATE STATE ─────────────────────────────────────────
update_state() {
  local iteration="$1"
  local commits="$2"
  mkdir -p "$(dirname "$STATE_FILE")"
  # Quoted heredoc + argv passthrough: bash leaves $(...) and $var alone,
  # python receives values via sys.argv. Prior unquoted heredoc tried to
  # bash-evaluate $(os.path.basename(os.getcwd())), silently corrupting
  # the checkpoint path.
  python3 - "$STATE_FILE" "$iteration" "$commits" "$GOAL_FILE" <<'PYTHON_EOF'
import json, os, sys

state_file = sys.argv[1]
iteration = int(sys.argv[2])
commits = int(sys.argv[3])
goal_file = sys.argv[4]

try:
    state = json.load(open(state_file)) if os.path.exists(state_file) else {}
except Exception:
    state = {}

# Don't overwrite a stop sentinel
if state.get('stop'):
    sys.exit(0)

state['iteration'] = iteration
state['commits_this_iter'] = commits
state['goal_file'] = goal_file
# Published on every write so consumers can always read it. Until 2026-08-29
# `converged` existed nowhere: `exit_reason` was a shell local, so the two
# readers of this file could not distinguish a running loop from a finished
# one and rendered nothing at all.
state.setdefault('converged', False)
state.setdefault('exit_reason', None)
history = state.get('history', [])
history.append({'iter': iteration, 'commits': commits})
state['history'] = history[-20:]  # keep last 20
json.dump(state, open(state_file, 'w'), indent=2)
PYTHON_EOF
}
# ────────────────────────────────────────────────────────────────

# ─── [LLM] CREATE FIX TASKS ──────────────────────────────────────
# Called when test_sample fails. Reads verify output and generates fix task.
_create_fix_tasks() {
  local task_file="$1"
  log_info "[LLM] create_fix_tasks → $task_file"

  # Find the most recent verify output
  local verify_output
  verify_output=$(ls -t logs/loop/iter-*-verify.txt 2>/dev/null | head -1 || true)

  local failure_context=""
  if [ -n "$verify_output" ] && [ -f "$verify_output" ]; then
    failure_context=$(cat "$verify_output" 2>/dev/null | head -100)
  fi

  local fix_prompt="The main workers completed but test_sample failed.
Create a single fix task to address the test failures.

## Original Goal
$(cat "$GOAL_FILE" 2>/dev/null | head -50)

## Failure Context
$failure_context

## Instructions
- Create exactly 1 task (JSON array format)
- Task: fix the specific failing tests or verification checks
- Use the $WORKER_MODEL model for this fix
- Include exact file paths and what to fix
- Workers commit via: committer \"fix: description\" file1 file2"

  mkdir -p "$(dirname "$task_file")"
  local tasks_json
  tasks_json=$(
    _timeout "$SUPERVISOR_TIMEOUT" claude --model "$SUPERVISOR_MODEL" \
      "${PURE_JUDGE_FLAGS[@]}" -p "$fix_prompt" 2>&1 \
      | python3 "$(_sibling_script loop_json.py)" --require-nonempty --max-tasks 1
  ) || tasks_json="[]"
  rm -f "$task_file"
  node_score_and_write "$tasks_json" "$task_file" >/dev/null

  local task_count
  task_count=$(grep -c '===TASK===' "$task_file" 2>/dev/null || true)
  log_info "Created $task_count fix task(s)"
}

# A missing ledger or an unreadable goal cannot establish exhaustion.
_attempts_exhausted() {
  [ -s "$ATTEMPTS_FILE" ] || return 1
  if python3 "$(_sibling_script loop_attempts.py)" exhausted --ledger "$ATTEMPTS_FILE" \
       --goal "$GOAL_FILE" --max-attempts "$MAX_ITEM_ATTEMPTS"; then
    log_warn "Every unchecked item is parked. See .claude/skipped.md before starting a fresh run."
    exit_reason="attempts_exhausted"
    return 0
  fi
  return 1
}

# ─── [DET] DETERMINISTIC CONVERGENCE CHECK ──────────────────────
# Returns 0 (converged, break) or 1 (not converged, continue).
# Convergence is based on measurable state, NOT LLM judgment.
_check_convergence() {
  local iteration="$1"

  # Success is tested BEFORE the give-up conditions, deliberately. With the
  # order reversed — as it was — a run that finished its goal on the very last
  # allowed iteration, or just as a ceiling came due, reported "max iterations
  # reached" instead of "converged": the reason the loop would have stopped
  # anyway overwrote the fact that it had actually succeeded.
  if [ -f "$GOAL_FILE" ]; then
    local remaining total
    remaining=$(grep -c '^\- \[ \]' "$GOAL_FILE" 2>/dev/null || true)
    remaining=${remaining:--1}
    total=$(grep -c '^\- \[' "$GOAL_FILE" 2>/dev/null || true)
    total=${total:-0}
    if [ "$total" -eq 0 ]; then
      # A goal file with no checkboxes reads as "0 unchecked", which is
      # indistinguishable from "everything is done". Calling that convergence
      # lets a malformed or mis-templated goal declare victory on iteration 1
      # having executed nothing.
      log_warn "Goal file has no '- [ ]' / '- [x]' items — convergence cannot be measured from it"
    elif [ "$remaining" = "0" ]; then
      # --holdout: a ticked checklist is not acceptance while a held-out
      # scenario fails (loop_holdout.sh says why). Falls through to the
      # give-up conditions below instead of returning converged.
      if ! holdout_blocks_convergence; then
        log_success "CONVERGED: 0 unchecked items remain in goal file (deterministic check)"
        exit_reason="converged"
        return 0
      fi
    elif [ "$remaining" -gt 0 ]; then
      _attempts_exhausted && return 0
      log_info "Convergence check: $remaining unchecked items remain — not done yet"
    fi
  fi

  # Hard stop: max iterations
  if [ "$iteration" -ge "$MAX_ITER" ]; then
    log_warn "Max iterations ($MAX_ITER) reached"
    exit_reason="max_iterations"
    return 0
  fi

  # Hard stop: resource ceilings (wall clock, spend) — see loop_bounds.sh.
  if bounds_exceeded; then
    return 0
  fi

  # Hard stop: too many consecutive no-commits
  if [ "$consecutive_no_commits" -ge "$MAX_CONSECUTIVE_NO_COMMITS" ]; then
    log_error "$MAX_CONSECUTIVE_NO_COMMITS consecutive iterations with no commits — loop stuck"
    exit_reason="stuck_no_commits"
    return 0
  fi

  return 1  # not converged, continue
}

# ─── GENERATE LOOP REPORT ────────────────────────────────────────
# Record the terminal verdict in the state file. Every exit path reaches
# generate_loop_report, so this is the one place that sees the outcome.
_persist_exit_state() {
  local reason="$1"
  [ -f "$STATE_FILE" ] || return 0
  python3 - "$STATE_FILE" "$reason" <<'PYTHON_EOF'
import json, sys
state_file, reason = sys.argv[1], sys.argv[2]
try:
    state = json.load(open(state_file))
except Exception:
    sys.exit(0)
state['exit_reason'] = reason or None
state['converged'] = (reason == 'converged')
json.dump(state, open(state_file, 'w'), indent=2)
PYTHON_EOF
}

generate_loop_report() {
  local total_iterations="$1"
  local exit_reason="$2"
  _persist_exit_state "$exit_reason"

  log_info ""
  log_info "═══════════════════════════════════════════════"
  log_info "Blueprint Loop Complete"
  log_info "  Iterations:   $total_iterations"
  log_info "  Exit reason:  $exit_reason"
  log_info "  Goal file:    $GOAL_FILE"

  # #3: per-iteration fix-rate summary (failed-test repairs over the run).
  local fixrate_summary=""
  if [ -f "$LOG_DIR/fix-rate.tsv" ]; then
    fixrate_summary=$(awk -F'\t' '{repaired+=$4} END{
      if(NR) printf "%d failed-tests repaired across %d measured iterations", repaired, NR}' \
      "$LOG_DIR/fix-rate.tsv")
    [ -n "$fixrate_summary" ] && log_info "  Fix-rate:     $fixrate_summary"
  fi
  local holdout_line
  holdout_line=$(holdout_report_line)
  if [ -n "$holdout_line" ]; then log_info "  Holdout:      $holdout_line"; fi
  log_info "═══════════════════════════════════════════════"

  # Write last-progress file for --status command
  mkdir -p "$LOG_DIR"
  {
    echo "Loop completed at $(date '+%Y-%m-%d %H:%M')"
    echo "Iterations: $total_iterations"
    echo "Exit: $exit_reason"
    echo "Goal: $GOAL_FILE"
    [ -n "$fixrate_summary" ] && echo "Fix-rate: $fixrate_summary"
    if [ -n "$holdout_line" ]; then echo "Holdout: $holdout_line"; fi
  } > "$LOG_DIR/last-progress"
  return 0
}
# ────────────────────────────────────────────────────────────────

# ─── CHECKPOINT ──────────────────────────────────────────────────
_save_checkpoint() {
  local iteration="$1"
  local phase="$2"
  local extra="${3:-}"
  local ckpt_file
  # --opt=value: a fingerprint line can begin with "-", which argparse would
  # otherwise read as the next option.
  ckpt_file=$(python3 "$(_sibling_script loop_checkpoint.py)" save \
    --goal "$GOAL_FILE" --iteration "$iteration" --phase "$phase" \
    --extra "$extra" --no-commits "${consecutive_no_commits:-0}" \
    --worker-failures "${consecutive_worker_failures:-0}" \
    --iteration-start-commit "$ITERATION_START_COMMIT" \
    --holdout="$(holdout_state_dir)" \
    --holdout-fingerprint="$(holdout_state_fingerprint)" \
    --holdout-changed-at="$(holdout_state_changed_at)")
  log_info "[CHECKPOINT] iter $iteration $phase → $ckpt_file"
}

_recover_checkpoint() {
  local recovered
  # The --holdout directory is part of the identity: a resume that drops it
  # would reconcile and converge with the held-out gate silently off.
  if ! recovered=$(python3 "$(_sibling_script loop_checkpoint.py)" recover \
      --goal "$GOAL_FILE" --holdout="$(holdout_state_dir)" 2>&1); then
    # The first line is the reason. A hint after it can name the interrupted
    # run's --holdout directory, which must not reach loop.log (inside the
    # checkout by default), so it goes to the terminal only.
    log_error "[RECOVERY] ${recovered%%$'\n'*}"
    case "$recovered" in
      *$'\n'*) printf '%s\n' "${recovered#*$'\n'}" >&2 ;;
    esac
    return 1
  fi
  RECOVERED_ITERATION=$(printf '%s' "$recovered" | python3 -c 'import json,sys; print(json.load(sys.stdin)["iteration"])')
  RECOVERED_PHASE=$(printf '%s' "$recovered" | python3 -c 'import json,sys; print(json.load(sys.stdin)["phase"])')
  RECOVERED_EXTRA=$(printf '%s' "$recovered" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("extra", ""))')
  RECOVERED_NO_COMMITS=$(printf '%s' "$recovered" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("consecutive_no_commits", 0))')
  RECOVERED_WORKER_FAILURES=$(printf '%s' "$recovered" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("consecutive_worker_failures", 0))')
  RECOVERED_START_COMMIT=$(printf '%s' "$recovered" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("iteration_start_commit", ""))')
  holdout_state_restore \
    "$(printf '%s' "$recovered" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("holdout_fingerprint", ""))')" \
    "$(printf '%s' "$recovered" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("holdout_changed_at", ""))')"
  local ckpt_file
  ckpt_file=$(printf '%s' "$recovered" | python3 -c 'import json,sys; print(json.load(sys.stdin)["checkpoint_file"])')
  log_info "[RECOVERY] Resuming iteration $RECOVERED_ITERATION after $RECOVERED_PHASE → $ckpt_file"
}

_clear_checkpoints() {
  python3 "$(_sibling_script loop_checkpoint.py)" clear --goal "$GOAL_FILE"
}

# ─── DRY RUN: preview plan, no claude calls, no state writes ────
run_dry_run_preview() {
  [ -f "$GOAL_FILE" ] || { echo "ERROR: Goal file not found: $GOAL_FILE" >&2; return 1; }
  local open total verify plan est
  open=$(grep -c '^\- \[ \]' "$GOAL_FILE" 2>/dev/null || true); open=${open:-0}
  total=$(grep -c '^\- \[' "$GOAL_FILE" 2>/dev/null || true); total=${total:-0}
  verify=$(_read_verify_cmd)
  est=$(( (open + MAX_WORKERS - 1) / MAX_WORKERS )); [ "$est" -gt "$MAX_ITER" ] && est=$MAX_ITER
  if [ "$total" -eq 0 ] && [ "$FREEFORM" = "true" ]; then plan="freeform (no checklist items in goal file)"
  elif [ "$total" -eq 0 ]; then plan="none -- refused at start: no '- [ ]' items (--freeform waives this)"
  elif [ "$open" -eq 0 ]; then plan="0 -- goal already converged (0 unchecked items)"
  else plan="up to $MAX_WORKERS/iteration, ~$est iteration(s) for $open open item(s) (capped at --max-iter $MAX_ITER)"
  fi
  cat <<EOF
[DRY RUN] Blueprint Loop preview -- no claude calls, no loop-state written
  Goal file:      $GOAL_FILE
  Goal items:     $open open / $total total (unchecked '- [ ]' items)
  Models:         supervisor=$SUPERVISOR_MODEL worker=$WORKER_MODEL
  Iter/workers:   max-iter=$MAX_ITER max-workers=$MAX_WORKERS
  State/log:      $STATE_FILE (would NOT be written) / $LOG_DIR
  Verify cmd:     ${verify:-(none declared in CLAUDE.md)}
  Holdout:        $(holdout_preview)
  Planned tasks:  $plan
EOF
}
# ────────────────────────────────────────────────────────────────

# ─── MAIN BLUEPRINT LOOP ────────────────────────────────────────
run_blueprint_loop() {
  mkdir -p "$LOG_DIR"
  ATTEMPTS_FILE="${STATE_FILE%.json}-attempts.jsonl"
  if [ "$RESUME" != "true" ]; then
    mkdir -p "$(dirname "$ATTEMPTS_FILE")"
    : > "$ATTEMPTS_FILE"   # a fresh run never inherits an old run's failures
  fi
  local iteration=0
  local consecutive_no_commits=0
  local consecutive_worker_failures=0
  local exit_reason="max_iterations"
  local resume_phase=""

  if [ "$RESUME" = "true" ]; then
    _recover_checkpoint || return 2
    iteration=$((RECOVERED_ITERATION - 1))
    consecutive_no_commits=$RECOVERED_NO_COMMITS
    consecutive_worker_failures=$RECOVERED_WORKER_FAILURES
    resume_phase=$RECOVERED_PHASE
    ITERATION_START_COMMIT=$RECOVERED_START_COMMIT
  fi

  log_info "Starting Blueprint Loop"
  log_info "  Goal:         $GOAL_FILE"
  log_info "  Max iter:     $MAX_ITER"
  log_info "  Max workers:  $MAX_WORKERS"
  log_info "  Max worker failures: $MAX_CONSECUTIVE_FAILURES"
  log_info "  Supervisor:   $SUPERVISOR_MODEL"
  log_info "  Workers:      $WORKER_MODEL"
  log_info "  State file:   $STATE_FILE"
  log_info "  Holdout:      $(holdout_summary)"
  holdout_announce

  # POST was already completed before the crash: finish its deterministic
  # convergence/state transition once, then continue at the next iteration.
  if [ "$resume_phase" = "post-done" ]; then
    iteration=$RECOVERED_ITERATION
    ITERATION=$iteration
    if _check_convergence "$iteration"; then
      generate_loop_report "$iteration" "$exit_reason"
      _clear_checkpoints
      if [ "$exit_reason" = "converged" ]; then return 0; fi
      return 2
    fi
    update_state "$iteration" "${RECOVERED_EXTRA:-0}"
    resume_phase=""
  fi

  while true; do
    iteration=$((iteration + 1))
    ITERATION=$iteration  # make available to node functions
    local task_file="$LOG_DIR/iter-${iteration}-tasks.txt"
    local all_workers_succeeded=false

    log_info ""
    log_info "═══ Iteration $iteration / $MAX_ITER ═══"

    if [ "$resume_phase" != "workers-done" ]; then
      if check_stop_sentinel; then exit_reason="user_stop"; break; fi
      if ! node_pre_flight; then exit_reason="pre_flight_failed"; break; fi
      ITERATION_START_COMMIT=$(git rev-parse HEAD 2>/dev/null || true)
      if check_interrupt; then exit_reason="interrupted"; break; fi
      # A resumed pre-done checkpoint can already have an exhausted ledger.
      if [ "$resume_phase" = "pre-done" ] && _attempts_exhausted; then break; fi
      node_health_check
      node_hydrate_context
      node_parse_todo
      _save_checkpoint "$iteration" "pre-done"

      local tasks_json task_count=0
      if ! tasks_json=$(node_supervisor "$iteration"); then
        exit_reason="supervisor_failed"
        break
      fi
      tasks_json=$(node_drop_parked_tasks "$tasks_json")
      node_score_and_write "$tasks_json" "$task_file" >/dev/null
      if [ -n "$task_file" ] && [ -f "$task_file" ]; then
        task_count=$(grep -c '===TASK===' "$task_file" 2>/dev/null || true)
      fi
      if [ "$task_count" -eq 0 ]; then
        consecutive_no_commits=$((consecutive_no_commits + 1))
        log_warn "No executable tasks this iteration (consecutive empty: $consecutive_no_commits / $MAX_CONSECUTIVE_NO_COMMITS)"
        if [ "$consecutive_no_commits" -ge "$MAX_CONSECUTIVE_NO_COMMITS" ]; then
          log_error "$MAX_CONSECUTIVE_NO_COMMITS consecutive empty iterations — loop appears stuck"
          exit_reason="stuck_no_tasks"
          break
        fi
        _check_convergence "$iteration" && break
        update_state "$iteration" 0
        continue
      fi
      node_run_workers "$task_file"
      all_workers_succeeded="$WORKERS_SUCCEEDED"
      _save_checkpoint "$iteration" "workers-done" "$all_workers_succeeded"
    else
      log_info "[RECOVERY] Workers already completed; continuing at POST"
      [ "$RECOVERED_EXTRA" = "true" ] && all_workers_succeeded=true
      resume_phase=""
    fi

    # [DET] Check for interrupt before syntax check (LangGraph breakpoint)
    if check_interrupt; then
      exit_reason="interrupted"
      break
    fi

    # [DET] syntax_check
    local syntax_failures
    syntax_failures=$(node_syntax_check)

    # [LLM] fix_node — only if needed, at most MAX_FIX_ATTEMPTS times per iter
    if [ -n "$syntax_failures" ]; then
      log_warn "Syntax failures detected — calling fix node (attempt 1/$MAX_FIX_ATTEMPTS)"
      node_fix_syntax "$syntax_failures"

      # Re-check after fix attempt
      syntax_failures=$(node_syntax_check)
      if [ -n "$syntax_failures" ]; then
        log_warn "Syntax still failing after fix — reverting broken files"
        while IFS= read -r f; do
          if [ -n "$f" ]; then
            git checkout -- "$f" 2>/dev/null && log_warn "Reverted: $f" || true
          fi
        done < <(printf "%b" "$syntax_failures")
      fi
    fi

    # [DET] test_sample
    local test_result=0
    node_test_sample || test_result=$?

    # [LLM] Mid-iteration fix — Stripe pattern: test fails → fix → re-test
    # One retry only. If it fails again, give up on this iteration (don't commit bad code)
    if [ $test_result -ne 0 ]; then
      log_warn "test_sample failed — attempting mid-iteration fix (1 attempt)"

      # Create fix tasks from the failed test context
      local fix_task_file="$LOG_DIR/iter-${ITERATION}-fix-tasks.txt"
      _create_fix_tasks "$fix_task_file" || true

      if [ -f "$fix_task_file" ] && [ -s "$fix_task_file" ]; then
        # Run fix workers
        node_run_workers "$fix_task_file"
        [ "$WORKERS_SUCCEEDED" = "true" ] || all_workers_succeeded=false

        # Re-run syntax + test to verify fix
        local fix_syntax_failures
        fix_syntax_failures=$(node_syntax_check)
        syntax_failures="$fix_syntax_failures"
        if [ -n "$fix_syntax_failures" ]; then
          log_warn "Fix introduced syntax errors — reverting"
          while IFS= read -r f; do
            [ -n "$f" ] && git checkout -- "$f" 2>/dev/null || true
          done < <(printf "%b" "$fix_syntax_failures")
        fi

        local fix_test_result=0
        node_test_sample || fix_test_result=$?
        test_result=$fix_test_result
        if [ $fix_test_result -ne 0 ]; then
          log_warn "Mid-iteration fix failed — completion remains unverified"
          consecutive_worker_failures=$((consecutive_worker_failures + 1))
          update_state "$iteration" 0
          # Fall through to convergence_check
        fi
      fi
    fi

    local verify_result
    verify_result=$(node_verify)

    # [DET] holdout — --holdout scenarios outside the repository (loop_holdout.sh).
    # Runs whatever the gates above said: the supervisor's next context needs
    # the count, and a red holdout under a green verify_cmd is the signal.
    local holdout_result=0
    node_holdout || holdout_result=$?
    holdout_note_divergence "$test_result"

    # Workers never edit the goal; the coordinator requires every gate.
    if [ "$all_workers_succeeded" = "true" ] && [ -z "$syntax_failures" ] \
       && [ "$test_result" -eq 0 ] && _verify_passed "$verify_result" \
       && [ "$holdout_result" -eq 0 ]; then
      node_reconcile_goal "$task_file" || true
    else
      log_warn "Skipping goal reconciliation because an execution or verification gate did not pass"
    fi
    node_record_attempts "$task_file" "$iteration" "$all_workers_succeeded" \
      "$syntax_failures" "$test_result" "$verify_result" "$holdout_result"

    # [DET] commit_changes
    local new_commits
    if ! new_commits=$(node_commit_changes); then
      exit_reason="commit_failed"
      break
    fi

    if [ "${new_commits:-0}" -eq 0 ]; then
      consecutive_no_commits=$((consecutive_no_commits + 1))
      log_warn "No commits this iteration (consecutive no-commit: $consecutive_no_commits)"
    else
      consecutive_no_commits=0
      log_success "Counted $new_commits commit(s) in iteration $iteration"
    fi
    if [ "$all_workers_succeeded" = "true" ]; then
      consecutive_worker_failures=0
    else
      consecutive_worker_failures=$((consecutive_worker_failures + 1))
      log_warn "Worker execution failed (consecutive: $consecutive_worker_failures)"
      if [ "$consecutive_worker_failures" -ge "$MAX_CONSECUTIVE_FAILURES" ]; then
        log_error "$MAX_CONSECUTIVE_FAILURES consecutive worker failures — all workers failed, writing blocker"
        {
          echo "## Blocker [$(date '+%Y-%m-%d %H:%M')]"
          echo "All $MAX_CONSECUTIVE_FAILURES consecutive worker runs returned failure."
          echo "Likely causes: workers hitting permission errors, wrong working directory, or unresolvable task conflicts."
          echo "Iteration: $iteration"
          echo "Last goal: $GOAL_FILE"
        } >> .claude/blockers.md
        exit_reason="all_workers_failed"
        break
      fi
    fi

    # [DET] checkpoint after POST
    _save_checkpoint "$iteration" "post-done" "${new_commits:-0}"

    # [DET] Deterministic convergence_check
    # Convergence = no more unchecked items in goal file, OR max iterations hit, OR stuck
    _check_convergence "$iteration" && break
    update_state "$iteration" "${new_commits:-0}"
  done

  generate_loop_report "$iteration" "$exit_reason"
  case "$exit_reason" in
    converged|max_iterations|stuck_no_commits|stuck_no_tasks|attempts_exhausted)
      _clear_checkpoints
      ;;
  esac
  # Exit status has to separate the three outcomes a caller actually has to act
  # on. It used to collapse "gave up" into success: every ceiling and every
  # stall returned 0, so `loop-runner.sh goal.md && echo done` printed done
  # after a run that stalled on iteration 3 of 20 with the goal untouched, and
  # start.sh wrote "completed" on the strength of that.
  #   0 — the goal was reached, or a human asked the run to stop
  #   1 — a stage failed outright; the run broke
  #   2 — the run gave up with goal items still unchecked (ceiling hit or stalled)
  case "$exit_reason" in
    supervisor_failed|commit_failed|pre_flight_failed|all_workers_failed) return 1 ;;
    converged|user_stop|interrupted) return 0 ;;
    *) return 2 ;;
  esac
}
# ────────────────────────────────────────────────────────────────

main() {
  parse_args "$@"

  if [ -z "$GOAL_FILE" ]; then
    print_usage
    exit 1
  fi

  # Before the dry run too: an in-repo holdout is refused whatever the mode.
  holdout_validate "$HOLDOUT_DIR" || exit 1
  holdout_warn_named "$HOLDOUT_DIR" "$GOAL_FILE" "$CONTEXT_FILE"

  if [ "$DRY_RUN" = "true" ]; then run_dry_run_preview; exit $?; fi

  refuse_checkbox_free_goal || exit 1
  run_blueprint_loop
}

main "$@"
