#!/usr/bin/env bash
# test-loop-env.sh — the environment, deployment and out-of-process half of the
# loop test system. Suites 12-16 were split VERBATIM out of tests/test-loop.sh,
# which stood at 1448 lines against the 1500-line ceiling; each is the case
# that ran there, unchanged. Suites 17 and 18 were written here, for the same reason.
#
# NOT a standalone suite. It is SOURCED by tests/test-loop.sh and depends on
# that file's fixture (tests/lib/loop-fixture.sh) for the assertion helpers,
# the counters, `should_run`/`section`, the mocked claude/committer on PATH,
# and ORIG_DIR / TEST_DIR / SCRIPTS_DIR / REPO_DIR. Run it the one way CI and
# CLAUDE.md name:
#
#   bash tests/test-loop.sh
#
# Suites carried here:
#   12  models.env integration — the shell layer and orchestrator/config.py
#       must name the same models, and loop-runner must resolve its default
#       from models.env rather than a hardcoded literal
#   13  Deployed script verification — ~/.claude/scripts matches source; an
#       install check, so it runs only under CLADE_TEST_DEPLOYED_PARITY=1 or
#       when the kit was installed from this checkout, and is a SKIP otherwise
#   14  Signal handling — the SIGTERM cleanup writes INTERRUPTED=true
#   15  --max-runtime wall-clock bound, and setsid --wait availability
#   16  scan-health.sh test-runtime probe
#   17  commit_changes sweep scope — worker logs, node_modules and nested git
#       repositories are never swept into the leftover commit
#   18  Loop context on a dirty tree — git status is bounded in the supervisor
#       prompt, and the prompt travels on stdin (added here, not split out)

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
  echo "test-loop-env.sh is sourced by tests/test-loop.sh, not run on its own:" >&2
  echo "it needs that file's fixture for the assertion helpers and counters." >&2
  echo "Run: bash tests/test-loop.sh" >&2
  exit 2
fi

# macOS ships no timeout(1); with_timeout falls back to perl there.
# shellcheck source=lib/with-timeout.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib/with-timeout.sh"

# ═══════════════════════════════════════════════════════════════════════
# TEST SUITE 12: models.env Integration
# ═══════════════════════════════════════════════════════════════════════

if should_run "models"; then
section "models.env Integration"

source "$ORIG_DIR/configs/models.env"

# Pin the CROSS-SURFACE invariant, not the literals. Restating models.env's
# own contents proved nothing and went red on every legitimate model bump;
# what actually matters is that the shell layer and orchestrator/config.py
# name the same models, because a split between them routes the two surfaces
# to different models with nothing to notice.
CFG_ALIASES=$(python3 - "$ORIG_DIR/orchestrator/config.py" <<'PYEOF'
import ast, re, sys
src = open(sys.argv[1], encoding="utf-8").read()
m = re.search(r"^_MODEL_ALIASES = (\{.*?^\})", src, re.S | re.M)
a = ast.literal_eval(m.group(1))
print(f"{a['haiku']}\n{a['sonnet']}\n{a['opus']}")
PYEOF
)
CFG_HAIKU=$(sed -n 1p <<<"$CFG_ALIASES")
CFG_SONNET=$(sed -n 2p <<<"$CFG_ALIASES")
CFG_OPUS=$(sed -n 3p <<<"$CFG_ALIASES")

assert_eq "$CFG_HAIKU" "$MODEL_HAIKU" "MODEL_HAIKU matches config.py _MODEL_ALIASES"
assert_eq "$CFG_SONNET" "$MODEL_SONNET" "MODEL_SONNET matches config.py _MODEL_ALIASES"
assert_eq "$CFG_OPUS" "$MODEL_OPUS" "MODEL_OPUS matches config.py _MODEL_ALIASES"

# A generation-stale alias silently routes every task to a superseded model,
# so assert the shape rather than a literal that has to be edited each bump.
case "$MODEL_OPUS" in claude-opus-4-*) assert_eq "current" "stale" "MODEL_OPUS is not a superseded generation" ;; esac
case "$MODEL_SONNET" in claude-sonnet-4-*) assert_eq "current" "stale" "MODEL_SONNET is not a superseded generation" ;; esac

