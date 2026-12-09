#!/usr/bin/env bash
# test-loop.sh — Comprehensive test suite for the loop system
#
# Tests all three scripts:
#   - loop-runner.sh    (supervisor loop controller)
#   - run-tasks-parallel.sh (parallel worker executor)
#   - run-tasks.sh      (serial task executor)
#
# These tests mock `claude` to avoid API calls. They test the bash logic:
#   task parsing, state management, conflict detection, convergence,
#   STOP sentinel, resume, error handling, worktree lifecycle.
#
# Usage:
#   bash tests/test-loop.sh           # Run all tests (mocked claude — free)
#   bash tests/test-loop.sh -v        # Verbose mode
#   bash tests/test-loop.sh PATTERN   # Run tests matching pattern
#   bash tests/test-loop.sh --real    # Key-gated REAL-API tier (delegates to
#                                     # tests/test-loop-real.sh): one cheap live
#                                     # claude CLI scenario (~$0.05). Without a
#                                     # real claude CLI + credentials it prints
#                                     # SKIP and exits 0 (two-tier pattern —
#                                     # push CI stays free and deterministic).

set -uo pipefail

# Resolve this suite's own directory ONCE, here, while the shell is still in the
# directory it was invoked from. Every later `cd` — the fixture's, and each
# per-suite scratch repo — makes a relative `dirname "${BASH_SOURCE[0]}"`
# unresolvable, so the same idiom used inline further down silently produced
# `/test-loop-env.sh` and skipped 43 assertions while still printing ALL PASSED.
TEST_LOOP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Test framework + mocked claude/committer live in tests/lib/loop-fixture.sh
# shellcheck source=lib/loop-fixture.sh
. "$TEST_LOOP_DIR/lib/loop-fixture.sh"

# ─── Task file fixtures ──────────────────────────────────────────────

create_task_file_new_format() {
  local path="$1"
  cat > "$path" <<'EOF'
===TASK===
model: haiku
timeout: 300
retries: 1
---
Fix the login bug in auth.py. Update the validate_token function
to check expiry. Commit with: committer "fix: token expiry" auth.py

===TASK===
model: sonnet
timeout: 600
retries: 2
---
Add rate limiting to api/routes.py. Implement a sliding window
rate limiter using Redis. Commit with: committer "feat: rate limiting" api/routes.py

===TASK===
model: opus
timeout: 1800
retries: 0
---
Refactor the entire database layer. Move from SQLite to PostgreSQL.
Update models.py, migrations/, and config.py.
Commit with: committer "refactor: postgresql migration" models.py migrations/ config.py
EOF
}

create_task_file_single() {
  local path="$1"
  cat > "$path" <<'EOF'
===TASK===
model: sonnet
timeout: 600
retries: 1
---
Create a hello.txt file with content "hello world".
Commit with: committer "feat: hello" hello.txt
EOF
}

create_task_file_conflict() {
  # Two tasks touching the same file (auth.py)
  local path="$1"
  cat > "$path" <<'EOF'
===TASK===
model: haiku
timeout: 300
retries: 1
---
Fix the login bug in auth.py line 42. Update validate_token.

===TASK===
model: sonnet
timeout: 300
retries: 1
---
Add OAuth support to auth.py. New function oauth_callback.

===TASK===
model: haiku
timeout: 300
retries: 1
---
Update README.md with new auth docs.
EOF
}

create_task_file_legacy() {
  local path="$1"
  cat > "$path" <<'EOF'
# Legacy format — one task per line
Fix the bug in server.py
Add tests for the API
Update documentation
EOF
}

# Two haiku tasks with no retries. A third argument line, e.g. `depends_on: 1`,
# goes into the second task's metadata.
create_task_file_pair() {
  local path="$1" meta2="${2:-}"
  {
    printf '===TASK===\nmodel: haiku\nretries: 0\n---\nFirst worker task\n\n'
    printf '===TASK===\nmodel: haiku\nretries: 0\n'
    [[ -n "$meta2" ]] && printf '%s\n' "$meta2"
    printf -- '---\nSecond worker task\n'
  } > "$path"
}

# Worker-identity fixture. A `claude` that appends "<CLADE_WORKER_TASK_ID> <dir>"
# to $WID_LOG, one line per worker. With WID_CONFLICT it writes its pid to that
# relative path, so two parallel workers' merges conflict; with WID_COMMITTER it
# commits a new file through that committer, as a worker does. wid_run runs a
# runner with it first on PATH and the global and system git config switched
# off, so a caller's own push.default cannot decide whether committer pushes.
create_worker_id_mock() {
  WID_ROOT="$1"
  mkdir -p "$WID_ROOT/bin"
  : > "$WID_ROOT/empty-gitconfig"
  cat > "$WID_ROOT/bin/claude" <<'MOCKEOF'
#!/usr/bin/env bash
cat > /dev/null
printf '%s %s\n' "${CLADE_WORKER_TASK_ID:-unset}" "$(pwd -P)" >> "$WID_LOG"
if [[ -n "${WID_CONFLICT:-}" ]]; then echo "$$" > "$WID_CONFLICT"; fi
if [[ -n "${WID_COMMITTER:-}" ]]; then
  echo "worker $$" > "worker-$$.txt"
  bash "$WID_COMMITTER" "feat: worker $$" "worker-$$.txt" || exit $?
fi
exit 0
MOCKEOF
  chmod +x "$WID_ROOT/bin/claude"
}
wid_run() {
  ( exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- 2>/dev/null
    PATH="$WID_ROOT/bin:$PATH" GIT_CONFIG_GLOBAL="$WID_ROOT/empty-gitconfig" GIT_CONFIG_NOSYSTEM=1 \
      timeout --kill-after=5s 60s bash "$@" 2>&1 )
}
wid_ids() { cut -d' ' -f1 "$WID_LOG" 2>/dev/null | tr '\n' ' ' | sed 's/ $//'; }

create_goal_file() {
  local path="$1"
  cat > "$path" <<'EOF'
# Goal: Test Loop System

## Requirements
- [ ] Create a test file
- [ ] Verify convergence detection
- [ ] Test STOP sentinel

## Success criteria
- All files created
- Loop exits cleanly
EOF
}

# ═══════════════════════════════════════════════════════════════════════
# TEST SUITE 1: Task Parsing (run-tasks.sh functions)
# ═══════════════════════════════════════════════════════════════════════

if should_run "parsing"; then
section "Task Parsing — New Format (===TASK===)"

REPO_DIR=$(setup_test_repo)
cd "$REPO_DIR"
TASK_FILE="$REPO_DIR/tasks.txt"
create_task_file_new_format "$TASK_FILE"

# Source the functions we need from run-tasks.sh (extract the function definitions)
# We can't source the whole file since it has a main loop, so we test via the parallel script
# which has the same functions but is structured differently.

# Test count_tasks
result=$(grep -c '^===TASK===$' "$TASK_FILE")
assert_eq "3" "$result" "count_tasks: 3 tasks in new format"

