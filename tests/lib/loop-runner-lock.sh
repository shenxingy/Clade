#!/usr/bin/env bash
# Sourced by test-loop.sh in the parallel suite. Use a serial dependency so
# the first worker sees the second registration only if setup finished first.
section "run-tasks-parallel.sh — shared repository ownership"
REPO_DIR=$(setup_test_repo)
cd "$REPO_DIR" || exit 1
runner="$SCRIPTS_DIR/run-tasks-parallel.sh"
create_worker_id_mock "$TEST_DIR/registration"
export WID_LOG="$WID_ROOT/worktrees"
cat > "$WID_ROOT/bin/claude" <<'MOCK'
#!/usr/bin/env bash
cat >/dev/null
if ( : >&9 ) 2>/dev/null; then echo leaked >> "$WID_LOG"; fi
git worktree list --porcelain | grep -c '^worktree ' >> "$WID_LOG"
git checkout -q "$(git branch --show-current)"
MOCK
create_task_file_pair tasks.txt "depends_on: 1"
wt_base="$WID_ROOT/trees"
output=$(WORKTREE_BASE="$wt_base" wid_run "$runner" tasks.txt)
assert_eq "3 3" "$(wid_ids)" "each worker can walk all sibling worktrees before checkout"

# A different checkout shares the lock. The holder never runs a worker,
# and exits without removing the lock file to exercise kernel release.
git worktree add -q --detach "$WID_ROOT/linked" HEAD
cp tasks.txt "$WID_ROOT/linked/tasks.txt"
: > "$WID_LOG"
lock_rc=0
(
  cd "$WID_ROOT/linked" || exit 1
  exec 8>>"$(git rev-parse --git-common-dir)/clade-parallel.lock"
  python3 -c 'import fcntl; fcntl.flock(8, fcntl.LOCK_EX | fcntl.LOCK_NB)' || exit 1
  WORKTREE_BASE="$wt_base" wid_run "$runner" tasks.txt --dry-run > "$WID_ROOT/dry" || exit 1
  WORKTREE_BASE="$wt_base" wid_run "$runner" tasks.txt > "$WID_ROOT/busy"
) || lock_rc=$?
assert_eq 75 "$lock_rc" "a competing runner in a linked checkout reports a temporary failure"
assert_contains "$(cat "$WID_ROOT/dry")" "[DRY RUN]" "a preview does not need an exclusive lock"
assert_eq "" "$(wid_ids)" "a busy runner launches no workers"
git worktree remove --force "$WID_ROOT/linked"
mkdir -p "$wt_base/task-2"
printf 'keep\n' > "$wt_base/task-2/note"
collision_rc=0
output=$(WORKTREE_BASE="$wt_base" wid_run "$runner" tasks.txt) || collision_rc=$?
assert_eq 1 "$collision_rc" "an occupied task path fails the batch"
assert_eq "keep" "$(cat "$wt_base/task-2/note" 2>/dev/null)" "an existing task directory survives"
assert_eq "2" "$(wid_ids)" "the released lock admits the next batch and its other task"
unset WID_LOG