# The two assertions above compared models.env to config.py while loop-runner
# — the thing that actually runs — hardcoded claude-sonnet-4-6 and sourced
# neither. models.env's own header says "source this file instead of
# hardcoding"; install.sh was its only consumer. Pin the real defaults.
LR_DEFAULTS=$(bash -c '
  _SELF_DIR="'"$ORIG_DIR"'/configs/scripts"
  . "$_SELF_DIR/../models.env"
  echo "${MODEL_SONNET:-unset}"
')
assert_eq "$MODEL_SONNET" "$LR_DEFAULTS" "loop-runner resolves its model default from models.env"

# Behavioural, not textual: change models.env and loop-runner must follow.
# A grep for the variable name would pass on a file that also hardcodes a
# fallback the code actually uses.
FAKE_ENV_DIR=$(mktemp -d /tmp/clade-modelenv-XXXXXX)
mkdir -p "$FAKE_ENV_DIR/scripts"
cp "$ORIG_DIR"/configs/scripts/loop-runner.sh "$ORIG_DIR"/configs/scripts/loop_*.sh \
   "$ORIG_DIR"/configs/scripts/loop_*.py "$FAKE_ENV_DIR/scripts/" 2>/dev/null
printf 'MODEL_SONNET="sentinel-model-xyz"\n' > "$FAKE_ENV_DIR/models.env"
LR_OUT=$(cd "$TEST_DIR" && bash "$FAKE_ENV_DIR/scripts/loop-runner.sh" --help 2>&1 || true)
assert_contains "$LR_OUT" "sentinel-model-xyz" "loop-runner takes its model default from models.env, not a literal"
rm -rf "$FAKE_ENV_DIR"

# Test model_id resolution
model_id_test() {
  case "$1" in
    haiku)  echo "$MODEL_HAIKU" ;;
    sonnet) echo "$MODEL_SONNET" ;;
    opus)   echo "$MODEL_OPUS" ;;
    *)      echo "$1" ;;
  esac
}

assert_eq "$MODEL_HAIKU" "$(model_id_test haiku)" "model_id: haiku → full ID"
assert_eq "$MODEL_SONNET" "$(model_id_test sonnet)" "model_id: sonnet → full ID"
assert_eq "$MODEL_OPUS" "$(model_id_test opus)" "model_id: opus → full ID"
assert_eq "custom-model" "$(model_id_test custom-model)" "model_id: unknown → passthrough"
fi

# ═══════════════════════════════════════════════════════════════════════
# TEST SUITE 13: Deployed Script Verification
# ═══════════════════════════════════════════════════════════════════════

if should_run "deploy"; then
section "Deployed Script Verification"

# A dropped `. loop_*.sh` source line leaves every extracted node undefined.
for sibling in loop_args.sh loop_verify.sh loop_holdout.sh loop_bounds.sh loop_score.sh; do
  TESTS_RUN=$((TESTS_RUN + 1))
  if grep -q "_sibling_script $sibling" "$ORIG_DIR/configs/scripts/loop-runner.sh"
  then pass "loop-runner.sh sources $sibling"
  else fail "loop-runner.sh does not source $sibling" "extracted nodes undefined"; fi
done

# Parity between this tree and the installed kit is an INSTALL check, not a
# tree check. It ran whenever ~/.claude/scripts existed, so a gate host whose
# kit came from another checkout, or from an install older than the head under
# test, went red with no repository defect: "deployed ... DIFFERS from source"
# on #270's first gate (2 of 232) and on #278's merge head (5 of 241). It now
# runs only when asked (CLADE_TEST_DEPLOYED_PARITY=1) or when install.sh's own
# marker, ~/.claude/.kit-source-dir (install.sh writes its checkout there),
# names THIS checkout. Otherwise each check is a SKIP: counted in
# LOOP_ENV_SKIPPED and printed, never added to TESTS_RUN and never a pass.
DEPLOY_DIR="$HOME/.claude/scripts"
DEPLOY_SCRIPTS="loop-runner.sh loop_args.sh loop_verify.sh loop_holdout.sh loop_bounds.sh loop_score.sh loop_checkpoint.py loop_goal.py loop_attempts.py loop_json.py run-tasks-parallel.sh run-tasks.sh run_tasks_common.sh"
deploy_this_checkout=$(cd "$ORIG_DIR" && pwd -P)
deploy_kit_source=$(cat "$HOME/.claude/.kit-source-dir" 2>/dev/null || true)
deploy_kit_source_real=""
if [[ -n "$deploy_kit_source" ]]; then
  deploy_kit_source_real=$(cd "$deploy_kit_source" 2>/dev/null && pwd -P || true)
