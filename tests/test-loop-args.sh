#!/usr/bin/env bash
# test-loop-args.sh — Argument parsing + planning-budget defaults for
#   configs/scripts/loop-runner.sh
#
# Both behaviors here were real incidents, not hypotheticals:
#
#   1. `loop-runner.sh --dry-run goal.md` — the order printed in the /loop skill
#      docs — took "$1" as the goal file unconditionally, so GOAL_FILE became
#      "--dry-run" and pre_flight died with "Goal file not found: --dry-run".
#      The goal file must parse from either side of the flags.
#
#   2. The supervisor planning budget defaulted to 120s through two separate
#      stuck runs. Planning cost scales with goal size, so the default has to be
#      big enough that a normal multi-requirement goal plans without a flag.
#
# --dry-run does no LLM calls and writes no loop state, which is what makes
# these assertions safe to run in CI.
#
# Usage:
#   bash tests/test-loop-args.sh        # Run all tests
#   bash tests/test-loop-args.sh -v     # Verbose mode

set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# macOS ships no timeout(1); with_timeout falls back to perl there.
# shellcheck source=lib/with-timeout.sh
. "$REPO_ROOT/tests/lib/with-timeout.sh"
RUNNER="$REPO_ROOT/configs/scripts/loop-runner.sh"

