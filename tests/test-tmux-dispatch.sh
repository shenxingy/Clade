#!/usr/bin/env bash
# test-tmux-dispatch.sh — configs/scripts/tmux-dispatch.sh's workers never run
# a task twice and never skip one.
#
# Each tmux pane runs the worker script that tmux-dispatch.sh writes from its
# WORKER_TMPL heredoc. A worker takes the next task index from a counter file
# under a lock: flock where the host has it, and otherwise (macOS has none) a
# fallback. The fallback was a mkdir, which is no lock where a mkdir that
# loses a race still exits 0, as before uutils 0.11.0 (see
# tests/lib/lock-fixtures.sh). These cases run four workers at once, from the
# template in the shipped script, with a stub `claude`, and require each of
# the tasks to run exactly once:
#   - with flock, where this host has it;
#   - without flock, and with a mkdir that loses races that way. There a
#     read of the counter takes half a second (slow_counter_cat, below), so
#     two workers inside the lock at once always read the same value.
# A worker still running at the cap is killed with every process it started,
# and a case requires that nothing is left. The last section breaks the
# fallback in a copy of the script, and that cleanup in a copy of this file,
# and requires each copy to go red.
#
# Usage:
#   bash tests/test-tmux-dispatch.sh
# Internal (the mutation section sets these for each mutant run):
#   TMUX_DISPATCH_SCRIPT=PATH     test this copy of the script instead
#   TMUX_DISPATCH_REPO_ROOT=PATH  the checkout, for a copy of this file run elsewhere
#   TMUX_DISPATCH_MUTANT=1        stop at the first failure; skip the mutations

set -uo pipefail

REPO_ROOT="${TMUX_DISPATCH_REPO_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
SCRIPT="${TMUX_DISPATCH_SCRIPT:-$REPO_ROOT/configs/scripts/tmux-dispatch.sh}"
MUTANT="${TMUX_DISPATCH_MUTANT:-}"