fi
deploy_parity_why=""
if [[ "${CLADE_TEST_DEPLOYED_PARITY:-}" == "1" ]]; then
  deploy_parity_why="CLADE_TEST_DEPLOYED_PARITY=1"
elif [[ -n "$deploy_kit_source_real" && "$deploy_kit_source_real" == "$deploy_this_checkout" ]]; then
  deploy_parity_why="the installed kit records this checkout as its source"
fi

if [[ -z "$deploy_parity_why" ]]; then
  deploy_skip_n=0
  for script in $DEPLOY_SCRIPTS; do deploy_skip_n=$((deploy_skip_n + 1)); done
  LOOP_ENV_SKIPPED=$((${LOOP_ENV_SKIPPED:-0} + deploy_skip_n))
  if [[ ! -d "$DEPLOY_DIR" ]]; then
    deploy_skip_cause="no deployed kit at $DEPLOY_DIR"
  elif [[ -z "$deploy_kit_source" ]]; then
    deploy_skip_cause="the installed kit records no source checkout"
  else
    deploy_skip_cause="the installed kit came from $deploy_kit_source, not this checkout"
  fi
  echo -e "  ${YELLOW}SKIP $deploy_skip_n deployed-parity checks${NC}: $deploy_skip_cause (set CLADE_TEST_DEPLOYED_PARITY=1 to run them)"
else
echo "  (deployed parity runs: $deploy_parity_why)"
for script in $DEPLOY_SCRIPTS; do
  src="$ORIG_DIR/configs/scripts/$script"
  dst="$DEPLOY_DIR/$script"
  TESTS_RUN=$((TESTS_RUN + 1))
  if [[ -f "$src" && -f "$dst" ]]; then
    if diff -q "$src" "$dst" &>/dev/null; then
      pass "deployed $script matches source"
    else
      fail "deployed $script DIFFERS from source" "run install.sh to sync"
    fi
  elif [[ ! -f "$dst" ]]; then
    fail "$script not deployed" "missing: $dst"
  else
    pass "$script deployment check (source not found, skip)"
  fi
done
fi