TESTS_RUN=0; TESTS_PASSED=0; TESTS_FAILED=0
VERBOSE="${1:-}"
GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[0;33m'; NC='\033[0m'
section() { printf "\n${YELLOW}━━━ %s ━━━${NC}\n" "$1"; }

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
GOAL="$WORK/goal.md"
cat > "$GOAL" <<'EOF'
# Goal: fixture

## Requirements
- [ ] first requirement
- [ ] second requirement

## Success criteria
- true
EOF

# run_dry <args...> → captures combined output in $OUT, exit code in $RC
run_dry() {
  OUT=$(cd "$WORK" && with_timeout 60 bash "$RUNNER" "$@" 2>&1)
  RC=$?
}

check() {
  local label="$1" cond="$2" detail="${3:-}"
  TESTS_RUN=$((TESTS_RUN + 1))
  if [[ "$cond" == "yes" ]]; then
    TESTS_PASSED=$((TESTS_PASSED + 1)); printf "  ${GREEN}✓${NC} %s\n" "$label"
    [[ "$VERBOSE" == "-v" ]] && [[ -n "$detail" ]] && printf "      %s\n" "$detail"
  else
    TESTS_FAILED=$((TESTS_FAILED + 1)); printf "  ${RED}✗${NC} %s\n" "$label"
    [[ -n "$detail" ]] && printf "      %s\n" "$detail"
  fi
  return 0
}

has() { [[ "$OUT" == *"$1"* ]] && echo yes || echo no; }

# ─── Goal file position ──────────────────────────────────────────────
section "Goal file parses from either side of the flags"

run_dry "$GOAL" --dry-run
check "goal BEFORE flags is accepted" "$(has 'Goal file:')" "rc=$RC"
check "goal BEFORE flags finds the 2 open items" "$(has '2 open / 2 total')" \
  "$(grep -o 'Goal items:.*' <<< "$OUT" | head -1)"

run_dry --dry-run "$GOAL"
check "goal AFTER flags is accepted (the documented form)" "$(has 'Goal file:')" "rc=$RC"
check "goal AFTER flags finds the 2 open items" "$(has '2 open / 2 total')" \
  "$(grep -o 'Goal items:.*' <<< "$OUT" | head -1)"
# The exact regression: the flag must never be mistaken for the goal path.
check "flag is not swallowed as the goal file" \
  "$([[ "$OUT" != *"Goal file not found: --dry-run"* ]] && echo yes || echo no)"

run_dry --max-iter 3 "$GOAL" --dry-run
check "goal between flags is accepted" "$(has 'Goal file:')" "rc=$RC"
check "surrounding flags still apply (max-iter=3)" "$(has 'max-iter=3')" \
  "$(grep -o 'Iter/workers:.*' <<< "$OUT" | head -1)"

# ─── Planning budget default ─────────────────────────────────────────
section "Supervisor planning budget"

# Guards the default itself: 120s was too small twice, so a regression to any
# value that low must fail here rather than surface as a stuck run.
DEFAULT=$(grep -E '^SUPERVISOR_TIMEOUT=' "$RUNNER" | head -1 | sed 's/[^0-9]*\([0-9]*\).*/\1/')
check "default supervisor timeout is set" "$([[ -n "$DEFAULT" ]] && echo yes || echo no)" "found: ${DEFAULT:-none}"
check "default supervisor timeout >= 300s" \
  "$([[ -n "$DEFAULT" && "$DEFAULT" -ge 300 ]] && echo yes || echo no)" "default=${DEFAULT}s"

run_dry --help
check "--help documents --supervisor-timeout" "$(has '--supervisor-timeout')" \
  "it was previously absent from the usage text, so nobody knew to raise it"
check "--help documents flexible goal position" "$(has '[options] GOAL_FILE')"

# ─── Timeout failure is self-describing ──────────────────────────────
section "Timeout failure message"

# exit 124 is timeout(1)'s kill code; the run used to print only the CLI's own
# last line ("Execution error"), which never mentions a timeout.
check "runner names the timeout explicitly" \
  "$(grep -q 'Supervisor timed out after' "$RUNNER" && echo yes || echo no)"
check "runner special-cases exit 124" \
  "$(grep -q 'supervisor_rc" -eq 124' "$RUNNER" && echo yes || echo no)"
check "runner suggests a concrete larger budget" \
  "$(grep -q 'supervisor-timeout \$((SUPERVISOR_TIMEOUT \* 2))' "$RUNNER" && echo yes || echo no)"


section "Resource ceilings are reachable and documented"

# Time is not a proxy for money: a cheap model can run all night for pennies
# while an expensive one burns the budget in an hour. Both ceilings must exist,
# and both must be findable — a flag nobody can read about is not a mitigation
# (loop-runner.sh already shipped --supervisor-timeout undocumented once).
run_dry --max-runtime 30 --max-cost 12.5 "$GOAL" --dry-run
check "--max-runtime is accepted" "$([[ $RC -eq 0 ]] && echo yes || echo no)" "rc=$RC"
check "--max-cost is accepted" "$([[ "$OUT" != *"Unknown option"* ]] && echo yes || echo no)" \
  "$(grep -o 'Unknown option.*' <<< "$OUT" | head -1)"

OUT="$(bash "$RUNNER" --help 2>&1 || true)"
check "--max-runtime is documented in usage" "$(has '--max-runtime')" "missing from --help"
check "--max-cost is documented in usage" "$(has '--max-cost')" "missing from --help"

section "--model and --worker-model reach every node"

# Two LLM nodes ran on a literal `--model sonnet` while every other one used
# $SUPERVISOR_MODEL, so `/loop --model <x>` silently did not apply to the
# verifier or the fix-task planner. The default was unchanged either way —
# SUPERVISOR_MODEL defaults to MODEL_SONNET — which is exactly why nobody
# noticed: the flag appeared to work until you looked at which node ran what.
# A third hardcoding was in prose, instructing the planner to "use sonnet
# model" regardless of --worker-model.
LOOP_GROUP=(
  "$REPO_ROOT/configs/scripts/loop-runner.sh"
  "$REPO_ROOT/configs/scripts/loop_verify.sh"
)
HARDCODED=$(grep -nE -- '--model[[:space:]]+(sonnet|opus|haiku|claude-[a-z0-9-]+)' \
  "${LOOP_GROUP[@]}" 2>/dev/null || true)
check "no LLM node hardcodes a --model literal" \
  "$([[ -z "$HARDCODED" ]] && echo yes || echo no)" "$HARDCODED"

PROSE=$(grep -niE 'use (the )?(sonnet|opus|haiku) model' "${LOOP_GROUP[@]}" 2>/dev/null || true)
check "no prompt tells the planner which model to use by name" \
  "$([[ -z "$PROSE" ]] && echo yes || echo no)" "$PROSE"

# And the variables the flags set are the ones the calls read.
MODEL_CALLS=$(grep -cE -- 'claude .*--model "\$SUPERVISOR_MODEL"|--model "\$SUPERVISOR_MODEL"' \
  "${LOOP_GROUP[@]}" 2>/dev/null | awk -F: '{s+=$2} END {print s+0}')
check "every claude call takes its model from \$SUPERVISOR_MODEL" \
  "$([[ "$MODEL_CALLS" -ge 3 ]] && echo yes || echo no)" "found $MODEL_CALLS"

section "documented overrides are assignable, not readonly"

# --max-consecutive-failures was documented in SKILL.md and the ceiling it
# raises was declared `readonly`, so passing the flag printed
# "loop_args.sh: line 68: MAX_CONSECUTIVE_FAILURES: readonly variable" and the
# override was discarded. The file already keeps SUPERVISOR_TIMEOUT writable
# with a comment saying exactly why; this one was missed.
run_dry --max-consecutive-failures 5 "$GOAL" --dry-run
check "no readonly error when overriding the failure ceiling" \
  "$([[ "$OUT" != *"readonly variable"* ]] && echo yes || echo no)" \
  "$(grep -o '.*readonly variable' <<< "$OUT" | head -1)"

# Every ceiling the usage text offers must be writable, not just this one.
READONLY_OVERRIDES=""
while read -r flag var; do
  [[ -z "$flag" ]] && continue
  if grep -qE "^readonly ${var}=" "$REPO_ROOT/configs/scripts/loop-runner.sh"; then
    READONLY_OVERRIDES="$READONLY_OVERRIDES $flag"
  fi
done <<'PAIRS'
--max-consecutive-failures MAX_CONSECUTIVE_FAILURES
--supervisor-timeout SUPERVISOR_TIMEOUT
--max-iter MAX_ITER
--max-workers MAX_WORKERS
PAIRS
check "no documented override targets a readonly variable" \
  "$([[ -z "$READONLY_OVERRIDES" ]] && echo yes || echo no)" "readonly:$READONLY_OVERRIDES"

section "--freeform waives the checklist refusal"

# A goal with no '- [ ]' line is refused at start (it could never converge);
# --freeform is the waiver start.sh passes for its ===TASK=== goals. The flag
# must parse on either side of the goal, appear in --help, and show in the
# dry-run plan — which is the only place a user sees the refusal coming.
PROSE="$WORK/prose.md"
printf '# Goal: prose only\n\nMake the README friendlier.\n' > "$PROSE"

run_dry "$PROSE" --dry-run
check "dry run warns a checkbox-free goal will be refused" "$(has 'refused at start')" \
  "$(grep -o 'Planned tasks:.*' <<< "$OUT" | head -1)"

run_dry "$PROSE" --freeform --dry-run
check "--freeform is accepted (no unknown-flag warning)" \
  "$([[ $RC -eq 0 && "$OUT" != *"Unknown flag"* ]] && echo yes || echo no)" "rc=$RC"
check "--freeform after the goal plans the goal as freeform" \
  "$(has 'freeform (no checklist items')" "$(grep -o 'Planned tasks:.*' <<< "$OUT" | head -1)"

run_dry --freeform --dry-run "$PROSE"
check "--freeform before the goal still parses the goal file" "$(has '0 open / 0 total')" \
  "$(grep -o 'Goal items:.*' <<< "$OUT" | head -1)"
check "--freeform before the goal plans the goal as freeform" \
  "$(has 'freeform (no checklist items')" "$(grep -o 'Planned tasks:.*' <<< "$OUT" | head -1)"

run_dry "$GOAL" --freeform --dry-run
check "--freeform leaves a checklist goal's plan unchanged" "$(has '2 open item(s)')" \
  "$(grep -o 'Planned tasks:.*' <<< "$OUT" | head -1)"

OUT="$(bash "$RUNNER" --help 2>&1 || true)"
check "--freeform is documented in usage" "$(has '--freeform')" "missing from --help"

printf "\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
if [[ "$TESTS_FAILED" -eq 0 ]]; then
  printf "  ${GREEN}ALL PASSED${NC} (%d/%d)\n" "$TESTS_PASSED" "$TESTS_RUN"
else
  printf "  ${RED}FAILED${NC} (%d/%d passed, %d failed)\n" "$TESTS_PASSED" "$TESTS_RUN" "$TESTS_FAILED"
fi
printf "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
[[ "$TESTS_FAILED" -eq 0 ]]
