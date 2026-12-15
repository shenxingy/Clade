# shellcheck shell=bash
# Sourced by tests/test-loop.sh (which reached its 1500-line cap): the
# run-tasks-parallel.sh verify-after-timeout cases. Uses the suite's framework
# (section, assert_*, pass/fail, setup_test_repo) and its TEST_DIR/SCRIPTS_DIR.

# A worker that wrote a passing change and then overran its timeout. The retry
# used to `git checkout . && git clean -fd` and the last attempt ended
# PERMANENTLY FAILED, so the passing patch was thrown away unchecked. A task's
# `verify:` line now runs in the worktree before that reset. The stub claude
# writes result.txt, records whether the file was already there (a retry that
# kept it would say "present"), then sleeps past the 1 s timeout. The timeout
# judge (analyze_timeout runs `claude --setting-sources ""`) gets a canned line.
section "run-tasks-parallel.sh — verify after timeout"
# macOS ships no timeout(1); with_timeout falls back to perl there.
# shellcheck source=with-timeout.sh
. "$(dirname "${BASH_SOURCE[0]}")/with-timeout.sh"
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
      with_timeout --kill-after=5s 90s bash "$SCRIPTS_DIR/run-tasks-parallel.sh" tasks.txt 2>&1 )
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