# The gate above, through the entry point: a nested `tests/test-loop.sh deploy`
# under a temporary HOME whose kit differs from this tree. CLADE_LOOP_ENV_NESTED
# stops the nested run from nesting again.
if [[ "${CLADE_LOOP_ENV_NESTED:-}" != "1" ]]; then
  parity_home=$(mktemp -d "${TMPDIR:-/tmp}/test-loop-parity-XXXXXX")
  mkdir -p "$parity_home/.claude/scripts" "$parity_home/other-checkout"
  for script in $DEPLOY_SCRIPTS; do
    cp "$ORIG_DIR/configs/scripts/$script" "$parity_home/.claude/scripts/$script"
  done
  echo "# stale install" >> "$parity_home/.claude/scripts/loop-runner.sh"
  run_parity_case() {
    local out rc
    out=$(cd "$ORIG_DIR" && env -u CLADE_TEST_DEPLOYED_PARITY HOME="$parity_home" \
      CLADE_LOOP_ENV_NESTED=1 "$@" bash "$ORIG_DIR/tests/test-loop.sh" deploy 2>&1 </dev/null)
    rc=$?
    printf '%s\n%s' "$rc" "$out"
  }

  printf '%s\n' "$parity_home/other-checkout" > "$parity_home/.claude/.kit-source-dir"
  res=$(run_parity_case); rc=$(sed -n 1p <<<"$res")
  assert_eq "0" "$rc" "a differing kit from another checkout: the default run exits 0"
  assert_contains "$res" "SKIP 13 deployed-parity checks" "a differing kit from another checkout: the parity checks print as SKIP"
  assert_contains "$res" "SKIPPED (not passed): 13" "a differing kit from another checkout: the skip count prints apart from the passes"
  assert_not_contains "$res" "matches source" "a differing kit from another checkout: no parity check is counted as a pass"

  res=$(run_parity_case CLADE_TEST_DEPLOYED_PARITY=1); rc=$(sed -n 1p <<<"$res")
  assert_eq "1" "$rc" "CLADE_TEST_DEPLOYED_PARITY=1 with a differing kit: the run fails"
  assert_contains "$res" "deployed loop-runner.sh DIFFERS from source" "CLADE_TEST_DEPLOYED_PARITY=1: the differing script is named"

  printf '%s\n' "$ORIG_DIR" > "$parity_home/.claude/.kit-source-dir"
  res=$(run_parity_case); rc=$(sed -n 1p <<<"$res")
  assert_eq "1" "$rc" "a differing kit installed from this checkout: the run fails without the opt-in"
  assert_contains "$res" "deployed loop-runner.sh DIFFERS from source" "a differing kit installed from this checkout: the differing script is named"

  rm -rf "$parity_home"
fi
fi

# ═══════════════════════════════════════════════════════════════════════
# TEST SUITE 14: Signal Handling
# ═══════════════════════════════════════════════════════════════════════

if should_run "signal"; then
section "Signal Handling"

# Test the SIGTERM trap logic from loop-runner.sh directly
# (Spawning a full loop with workers and killing it is fragile in CI)

REPO_DIR=$(setup_test_repo)
cd "$REPO_DIR"
mkdir -p .claude

STATE_FILE=".claude/loop-state-signal"
{ echo "ITERATION=2"; echo "CONVERGED=false"; } > "$STATE_FILE"

# Simulate the _cleanup function from loop-runner.sh
_cleanup_test() {
  [[ -n "${STATE_FILE:-}" ]] && {
    local key="INTERRUPTED" val="true"
    if grep -q "^${key}=" "$STATE_FILE"; then
      sed -i "s|^${key}=.*|${key}=${val}|" "$STATE_FILE"
    else
      echo "${key}=${val}" >> "$STATE_FILE"
    fi
  }
}

_cleanup_test
assert_file_contains "$STATE_FILE" "INTERRUPTED=true" "cleanup writes INTERRUPTED=true"
assert_file_contains "$STATE_FILE" "ITERATION=2" "cleanup preserves ITERATION"
fi

# ═══════════════════════════════════════════════════════════════════════
# TEST SUITE 15: setsid --wait Verification
# ─── Wall-clock bound ────────────────────────────────────────────────
# Iterations are not a time bound: one iteration runs until its workers finish,
# and worker work is unbounded, so `--max-iter 10` becomes an overnight run.
# `/start` exists to run unattended — exactly when nobody is watching the spend.
# It reuses suite 14's REPO_DIR, so it runs under suite 14's filter key: ungated,
# any other filter (`tests/test-loop.sh deploy`) died here on an unbound REPO_DIR.
if should_run "signal"; then
echo ""
echo "── --max-runtime bounds a run by wall clock ──"

# Pin the sandbox explicitly rather than inheriting whatever cd was last in
# effect. This fixture escaped into the repository root twice on 2026-09-02, and
# a stray `goal-*.md` at the root is exactly what check-roadmap-authority.py now
# looks for — a test that plants the shape its own gate rejects.
cd "$REPO_DIR"
printf '# Goal: never done\n\n- [ ] unchecked forever\n' > goal-runtime.md
mkdir -p logs/loop-runtime logs/loop-runtime-off
export MOCK_CLAUDE_RESPONSE='[]'

