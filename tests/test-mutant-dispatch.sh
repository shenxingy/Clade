#!/usr/bin/env bash
# test-mutant-dispatch.sh — tests/lib/mutant-dispatch.sh refills a free slot as
# soon as any mutant ends, keeps each one's exit status, and never runs more
# than JOBS at once.
#
# Thirteen suites rerun themselves once per mutant through mutants_run. Each used
# to carry its own loop that waited for the OLDEST running mutant, because
# bash 3.2 has no `wait -n`, and one slow mutant then idled every other slot.
# These cases pin the shared dispatcher:
#   - a slot is refilled while the oldest mutant still runs: mutant 0 ends only
#     once mutant 5 has started, which a wait on the oldest never allows;
#   - each mutant's own exit status reaches MUT_RCS, when they end out of order;
#   - at most JOBS run at once, and all JOBS are used;
#   - a JOBS of 0 or one that is not a number runs one at a time; a COUNT of 0
#     runs nothing;
#   - a mutant whose shell is killed is collected with its status, and the run
#     does not hang on it.
# The last section removes each guard from a copy of the library and requires
# this file to go red.
#
# Usage:
#   bash tests/test-mutant-dispatch.sh
# Internal (the mutation section sets these for each mutant run):
#   MUTANT_DISPATCH_LIB=PATH   test this copy of the library instead
#   MUTANT_DISPATCH_MUTANT=1   stop at the first failure; skip the mutations

set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LIB="${MUTANT_DISPATCH_LIB:-$REPO_ROOT/tests/lib/mutant-dispatch.sh}"
MUTANT="${MUTANT_DISPATCH_MUTANT:-}"