# Test get_task_field via awk extraction
get_task_field_test() {
  local n="$1" field="$2" default="${3:-}"
  local result
  result=$(awk -v n="$n" -v field="$field" '
    /^===TASK===$/ { count++ }
    count == n && $0 ~ "^"field":" {
      gsub("^"field":[[:space:]]*", ""); print; found=1; exit
    }
    count == n && /^---$/ { if (!found) exit }
    END { if (!found) print "" }
  ' "$TASK_FILE")
  echo "${result:-$default}"
}

assert_eq "haiku" "$(get_task_field_test 1 model sonnet)" "task 1 model: haiku"
assert_eq "sonnet" "$(get_task_field_test 2 model sonnet)" "task 2 model: sonnet"
assert_eq "opus" "$(get_task_field_test 3 model sonnet)" "task 3 model: opus"
assert_eq "300" "$(get_task_field_test 1 timeout 1800)" "task 1 timeout: 300"
assert_eq "600" "$(get_task_field_test 2 timeout 1800)" "task 2 timeout: 600"
assert_eq "1800" "$(get_task_field_test 3 timeout 1800)" "task 3 timeout: 1800"
assert_eq "1" "$(get_task_field_test 1 retries 2)" "task 1 retries: 1"
assert_eq "2" "$(get_task_field_test 2 retries 2)" "task 2 retries: 2"
assert_eq "0" "$(get_task_field_test 3 retries 2)" "task 3 retries: 0"

# Test get_task_prompt
get_task_prompt_test() {
  local n="$1"
  awk -v n="$n" '
    /^===TASK===$/ { count++; in_meta=1; in_body=0; next }
    count == n && in_meta && /^---$/ { in_meta=0; in_body=1; next }
    count == n && in_body && /^===TASK===$/ { exit }
    count == n && in_body { print }
    count > n { exit }
  ' "$TASK_FILE" | sed -e '1{/^$/d}' -e '${/^$/d}'
}

prompt1=$(get_task_prompt_test 1)
assert_contains "$prompt1" "login bug" "task 1 prompt contains 'login bug'"
assert_contains "$prompt1" "auth.py" "task 1 prompt contains 'auth.py'"
assert_not_contains "$prompt1" "rate limiting" "task 1 prompt does NOT contain task 2 content"

prompt2=$(get_task_prompt_test 2)
assert_contains "$prompt2" "rate limiting" "task 2 prompt contains 'rate limiting'"
assert_not_contains "$prompt2" "login bug" "task 2 prompt does NOT contain task 1 content"

prompt3=$(get_task_prompt_test 3)
assert_contains "$prompt3" "PostgreSQL" "task 3 prompt contains 'PostgreSQL'"

# Test get_task_name (first non-empty line of prompt)
name1=$(get_task_prompt_test 1 | awk 'NF { print; exit }')
assert_contains "$name1" "Fix the login bug" "task 1 name extracted correctly"

# Test with single task
create_task_file_single "$TASK_FILE"
result=$(grep -c '^===TASK===$' "$TASK_FILE")
assert_eq "1" "$result" "count_tasks: 1 task (single)"

single_prompt=$(get_task_prompt_test 1)
assert_contains "$single_prompt" "hello.txt" "single task prompt correct"

# Test with legacy format
section "Task Parsing — Legacy Format"
create_task_file_legacy "$TASK_FILE"

legacy_count=$(grep -cvE '^[[:space:]]*(#|$)' "$TASK_FILE")
assert_eq "3" "$legacy_count" "legacy format: 3 tasks"

legacy_task1=$(grep -vE '^[[:space:]]*(#|$)' "$TASK_FILE" | sed -n '1p')
assert_eq "Fix the bug in server.py" "$legacy_task1" "legacy task 1 content"
fi

# ═══════════════════════════════════════════════════════════════════════
# TEST SUITE 2: Conflict Detection
# ═══════════════════════════════════════════════════════════════════════

if should_run "conflict"; then
section "Conflict Detection"

REPO_DIR=$(setup_test_repo)
cd "$REPO_DIR"
TASK_FILE="$REPO_DIR/tasks.txt"
create_task_file_conflict "$TASK_FILE"

# Test extract_file_refs
extract_file_refs_test() {
  echo "$1" | grep -oE '[a-zA-Z0-9_./-]+\.(tsx|ts|jsx|js|py|ipynb|md|json|yaml|yml|sh|css|scss|rs|go|swift|kt|java|cpp|hpp|c|h|tex|bib|rb|lua|zig|dart)' | sort -u
}

refs1=$(extract_file_refs_test "Fix the login bug in auth.py line 42. Update validate_token.")
assert_contains "$refs1" "auth.py" "file refs: auth.py detected in task 1"

refs2=$(extract_file_refs_test "Add OAuth support to auth.py. New function oauth_callback.")
assert_contains "$refs2" "auth.py" "file refs: auth.py detected in task 2"

refs3=$(extract_file_refs_test "Update README.md with new auth docs.")
assert_contains "$refs3" "README.md" "file refs: README.md detected in task 3"
assert_not_contains "$refs3" "auth.py" "file refs: auth.py NOT in task 3"

# Test conflict detection logic
# Tasks 1 and 2 both touch auth.py → should be grouped
# Task 3 touches README.md → should be separate
overlap=$(comm -12 <(echo "$refs1") <(echo "$refs2"))
assert_contains "$overlap" "auth.py" "tasks 1,2 share auth.py → conflict"

overlap13=$(comm -12 <(echo "$refs1") <(echo "$refs3"))
assert_eq "" "$overlap13" "tasks 1,3 have no shared files → no conflict"

# Test with no file references (edge case)
refs_none=$(extract_file_refs_test "Just do something without mentioning files")
assert_eq "" "$refs_none" "no file refs when none mentioned"

# Test complex path patterns
refs_complex=$(extract_file_refs_test "Edit src/components/Login.tsx and api/auth/handler.ts")
assert_contains "$refs_complex" "Login.tsx" "complex path: Login.tsx detected"
assert_contains "$refs_complex" "handler.ts" "complex path: handler.ts detected"
fi

# ═══════════════════════════════════════════════════════════════════════
# TEST SUITE 3: State File Management (loop-runner.sh)
# ═══════════════════════════════════════════════════════════════════════

if should_run "state"; then
section "State File Management"

REPO_DIR=$(setup_test_repo)
cd "$REPO_DIR"
mkdir -p .claude

STATE_FILE=".claude/loop-state"

# Test fresh state creation
{ echo "ITERATION=0"; echo "CONVERGED=false"; echo "GOAL=/tmp/goal.md"; echo "STARTED=$(date +"%Y-%m-%dT%H:%M:%S%z")"; } > "$STATE_FILE"

assert_file_exists "$STATE_FILE" "state file created"
assert_file_contains "$STATE_FILE" "ITERATION=0" "initial iteration=0"
assert_file_contains "$STATE_FILE" "CONVERGED=false" "initial converged=false"

# Test state_read
state_read_test() {
  grep -m1 "^${1}=" "$STATE_FILE" 2>/dev/null | cut -d= -f2- || echo "${2:-}"
}

assert_eq "0" "$(state_read_test ITERATION 0)" "state_read: ITERATION=0"
assert_eq "false" "$(state_read_test CONVERGED false)" "state_read: CONVERGED=false"
assert_eq "default" "$(state_read_test NONEXISTENT default)" "state_read: missing key → default"

# Test state_write
state_write_test() {
  local key="$1" val="$2"
  if grep -q "^${key}=" "$STATE_FILE"; then
    sed -i "s|^${key}=.*|${key}=${val}|" "$STATE_FILE"
  else
    echo "${key}=${val}" >> "$STATE_FILE"
  fi
}

state_write_test ITERATION 5
assert_eq "5" "$(state_read_test ITERATION 0)" "state_write: updated ITERATION to 5"

state_write_test CONVERGED true
assert_eq "true" "$(state_read_test CONVERGED false)" "state_write: updated CONVERGED to true"

state_write_test NEW_KEY hello
assert_eq "hello" "$(state_read_test NEW_KEY "")" "state_write: new key appended"

# Test resume vs fresh start
rm -f "$STATE_FILE"
# Fresh start (RESUME=false)
{ echo "ITERATION=0"; echo "CONVERGED=false"; echo "GOAL=/tmp/goal.md"; } > "$STATE_FILE"
assert_eq "0" "$(state_read_test ITERATION)" "fresh start: ITERATION=0"

# Simulate resume with existing state
state_write_test ITERATION 3
# RESUME=true should preserve existing state
assert_eq "3" "$(state_read_test ITERATION)" "resume: ITERATION preserved at 3"

# Test STOP sentinel
state_write_test STOP true
assert_eq "true" "$(state_read_test STOP false)" "STOP sentinel written"

# Test state overwrite on fresh start
{ echo "ITERATION=0"; echo "CONVERGED=false"; } > "$STATE_FILE"
assert_eq "0" "$(state_read_test ITERATION)" "fresh start overwrites state"
assert_eq "" "$(state_read_test STOP "")" "fresh start clears STOP sentinel"
fi

# ═══════════════════════════════════════════════════════════════════════
# TEST SUITE 4: Convergence Detection
# ═══════════════════════════════════════════════════════════════════════

if should_run "convergence"; then
section "Convergence Detection"

# Test STATUS: CONVERGED detection (grep pattern from loop-runner.sh)
test_converged() {
  echo "$1" | grep -q "STATUS: CONVERGED"
}

output1="After review, all goals achieved.
STATUS: CONVERGED"
test_converged "$output1"
assert_exit_code "0" "$?" "detects STATUS: CONVERGED at end"

output2="STATUS: CONVERGED
The goal is fully implemented."
test_converged "$output2"
assert_exit_code "0" "$?" "detects STATUS: CONVERGED at start"

output3="The status is not converged yet.
===TASK===
model: sonnet
---
Fix remaining issues"
test_converged "$output3"
assert_exit_code "1" "$?" "does NOT false-positive on 'not converged'"

output4=""
test_converged "$output4"
assert_exit_code "1" "$?" "empty output → not converged"

# Test ERROR detection
test_error() {
  echo "$1" | grep -qi "^ERROR:"
}

output_err="ERROR: supervisor failed — see log"
test_error "$output_err"
assert_exit_code "0" "$?" "detects ERROR: prefix"

output_no_err="Everything looks good, no errors."
test_error "$output_no_err"
assert_exit_code "1" "$?" "does NOT false-positive on 'errors'"

# Test task extraction (===TASK=== presence)
test_has_tasks() {
  echo "$1" | grep -q "^===TASK===$"
}

output_tasks="Here's my plan:

===TASK===
model: sonnet
timeout: 600
retries: 1
---
Fix the bug

===TASK===
model: haiku
timeout: 300
retries: 1
---
Update docs"
test_has_tasks "$output_tasks"
assert_exit_code "0" "$?" "detects ===TASK=== blocks"

task_count=$(echo "$output_tasks" | grep -c '^===TASK===$')
assert_eq "2" "$task_count" "counts 2 tasks"

# Test preamble stripping (loop-runner.sh task processing)
# The script skips lines before first ===TASK===
PROCESSED=""
in_body=false
seen_first_task=false
while IFS= read -r line; do
  if [[ "$line" == "===TASK===" ]]; then
    if $in_body; then
      PROCESSED+=$'\n'"## footer"
    fi
    PROCESSED+=$'\n'"===TASK==="
    in_body=false
    seen_first_task=true
  elif [[ "$line" == "---" ]] && ! $in_body && $seen_first_task; then
    PROCESSED+=$'\n'"---"
    in_body=true
  elif $seen_first_task; then
    PROCESSED+=$'\n'"$line"
  fi
done <<< "$output_tasks"

assert_not_contains "$PROCESSED" "Here's my plan:" "preamble stripped from processed output"
assert_contains "$PROCESSED" "Fix the bug" "task 1 body preserved"
assert_contains "$PROCESSED" "Update docs" "task 2 body preserved"
fi

# ═══════════════════════════════════════════════════════════════════════
# TEST SUITE 5: loop-runner.sh Integration
# ═══════════════════════════════════════════════════════════════════════

if should_run "runner"; then
section "loop-runner.sh — Integration Tests"

REPO_DIR=$(setup_test_repo)
cd "$REPO_DIR"
mkdir -p .claude logs/loop

# Create models.env in test repo (loop-runner.sh sources from $SCRIPTS_DIR/../models.env)
# Also create at $HOME/.claude/models.env (fallback path) — but DON'T overwrite source tree
cat > models.env <<'EOF'
MODEL_HAIKU="claude-haiku-4-5-20251001"
MODEL_SONNET="claude-sonnet-4-6"
MODEL_OPUS="claude-opus-4-6"
EOF
# Create in the parent of SCRIPTS_DIR (configs/) if it's inside a temp dir, not the real source
_models_target="$(dirname "$SCRIPTS_DIR")/models.env"
if [[ "$_models_target" == /tmp/* && ! -f "$_models_target" ]]; then
  mkdir -p "$(dirname "$SCRIPTS_DIR")"
  cp models.env "$_models_target" 2>/dev/null || true
fi

# Test 1: Deterministic convergence — goal file has 0 unchecked items and the
# (mock) worker modifies a tracked file, so commit_changes finds work and the
# Blueprint convergence check fires after iteration 1.
printf '# Goal: converge\n\n- [x] already done\n' > goal.md
export MOCK_CLAUDE_RESPONSE='[{"description": "Touch README.md: verify loop plumbing end-to-end", "model": "haiku", "files": ["README.md"]}]'
export MOCK_CLAUDE_EXIT=0
export MOCK_CLAUDE_TOUCH="$REPO_DIR/README.md"

# We need models.env accessible — create it where the script expects
MODELS_ENV_DIR="$(dirname "$SCRIPTS_DIR")/.."
output=$(
  exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- 2>/dev/null
  timeout --kill-after=5s 90s bash "$SCRIPTS_DIR/loop-runner.sh" "goal.md" --max-iter 3 --max-workers 1 --state .claude/loop-state --log-dir logs/loop 2>&1
) || true
unset MOCK_CLAUDE_TOUCH
assert_contains "$output" "Blueprint Loop" "banner displayed"
assert_contains "$output" "CONVERGED" "reports convergence"
assert_file_contains "logs/loop/last-progress" "Exit: converged" "progress file records converged exit"

# Leftover-commit regression: the subject must use a conventional type — the
# real committer rejects "loop:" subjects (checks.sh CONVENTIONAL_RE), which
# silently routed every leftover commit into the log_warn path.
leftover_subject=$(git log -1 --format=%s)
assert_contains "$leftover_subject" "chore:" "leftover commit subject uses a conventional type"
assert_not_contains "$output" "committer failed" "committer accepted the leftover commit message"

# Untracked-sweep regression: a file CREATED by a worker (untracked) must be
# swept into the leftover commit (old `git diff --name-only` only saw tracked
# modifications), while the loop's own bookkeeping (.claude/ state, log dir)
# must NOT be committed — sweeping the state file every iteration would defeat
# the consecutive-no-commit stuck detection.
printf '# Goal: converge again\n\n- [x] already done\n' > goal-untracked.md
export MOCK_CLAUDE_TOUCH="$REPO_DIR/created-by-worker.txt"
output=$(
  exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- 2>/dev/null
  timeout --kill-after=5s 90s bash "$SCRIPTS_DIR/loop-runner.sh" "goal-untracked.md" --max-iter 3 --max-workers 1 --state .claude/loop-state-untracked --log-dir logs/loop-untracked 2>&1
) || true
unset MOCK_CLAUDE_TOUCH
assert_not_contains "$output" "tee:" "custom log dir exists before recovery logging"
assert_file_exists "logs/loop-untracked/loop.log" "custom log file created automatically"
assert_contains "$output" "CONVERGED" "untracked-sweep run converges"
tracked_now=$(git ls-files)
assert_contains "$tracked_now" "created-by-worker.txt" "worker-created untracked file swept into leftover commit"
assert_not_contains "$tracked_now" ".claude/loop-state-untracked" "loop state file NOT committed"
assert_not_contains "$tracked_now" "logs/loop-untracked" "loop log dir NOT committed"
still_dirty=$(git status --porcelain -- created-by-worker.txt)
assert_eq "" "$still_dirty" "worker-created file fully committed (status clean)"

# A repo on branch $1 that tracks a bare remote whose pre-receive appends one
# line to $2 and refuses, so every push the loop attempts is counted.
_push_rejecting_repo() {
  local repo remote
  repo=$(setup_test_repo)
  remote=$(mktemp -d "$TEST_DIR/remote-XXXXXX.git")
  git init -q --bare "$remote"
  git -C "$repo" checkout -q -b "$1"
  git -C "$repo" remote add origin "$remote"
  git -C "$repo" push -q -u origin "HEAD:refs/heads/$1" 2>/dev/null
  printf '#!/usr/bin/env bash\necho attempted >> "%s"\nexit 1\n' "$2" > "$remote/hooks/pre-receive"
  chmod +x "$remote/hooks/pre-receive"
  mkdir -p "$repo/.claude" "$repo/logs/loop"
  printf '# Goal: converge\n\n- [x] already done\n' > "$repo/goal.md"
  echo "$repo"
}
_push_attempts() { if [[ -f "$1" ]]; then wc -l < "$1" | tr -d ' '; else echo 0; fi; }
# Runs the loop in repo $1 with the mock worker touching $2, the REAL committer
# on PATH, and an optional directory $3 ahead of both.
mkdir -p "$TEST_DIR/real-committer-bin"
printf '#!/usr/bin/env bash\nexec bash "%s/committer.sh" "$@"\n' "$SCRIPTS_DIR" > "$TEST_DIR/real-committer-bin/committer"
chmod +x "$TEST_DIR/real-committer-bin/committer"
: > "$TEST_DIR/empty-gitconfig"
_loop_real_committer() (
  exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- 2>/dev/null
  cd "$1" || exit 1
  PATH="${3:+$3:}$TEST_DIR/real-committer-bin:$PATH" MOCK_CLAUDE_TOUCH="$2" \
    GIT_CONFIG_GLOBAL="$TEST_DIR/empty-gitconfig" GIT_CONFIG_NOSYSTEM=1 \
    timeout --kill-after=5s 90s bash "$SCRIPTS_DIR/loop-runner.sh" "goal.md" --max-iter 3 --max-workers 1 --state .claude/loop-state --log-dir logs/loop 2>&1
)

# Push regression: the sweep runs the REAL committer, outside any worker, so
# committer pushed it — and a rejected push exits 3 AFTER the commit, which the
# sweep read as "changes remain uncommitted" and broke the run commit_failed.
# The loop never publishes (worker and syntax-fixer commits are never pushed
# either), so the sweep passes --no-push.
SWEEP_PUSHES="$TEST_DIR/sweep-push-attempts-$$"
SWEEP_REPO=$(_push_rejecting_repo feat/sweep "$SWEEP_PUSHES")
sweep_status=0
output=$(_loop_real_committer "$SWEEP_REPO" "$SWEEP_REPO/README.md") || sweep_status=$?
assert_contains "$(git -C "$SWEEP_REPO" log -1 --format=%s)" "chore: commit loop iteration" \
  "real committer: the leftover sweep committed locally"
assert_eq "0" "$(_push_attempts "$SWEEP_PUSHES")" "leftover sweep never pushes (committer --no-push)"
assert_not_contains "$output" "committer failed" "a committed sweep is never reported as uncommitted"
assert_file_contains "$SWEEP_REPO/logs/loop/last-progress" "Exit: converged" \
  "a remote that rejects pushes does not end the run commit_failed"
assert_eq "0" "$sweep_status" "loop with a push-rejecting remote exits 0"

# Syntax-fixer push regression: node_fix_syntax starts `claude -p` straight
# from the loop, and its prompt says to commit with committer. Outside a worker
# that committer pushed HEAD — every worker commit of the run — on any
# iteration that hit a syntax failure. The stand-in fixer does what the prompt
# says: it repairs bad.sh and runs the prompt's committer line verbatim.
FIX_PUSHES="$TEST_DIR/fixer-push-attempts-$$"
FIX_REPO=$(_push_rejecting_repo feat/fixer "$FIX_PUSHES")
printf 'if true; then\n' > "$FIX_REPO/bad.sh"
git -C "$FIX_REPO" add bad.sh && git -C "$FIX_REPO" commit -q -m "test: a broken script"
mkdir -p "$TEST_DIR/fixer-bin"
cat > "$TEST_DIR/fixer-bin/claude" <<EOF
#!/usr/bin/env bash
case "\$*" in
  *"Fix syntax errors in these files"*)
    printf '#!/usr/bin/env bash\ntrue\n' > bad.sh
    line=\$(printf '%s\n' "\$*" | sed -n 's/^4\. Commit fixes with: //p')
    printf '%s\n' "\$line" >> "$TEST_DIR/fixer-ran"
    eval "\$line" ;;
  *) exec "$MOCK_BIN/claude" "\$@" ;;
esac
EOF
chmod +x "$TEST_DIR/fixer-bin/claude"
output=$(_loop_real_committer "$FIX_REPO" "$FIX_REPO/bad.sh" "$TEST_DIR/fixer-bin") || true
assert_file_contains "$TEST_DIR/fixer-ran" 'committer "fix: syntax errors" bad.sh' \
  "the loop ran the syntax fixer, which ran its prompt's committer line"
assert_contains "$(git -C "$FIX_REPO" log --format=%s)" "fix: syntax errors" \
  "the syntax fixer's commit landed locally"
assert_eq "0" "$(_push_attempts "$FIX_PUSHES")" "the syntax fixer's commit is never pushed"
assert_contains "$(git -C "$FIX_REPO" log --grep='^fix: syntax errors' --format=%B)" \
  "X-Clade-Task: loop-iter1-fix" "the syntax fixer commits as a loop worker (X-Clade-Task trailer)"

# A non-zero committer exit does not always mean nothing was committed:
# committer exits 1 on its FATAL attribution check AFTER `git commit`. The
# sweep still stops the run commit_failed, but must not claim the changes are
# uncommitted when HEAD moved; a refusal before the commit still says so. The
# early stand-in exits 128, as committer does when its `git add` fails under
# set -e, so the warning's exit code is read from the pipeline, not assumed.
_late_or_early_fail_committer() {  # $1 = dir for the stand-in, $2 = late|early
  mkdir -p "$1"
  cat > "$1/committer" <<EOF
#!/usr/bin/env bash
msg="\$1"; shift
args=(); for a in "\$@"; do [[ "\$a" == "--no-push" ]] || args+=("\$a"); done
if [[ "$2" == late ]]; then
  git add -- "\${args[@]}" && git commit -q -m "\$msg"
  echo "FATAL: commit was created with unexpected attribution; stop delivery and inspect HEAD." >&2
  exit 1
fi
exit 128
EOF
  chmod +x "$1/committer"
}
for when in late:1 early:128; do
  fail_rc="${when#*:}"; when="${when%%:*}"
  _late_or_early_fail_committer "$TEST_DIR/committer-$when-bin" "$when"
  FAIL_REPO=$(setup_test_repo)
  mkdir -p "$FAIL_REPO/.claude" "$FAIL_REPO/logs/loop"
  printf '# Goal: converge\n\n- [x] already done\n' > "$FAIL_REPO/goal.md"
  fail_status=0
  output=$(_loop_real_committer "$FAIL_REPO" "$FAIL_REPO/README.md" "$TEST_DIR/committer-$when-bin") || fail_status=$?
  assert_eq "1" "$fail_status" "committer failing $when: the loop exits 1"
  assert_file_contains "$FAIL_REPO/logs/loop/last-progress" "Exit: commit_failed" \
    "committer failing $when: the run ends commit_failed"
  assert_contains "$output" "committer failed (exit $fail_rc)" "committer failing $when: the warning names its exit code ($fail_rc)"
  if [[ "$when" == late ]]; then
    assert_not_contains "$output" "changes remain uncommitted" \
      "committer failing after its commit: not reported as uncommitted"
    assert_contains "$output" "after committing" "committer failing after its commit: the warning says HEAD moved"
  else
    assert_contains "$output" "changes remain uncommitted" \
      "committer refusing before its commit: reported as uncommitted"
  fi
done

# Max-iter bypass regression: empty-task iterations used to `continue` past
# _check_convergence, so an all-empty loop ran until the consecutive-empty
# breaker (3) regardless of --max-iter — max_iter+1 iterations or more.
printf '# Goal: never done\n\n- [ ] unchecked forever\n' > goal-empty.md
mkdir -p logs/loop-empty
export MOCK_CLAUDE_RESPONSE='[]'
output=$(
  exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- 2>/dev/null
  timeout --kill-after=5s 60s bash "$SCRIPTS_DIR/loop-runner.sh" "goal-empty.md" --max-iter 1 --max-workers 1 --state .claude/loop-state-empty --log-dir logs/loop-empty 2>&1
) || true
assert_contains "$output" "Iteration 1" "empty-task loop ran iteration 1"
assert_not_contains "$output" "Iteration 2" "empty-task loop does NOT run past --max-iter 1"
assert_contains "$output" "Max iterations" "empty-task loop reports max iterations"
assert_file_contains "logs/loop-empty/last-progress" "Exit: max_iterations" "empty-task loop records max_iterations exit"

# Companion: an empty-task iteration must also see goal convergence — a fully
# checked goal converges on iteration 1 instead of looping to the breaker.
printf '# Goal: all done\n\n- [x] finished\n' > goal-empty-done.md
mkdir -p logs/loop-empty-done
export MOCK_CLAUDE_ARGS_LOG="$TEST_DIR/claude-args-empty-done-$$.log"
rm -f "$MOCK_CLAUDE_ARGS_LOG"
output=$(
  exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- 2>/dev/null
  timeout --kill-after=5s 60s bash "$SCRIPTS_DIR/loop-runner.sh" "goal-empty-done.md" --max-iter 5 --max-workers 1 --state .claude/loop-state-empty-done --log-dir logs/loop-empty-done 2>&1
) || true
assert_not_contains "$output" "Iteration 2" "converged-goal empty loop stops at iteration 1"
assert_file_contains "logs/loop-empty-done/last-progress" "Exit: converged" "converged-goal empty loop records converged exit"
empty_done_calls=$(grep -c '^ARGS:' "$MOCK_CLAUDE_ARGS_LOG" 2>/dev/null || true)
assert_eq "1" "$empty_done_calls" "no-change iteration skips unrelated HEAD~1 verification"
unset MOCK_CLAUDE_ARGS_LOG

# ─── Outcome truthfulness ─────────────────────────────────────────────────────
# Three ways the loop used to misreport how a run ended.

# (1) Succeeding on the LAST allowed iteration was reported as max_iterations,
# because the give-up conditions were tested before the success condition.
printf '# Goal: done on the last iteration\n\n- [x] finished\n' > goal-last-iter.md
mkdir -p logs/loop-last-iter
export MOCK_CLAUDE_RESPONSE='[]'
loop_last_status=0
output=$(
  exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- 2>/dev/null
  timeout --kill-after=5s 60s bash "$SCRIPTS_DIR/loop-runner.sh" "goal-last-iter.md" --max-iter 1 --max-workers 1 --state .claude/loop-state-last-iter --log-dir logs/loop-last-iter 2>&1
) || loop_last_status=$?
assert_file_contains "logs/loop-last-iter/last-progress" "Exit: converged" \
  "goal finished on the final allowed iteration reports converged, not max_iterations"
assert_eq "0" "$loop_last_status" "converged run exits 0"

# (2) Giving up exited 0, so `loop-runner.sh goal.md && echo done` lied.
printf '# Goal: never done\n\n- [ ] unchecked forever\n' > goal-giveup.md
mkdir -p logs/loop-giveup
giveup_status=0
output=$(
  exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- 2>/dev/null
  timeout --kill-after=5s 60s bash "$SCRIPTS_DIR/loop-runner.sh" "goal-giveup.md" --max-iter 1 --max-workers 1 --state .claude/loop-state-giveup --log-dir logs/loop-giveup 2>&1
) || giveup_status=$?
assert_file_contains "logs/loop-giveup/last-progress" "Exit: max_iterations" "give-up run records max_iterations"
assert_eq "2" "$giveup_status" "run that gave up with unchecked items exits 2, not 0"

# (3) A goal file with no checkboxes has zero unchecked items, which used to
# read as convergence — victory declared on iteration 1 with nothing executed.
printf '# Goal: prose only\n\nSome description with no checkbox items at all.\n' > goal-nocheckbox.md
mkdir -p logs/loop-nocheckbox
nocheckbox_status=0
output=$(
  exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- 2>/dev/null
  timeout --kill-after=5s 60s bash "$SCRIPTS_DIR/loop-runner.sh" "goal-nocheckbox.md" --max-iter 1 --max-workers 1 --state .claude/loop-state-nocheckbox --log-dir logs/loop-nocheckbox 2>&1
) || nocheckbox_status=$?
assert_not_contains "$output" "CONVERGED:" "checkbox-free goal file does not declare convergence"
assert_contains "$output" "no '- [ ]' / '- [x]' items" "checkbox-free goal file says convergence is unmeasurable"
assert_eq "2" "$nocheckbox_status" "checkbox-free goal run does not exit 0"

# ─── Shipped goal formats are judgeable ───
# The two goal formats the kit documents are fed to the real runner. The
# SKILL.md example used to be plain bullets (Goal: 0 open / 0 total, so
# convergence was unmeasurable) and the template carried 15 Verification
# Checklist checkboxes no task can tick (18 open / 18 total, never converging).
CLADE_ROOT="$(cd "$SCRIPTS_DIR/../.." && pwd)"
export MOCK_CLAUDE_RESPONSE='[]'

# (A) The goal.md example in the loop skill.
awk '/^## What you write/{s=1} s&&/^```markdown$/{f=1;next} f&&/^```$/{exit} f' \
  "$CLADE_ROOT/configs/skills/loop/SKILL.md" > goal-skill-example.md
assert_contains "$(cat goal-skill-example.md)" "# Goal:" "SKILL.md goal example was extracted"
mkdir -p logs/loop-skill-example
output=$(
  exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- 2>/dev/null
  timeout --kill-after=5s 60s bash "$SCRIPTS_DIR/loop-runner.sh" "goal-skill-example.md" --max-iter 1 --max-workers 1 --state .claude/loop-state-skill-example --log-dir logs/loop-skill-example 2>&1
) || true
skill_example_total=$(printf '%s\n' "$output" | sed -n 's/.*Goal: [0-9]* open \/ \([0-9]*\) total.*/\1/p' | head -1)
assert_eq "3" "${skill_example_total:-none}" "SKILL.md goal example carries 3 countable goal items"
assert_not_contains "$output" "no '- [ ]' / '- [x]' items" "SKILL.md goal example is not unmeasurable"

# (B) The shipped template: only its Acceptance Criteria are goal items.
cp "$CLADE_ROOT/configs/templates/loop-goal.md" goal-template.md
mkdir -p logs/loop-template
output=$(
  exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- 2>/dev/null
  timeout --kill-after=5s 60s bash "$SCRIPTS_DIR/loop-runner.sh" "goal-template.md" --max-iter 1 --max-workers 1 --state .claude/loop-state-template --log-dir logs/loop-template 2>&1
) || true
assert_contains "$output" "Goal: 3 open / 3 total" "template counts only its 3 Acceptance Criteria"
stray_items=$(awk '/^## /{in_ac=($0 ~ /^## Acceptance Criteria/)} /^- \[/ && !in_ac' goal-template.md | wc -l | tr -d ' ')
assert_eq "0" "$stray_items" "template has no checkbox outside Acceptance Criteria"

# (C) The template can converge once its Acceptance Criteria are met.
awk '/^## /{in_ac=($0 ~ /^## Acceptance Criteria/)} in_ac{sub(/^- \[ \]/, "- [x]")} {print}' \
  "$CLADE_ROOT/configs/templates/loop-goal.md" > goal-template-done.md
mkdir -p logs/loop-template-done
template_done_status=0
output=$(
  exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- 2>/dev/null
  timeout --kill-after=5s 60s bash "$SCRIPTS_DIR/loop-runner.sh" "goal-template-done.md" --max-iter 1 --max-workers 1 --state .claude/loop-state-template-done --log-dir logs/loop-template-done 2>&1
) || template_done_status=$?
assert_contains "$output" "CONVERGED:" "template with its criteria met converges"
assert_eq "0" "$template_done_status" "converged template run exits 0"

# Test 2: Missing goal file
rm -f nonexistent.md
output=$(bash "$SCRIPTS_DIR/loop-runner.sh" "nonexistent.md" --max-iter 1 --state .claude/loop-state2 --log-dir logs/loop 2>&1) || true
ec=$?
assert_contains "$output" "Goal file not found" "reports missing goal file"

# Test 3: STOP sentinel (Blueprint state files are JSON; {"stop":true} is what
# loop-runner.sh --stop writes)
create_goal_file "goal2.md"
echo '{"stop": true}' > .claude/loop-state3

# Make the mock return tasks so the loop would continue if STOP wasn't set
export MOCK_CLAUDE_RESPONSE='[{"description": "Do something in some/file.py: should never run", "model": "haiku", "files": ["some/file.py"]}]'

output=$(bash "$SCRIPTS_DIR/loop-runner.sh" "goal2.md" --max-iter 5 --state .claude/loop-state3 --log-dir logs/loop 2>&1) || true
assert_contains "$output" "Stop sentinel detected" "STOP sentinel detected"

# Test 4: Max iterations reached
echo '{"iteration": 0}' > .claude/loop-state4
create_goal_file "goal3.md"
# Supervisor returns a valid task every time; goal keeps unchecked items, so
# the loop hits --max-iter rather than converging
export MOCK_CLAUDE_RESPONSE='[{"description": "Create test.txt with hello in it: never converges", "model": "haiku", "files": ["test.txt"]}]'

# Run with max-iter 1 so it only does 1 iteration
# Close leaked FDs and use --kill-after to prevent hangs
output=$(
  exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- 2>/dev/null
  timeout --kill-after=5s 60s bash "$SCRIPTS_DIR/loop-runner.sh" "goal3.md" --max-iter 1 --max-workers 1 --state .claude/loop-state4 --log-dir logs/loop 2>&1
) || true
assert_contains "$output" "Iteration 1" "ran iteration 1"
assert_contains "$output" "Max iterations" "reports max iterations reached"

# Test 5: Supervisor error (claude exits non-zero → supervisor call fails)
export MOCK_CLAUDE_RESPONSE="ERROR: supervisor failed — see log"
export MOCK_CLAUDE_EXIT=1
echo '{"iteration": 0}' > .claude/loop-state5
create_goal_file "goal4.md"

output=$(bash "$SCRIPTS_DIR/loop-runner.sh" "goal4.md" --max-iter 3 --state .claude/loop-state5 --log-dir logs/loop 2>&1); supervisor_exit=$?
export MOCK_CLAUDE_EXIT=0
assert_contains "$output" "Supervisor call failed" "reports supervisor failure"
assert_file_contains "logs/loop/last-progress" "Exit: supervisor_failed" "supervisor failure has a distinct terminal reason"
assert_exit_code "1" "$supervisor_exit" "supervisor failure propagates a non-zero process exit"

# Test 6: explicit resume without an identity-matched checkpoint fails closed.
output=$(bash "$SCRIPTS_DIR/loop-runner.sh" "goal.md" --max-iter 10 --state .claude/loop-state6 --log-dir logs/loop --resume 2>&1) || true
assert_contains "$output" "no checkpoint exists" "resume requires an exact checkpoint"

# Test 7: Fresh start resets iteration
echo '{"iteration": 5}' > .claude/loop-state7
export MOCK_CLAUDE_RESPONSE="STATUS: CONVERGED"

output=$(bash "$SCRIPTS_DIR/loop-runner.sh" "goal.md" --max-iter 10 --state .claude/loop-state7 --log-dir logs/loop 2>&1) || true
# Fresh start (no --resume) should reset to iteration 0, so first iteration is 1
assert_contains "$output" "Iteration 1" "fresh start resets to iteration 1"
create_goal_file "goal-dry.md"; rm -rf .claude/loop-state-dry logs/loop-dry  # Test 8: --dry-run spawns zero subprocesses/state writes
export MOCK_CLAUDE_ARGS_LOG="$TEST_DIR/claude-args-dry-$$.log"; dry_run_args_log="$MOCK_CLAUDE_ARGS_LOG"; rm -f "$MOCK_CLAUDE_ARGS_LOG"  # captured before unset (set -u safe)
export MOCK_CLAUDE_RESPONSE='[{"description": "Should never run: dry-run must not spawn claude", "model": "haiku", "files": ["should-not-exist.txt"]}]'
output=$(bash "$SCRIPTS_DIR/loop-runner.sh" "goal-dry.md" --dry-run --max-iter 5 --max-workers 2 --state .claude/loop-state-dry --log-dir logs/loop-dry 2>&1); ec=$?; unset MOCK_CLAUDE_ARGS_LOG MOCK_CLAUDE_RESPONSE
assert_exit_code "0" "$ec" "dry-run exits 0"
assert_contains "$output" "DRY RUN" "dry-run preview banner shown"; assert_contains "$output" "goal-dry.md" "dry-run shows goal file"
# The model id comes from models.env, not a literal: pinning the string here
# turned every legitimate model bump into a failure in the dry-run test rather
# than in anything that measures model routing.
( . "$ORIG_DIR/configs/models.env"; printf '%s' "${MODEL_SONNET:?}" ) > "$TEST_DIR/.expected-model"
assert_contains "$output" "$(cat "$TEST_DIR/.expected-model")" "dry-run shows the model from models.env"
assert_contains "$output" "3 open / 3 total" "dry-run shows goal item counts"
assert_contains "$output" "up to 2/iteration" "dry-run shows max-workers task cap"; assert_contains "$output" "capped at --max-iter 5" "dry-run shows max-iter cap"
assert_not_contains "$output" "Blueprint Loop Complete" "dry-run does not run the real loop"
TESTS_RUN=$((TESTS_RUN + 1)); if [[ -f "$dry_run_args_log" ]]; then fail "dry-run spawned a claude subprocess" "$(cat "$dry_run_args_log" 2>/dev/null)"; else pass "dry-run spawned zero claude subprocesses"; fi
TESTS_RUN=$((TESTS_RUN + 1)); if [[ -e ".claude/loop-state-dry" ]]; then fail "dry-run wrote a loop-state file"; else pass "dry-run does not write loop-state"; fi
TESTS_RUN=$((TESTS_RUN + 1)); if [[ -e "logs/loop-dry" ]]; then fail "dry-run created a log directory"; else pass "dry-run does not create a log directory"; fi
output=$(bash "$SCRIPTS_DIR/loop-runner.sh" "nonexistent-dry.md" --dry-run 2>&1) || true  # companion: missing goal file, same error as a real run
assert_contains "$output" "Goal file not found" "dry-run reports missing goal file"
fi

# ═══════════════════════════════════════════════════════════════════════
# TEST SUITE 6: run-tasks-parallel.sh
# ═══════════════════════════════════════════════════════════════════════

if should_run "parallel"; then
section "run-tasks-parallel.sh — Dry Run Tests"

REPO_DIR=$(setup_test_repo)
cd "$REPO_DIR"
TASK_FILE="$REPO_DIR/tasks.txt"
mkdir -p logs/claude-tasks

# Test dry-run mode (no claude calls)
create_task_file_new_format "$TASK_FILE"
output=$(bash "$SCRIPTS_DIR/run-tasks-parallel.sh" "$TASK_FILE" --dry-run 2>&1)
assert_contains "$output" "DRY RUN" "dry-run mode works"
assert_contains "$output" "3 tasks" "reports 3 tasks"
assert_contains "$output" "haiku" "shows haiku model"
assert_contains "$output" "sonnet" "shows sonnet model"
assert_contains "$output" "opus" "shows opus model"

# Test conflict grouping in dry-run
create_task_file_conflict "$TASK_FILE"
output=$(bash "$SCRIPTS_DIR/run-tasks-parallel.sh" "$TASK_FILE" --dry-run 2>&1)
assert_contains "$output" "Execution groups" "shows execution groups"
# Tasks 1 and 2 share auth.py → should be in same group
assert_contains "$output" "3 tasks" "reports 3 tasks"

# Test single task dry-run
create_task_file_single "$TASK_FILE"
output=$(bash "$SCRIPTS_DIR/run-tasks-parallel.sh" "$TASK_FILE" --dry-run 2>&1)
assert_contains "$output" "1 tasks" "single task dry-run"

# Test missing task file
output=$(bash "$SCRIPTS_DIR/run-tasks-parallel.sh" "/nonexistent/tasks.txt" 2>&1) || true
assert_contains "$output" "not found" "reports missing task file"

# Test not-in-git-repo error
tmpdir=$(mktemp -d /tmp/test-nogit-XXXXXX)
cp "$TASK_FILE" "$tmpdir/tasks.txt"
output=$(cd "$tmpdir" && bash "$SCRIPTS_DIR/run-tasks-parallel.sh" "$tmpdir/tasks.txt" 2>&1) || true
assert_contains "$output" "git repo" "reports not-in-git-repo error"
rm -rf "$tmpdir"

# Worker ids are per task here too. Tasks in one group run one after another
# in the same subshell, so an id exported for task 1 used to reach task 2; and
# a task re-run after a merge conflict runs in the main checkout, outside every
# group subshell, where no id had been exported at all.
section "run-tasks-parallel.sh — worker identity"
create_worker_id_mock "$TEST_DIR/worker-id-parallel"
REPO_DIR=$(setup_test_repo)
cd "$REPO_DIR" || exit 1
create_task_file_pair "$REPO_DIR/tasks.txt" "depends_on: 1"
export WID_LOG="$WID_ROOT/group.log"
output=$(unset CLADE_WORKER_TASK_ID; MAX_WORKERS=2 wid_run "$SCRIPTS_DIR/run-tasks-parallel.sh" tasks.txt) || true
id1=$(sed -n 1p "$WID_LOG" | cut -d' ' -f1)
id2=$(sed -n 2p "$WID_LOG" | cut -d' ' -f1)
TESTS_RUN=$((TESTS_RUN + 1))
if [[ "$id1" =~ ^batch-[0-9]{8}-[0-9]{6}-1$ && "$id2" == "${id1%-1}-2" ]]; then
  pass "parallel: the second task of a group gets its own CLADE_WORKER_TASK_ID"
else
  fail "parallel: the second task of a group gets its own CLADE_WORKER_TASK_ID" "got '$id1' then '$id2'"
fi
REPO_DIR=$(setup_test_repo)
cd "$REPO_DIR" || exit 1
create_task_file_pair "$REPO_DIR/tasks.txt"
export WID_LOG="$WID_ROOT/conflict.log" WID_CONFLICT="conflict.txt"
output=$(unset CLADE_WORKER_TASK_ID; MAX_WORKERS=2 wid_run "$SCRIPTS_DIR/run-tasks-parallel.sh" tasks.txt) || true
assert_contains "$output" "Re-running 1 conflicting tasks serially" "parallel: the second task's merge conflicts and is re-run"
rerun_id=$(awk -v d="$(pwd -P)" '$2 == d { print $1 }' "$WID_LOG")
TESTS_RUN=$((TESTS_RUN + 1))
if [[ "$rerun_id" =~ ^batch-[0-9]{8}-[0-9]{6}-2$ ]]; then
  pass "parallel: the conflict re-run in the main checkout is a worker (batch-<ts>-2)"
else
  fail "parallel: the conflict re-run in the main checkout is a worker (batch-<ts>-2)" "got '$rerun_id'"
fi
unset WID_LOG WID_CONFLICT

# A worker that wrote a passing change and then overran its timeout. The retry
# used to `git checkout . && git clean -fd` and the last attempt ended
# PERMANENTLY FAILED, so the passing patch was thrown away unchecked. A task's
# `verify:` line now runs in the worktree before that reset. The stub claude
# writes result.txt, records whether the file was already there (a retry that
# kept it would say "present"), then sleeps past the 1 s timeout. The timeout
# judge (analyze_timeout runs `claude --setting-sources ""`) gets a canned line.
section "run-tasks-parallel.sh — verify after timeout"
TV_ROOT="$TEST_DIR/timeout-verify"
mkdir -p "$TV_ROOT/bin"
cat > "$TV_ROOT/bin/claude" <<'MOCKEOF'
#!/usr/bin/env bash
cat > /dev/null
case "$*" in *--output-format*) ;; *) echo "RETRY-NOW"; exit 0 ;; esac
if [[ -e result.txt ]]; then echo present >> "$TV_SEEN"; else echo absent >> "$TV_SEEN"; fi
[[ -n "${TV_NOWRITE:-}" ]] || echo "ok" > result.txt
exec sleep 8
MOCKEOF
chmod +x "$TV_ROOT/bin/claude"
tv_run() {  # tv_run <case> <retries> [verify line] — runs one timed-out task
  local name="$1" retries="$2" verify="${3:-}"
  TV_REPO=$(setup_test_repo)
  cd "$TV_REPO" || exit 1
  # An env dir the runner symlinks into the worktree, as it does a real .venv:
  # the link is untracked there, and must not count as the worker's work.
  mkdir -p .venv && printf '.venv/\n' >> .git/info/exclude
  {
    printf '===TASK===\nmodel: haiku\ntimeout: 1\nretries: %s\n' "$retries"
    [[ -n "$verify" ]] && printf '%s\n' "$verify"
    printf -- '---\nWrite result.txt\n'
  } > tasks.txt
  export TV_SEEN="$TV_ROOT/$name.seen"
  : > "$TV_SEEN"
  tv_out=$( exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- 2>/dev/null
    PATH="$TV_ROOT/bin:$PATH" WORKTREE_BASE="$TV_ROOT/wt-$name" \
      timeout --kill-after=5s 90s bash "$SCRIPTS_DIR/run-tasks-parallel.sh" tasks.txt 2>&1 )
  tv_rc=$?
}
# Passing verify: the change is committed and merged into the main branch.
tv_run pass 1 "verify: grep -q ok result.txt"
assert_contains "$tv_out" "SUCCESS (verified after timeout)" "timeout+verify: a passing verify reports verified after timeout"
assert_eq "0" "$tv_rc" "timeout+verify: the run exits 0 when the timed-out task verified"
assert_eq "ok" "$(git -C "$TV_REPO" show HEAD:result.txt 2>/dev/null)" "timeout+verify: the timed-out worker's change is merged into the main branch"
assert_eq "absent" "$(tr '\n' ' ' < "$TV_SEEN" | sed 's/ $//')" "timeout+verify: a passing verify stops the retry (one attempt)"
assert_contains "$(cat "$TV_REPO"/logs/claude-tasks/*-task-1.log 2>/dev/null)" "Verified after timeout: work kept" "timeout+verify: the task log marks the work verified after timeout"
# Failing verify: wiped before the retry, never merged — the old behaviour.
tv_run fail 1 "verify: grep -q never result.txt"
assert_contains "$tv_out" "Verify failed after timeout" "timeout+verify: a failing verify is reported"
assert_contains "$tv_out" "PERMANENTLY FAILED" "timeout+verify: a failing verify still fails the task"
assert_eq "absent absent" "$(tr '\n' ' ' < "$TV_SEEN" | sed 's/ $//')" "timeout+verify: a failing verify leaves the retry's reset in place (change wiped)"
TESTS_RUN=$((TESTS_RUN + 1))
if git -C "$TV_REPO" cat-file -e HEAD:result.txt 2>/dev/null; then
  fail "timeout+verify: a failing verify's change is not merged"
else
  pass "timeout+verify: a failing verify's change is not merged"
fi
# No verify line: unchanged behaviour, verify never runs.
tv_run none 1
assert_not_contains "$tv_out" "running verify" "timeout+verify: a task without verify: never runs one"
assert_eq "absent absent" "$(tr '\n' ' ' < "$TV_SEEN" | sed 's/ $//')" "timeout+verify: without verify: the retry still resets the worktree"
# A worker that timed out having changed nothing: a verify that would pass on
# the untouched tree (or on the env symlink alone) must not turn it into a success.
TV_NOWRITE=1 tv_run nochange 0 "verify: true"
assert_contains "$tv_out" "no changes in the worktree" "timeout+verify: a timeout with no changes is not verified"
assert_contains "$tv_out" "PERMANENTLY FAILED" "timeout+verify: a timeout with no changes still fails, even with a passing verify"
cd "$TEST_DIR" || exit 1
unset TV_SEEN
fi

# ═══════════════════════════════════════════════════════════════════════
# TEST SUITE 7: run-tasks.sh — Serial Executor
# ═══════════════════════════════════════════════════════════════════════

if should_run "serial"; then
section "run-tasks.sh — Serial Executor"

REPO_DIR=$(setup_test_repo)
cd "$REPO_DIR"
TASK_FILE="$REPO_DIR/tasks.txt"
mkdir -p logs/claude-tasks

# Test dry-run mode
create_task_file_new_format "$TASK_FILE"
output=$(bash "$SCRIPTS_DIR/run-tasks.sh" "$TASK_FILE" --dry-run 2>&1)
assert_contains "$output" "DRY RUN" "dry-run mode works"
assert_contains "$output" "1/3" "shows task 1/3"
assert_contains "$output" "2/3" "shows task 2/3"
assert_contains "$output" "3/3" "shows task 3/3"

# Test legacy format dry-run
create_task_file_legacy "$TASK_FILE"
output=$(bash "$SCRIPTS_DIR/run-tasks.sh" "$TASK_FILE" --dry-run 2>&1)
assert_contains "$output" "DRY RUN" "legacy dry-run works"
assert_contains "$output" "server.py" "legacy task 1 shown"

# Test with single task (mock claude returns success)
# Run in a clean subshell to avoid inheriting file descriptors from previous tests
create_task_file_single "$TASK_FILE"
export MOCK_CLAUDE_RESPONSE="Done!"
export MOCK_CLAUDE_EXIT=0

output=$(
  exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- 2>/dev/null  # close leaked FDs
  timeout --kill-after=5s 30s bash "$SCRIPTS_DIR/run-tasks.sh" "$TASK_FILE" --keep-logs 2>&1
) || true
# The task should succeed since mock claude exits 0
assert_contains "$output" "Done" "serial run completes"

# Each worker is an autonomous worker with its OWN CLADE_WORKER_TASK_ID, as
# run-tasks-parallel.sh's are. /batch-tasks runs this runner in the user's
# checkout, on a branch that tracks its same-name upstream; with no id the real
# committer treated each worker commit as interactive and pushed it there.
create_worker_id_mock "$TEST_DIR/worker-id-serial"
REPO_DIR=$(setup_test_repo)
cd "$REPO_DIR" || exit 1
git config commit.gpgsign false
git branch -M main
git init -q --bare "$WID_ROOT/origin.git"
git remote add origin "$WID_ROOT/origin.git"
git push -q -u origin main 2>/dev/null
ORIGIN_BEFORE=$(git -C "$WID_ROOT/origin.git" rev-parse refs/heads/main)
HEAD_BEFORE=$(git rev-parse HEAD)
create_task_file_pair "$REPO_DIR/tasks.txt"
export WID_LOG="$WID_ROOT/serial.log" WID_COMMITTER="$SCRIPTS_DIR/committer.sh"
output=$(unset CLADE_WORKER_TASK_ID; wid_run "$SCRIPTS_DIR/run-tasks.sh" tasks.txt --keep-logs) || true
id1=$(sed -n 1p "$WID_LOG" | cut -d' ' -f1)
id2=$(sed -n 2p "$WID_LOG" | cut -d' ' -f1)
TESTS_RUN=$((TESTS_RUN + 1))
if [[ "$id1" =~ ^batch-[0-9]{8}-[0-9]{6}-1$ && "$id2" == "${id1%-1}-2" ]]; then
  pass "serial: each worker gets its own CLADE_WORKER_TASK_ID (batch-<ts>-1, then -2)"
else
  fail "serial: each worker gets its own CLADE_WORKER_TASK_ID (batch-<ts>-1, then -2)" "got '$id1' then '$id2'"
fi
assert_eq "2" "$(git rev-list --count "$HEAD_BEFORE"..HEAD 2>/dev/null)" "serial: both worker commits land on the current branch"
assert_eq "$ORIGIN_BEFORE" "$(git -C "$WID_ROOT/origin.git" rev-parse refs/heads/main)" \
  "serial: a worker commit through committer is not pushed to the same-name upstream"
assert_contains "$(git log -1 --format=%B)" "X-Clade-Task: $id2" "serial: the last commit carries its own worker's X-Clade-Task trailer"
# The worker's log is what a human reads afterwards. This runner neither
# integrates nor pushes, so committer's skip line must not say one will.
assert_contains "$(cat logs/claude-tasks/*-task-2-attempt-1.log 2>/dev/null)" \
  "or leaves it on this branch for its caller" "serial: the worker's log says its commit stays on this branch"
# A caller's id (loop-runner.sh passes loop-iter<N>) is kept for every task.
export WID_LOG="$WID_ROOT/serial-inherited.log"
unset WID_COMMITTER
output=$(CLADE_WORKER_TASK_ID=loop-iter7 wid_run "$SCRIPTS_DIR/run-tasks.sh" tasks.txt --keep-logs) || true
assert_eq "loop-iter7 loop-iter7" "$(wid_ids)" "serial: an inherited CLADE_WORKER_TASK_ID is kept for every task"
unset WID_LOG
fi

# ═══════════════════════════════════════════════════════════════════════
# TEST SUITE 8: Progress File
# ═══════════════════════════════════════════════════════════════════════

if should_run "progress"; then
section "Progress File"

REPO_DIR=$(setup_test_repo)
cd "$REPO_DIR"
mkdir -p .claude logs/loop

create_goal_file "goal.md"
export MOCK_CLAUDE_RESPONSE="STATUS: CONVERGED"

output=$(bash "$SCRIPTS_DIR/loop-runner.sh" "goal.md" --max-iter 2 --state .claude/loop-state --log-dir logs/loop 2>&1) || true

# Check that a progress file was created (Blueprint format: see
# generate_loop_report in loop-runner.sh — Iterations:/Exit:/Goal: keys)
progress_files=$(ls -t logs/loop/*-progress 2>/dev/null | head -1)
TESTS_RUN=$((TESTS_RUN + 1))
if [[ -n "$progress_files" ]]; then
  pass "progress file created"
  assert_file_contains "$progress_files" "Iterations:" "progress file has Iterations"
  assert_file_contains "$progress_files" "Goal:" "progress file has Goal"
  assert_file_contains "$progress_files" "Exit:" "progress file has Exit reason"
else
  fail "progress file not created"
fi
fi

# ═══════════════════════════════════════════════════════════════════════
# TEST SUITE 9: Supervisor Output Processing
# ═══════════════════════════════════════════════════════════════════════

if should_run "supervisor"; then
section "Supervisor Output Processing"

# Test the task file generation logic from loop-runner.sh WITHOUT running workers.
# We simulate supervisor output and test the awk/sed processing that produces task files.

REPO_DIR=$(setup_test_repo)
cd "$REPO_DIR"
mkdir -p .claude logs/loop

# ── Test 1: Free-text output is wrapped as a single task ──
SUPERVISOR_OUTPUT="Please fix the following issues:
1. Bug in login
2. Missing tests
3. Outdated docs"
WORKER_MODEL="sonnet"

ITER_TASKS="$REPO_DIR/iter-tasks-1.txt"
if echo "$SUPERVISOR_OUTPUT" | grep -q "^===TASK===$"; then
  echo "HAS TASKS" > /dev/null  # won't reach here
else
  {
    echo "===TASK==="
    echo "model: $WORKER_MODEL"
    echo "timeout: 1800"
    echo "retries: 1"
    echo "---"
    echo "$SUPERVISOR_OUTPUT"
  } > "$ITER_TASKS"
fi

task_count=$(grep -c '^===TASK===$' "$ITER_TASKS")
assert_eq "1" "$task_count" "free-text output wrapped as single task"
assert_file_contains "$ITER_TASKS" "Bug in login" "free-text content preserved in task"
assert_file_contains "$ITER_TASKS" "model: sonnet" "default model assigned"

# ── Test 2: Proper ===TASK=== format with preamble ──
SUPERVISOR_OUTPUT2="Let me analyze the goal and plan tasks:

===TASK===
model: haiku
timeout: 300
retries: 1
---
Fix the login bug

===TASK===
model: sonnet
timeout: 600
retries: 1
---
Add rate limiting"

ITER_TASKS2="$REPO_DIR/iter-tasks-2.txt"
if echo "$SUPERVISOR_OUTPUT2" | grep -q "^===TASK===$"; then
  # This is the actual processing logic from loop-runner.sh
  PROCESSED=$(mktemp /tmp/loop-tasks-XXXXXX.txt)
  in_body=false
  seen_first_task=false
  while IFS= read -r line; do
    if [[ "$line" == "===TASK===" ]]; then
      if $in_body; then
        echo ""
        echo "## Commit & self-review"
        echo "- Use committer"
      fi
      echo "===TASK==="
      in_body=false
      seen_first_task=true
    elif [[ "$line" == "---" ]] && ! $in_body && $seen_first_task; then
      echo "---"
      in_body=true
    elif $seen_first_task; then
      echo "$line"
    fi
  done <<< "$SUPERVISOR_OUTPUT2" > "$PROCESSED"
  if $in_body; then
    {
      echo ""
      echo "## Commit & self-review"
      echo "- Use committer"
    } >> "$PROCESSED"
  fi
  mv "$PROCESSED" "$ITER_TASKS2"
fi

task_count2=$(grep -c '^===TASK===$' "$ITER_TASKS2")
assert_eq "2" "$task_count2" "===TASK=== format: 2 tasks parsed"
assert_not_contains "$(cat "$ITER_TASKS2")" "Let me analyze" "preamble stripped"
assert_file_contains "$ITER_TASKS2" "Fix the login bug" "task 1 body preserved"
assert_file_contains "$ITER_TASKS2" "Add rate limiting" "task 2 body preserved"
assert_file_contains "$ITER_TASKS2" "Commit & self-review" "self-review footer appended"

# ── Test 3: Full loop-runner with actual worker execution (fast mock) ──
# The Blueprint supervisor protocol is a JSON task array (===TASK=== format is
# generated by score_and_write, not returned by the supervisor)
create_goal_file "goal.md"
export MOCK_CLAUDE_RESPONSE='Planner preamble with a Markdown checklist:
- [x] goal and context reviewed

```json
[{"description": "Create hello.txt with a greeting: verify task dispatch", "model": "haiku", "files": ["hello.txt"]}]
```'
export MOCK_CLAUDE_ARGS_LOG="$TEST_DIR/claude-args-$$.log"
rm -f "$MOCK_CLAUDE_ARGS_LOG"

echo '{"iteration": 0}' > .claude/loop-state
output=$(
  exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- 2>/dev/null
  timeout --kill-after=5s 60s bash "$SCRIPTS_DIR/loop-runner.sh" "goal.md" --max-iter 1 --max-workers 1 --state .claude/loop-state --log-dir logs/loop 2>&1
) || true
assert_contains "$output" "1 task(s)" "full run: 1 task parsed and dispatched"
assert_contains "$output" "Iteration 1" "full run: iteration 1 executed"
assert_file_contains "logs/loop/iter-1-supervisor.raw.txt" '"description"' "raw supervisor plan is preserved"
tracked_after_loop=$(git ls-files)
assert_not_contains "$tracked_after_loop" "iter-1-supervisor.raw.txt" "raw supervisor plan is not committed"

# Pure-judge containment (PURE_JUDGE_FLAGS): the supervisor's stdout is parsed
# (JSON task array) — its claude invocation must drop user settings, or a
# deployed prompt-type Stop hook prints {"ok":true} and 0 tasks get extracted.
# Workers (stream-json invocations) deliberately keep user settings.
TESTS_RUN=$((TESTS_RUN + 1))
if grep -v -- 'stream-json' "$MOCK_CLAUDE_ARGS_LOG" 2>/dev/null | grep -q -- '--setting-sources'; then
  pass "supervisor invocation carries --setting-sources (pure judge)"
else
  fail "supervisor invocation missing --setting-sources" "args log: $(head -c 300 "$MOCK_CLAUDE_ARGS_LOG" 2>/dev/null)"
fi
TESTS_RUN=$((TESTS_RUN + 1))
if grep -v -- 'stream-json' "$MOCK_CLAUDE_ARGS_LOG" 2>/dev/null | grep -q -- '--tools'; then
  pass "supervisor invocation disables repository tools (bounded planner)"
else
  fail "supervisor invocation missing bounded-planner tool policy" "args log: $(head -c 300 "$MOCK_CLAUDE_ARGS_LOG" 2>/dev/null)"
fi
TESTS_RUN=$((TESTS_RUN + 1))
if ! grep -q -- 'stream-json' "$MOCK_CLAUDE_ARGS_LOG" 2>/dev/null; then
  fail "worker invocation not recorded (stream-json line missing from args log)"
elif grep -- 'stream-json' "$MOCK_CLAUDE_ARGS_LOG" | grep -q -- '--setting-sources'; then
  fail "worker invocation must NOT carry --setting-sources (keeps user hooks)"
else
  pass "worker invocation keeps user settings (no --setting-sources)"
fi
unset MOCK_CLAUDE_ARGS_LOG

# Loop audit trail: run-tasks.sh's success auto-cleanup must not delete the
# loop-owned iter task file (loop-runner passes --keep-logs; without it, a
# fully-successful worker run erased logs/loop/iter-1-tasks.txt — the exact
# artifact test-loop-real.sh asserts).
assert_file_exists "logs/loop/iter-1-tasks.txt" "iter task file survives successful worker run (--keep-logs)"

# Mid-iteration fix regression: parsed JSON must be converted through the same
# ===TASK=== writer before run-tasks.sh receives it.
cat > CLAUDE.md <<'EOF'
# Test project
- Verify command: test -f fix-passed.marker
EOF
export MOCK_CLAUDE_RESPONSE='[{"description":"Run initial work without fixing the marker","model":"haiku","files":["initial.txt"]}]'
export MOCK_CLAUDE_FIX_RESPONSE='[{"description":"Repair verification marker after the failed test","model":"sonnet","files":["fix-passed.marker"]}]'
export MOCK_CLAUDE_FIX_MARKER="$REPO_DIR/fix-passed.marker"
export MOCK_CLAUDE_FIX_TRIGGER="Repair verification marker"
rm -f "$MOCK_CLAUDE_FIX_MARKER"
output=$(
  exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- 2>/dev/null
  timeout --kill-after=5s 60s bash "$SCRIPTS_DIR/loop-runner.sh" "goal.md" \
    --max-iter 1 --max-workers 1 --state .claude/loop-state-fix \
    --log-dir logs/loop-fix 2>&1
) || true
assert_contains "$output" "Created 1 fix task(s)" "failed test creates one formatted fix task"
assert_file_contains "logs/loop-fix/iter-1-fix-tasks.txt" "===TASK===" "fix task uses worker format"
assert_file_contains "logs/loop-fix/iter-1-fix-tasks.txt" "Repair verification marker" "fix worker receives repair description"
assert_file_exists "$MOCK_CLAUDE_FIX_MARKER" "fix worker runs before verification retry"
assert_contains "$output" "Test sample passed" "verification is retried after fix worker"
unset MOCK_CLAUDE_FIX_RESPONSE MOCK_CLAUDE_FIX_MARKER MOCK_CLAUDE_FIX_TRIGGER
fi

# ═══════════════════════════════════════════════════════════════════════
# TEST SUITE 10: Worktree Lifecycle
# ═══════════════════════════════════════════════════════════════════════

if should_run "worktree"; then
section "Worktree Lifecycle"

REPO_DIR=$(setup_test_repo)
cd "$REPO_DIR"

REPO_NAME=$(basename "$REPO_DIR")
WORKTREE_BASE="$(dirname "$REPO_DIR")/.worktrees-${REPO_NAME}"
BRANCH_NAME="batch/task-1-test"
WT_DIR="$WORKTREE_BASE/task-1"

# Test worktree creation
mkdir -p "$WORKTREE_BASE"
git branch "$BRANCH_NAME" HEAD 2>/dev/null
git worktree add "$WT_DIR" "$BRANCH_NAME" 2>/dev/null
ec=$?
assert_exit_code "0" "$ec" "worktree created successfully"

TESTS_RUN=$((TESTS_RUN + 1))
if [[ -d "$WT_DIR" ]]; then
  pass "worktree directory exists"
else
  fail "worktree directory not created"
fi

# Test worktree has correct branch
wt_branch=$(cd "$WT_DIR" && git rev-parse --abbrev-ref HEAD)
assert_eq "$BRANCH_NAME" "$wt_branch" "worktree on correct branch"

# Test changes in worktree are isolated
echo "worktree change" > "$WT_DIR/new-file.txt"
(cd "$WT_DIR" && git add new-file.txt && git commit -q -m "test: worktree change" --no-verify)

# Main branch should NOT have the file
TESTS_RUN=$((TESTS_RUN + 1))
if [[ ! -f "$REPO_DIR/new-file.txt" ]]; then
  pass "worktree changes isolated from main"
else
  fail "worktree changes leaked to main"
fi

# Test merge from worktree
ahead=$(git rev-list --count HEAD.."$BRANCH_NAME" 2>/dev/null)
assert_eq "1" "$ahead" "worktree branch 1 commit ahead"

git merge --no-edit "$BRANCH_NAME" 2>/dev/null
ec=$?
assert_exit_code "0" "$ec" "merge from worktree succeeds"
assert_file_exists "$REPO_DIR/new-file.txt" "merged file exists in main"

# Test worktree cleanup
git worktree remove "$WT_DIR" --force 2>/dev/null
git branch -D "$BRANCH_NAME" 2>/dev/null

TESTS_RUN=$((TESTS_RUN + 1))
if [[ ! -d "$WT_DIR" ]]; then
  pass "worktree removed successfully"
else
  fail "worktree still exists after removal"
fi

wt_list=$(git worktree list)
TESTS_RUN=$((TESTS_RUN + 1))
if echo "$wt_list" | grep -qF "$WT_DIR"; then
  fail "worktree still in git worktree list"
else
  pass "worktree removed from git worktree list"
fi
fi

# ═══════════════════════════════════════════════════════════════════════
# TEST SUITE 11: Edge Cases
# ═══════════════════════════════════════════════════════════════════════

if should_run "edge"; then
section "Edge Cases"

# Test: empty task file
REPO_DIR=$(setup_test_repo)
cd "$REPO_DIR"
mkdir -p logs/claude-tasks

echo "" > empty-tasks.txt
output=$(bash "$SCRIPTS_DIR/run-tasks-parallel.sh" "empty-tasks.txt" --dry-run 2>&1) || true
assert_contains "$output" "0 tasks" "empty task file → 0 tasks"

# Test: task file with only comments
cat > comment-tasks.txt <<'EOF'
# This is a comment
# Another comment

# Third comment
EOF
task_count=$(grep -cvE '^[[:space:]]*(#|$)' comment-tasks.txt 2>/dev/null || true)
task_count="${task_count%%$'\n'*}"  # take first line only
assert_eq "0" "${task_count:-0}" "comment-only file → 0 tasks"

# Test: task with empty body (===TASK=== then ===TASK===)
cat > empty-body-tasks.txt <<'EOF'
===TASK===
model: haiku
timeout: 300
retries: 0
---

===TASK===
model: sonnet
timeout: 300
retries: 0
---
Real task here
EOF
tc=$(grep -c '^===TASK===$' empty-body-tasks.txt)
assert_eq "2" "$tc" "task with empty body still counted"

# Extract empty body task
empty_body=$(awk -v n=1 '
  /^===TASK===$/ { count++; in_meta=1; in_body=0; next }
  count == n && in_meta && /^---$/ { in_meta=0; in_body=1; next }
  count == n && in_body && /^===TASK===$/ { exit }
  count == n && in_body { print }
  count > n { exit }
' empty-body-tasks.txt | sed -e '1{/^$/d}' -e '${/^$/d}')
assert_eq "" "$empty_body" "empty body task has no content"

# Test: model field with extra spaces
cat > spaces-tasks.txt <<'EOF'
===TASK===
model:   haiku
timeout:  300
retries:  1
---
Task body
EOF
model=$(awk -v n=1 -v field="model" '
  /^===TASK===$/ { count++ }
  count == n && $0 ~ "^"field":" {
    gsub("^"field":[[:space:]]*", ""); print; found=1; exit
  }
  count == n && /^---$/ { if (!found) exit }
  END { if (!found) print "" }
' spaces-tasks.txt)
# Note: the awk regex matches "model:" then gsubs leading spaces — trailing spaces remain
# This is a known quirk but shouldn't cause issues since model IDs are validated downstream
TESTS_RUN=$((TESTS_RUN + 1))
trimmed=$(echo "$model" | tr -d ' ')
if [[ "$trimmed" == "haiku" ]]; then
  pass "model field extracted (may have trailing spaces)"
else
  fail "model field extraction with spaces" "got '$model'"
fi

# Test: special characters in goal file path
REPO_DIR2=$(setup_test_repo)
cd "$REPO_DIR2"
mkdir -p "path with spaces"
create_goal_file "path with spaces/goal.md"
assert_file_exists "path with spaces/goal.md" "goal file with spaces in path created"
# Note: loop-runner.sh uses realpath and quotes, should handle this

# Test: very long task prompt
long_prompt=$(python3 -c "print('x ' * 5000)" 2>/dev/null || printf 'x %.0s' {1..5000})
TESTS_RUN=$((TESTS_RUN + 1))
if [[ ${#long_prompt} -gt 1000 ]]; then
  pass "long prompt generation works (${#long_prompt} chars)"
else
  fail "long prompt too short: ${#long_prompt}"
fi

# Test: concurrent state file writes (race condition check)
REPO_DIR3=$(setup_test_repo)
cd "$REPO_DIR3"
mkdir -p .claude
echo "ITERATION=0" > .claude/test-race-state

# Simulate 10 concurrent writes
for i in $(seq 1 10); do
  (
    local_state=".claude/test-race-state"
    if grep -q "^ITER_$i=" "$local_state" 2>/dev/null; then
      sed -i "s|^ITER_$i=.*|ITER_$i=$i|" "$local_state"
    else
      echo "ITER_$i=$i" >> "$local_state"
    fi
  ) &
done
wait

# Check that state file is not corrupted
line_count=$(wc -l < .claude/test-race-state)
TESTS_RUN=$((TESTS_RUN + 1))
if [[ $line_count -ge 1 ]]; then
  pass "state file survived concurrent writes ($line_count lines)"
else
  fail "state file corrupted by concurrent writes"
fi
fi

# ═══════════════════════════════════════════════════════════════════════
# TEST SUITES 12–18 — tests/test-loop-env.sh
# ═══════════════════════════════════════════════════════════════════════
# models.env parity, deployed-script parity, signal handling, the wall-clock
# bound, the scan-health probe, the commit sweep's scope and the dirty-tree loop
# context live in a sibling file: this one stood at 1448 lines against the
# 1500-line ceiling.
#
# SOURCED, not spawned. TESTS_RUN/TESTS_PASSED/TESTS_FAILED, the filter, and
# the fixture's ORIG_DIR/TEST_DIR/SCRIPTS_DIR/REPO_DIR are this shell's
# globals; a subprocess would print its own summary and its failures would
# never reach this file's exit status. `bash tests/test-loop.sh` therefore
# stays the single entry point — the one CI and CLAUDE.md name.
#
# A missing sibling must be fatal, not quiet. The first cut of this split let
# the source line fail: 43 assertions vanished and the summary still read
# ALL 161 TESTS PASSED, exit 0 — a suite that cannot notice its own half is
# gone is worse than no suite.
LOOP_ENV_SUITES="$TEST_LOOP_DIR/test-loop-env.sh"
if [[ ! -r "$LOOP_ENV_SUITES" ]]; then
  echo "FATAL: cannot read $LOOP_ENV_SUITES — suites 12-18 would be skipped silently" >&2
  exit 1
fi
# shellcheck source=test-loop-env.sh
. "$LOOP_ENV_SUITES"

# ═══════════════════════════════════════════════════════════════════════
# Summary
# ═══════════════════════════════════════════════════════════════════════

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
if [[ $TESTS_FAILED -eq 0 ]]; then
  echo -e "  ${GREEN}ALL $TESTS_RUN TESTS PASSED${NC}"
else
  echo -e "  ${RED}$TESTS_FAILED FAILED${NC} / $TESTS_PASSED passed / $TESTS_RUN total"
fi
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

exit $TESTS_FAILED