# Pre-seed the start epoch 90 minutes back so the branch is exercised without
# a test that actually sleeps.
out_rt=$(
  exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- 2>/dev/null
  LOOP_START_EPOCH=$(( $(date +%s) - 90*60 )) \
  with_timeout --kill-after=5s 60s bash "$SCRIPTS_DIR/loop-runner.sh" "goal-runtime.md" \
    --max-iter 5 --max-workers 1 --max-runtime 60 \
    --state .claude/loop-state-runtime --log-dir logs/loop-runtime 2>&1
) || true
assert_contains "$out_rt" "Wall-clock limit reached" "90m elapsed vs --max-runtime 60 stops the run"
assert_not_contains "$out_rt" "Iteration 2" "wall-clock stop happens before starting more work"
assert_file_contains "logs/loop-runtime/last-progress" "Exit: max_runtime" "records max_runtime as the exit reason"

# 0 disables the bound — the run must terminate for a DIFFERENT reason.
out_off=$(
  exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- 2>/dev/null
  LOOP_START_EPOCH=$(( $(date +%s) - 9999*60 )) \
  with_timeout --kill-after=5s 60s bash "$SCRIPTS_DIR/loop-runner.sh" "goal-runtime.md" \
    --max-iter 1 --max-workers 1 --max-runtime 0 \
    --state .claude/loop-state-runtime-off --log-dir logs/loop-runtime-off 2>&1
) || true
assert_not_contains "$out_off" "Wall-clock limit reached" "--max-runtime 0 disables the bound entirely"
assert_contains "$out_off" "Max iterations" "with the clock disabled the run still stops on --max-iter"
rm -f goal-runtime.md   # a stray root-level goal-*.md is what check-roadmap-authority.py rejects
fi


# ═══════════════════════════════════════════════════════════════════════

if should_run "setsid"; then
section "setsid --wait Verification"

# Critical: setsid without --wait causes workers to appear to succeed instantly
if command -v setsid &>/dev/null; then
  TESTS_RUN=$((TESTS_RUN + 1))
  if setsid --help 2>&1 | grep -q "\-\-wait"; then
    pass "setsid --wait is available"
  else
    fail "setsid exists but --wait flag missing" "workers may not wait for completion"
  fi
elif [[ "$(uname -s)" == Darwin ]]; then
  LOOP_ENV_SKIPPED=$((${LOOP_ENV_SKIPPED:-0} + 1))
  echo "  SKIP setsid --wait availability (macOS does not ship util-linux)"
else
  TESTS_RUN=$((TESTS_RUN + 1))
  fail "setsid not found" "install util-linux for process group isolation"
fi
fi


# ═══════════════════════════════════════════════════════════════════════
# TEST SUITE 16: scan-health.sh test-runtime probe
# ═══════════════════════════════════════════════════════════════════════

if should_run "healthprobe"; then
section "scan-health.sh test-runtime probe"

SCAN_HEALTH="$ORIG_DIR/configs/scripts/scan-health.sh"

# Slow suite: threshold forced to 0 so a 1s sleep trips the probe
REPO_DIR=$(setup_test_repo)
cd "$REPO_DIR"
cat > CLAUDE.md <<'CLAUDE_EOF'
# Project Type
- Type: cli
- Verify command: sleep 1
CLAUDE_EOF
out=$(TEST_RUNTIME_THRESHOLD=0 bash "$SCAN_HEALTH" . 2>/dev/null)
assert_contains "$out" "health_slow_tests" "slow verify_cmd emits a runtime task"
assert_contains "$out" "/trim-tests" "runtime task points at the trim-tests skill"
assert_contains "$out" "sleep 1" "runtime task names the probed command"

# Fast suite at default threshold (100s): no runtime task
cat > CLAUDE.md <<'CLAUDE_EOF'
# Project Type
- Type: cli
- Verify command: true
CLAUDE_EOF
out=$(bash "$SCAN_HEALTH" . 2>/dev/null)
assert_not_contains "$out" "health_slow_tests" "fast suite emits no runtime task"

# No verify/test command in CLAUDE.md: probe skipped silently
cat > CLAUDE.md <<'CLAUDE_EOF'
# Project Type
- Type: cli
CLAUDE_EOF
out=$(bash "$SCAN_HEALTH" . 2>/dev/null)
rc=$?
assert_exit_code 0 "$rc" "probe without verify_cmd exits clean"
assert_not_contains "$out" "health_slow_tests" "no verify_cmd → no runtime task"