TESTS_RUN=0; TESTS_PASSED=0; TESTS_FAILED=0
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[0;33m'; NC='\033[0m'

pass() { TESTS_RUN=$((TESTS_RUN+1)); TESTS_PASSED=$((TESTS_PASSED+1)); echo -e "  ${GREEN}✓${NC} $1"; }
fail() {
  TESTS_RUN=$((TESTS_RUN+1)); TESTS_FAILED=$((TESTS_FAILED+1))
  echo -e "  ${RED}✗${NC} $1"; [[ -n "${2:-}" ]] && echo -e "    ${RED}→ $2${NC}"
  # A mutant run only has to show that SOMETHING noticed.
  [[ -n "$MUTANT" ]] && exit 1
  return 0
}
section() { echo ""; echo -e "${YELLOW}━━━ $1 ━━━${NC}"; }
assert_eq() {
  if [[ "$1" == "$2" ]]; then pass "$3"; else fail "$3" "expected '$2', got '$1'"; fi
}

command -v python3 >/dev/null 2>&1 || { echo "SKIP: python3 not found — nothing in this suite ran"; exit 0; }

SANDBOX="$(mktemp -d "${TMPDIR:-/tmp}/clade-mutant-dispatch-XXXXXX")"
trap 'rm -rf "$SANDBOX"' EXIT

# shellcheck source=lib/mutant-dispatch.sh
. "$LIB"

# Runs a case in the background and ends it after $1 seconds, so a dispatcher
# that never returns fails its case instead of hanging the suite. A poll, not
# timeout(1), which macOS lacks.
with_deadline() {
  local secs="$1" pid dog rc; shift
  "$@" & pid=$!
  ( n=0
    while kill -0 "$pid" 2>/dev/null; do
      [[ "$n" -ge $((secs * 10)) ]] && { kill -TERM "$pid" 2>/dev/null; exit 0; }
      sleep 0.1; n=$((n + 1))
    done ) & dog=$!
  wait "$pid"; rc=$?
  wait "$dog" 2>/dev/null
  return "$rc"
}

# Each case runs in its own background shell (with_deadline), so the
# run_mutant it defines stays there. The marks directories are per case.

# Mutant 0 ends only once mutant 5 has started (or after 10 s, with exit 1).
# Two slots: the other one must take mutants 1 to 5 while mutant 0 runs.
case_refill() {
  local m="$SANDBOX/refill"; mkdir -p "$m"
  run_mutant() {
    if [[ "$1" -eq 0 ]]; then
      local n=0
      while [[ ! -e "$m/started-5" && "$n" -lt 100 ]]; do sleep 0.1; n=$((n + 1)); done
      [[ -e "$m/started-5" ]]
    else
      : > "$m/started-$1"; sleep 0.1
    fi
  }
  mutants_run 6 2
  echo "${MUT_RCS[*]}"
}

STATUS_CODES=(3 0 7 1 0 5 124)
# Mutant I sleeps (6 - I)/10 s, so they end last-started first.
case_status() {
  run_mutant() { sleep "0.$((6 - $1))"; return "${STATUS_CODES[$1]}"; }
  mutants_run 7 3
  echo "${MUT_RCS[*]}"
}

# Each mutant records how many were running when it started.
concurrency_case() {
  local m="$SANDBOX/$1" count="$2" jobs="$3" hold="$4"; mkdir -p "$m/run"
  run_mutant() {
    mkdir "$m/run/$1"
    find "$m/run" -mindepth 1 -maxdepth 1 | wc -l | tr -d ' ' > "$m/seen-$1"
    sleep "$hold"
    rmdir "$m/run/$1"
  }
  mutants_run "$count" "$jobs"
  echo "${MUT_RCS[*]} max=$(cat "$m"/seen-* | sort -n | tail -1)"
}

case_none() {
  run_mutant() { : > "$SANDBOX/none-ran"; }
  mutants_run 0 4
  echo "collected=${#MUT_RCS[@]} ran=$([[ -e "$SANDBOX/none-ran" ]] && echo yes || echo no)"
}

# Mutant 1's shell is killed by its own child, before run_mutant returns.
case_killed() {
  run_mutant() {
    if [[ "$1" -eq 1 ]]; then sh -c 'kill -9 $PPID'; sleep 5; fi
    return 0
  }
  mutants_run 3 2
  echo "${MUT_RCS[*]}"
}

section "a free slot takes the next mutant while the oldest still runs"
assert_eq "$(with_deadline 30 case_refill)" "0 0 0 0 0 0" \
  "mutant 0 saw mutant 5 start: the other slot was refilled four times"

section "each mutant's own exit status reaches MUT_RCS"
assert_eq "$(with_deadline 20 case_status)" "3 0 7 1 0 5 124" \
  "seven statuses, in mutant order, though they ended in reverse"

section "at most JOBS run at once, and JOBS are used"
assert_eq "$(with_deadline 30 concurrency_case cap 8 3 1)" "0 0 0 0 0 0 0 0 max=3" \
  "eight mutants on three slots: three at a time, never four"

section "a JOBS that is not a positive integer means one at a time"
assert_eq "$(with_deadline 10 concurrency_case zero 3 0 0.2)" "0 0 0 max=1" "JOBS 0"
assert_eq "$(with_deadline 10 concurrency_case junk 2 abc 0.2)" "0 0 max=1" "JOBS abc"

section "a COUNT of 0 runs nothing and returns"
assert_eq "$(with_deadline 10 case_none)" "collected=0 ran=no" "no mutant ran, none collected"

section "a mutant whose shell is killed is collected, and the run ends"
assert_eq "$(with_deadline 20 case_killed 2>/dev/null)" "0 137 0" \
  "the killed one has status 137 (SIGKILL); the others 0"

# ─── Mutations: removing each guard turns this suite red ─────────────
if [[ -z "$MUTANT" ]]; then
section "mutations: removing each guard turns this suite red"
MUT_DIR="$SANDBOX/mutants"; mkdir -p "$MUT_DIR"
MUT_NAMES=(); MUT_EXPECT=(); NMUT=0
# mutation red|green NAME OLD NEW: a copy of the library with OLD, which must
# occur exactly once, replaced by NEW.
mutation() {
  if python3 - "$LIB" "$MUT_DIR/m$NMUT.sh" "$3" "$4" <<'PY'
import sys
src, dst, old, new = sys.argv[1:5]
text = open(src, encoding="utf-8").read()
if text.count(old) != 1:
    sys.exit(1)
open(dst, "w", encoding="utf-8").write(text.replace(old, new))
PY
  then
    MUT_EXPECT[NMUT]="$1"; MUT_NAMES[NMUT]="$2"; NMUT=$((NMUT + 1))
  else
    fail "mutation anchor for '$2'" "it no longer occurs exactly once in $LIB"
  fi
}
mutation red "refilling any free slot (a wait on the oldest instead)" \
  '    while [[ "$j" -lt "$next" ]]; do' \
  '    while [[ "$j" -lt "$next" && "$j" -le "$low" ]]; do'
mutation red "each run's own exit status" \
  'wait "${pids[$j]}"; MUT_RCS[j]=$?' 'wait "${pids[$j]}"; MUT_RCS[j]=0'
mutation red "the JOBS cap" \
  'while [[ "$next" -lt "$count" && "$nrun" -lt "$jobs" ]]; do' \
  'while [[ "$next" -lt "$count" && "$nrun" -le "$jobs" ]]; do'
mutation red "a JOBS below 1 meaning one at a time" \
  '  [[ "$jobs" =~ ^[0-9]+$ && "$jobs" -ge 1 ]] || jobs=1' '  :'
mutation red "returning only once every run has ended" \
  '  while [[ "$next" -lt "$count" || "$nrun" -gt 0 ]]; do' \
  '  while [[ "$next" -lt "$count" ]]; do'
mutation green "no-op control (a comment reworded)" \
  '# Every run below `low` has been collected; scan the rest.' \
  '# Every run below `low` is collected; scan the others.'

run_mutant() {
  MUTANT_DISPATCH_LIB="$MUT_DIR/m$1.sh" MUTANT_DISPATCH_MUTANT=1 \
    bash "$REPO_ROOT/tests/test-mutant-dispatch.sh" > "$MUT_DIR/m$1.log" 2>&1
}
mutants_run "$NMUT" 4

I=0
while [[ "$I" -lt "$NMUT" ]]; do
  RC="${MUT_RCS[$I]}"
  # The escape byte via printf: BSD sed reads `\x1b` as a literal x1b.
  FIRST=$(grep -m1 '✗' "$MUT_DIR/m$I.log" 2>/dev/null \
    | sed "s/$(printf '\033')\[[0-9;]*m//g; s/^ *✗ *//")
  if [[ "${MUT_EXPECT[$I]}" == green ]]; then
    if [[ "$RC" -eq 0 ]]; then pass "control: ${MUT_NAMES[$I]} leaves the suite green"
    else fail "control: ${MUT_NAMES[$I]} leaves the suite green" "rc=$RC, first failure: $FIRST"; fi
  elif [[ "$RC" -ne 0 && -n "$FIRST" ]]; then
    pass "without ${MUT_NAMES[$I]}: red — $FIRST"
  elif [[ "$RC" -ne 0 ]]; then
    fail "without ${MUT_NAMES[$I]}: inconclusive" "rc=$RC with no failed assertion"
  else
    fail "without ${MUT_NAMES[$I]}: the suite stayed GREEN" "this guard is claimed and not checked"
  fi
  I=$((I + 1))
done
fi

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
if [[ $TESTS_FAILED -eq 0 ]]; then
  echo -e "  ${GREEN}ALL PASSED${NC} ($TESTS_PASSED/$TESTS_RUN)"
else
  echo -e "  ${RED}$TESTS_FAILED FAILED${NC} / $TESTS_PASSED passed / $TESTS_RUN total"
fi
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
exit "$TESTS_FAILED"