TESTS_RUN=0; TESTS_PASSED=0; TESTS_FAILED=0; TESTS_SKIPPED=0
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[0;33m'; NC='\033[0m'

pass() { TESTS_RUN=$((TESTS_RUN+1)); TESTS_PASSED=$((TESTS_PASSED+1)); echo -e "  ${GREEN}✓${NC} $1"; }
fail() {
  TESTS_RUN=$((TESTS_RUN+1)); TESTS_FAILED=$((TESTS_FAILED+1))
  echo -e "  ${RED}✗${NC} $1"; [[ -n "${2:-}" ]] && echo -e "    ${RED}→ $2${NC}"
  # A mutant run only has to show that SOMETHING noticed.
  [[ -n "$MUTANT" ]] && exit 1
  return 0
}
skip() { TESTS_SKIPPED=$((TESTS_SKIPPED+1)); echo -e "  ${YELLOW}-${NC} skipped: $1"; }
section() { echo ""; echo -e "${YELLOW}━━━ $1 ━━━${NC}"; }
assert_eq() {
  if [[ "$1" == "$2" ]]; then pass "$3"; else fail "$3" "expected '$2', got '$1'"; fi
}

SANDBOX="$(mktemp -d "${TMPDIR:-/tmp}/clade-tmux-dispatch-XXXXXX")"
trap 'rm -rf "$SANDBOX"' EXIT
# The sandbox's own name, which mktemp makes of letters and digits. A pattern
# for pgrep and pkill (kill_matching, below) starts here and never at TMPDIR:
# they read it as a regular expression, and a | or a + in TMPDIR would widen
# or break it.
TAG="${SANDBOX##*/}"

# kill_matching PATTERN: kill -9 every process whose command line matches
# PATTERN, which must begin with "$TAG/", until none is left. Fails if one is
# still there after 5 s, and does nothing where pgrep is missing.
kill_matching() {
  local pat="$1" n=0
  [[ "$TAG" == clade-tmux-dispatch-?* && "$pat" == "$TAG"/?* ]] || return 1
  command -v pgrep >/dev/null 2>&1 || return 0
  while pgrep -f "$pat" >/dev/null 2>&1; do
    [[ "$n" -lt 50 ]] || return 1
    pkill -9 -f "$pat" 2>/dev/null
    sleep 0.1; n=$((n + 1))
  done
}

# shellcheck source=lib/lock-fixtures.sh
. "$REPO_ROOT/tests/lib/lock-fixtures.sh"

TOTAL=24

# A claude that records which task it was given and takes a moment, so the
# four workers come back to the counter together. Its prompt is the task
# file's text, `task N`.
STUB="$SANDBOX/stub"; mkdir -p "$STUB"
cat > "$STUB/claude" << 'EOF'
#!/usr/bin/env bash
printf '%s\n' "$3" >> "$CLAIMS_FILE"
sleep 0.05
EOF
chmod +x "$STUB/claude"

# make_work NAME: a work directory as tmux-dispatch.sh lays one out (a counter
# at 1, one file per task), and the worker script it writes there: the
# WORKER_TMPL heredoc with its two placeholders filled. Prints the directory.
make_work() {
  local w="$SANDBOX/$1" i
  mkdir -p "$w"
  echo 1 > "$w/counter"
  for i in $(seq 1 "$TOTAL"); do echo "task $i" > "$w/task-$i.txt"; done
  awk -v start="cat > \"\$WORKER_SCRIPT\" << 'WORKER_TMPL'" '
    $0 == start { f = 1; next }
    $0 == "WORKER_TMPL" { f = 0 }
    f' "$SCRIPT" | sed -e "s|@WORK_DIR@|$w|g" -e "s|@TOTAL@|$TOTAL|g" > "$w/worker.sh"
  echo "$w"
}

# run_workers DIR PATH [TICKS]: four workers at once, under PATH. They wait for
# one start file, so all four reach the lock together: started one by one, they
# can come to it far enough apart that the first holds it before the others
# look, and a lock that only fails a race never meets one. A worker still
# running after TICKS tenths of a second (default 200: 20 s) is killed, with
# every process it started, so a lock that is never released fails the case
# instead of hanging the suite. Prints how many had to be killed.
run_workers() {
  local w="$1" path="$2" ticks="${3:-200}" i n=0 killed=0
  local -a pids=()
  for i in 1 2 3 4; do
    env PATH="$path" CLAIMS_FILE="$w/claims" GO="$w/go" \
      bash -c 'while [[ ! -e "$GO" ]]; do sleep 0.01; done; exec bash "$0"' "$w/worker.sh" \
      > "$w/worker-$i.out" 2>&1 &
    pids+=("$!")
  done
  : > "$w/go"
  while [[ "$n" -lt "$ticks" ]]; do
    kill -0 "${pids[@]}" 2>/dev/null || break
    sleep 0.1; n=$((n + 1))
  done
  for i in "${pids[@]}"; do
    if kill -0 "$i" 2>/dev/null; then kill -9 "$i" 2>/dev/null; killed=$((killed + 1)); fi
    wait "$i" 2>/dev/null
  done
  # A worker claims a task in a subshell, $( ... ), a process of its own, and
  # the kill -9 above leaves it running. Reparented, it spins on the lock for
  # good: once the sandbox is gone, no one can take a lock there. On 2026-11-28
  # one host held 67 of them, left by this suite's runs that day, the oldest
  # five hours old, each using 5 to 9% of a CPU. A fork keeps its parent's
  # command line, so each names DIR/worker.sh.
  kill_matching "$TAG${w#"$SANDBOX"}/worker.sh"
  echo "$killed"
}

# slow_counter_cat DIR: writes DIR/cat, a cat that hands back a read of a
# file named `counter` only after half a second, and adds a line to
# <that file>-reads for each such read. Anything else goes to the real cat.
#
# A worker holds the lock only while it reads and rewrites the counter: one
# cat and one write, a few milliseconds. So when a broken lock lets two
# workers in, a task runs twice only if they happen to read inside those few
# milliseconds. Measured on 2026-11-28 at a load of about 100 on a 32-core
# host, the mkdir lock put back (the first mutation below) left this suite
# green in 1 of 30 runs. Half a second is longer than the 0.2 s window in
# which racy_mkdir lets a second racer in, so here two workers inside the lock
# at once read the same value.
slow_counter_cat() {
  local dir="$1" real
  real=$(command -v cat)
  mkdir -p "$dir"
  rm -f "$dir/cat"
  cat > "$dir/cat" << EOF
#!/usr/bin/env bash
if [[ \$# -eq 1 && "\${1##*/}" == counter ]]; then
  value=\$("$real" "\$1") || exit
  echo read >> "\$1-reads"
  sleep 0.5
  printf '%s\n' "\$value"
  exit 0
fi
exec "$real" "\$@"
EOF
  chmod +x "$dir/cat"
}

# check_claims DIR KILLED LABEL: each task ran once, all of them, and every
# worker ended by itself.
check_claims() {
  local w="$1" killed="$2" label="$3" want i ran twice
  want=$(for i in $(seq 1 "$TOTAL"); do printf 'task %s\n' "$i"; done)
  ran=$(sort -u "$w/claims" 2>/dev/null)
  twice=$(sort "$w/claims" 2>/dev/null | uniq -d | tr '\n' ' ')
  assert_eq "$killed" "0" "$label: every worker ends by itself"
  assert_eq "${twice:-none}" "none" "$label: no task runs twice"
  assert_eq "$(sort <<< "$ran")" "$(sort <<< "$want")" "$label: every task runs"
  assert_eq "$(grep -c success "$w/results" 2>/dev/null)" "$TOTAL" "$label: one result per task"
}

section "the worker script comes from the shipped template"
W0=$(make_work template)
if grep -q 'COUNTER_FILE' "$W0/worker.sh" && ! grep -q '@WORK_DIR@\|@TOTAL@' "$W0/worker.sh"; then
  pass "the WORKER_TMPL heredoc was found, and both placeholders filled"
else
  fail "the WORKER_TMPL heredoc was found, and both placeholders filled" \
    "$(wc -l < "$W0/worker.sh" | tr -d ' ') lines extracted from $SCRIPT"
fi

section "four workers at once, with flock"
if command -v flock >/dev/null 2>&1; then
  W1=$(make_work flock)
  K1=$(run_workers "$W1" "$STUB:$PATH")
  check_claims "$W1" "$K1" "with flock"
else
  skip "this host has no flock; the next section covers its fallback"
fi

section "four workers at once, without flock and with a mkdir that loses races"
NOFLOCK="$SANDBOX/noflock-bin"
racy_mkdir "$NOFLOCK"
slow_counter_cat "$NOFLOCK"
path_without flock "$NOFLOCK"
# Every claim holds the lock for half a second here, so 8 tasks, not 24: about
# 6 s, well inside run_workers' 20 s.
TOTAL=8
W2=$(make_work noflock)
K2=$(run_workers "$W2" "$STUB:$NOFLOCK")
check_claims "$W2" "$K2" "without flock"
# A worker that stopped reading the counter with cat would bypass the slow
# read, and the first mutation below would again pass by chance.
reads=$(wc -l < "$W2/counter-reads" 2>/dev/null | tr -d ' ')
if [[ "${reads:-0}" -ge "$TOTAL" ]]; then
  pass "without flock: every claim read the counter through the slow cat ($reads reads)"
else
  fail "without flock: every claim read the counter through the slow cat" \
    "${reads:-0} reads for $TOTAL tasks: update slow_counter_cat to the way a worker reads the counter"
fi

section "a worker still running at the cap is killed with what it started"
if command -v pgrep >/dev/null 2>&1; then
  # Each of these workers waits on a subshell that never ends, as a worker of
  # the mutant that never releases the lock waits on the subshell that claims
  # a task. The subshell first leaves a file, so none left running below
  # cannot mean none had started.
  W3="$SANDBOX/stuck"; mkdir -p "$W3"
  printf '%s\n' '#!/usr/bin/env bash' \
    'held=$(: > "${0%/*}/started.$$"; while :; do sleep 0.05; done)' > "$W3/worker.sh"
  K3=$(run_workers "$W3" "$PATH" 20)
  started=$(find "$W3" -name 'started.*' | wc -l | tr -d ' ')
  assert_eq "$started" "4" "each stuck worker had started its subshell"
  assert_eq "$K3" "4" "a worker that never ends is killed at the cap"
  left=$(pgrep -f "$TAG/stuck/worker.sh" | wc -l | tr -d ' ')
  # Before the check, since a failed check ends a mutant run on the spot.
  kill_matching "$TAG/stuck/worker.sh"
  assert_eq "$left" "0" "nothing a worker killed at the cap started is left running"
else
  skip "pgrep not found: run_workers cannot kill what a killed worker started"
fi

# ─── Mutations: breaking the fallback, the slow read, or the cleanup turns this red ─
if [[ -z "$MUTANT" ]]; then
section "mutations: breaking the fallback lock, the slow read, or the cleanup turns this suite red"
MUT_DIR="$SANDBOX/mutants"; mkdir -p "$MUT_DIR"
NMUT=0
# mutation red|green NAME OLD NEW [suite]: run this file against a copy of the
# script with OLD, which must occur exactly once, replaced by NEW. With
# `suite`, the copy is of this file, changed only above this section (which
# quotes every anchor), and it runs in this file's place.
mutation() {
  local expect="$1" name="$2" target="${5:-script}" src="$SCRIPT" dst="$MUT_DIR/m$NMUT.sh" first rc
  local -a run
  if [[ "$target" == suite ]]; then
    src="$REPO_ROOT/tests/test-tmux-dispatch.sh"; dst="$MUT_DIR/m$NMUT.test.sh"
    run=(env TMUX_DISPATCH_REPO_ROOT="$REPO_ROOT" TMUX_DISPATCH_MUTANT=1 bash "$dst")
  else
    run=(env TMUX_DISPATCH_SCRIPT="$dst" TMUX_DISPATCH_MUTANT=1 bash "$REPO_ROOT/tests/test-tmux-dispatch.sh")
  fi
  if ! python3 - "$src" "$dst" "$3" "$4" "$target" <<'PY'
import sys
src, dst, old, new, target = sys.argv[1:6]
text = open(src, encoding="utf-8").read()
cut = text.find("\n# ─── Mutations:") if target == "suite" else len(text)
if cut < 0 or text[:cut].count(old) != 1:
    sys.exit(1)
open(dst, "w", encoding="utf-8").write(text[:cut].replace(old, new) + text[cut:])
PY
  then
    fail "mutation anchor for '$name'" "it no longer occurs exactly once in $src"
    return
  fi
  "${run[@]}" > "$MUT_DIR/m$NMUT.log" 2>&1
  rc=$?
  # The escape byte via printf: BSD sed reads `\x1b` as a literal x1b.
  first=$(grep -m1 '✗' "$MUT_DIR/m$NMUT.log" | sed "s/$(printf '\033')\[[0-9;]*m//g; s/^ *✗ *//")
  if [[ "$expect" == green ]]; then
    if [[ "$rc" -eq 0 ]]; then pass "control: $name leaves the suite green"
    else fail "control: $name leaves the suite green" "rc=$rc, first failure: $first"; fi
  elif [[ "$rc" -ne 0 && -n "$first" ]]; then
    pass "without $name: red — $first"
  elif [[ "$rc" -ne 0 ]]; then
    fail "without $name: inconclusive" "rc=$rc with no failed assertion"
  else
    fail "without $name: the suite stayed GREEN" "this guard is claimed and not checked"
  fi
  NMUT=$((NMUT + 1))
}
if command -v python3 >/dev/null 2>&1; then
  mutation red "a create that only one racer wins (the mkdir lock back)" \
    'until ( set -C; : > "${COUNTER_FILE}.held" ) 2>/dev/null; do sleep 0.05; done
                trap '"'"'rm -f "${COUNTER_FILE}.held"'"'"' EXIT' \
    'while ! mkdir "${COUNTER_FILE}.lockdir" 2>/dev/null; do sleep 0.05; done
                trap '"'"'rmdir "${COUNTER_FILE}.lockdir" 2>/dev/null'"'"' EXIT'
  mutation red "releasing the fallback lock" \
    "trap 'rm -f \"\${COUNTER_FILE}.held\"' EXIT" ':'
  # Not a broken lock: a counter read that slow_counter_cat cannot slow, which
  # would leave the first mutation passing by chance again.
  mutation red "reading the counter with cat (what slow_counter_cat slows)" \
    'current=$(cat "$COUNTER_FILE")' \
    'read -r current < "$COUNTER_FILE"'
  mutation green "no-op control (a comment reworded)" \
    '# No flock (macOS): spin on an O_EXCL create.' \
    '# No flock (as on macOS): spin on an O_EXCL create.'
  if command -v pgrep >/dev/null 2>&1; then
    # This file's own cleanup, in a copy of it: without it, what a worker
    # killed at the cap started would spin for good.
    mutation red "run_workers killing what a worker killed at the cap started" \
      '  kill_matching "$TAG${w#"$SANDBOX"}/worker.sh"' '  :' suite
    mutation green "no-op control on this file (a comment reworded)" \
      '# Each of these workers waits on a subshell that never ends' \
      '# Each of these workers waits on a subshell that does not end' suite
  else
    skip "pgrep not found: the cleanup at the cap cannot be checked"
  fi
else
  skip "python3 not found: the mutations need it to write each copy"
fi
fi

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
if [[ $TESTS_FAILED -eq 0 ]]; then
  echo -e "  ${GREEN}ALL PASSED${NC} ($TESTS_PASSED/$TESTS_RUN, $TESTS_SKIPPED skipped)"
else
  echo -e "  ${RED}$TESTS_FAILED FAILED${NC} / $TESTS_PASSED passed / $TESTS_RUN total ($TESTS_SKIPPED skipped)"
fi
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
exit "$TESTS_FAILED"