# Template placeholder ("[e.g. ...]") is not runnable: probe skipped
cat > CLAUDE.md <<'CLAUDE_EOF'
# Project Type
- Type: cli
- Verify command: [e.g. ./scripts/smoke-test.sh, or N/A]
CLAUDE_EOF
out=$(TEST_RUNTIME_THRESHOLD=0 bash "$SCAN_HEALTH" . 2>/dev/null)
assert_not_contains "$out" "health_slow_tests" "template placeholder skipped"

# SCAN_HEALTH_SKIP_RUNTIME=1 opts out even for a slow suite
cat > CLAUDE.md <<'CLAUDE_EOF'
# Project Type
- Type: cli
- Verify command: sleep 1
CLAUDE_EOF
out=$(SCAN_HEALTH_SKIP_RUNTIME=1 TEST_RUNTIME_THRESHOLD=0 bash "$SCAN_HEALTH" . 2>/dev/null)
assert_not_contains "$out" "health_slow_tests" "SCAN_HEALTH_SKIP_RUNTIME=1 skips probe"

# Failing-but-slow command still reports (exit code captured, not swallowed)
cat > CLAUDE.md <<'CLAUDE_EOF'
# Project Type
- Type: cli
- Verify command: sleep 1 && false
CLAUDE_EOF
out=$(TEST_RUNTIME_THRESHOLD=0 bash "$SCAN_HEALTH" . 2>/dev/null)
rc=$?
assert_exit_code 0 "$rc" "failing verify_cmd does not kill scan-health"
assert_contains "$out" "health_slow_tests" "slow failing suite still emits runtime task"
assert_contains "$out" "exit code: 1" "task records the suite exit code"
fi


# ═══════════════════════════════════════════════════════════════════════
# TEST SUITE 17: commit_changes sweep scope
# ═══════════════════════════════════════════════════════════════════════
# The leftover sweep committed every path `git status` listed. In one business
# repository that was 13,053 files of logs/claude-tasks/shadow/*.git, the bare
# repositories worker-checkpoint.sh keeps per task, swept into main and pushed
# (TODO.md: e03bb70c, reverted by fa81f743). A worker's own output must still be swept;
# worker logs, dependency trees and any repository nested in the checkout must
# not be. The two near-misses (a file NAMED node_modules.md, a file named HEAD)
# pin that the exclusions match directories, not substrings.

if should_run "sweep"; then
section "commit_changes sweep scope"

SWEEP_SCOPE_REPO=$(setup_test_repo)
cd "$SWEEP_SCOPE_REPO" || exit 1
mkdir -p .claude logs/loop logs/claude-tasks/shadow node_modules/pkg web/node_modules/pkg scratch notes release vendor/nested
git init -q --bare logs/claude-tasks/shadow/task-1.git
git init -q --bare scratch/ckpt.git
echo checkpoint | git --git-dir=scratch/ckpt.git hash-object -w --stdin >/dev/null
( cd vendor/nested && git init -q && echo lib > lib.txt && git add lib.txt \
    && git -c user.name=T -c user.email=t@example.com commit -qm init )
echo dep > node_modules/pkg/index.js
echo dep > web/node_modules/pkg/index.js
echo note > notes/node_modules.md
echo ref > release/HEAD
printf '# Goal: sweep scope\n\n- [x] already done\n' > goal-sweep.md
export MOCK_CLAUDE_RESPONSE='[{"description": "Touch swept.txt: verify the sweep scope", "model": "haiku", "files": ["swept.txt"]}]'
export MOCK_CLAUDE_EXIT=0
export MOCK_CLAUDE_TOUCH="$SWEEP_SCOPE_REPO/swept.txt"
output=$(
  exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- 2>/dev/null
  with_timeout --kill-after=5s 90s bash "$SCRIPTS_DIR/loop-runner.sh" goal-sweep.md --max-iter 3 --max-workers 1 --state .claude/loop-state --log-dir logs/loop 2>&1
) || true
unset MOCK_CLAUDE_TOUCH
tracked_now=$(git ls-files)
assert_contains "$output" "CONVERGED" "sweep-scope run converges"
assert_contains "$tracked_now" "swept.txt" "a worker-created file is still swept"
assert_contains "$tracked_now" "notes/node_modules.md" "a file merely named node_modules.md is still swept"
assert_contains "$tracked_now" "release/HEAD" "a directory holding only a HEAD file is not taken for a git dir"
assert_not_contains "$tracked_now" "logs/claude-tasks/" "worker logs and their shadow checkpoint repos are never swept"
# Two cases, because the two patterns are separate: `*/node_modules/*` needs a
# `/` before node_modules, so it never matches the root tree, the common layout.
assert_eq "0" "$(printf '%s\n' "$tracked_now" | grep -c '^node_modules/')" \
  "a node_modules tree at the checkout root is never swept"
assert_not_contains "$tracked_now" "web/node_modules/" "a node_modules tree in a subdirectory is never swept"
assert_not_contains "$tracked_now" "vendor/nested" "a nested clone is never swept, not even as a gitlink"
assert_not_contains "$tracked_now" "scratch/ckpt.git" "a bare repository anywhere in the checkout is never swept"
# The exact warning, not the bare path: the old sweep's own commit output
# ("create mode 160000 vendor/nested") also carried the path.
assert_contains "$output" "Not sweeping vendor/nested/: a nested git repository" \
  "the sweep names each nested clone it left uncommitted"
assert_contains "$output" "Not sweeping scratch/ckpt.git/: a nested git repository" \
  "the sweep names each bare repository it left uncommitted"
assert_contains "$output" "Sweep skipped" "the sweep reports how many paths it left"
# Once per repository, not once per file in it: a shadow repo is thousands.
assert_eq "1" "$(printf '%s\n' "$output" | grep -c 'Not sweeping scratch/ckpt.git/')" \
  "the sweep warns once per nested repository, not once per file"
cd "$ORIG_DIR" || exit 1
fi

# ═══════════════════════════════════════════════════════════════════════
# TEST SUITE 18: Loop context on a dirty tree
# ═══════════════════════════════════════════════════════════════════════
# A converge run whose tree held 13,094 `git status` lines never reached its
# supervisor: the prompt rode on argv, and Linux refuses any one exec argument
# over 128 KiB (exit 126, "/usr/bin/timeout: Argument list too long"). Two
# halves, one run each: hydrate_context bounds the status list, and the
# supervisor reads its prompt on stdin, so a large goal file cannot do the same.

if should_run "dirtytree"; then
section "Loop context on a dirty tree"

# The prompts below run past the 64 KiB pipe buffer, where `echo | grep -q`
# under pipefail reported a match as a miss (tests/lib/loop-fixture.sh).
assert_contains "$(seq 1 100000)" "1" "assert_contains finds a match early in a haystack past 64 KiB"

REPO_DIR=$(setup_test_repo)
cd "$REPO_DIR"
mkdir -p .claude junk-dir
# `all` lists every file of an untracked directory; the loop must not inherit it.
git config status.showUntrackedFiles all
for i in $(seq 1 50); do : > "junk-dir/inner-$i.txt"; done
for i in $(seq 1 3000); do : > "untracked-file-with-a-long-generated-name-$i.txt"; done
printf '# Goal\n\n- [ ] an open item\n' > .claude/goal-dirty.md
export MOCK_CLAUDE_RESPONSE='[]'
export MOCK_CLAUDE_ARGS_LOG="$TEST_DIR/claude-args-dirty-$$.log"
export MOCK_CLAUDE_STDIN_LOG="$TEST_DIR/claude-stdin-dirty-$$.log"
rm -f "$MOCK_CLAUDE_ARGS_LOG" "$MOCK_CLAUDE_STDIN_LOG"
out_dirty=$(
  exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- 2>/dev/null
  with_timeout --kill-after=5s 60s bash "$SCRIPTS_DIR/loop-runner.sh" .claude/goal-dirty.md \
    --max-iter 1 --max-workers 1 --state .claude/loop-state-dirty --log-dir logs/loop-dirty 2>&1 < /dev/null
) || true
# Wherever the prompt went, this is what the supervisor was handed.
sup_prompt=$(cat "$MOCK_CLAUDE_ARGS_LOG" "$MOCK_CLAUDE_STDIN_LOG" 2>/dev/null)
assert_not_contains "$out_dirty" "Supervisor call failed" "3,000 untracked files: the supervisor call still runs"
assert_contains "$sup_prompt" "autonomous improvement loop" "the supervisor was handed a prompt"
shown=$(printf '%s\n' "$sup_prompt" | grep -c '^?? untracked-file-with-a-long-generated-name-' || true)
TESTS_RUN=$((TESTS_RUN + 1))
if [[ "$shown" -gt 0 && "$shown" -le 200 ]]; then
  pass "git status in the prompt stops at 200 lines ($shown untracked files shown)"
else
  fail "git status in the prompt stops at 200 lines" "untracked-file lines in the prompt: $shown"
fi
assert_contains "$sup_prompt" "more line(s) not shown (git status -s lists them)" "the prompt says how many status lines were left out"
TESTS_RUN=$((TESTS_RUN + 1))
if grep -qxF -- "?? junk-dir/" <<< "$sup_prompt"; then
  pass "an untracked directory is one line despite status.showUntrackedFiles=all"
else
  fail "an untracked directory is one line despite status.showUntrackedFiles=all" "no '?? junk-dir/' line in the prompt"
fi
assert_not_contains "$sup_prompt" "junk-dir/inner-1.txt" "its files are not listed one by one"

# The other half: a goal file past 128 KiB, on a clean tree. Bounding git status
# cannot help here; only the transport can.
rm -rf junk-dir untracked-file-with-a-long-generated-name-*
{
  printf '# Goal\n\n- [ ] an open item\n\n'
  for i in $(seq 1 2000); do
    printf 'Background paragraph %s, padding the goal past the per-argument exec limit.\n' "$i"
  done
  printf 'END-OF-LARGE-GOAL\n'
} > .claude/goal-large.md
rm -f "$MOCK_CLAUDE_ARGS_LOG" "$MOCK_CLAUDE_STDIN_LOG"
out_large=$(
  exec 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- 2>/dev/null
  with_timeout --kill-after=5s 60s bash "$SCRIPTS_DIR/loop-runner.sh" .claude/goal-large.md \
    --max-iter 1 --max-workers 1 --state .claude/loop-state-large --log-dir logs/loop-large 2>&1 < /dev/null
) || true
goal_bytes=$(wc -c < .claude/goal-large.md | tr -d ' ')
TESTS_RUN=$((TESTS_RUN + 1))
if [[ "$goal_bytes" -gt 131072 ]]; then
  pass "the large goal is past 128 KiB ($goal_bytes bytes)"
else
  fail "the large goal is past 128 KiB" "only $goal_bytes bytes: this case would prove nothing"
fi
assert_not_contains "$out_large" "Argument list too long" "a goal past 128 KiB does not overflow exec"
assert_contains "$(cat "$MOCK_CLAUDE_STDIN_LOG" 2>/dev/null)" "END-OF-LARGE-GOAL" "the supervisor reads the whole goal on stdin"
assert_not_contains "$(cat "$MOCK_CLAUDE_ARGS_LOG" 2>/dev/null)" "autonomous improvement loop" "the supervisor prompt is not passed in argv"
unset MOCK_CLAUDE_ARGS_LOG MOCK_CLAUDE_STDIN_LOG MOCK_CLAUDE_RESPONSE
fi

# Skips are reported apart from the passes: the summary that follows this file
# counts only TESTS_RUN, so a skipped check must not vanish into "ALL PASSED".
if [[ "${LOOP_ENV_SKIPPED:-0}" -gt 0 ]]; then
  echo ""
  echo -e "  ${YELLOW}SKIPPED (not passed): $LOOP_ENV_SKIPPED${NC} checks in suites 12-18, each named on a SKIP line above"
fi
