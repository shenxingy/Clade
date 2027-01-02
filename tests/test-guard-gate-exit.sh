#!/usr/bin/env bash
# shellcheck disable=SC2016  # the commands below are fixtures, kept literal
# test-guard-gate-exit.sh — pre-tool-guardian's gate-exit rule
#   (configs/hooks/lib/guard-gate-exit.sh, called from pre-tool-guardian.sh)
#
# A commit, push or merge must not run on a gate whose exit status was thrown
# away on the way to it: `pytest … | tail -1 && committer …`, `delivery.py
# ready … | python3 -c 'print(…)' && gh pr merge …`, `gate ; git push`. Each
# of those shipped red code in real repositories while prose rules against
# them existed. Every case goes through the hook itself, the entry point
# Claude Code runs, never the lib alone, so a hook that stops calling the lib
# turns this suite red.
#
# Both directions are pinned: the shapes that lose the status are refused, and
# the ways of writing the same thing that keep it (&&, set -o pipefail,
# PIPESTATUS, rc=$?, `|| exit 1`, if/then, reading output with nothing after)
# pass, as does text that only mentions a gate (quotes, heredocs, comments).
#
# The last suite removes each guard in turn from a copy of the hook and its
# lib/ and requires this suite to go red, beside a no-op control that must stay
# green. A mutation whose anchor no longer matches exactly once is a failure,
# not a skip.
#
# Usage:
#   bash tests/test-guard-gate-exit.sh        # Run all tests
#   bash tests/test-guard-gate-exit.sh -v     # Verbose mode
# Internal (the mutation suite sets these for each mutant run):
#   GATE_EXIT_HOOK=<path>   test this copy of pre-tool-guardian.sh
#   GATE_EXIT_MUTANT=1      stop at the first failure; skip the mutations

set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# macOS ships no timeout(1); with_timeout falls back to perl there.
# shellcheck source=lib/with-timeout.sh
. "$REPO_ROOT/tests/lib/with-timeout.sh"
HOOK="${GATE_EXIT_HOOK:-$REPO_ROOT/configs/hooks/pre-tool-guardian.sh}"
GATE_EXIT_MUTANT="${GATE_EXIT_MUTANT:-}"

# ─── Test framework (mirrors tests/test-ask-while-live.sh) ───────────
TESTS_RUN=0
TESTS_PASSED=0
TESTS_FAILED=0
VERBOSE="${1:-}"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
NC='\033[0m'

pass() {
  TESTS_PASSED=$((TESTS_PASSED + 1))
  echo -e "  ${GREEN}✓${NC} $1"
}

fail() {
  TESTS_FAILED=$((TESTS_FAILED + 1))
  echo -e "  ${RED}✗${NC} $1"
  [[ -n "${2:-}" ]] && echo -e "    ${RED}→ $2${NC}"
  # A mutant run only has to show that SOMETHING noticed.
  [[ -n "$GATE_EXIT_MUTANT" ]] && exit 1
  return 0
}

section() { echo ""; echo -e "${YELLOW}━━━ $1 ━━━${NC}"; }

SANDBOX=$(mktemp -d)
trap 'rm -rf "$SANDBOX"' EXIT
# A cwd that is no git repository, so the force-push rule reads no branch.
mkdir -p "$SANDBOX/cwd"

# run_hook <command> [hook] → RUN_OUT, RUN_RC. The command reaches jq on
# stdin, as the hook's own helpers pass it.
run_hook() {
  RUN_OUT=$(printf '%s' "$1" \
    | jq -Rs --arg cwd "$SANDBOX/cwd" '{tool_name:"Bash",tool_input:{command:.,description:"d"},cwd:$cwd}' \
    | bash "${2:-$HOOK}" 2>/dev/null)
  RUN_RC=$?
}

# verdict_of → BLOCK, ALLOW, CRASH or OTHER for RUN_OUT / RUN_RC.
verdict_of() {
  if [[ "$RUN_RC" != 0 ]]; then echo CRASH; return; fi
  if [[ -z "$RUN_OUT" ]]; then echo ALLOW; return; fi
  jq -r 'if .hookSpecificOutput.permissionDecision == "deny" then "BLOCK" else "OTHER" end' <<< "$RUN_OUT" 2>/dev/null || echo OTHER
}

reason_of() { jq -r '.hookSpecificOutput.permissionDecisionReason // ""' <<< "$RUN_OUT" 2>/dev/null; }

# expect <BLOCK|ALLOW> <label> <command> [reason substring]
# A BLOCK must be THIS rule's: its reason opens with one of the two first
# sentences below (or carries the given substring), not another guard's.
PIPE_SENTENCE="A gate's exit status is lost before a commit, push or merge"
SEP_SENTENCE="A gate and a commit, push or merge are joined by ';' or a line break"
expect() {
  local want="$1" label="$2" cmd="$3" sub="${4:-}" got reason
  TESTS_RUN=$((TESTS_RUN + 1))
  run_hook "$cmd"
  got=$(verdict_of)
  reason=$(reason_of)
  if [[ "$got" != "$want" ]]; then
    fail "$label" "want $want, got $got: $(printf '%s' "$cmd" | tr '\n' '|')"
    return 0
  fi
  if [[ "$want" == BLOCK ]]; then
    if [[ -n "$sub" && "$reason" != *"$sub"* ]]; then
      fail "$label" "reason lacks '$sub': $reason"
      return 0
    fi
    if [[ "$reason" != "$PIPE_SENTENCE"* && "$reason" != "$SEP_SENTENCE"* ]]; then
      fail "$label" "refused by another rule: $reason"
      return 0
    fi
  fi
  pass "$label"
  [[ "$VERBOSE" == "-v" ]] && printf '      cmd: %s\n' "$cmd"
  return 0
}

# ─── The shapes that shipped red code ─────────────────────────────────
section "The incidents: a gate whose status never reaches the delivery"

expect BLOCK "pytest | tail -1 && committer (committed and pushed a failing test)" \
  'pytest tests/test_popup.py -q | tail -1 && committer "fix: popup" src/a.py tests/test_popup.py' \
  "'pytest' is piped into 'tail'"
expect BLOCK "delivery.py ready | python3 -c print && gh pr merge (merged a refused PR)" \
  'python3 scripts/delivery.py ready 1308 | python3 -c "import json,sys; print(json.load(sys.stdin))" && gh pr merge 1308 --squash' \
  "'delivery.py ready' is piped into 'python3'"
expect BLOCK "gate ; committer (the commit runs whatever the gate said)" \
  'bash scripts/gate.sh; committer "fix: x" a.py' "runs whether or not 'gate.sh' passed"
expect BLOCK "gate on one line, commit on the next" \
  $'pytest -q\ngit add a.py && git commit -m "fix: x"' "'git commit' runs whether"

section "Negation only inverts the status of its own pipeline"
expect BLOCK "an unrelated negative check cannot recover a discarded gate" \
  $'(make check | cat)\n! test -f paused && git commit -m sample' "$SEP_SENTENCE"
expect BLOCK "a negative check in an AND chain leaves the filter in place" \
  'go test ./... | sort && ! grep -q TODO notes && git push' "$PIPE_SENTENCE"
expect BLOCK "negating delivery still runs it" 'pytest; ! git push' "$SEP_SENTENCE"
expect BLOCK "negating a group still runs delivery inside it" \
  'make check; ! (git push)' "$SEP_SENTENCE"
expect ALLOW "a negated test can check the gate result" \
  'make check; ! test "$?" -ne 0 && git push'
expect ALLOW "a negated pipeline does not start a gate" \
  '! pytest | cat; git push'
expect ALLOW "a negated subshell does not start a gate" '! (pytest); git push'
expect ALLOW "a negated block does not start a gate" '! { pytest; }; git push'
expect ALLOW "a later negated pipeline does not filter a successful gate" \
  'make check && ! cat notes | grep -q TODO && git push'
expect ALLOW "the pipeline and the negative check must both succeed" \
  'set -o pipefail; go test ./... | sort && ! grep -q TODO notes && git push'

section "Every gate it knows"
expect BLOCK "python -m pytest from a venv, inside a cd chain" \
  'cd orchestrator && .venv/bin/python -m pytest tests/ -q | tail -3 && cd .. && committer "x" f'
expect BLOCK "uv run pytest" 'uv run pytest -q | tail -5 && git push origin feat/x'
expect BLOCK "pytest behind an assignment" 'PYTHONPATH=. pytest -q | tail -1 && committer "x" f'
expect BLOCK "pytest behind timeout N" 'timeout 600 pytest -q | tail -3 && committer "x" f'
expect BLOCK "pytest behind env" 'env CI=1 pytest -q | tail -3 && committer "x" f'
expect BLOCK "ci-local.py" 'python3 ~/.claude/scripts/ci-local.py | tail -3 && land-pr.py 9 --record g.json'
expect BLOCK "ci-local.py ; land-pr.py" 'python3 ci-local.py --json > g.json; land-pr.py 9 --record g.json'
expect BLOCK "./gate.sh run directly" './gate.sh | tail -2 && git push'
expect BLOCK "bash scripts/gate-full.sh | tee" 'bash scripts/gate-full.sh | tee gate.log && gh pr merge 5 --squash'
expect BLOCK "npm test ;" 'npm test; git push'
expect BLOCK "npm --prefix web test (an option that takes a value)" 'npm --prefix web test | tail && git push'
expect BLOCK "pnpm test" 'pnpm test --silent | tail -5 && git push'
expect BLOCK "npm run test:unit" 'npm run test:unit | tail && git push'
expect BLOCK "yarn test" 'yarn test; git commit -am "x"'
expect BLOCK "make test | grep" "make test 2>&1 | grep -E 'FAIL|PASS' && git commit -am x"
expect BLOCK "xcodebuild test | xcpretty" 'xcodebuild test -scheme App | xcpretty && git push'
expect BLOCK "cargo test" 'cargo test | tail; land-pr.py 4'
expect BLOCK "go test" 'go test ./... ; git commit -m "x"'

section "Every delivery it knows"
expect BLOCK "committer" 'pytest; committer "x" f'
expect BLOCK "git commit" 'pytest; git commit -m "x"'
expect BLOCK "git -C dir commit (a global option that takes a value)" 'pytest; git -C repo commit -m "x"'
expect BLOCK "git push" 'pytest; git push origin feat/x'
expect BLOCK "gh pr merge" 'pytest; gh pr merge 12 --squash'
expect BLOCK "land-pr.py" 'pytest; python3 land-pr.py 12 --record g.json'
expect BLOCK "a force push is refused here, not rewritten into a lease" \
  'pytest -q | tail -1 && git push --force origin feat/x'

section "Statement structure"
expect BLOCK "set -e does not cover a pipe" 'set -e; pytest | tail -3; committer "x" f' "'pytest' is piped into 'tail'"
expect BLOCK "set -e does not cover a gate inside an && list" 'set -e; pytest && echo ok; committer "x" f'
expect BLOCK "set +o pipefail turns it back off" 'set -o pipefail; set +o pipefail; pytest | tail -1 && committer "x" f'
expect BLOCK "if <gate> | tail; then commit" 'if pytest | tail -1; then committer "x" f; fi'
expect BLOCK "{ gate | tail; } && commit" '{ pytest | tail; } && committer "x" f'
expect BLOCK "( gate | tail ) && commit" '(pytest -q | tail -1) && committer "x" f'
expect BLOCK "X=\$(gate | tail) && commit" 'X=$(pytest | tail -1) && committer "x" f'
expect BLOCK "X=\`gate | tail\` && commit" 'X=`pytest | tail -1` && committer "x" f'
expect BLOCK "an echo of PIPESTATUS reads it and loses it" \
  'pytest | tail -5; echo "rc=${PIPESTATUS[0]}"; committer "x" f'
expect BLOCK "a pipe split over two lines" $'pytest -q |\n  tail -3 && committer "x" f' "'pytest' is piped into 'tail'"
expect BLOCK "a line continuation inside the delivery" $'pytest | tail -1 && git \\\n  push origin feat/x'
expect BLOCK "2>&1 is a redirection, not a background job" 'pytest -q 2>&1 | tail -1 && committer "x" f'
expect BLOCK "a redirection glued to the gate" 'pytest>log; committer "x" f'
expect BLOCK "a # inside a word is no comment" 'pytest -q a#b | tail && committer "x" f'
expect BLOCK "after arithmetic, whose << is a shift" $'echo $((1 << 2))\npytest | tail -1 && committer "x" f'
expect BLOCK "after a quoted heredoc" $'cat <<\'EOF\' > notes.md\nx\nEOF\npytest | tail -1 && committer "x" f'
expect BLOCK "after a <<- heredoc with a tab-indented delimiter" \
  $'cat <<-EOF > notes.md\n\tx\n\tEOF\npytest -q | tail -1 && committer "x" f'
expect BLOCK "after a single-quoted backslash" "echo 'C:\\' ; pytest | tail -1 && committer \"x\" f"

# ─── What must still run ──────────────────────────────────────────────
section "Reading output, or keeping the status: allowed"
expect ALLOW "reading output only" 'pytest -q 2>&1 | tail -20'
expect ALLOW "gate && commit" 'pytest && committer "x" f'
expect ALLOW "gate && commit across a line break" $'pytest -q &&\n  committer "x" f'
expect ALLOW "set -o pipefail first" 'set -o pipefail; pytest | tail -5 && committer "x" f'
expect ALLOW "set -euo pipefail first" 'set -euo pipefail; pytest | tail -5 && committer "x" f'
expect ALLOW "zsh: setopt pipefail first" 'setopt pipefail; pytest | tail -1 && committer "x" f'
expect ALLOW "set -e makes ; stop on a failed gate" 'set -e; pytest; committer "x" f'
expect ALLOW "PIPESTATUS consulted before the delivery" \
  'pytest | tail -5; [ "${PIPESTATUS[0]}" = 0 ] && committer "x" f'
expect ALLOW "rc=\$? captured, then tested" \
  'pytest > log 2>&1; rc=$?; tail log; [ $rc -eq 0 ] && committer "x" f'
expect ALLOW "|| exit 1 after the gate" 'pytest || exit 1; committer "x" f'
expect ALLOW "if gate; then commit; fi" 'if pytest -q; then committer "x" f; fi'
expect ALLOW "if gate / then on its own line" $'if pytest -q\nthen\n  committer "x" f\nfi'
expect ALLOW "the else branch is not the gate's success" 'if pytest; then echo ok; else committer "x" f; fi'
expect ALLOW "if ! gate; then exit; fi; commit" 'if ! pytest -q; then exit 1; fi; committer "x" f'
expect ALLOW "( gate ) && commit" '(pytest) && committer "x" f'
expect ALLOW "{ gate; } && commit" '{ pytest; } && committer "x" f'
expect ALLOW "a gate record, then land-pr.py" 'python3 ci-local.py --json > g.json && land-pr.py 12 --record g.json'
expect ALLOW "a gate with nothing after" 'python3 ci-local.py --json > gate.json; echo $?'

section "Text that only mentions a gate: allowed"
expect ALLOW "a commit message" 'git commit -m "a; pytest | tail -1 && git push origin x"'
expect ALLOW "a single-quoted string" "printf '%s\\n' 'a; pytest | tail -1 && git push origin x'"
expect ALLOW "an \$'…' string with an escaped quote" "printf \$'it\\'s; pytest | tail -1 && git push origin x'"
expect ALLOW "a heredoc body" $'cat <<\'EOF\' > notes.md\npytest | tail -1 && committer "x" f\nEOF'
expect ALLOW "a commit message from a heredoc" $'git commit -F - <<\'EOF\'\nbody: pytest | tail; committer x f\nEOF'
expect ALLOW "a comment line" $'# pytest | tail && committer "x" f\nls'
expect ALLOW "a trailing comment" 'ls # ; pytest | tail -1 && committer "x" f'
expect ALLOW "grep for the word pytest" 'grep -rn pytest . | head; git commit -m "x"'
expect ALLOW "a string another shell runs (not read, by design)" "bash -c 'pytest | tail; git push'"
expect ALLOW "a build is no gate" 'npm run build | tail && git push'
expect ALLOW "commit and push with no gate" 'committer "fix: x" a b && git push'

section "Cost and failure"
# A 100 KB commit message, read as one quoted word. No push word in it: the
# guardian's force-push walk would read it too, and this bounds the whole hook
# with this rule in it. A bound, not a benchmark: measured 2026-12-08, the hook
# took under 1 s on a Linux host and 2 s on a Mac (bash 3.2, BWK awk), the lib's
# awk 0.24 s of it. Not timed in a mutant run, where many copies share the CPU.
BIG=$(awk 'BEGIN { for (i = 0; i < 3000; i++) printf "pytest is a test word; committer x; " }')
START=$(date +%s)
expect ALLOW "a 100 KB double-quoted commit message" "git commit -m \"$BIG\" && gh pr merge 3"
ELAPSED=$(( $(date +%s) - START ))
if [[ -z "$GATE_EXIT_MUTANT" ]]; then
  TESTS_RUN=$((TESTS_RUN + 1))
  if [[ "$ELAPSED" -le 10 ]]; then pass "  … within 10 s (${ELAPSED} s; the hook's timeout is 15 s)"
  else fail "  … within 10 s" "took ${ELAPSED} s"; fi
fi

# Without the lib, the hook runs the command unchecked (fails open, as the lib
# says) and still exits 0 with no output — it does not crash.
if [[ -z "$GATE_EXIT_MUTANT" ]]; then
  NOLIB="$SANDBOX/nolib"
  mkdir -p "$NOLIB/lib"
  cp "$HOOK" "$NOLIB/pre-tool-guardian.sh"
  cp "$(dirname "$HOOK")/lib/"*.sh "$NOLIB/lib/"
  rm -f "$NOLIB/lib/guard-gate-exit.sh"
  TESTS_RUN=$((TESTS_RUN + 1))
  run_hook 'pytest -q | tail -1 && committer "x" f' "$NOLIB/pre-tool-guardian.sh"
  if [[ "$(verdict_of)" == ALLOW ]]; then pass "without lib/guard-gate-exit.sh the hook fails open, exit 0"
  else fail "without lib/guard-gate-exit.sh the hook fails open, exit 0" "got $(verdict_of): $RUN_OUT"; fi
fi

# ─── Mutations: removing each guard turns this suite red ──────────────
if [[ -z "$GATE_EXIT_MUTANT" ]]; then
section "Mutations: removing each guard turns this suite red"

MUT_DIR="$SANDBOX/mutants"
mkdir -p "$MUT_DIR"
MUT_NAMES=(); MUT_HOOKS=(); MUT_EXPECT=()
NMUT=0

# mutation EXPECT TARGET NAME ANCHOR REPLACEMENT [ANCHOR REPLACEMENT ...] —
# TARGET is hook or lib; literal text, no regex, each anchor exactly once.
# Every mutant is a full copy of the hook and its lib/.
mutation() {
  local expect="$1" target="$2" name="$3" dir file
  shift 3
  dir="$MUT_DIR/m$NMUT"
  mkdir -p "$dir/lib"
  cp "$HOOK" "$dir/pre-tool-guardian.sh"
  cp "$(dirname "$HOOK")/lib/"*.sh "$dir/lib/"
  case "$target" in
    hook) file="$dir/pre-tool-guardian.sh" ;;
    *) file="$dir/lib/guard-gate-exit.sh" ;;
  esac
  if [[ "$#" -eq 0 || $(($# % 2)) -ne 0 ]]; then
    TESTS_RUN=$((TESTS_RUN + 1))
    fail "mutation '$name': needs ANCHOR REPLACEMENT pairs, got $# argument(s)"
    return 0
  fi
  while [[ "$#" -ge 2 ]]; do
    if ! GE_A="$1" GE_R="$2" awk '
        { buf = buf (NR > 1 ? "\n" : "") $0 }
        END {
          a = ENVIRON["GE_A"]; r = ENVIRON["GE_R"]; s = buf; out = ""; n = 0
          while ((i = index(s, a)) > 0) { out = out substr(s, 1, i - 1) r; s = substr(s, i + length(a)); n++ }
          if (n != 1) exit 3
          printf "%s\n", out s
        }' "$file" > "$file.next"; then
      TESTS_RUN=$((TESTS_RUN + 1))
      fail "mutation '$name': its anchor no longer matches the $target exactly once"
      return 0
    fi
    mv "$file.next" "$file"
    shift 2
  done
  MUT_NAMES[NMUT]="$name"; MUT_HOOKS[NMUT]="$dir/pre-tool-guardian.sh"; MUT_EXPECT[NMUT]="$expect"
  NMUT=$((NMUT + 1))
}

mutation green lib "no-op control (a comment reworded)" \
  '# stage_done — one simple command of a pipeline ends.' '# stage_done — one simple command of a pipeline has ended.'

# Wiring
mutation red hook "the hook's call into the lib" \
  'declare -F gd_gate_exit_check >/dev/null && gd_gate_exit_check' ':'

# The two verdicts, and what exempts them
mutation red lib "the pipe verdict" \
  'if (masked) { printf "pipe' 'if (0) { printf "pipe'
mutation red lib "the ; / line-break verdict" \
  'if (lost) { printf "sep' 'if (0) { printf "sep'
mutation red lib "set -o pipefail exempts the pipe" \
  'masked = (GATE[i] < NST[i] && !PFS[i])' 'masked = (GATE[i] < NST[i])'
mutation red lib "set -e makes ; stop" \
  'if (!EES[j - 1] || anded) lost = 1' 'lost = 1'
mutation red lib "but not after an && list" \
  'if (!EES[j - 1] || anded) lost = 1' 'if (!EES[j - 1]) lost = 1'
mutation red lib "then (and do) run only on success" \
  'if (KW[j] == "then" || KW[j] == "do") s = "&&"' 'if (0) s = "&&"'
mutation red lib "else / elif end the walk" \
  'else if (KW[j] == "else" || KW[j] == "elif") break' 'else if (0) break'
mutation red lib "|| ends the walk" \
  '      else break
      if (CONSULT[j]) break' '      if (CONSULT[j]) break'
mutation red lib "a statement that reads the status ends the walk" \
  '      if (CONSULT[j]) break' ''
mutation red lib "an echo of the status does not read it" \
  'STATUSREF && HB != "echo" && HB != "printf" && HB != "print") CONS = 1' 'STATUSREF) CONS = 1'
mutation red lib "rc=\$? (no command word) reads the status" \
  '  HB = (k <= n) ? bn(W[k]) : ""' '  if (k > n) return
  HB = bn(W[k])'
mutation red lib "if ! <gate> is not the gate's status" \
  'if (w == "!") { NEG = 1; continue }' 'if (w == "!") continue'

# set / setopt
mutation red lib "set -o pipefail is read" \
  'if (W[j + 1] == "pipefail") PF = v' 'if (0) PF = v'
mutation red lib "set +o turns it off" \
  'v = (substr(a, 1, 1) == "-")' 'v = 1'
mutation red lib "set -e is read" \
  'if (a ~ /^[-+][A-Za-z]+$/ && index(a, "e") > 0) EE' 'if (0) EE'
mutation red lib "setopt pipefail is read" \
  'if (a == "pipefail") PF = v' 'if (0) PF = v'

# Statement structure
mutation red lib "a } or fi takes the separator after it" \
  'if (NS > 0 && sep != "\n" && sep != "") SEP[NS] = sep' ''
mutation red lib "a line break after && adds no separator" \
  'if (NS > 0 && sep != "\n" && sep != "") SEP[NS] = sep' 'if (NS > 0 && sep != "") SEP[NS] = sep'
mutation red lib "then on its own line still applies" \
  'if (KWC != "") PENDKW = KWC' ''
mutation red lib "a leading { is no command" \
  ' || w == "{" || w == "}") continue' ') continue'
mutation red lib "a line break after a pipe continues the pipeline" \
  'if (NW == 0 && NSTG > 0) { i++ } else' 'if (0) { i++ } else'
mutation red lib "( ) \$( ) and backticks are read through" \
  'if (c == "`" || c == "(" || c == ")") { flush(); i++; continue }' ''
mutation red lib "backticks too" \
  'if (c == "`" || c == "(" || c == ")")' 'if (c == "(" || c == ")")'
mutation red lib "2>&1 is a redirection" \
  'if (nc == ">" || (INTOK && TOK ~ /[<>]$/))' 'if (nc == ">")'
mutation red lib "a redirection ends the word before it" \
  'if (INTOK && TOK !~ /^[0-9]+$/ && TOK !~ /[<>&]$/) flush()' 'if (0) flush()'
mutation red lib "a backslash-newline continues the line" \
  'if (nc == "\n") { i += 2; continue }' 'if (0) { i += 2; continue }'

# Quotes, heredocs, comments, arithmetic
mutation red lib "double-quoted text is one word" \
  'if (c == "\"") { tstart(); e = skipto' 'if (0) { tstart(); e = skipto'
mutation red lib "single-quoted text is one word" \
  'if (c == "\047") { tstart(); e = skipto' 'if (0) { tstart(); e = skipto'
mutation red lib "no backslash escape inside single quotes" \
  'if (c == "\\" && esc) { i++; continue }' 'if (c == "\\") { i++; continue }'
mutation red lib "an \$'…' string honours its escapes" \
  'if (c == "$" && nc == "\047")' 'if (0)'
mutation red lib "a heredoc body is data" \
  'if (word != "") { HDN++' 'if (0) { HDN++'
mutation red lib "a quoted heredoc delimiter" \
  'if (qc == "\047" || qc == "\"") {' 'if (0) {'
mutation red lib "<<- strips the delimiter's tabs" \
  'if (HDS[h]) sub(/^\t+/, "", line)' ''
mutation red lib "comments" \
  'if (c == "#" && !INTOK)' 'if (0)'
mutation red lib "# inside a word is no comment" \
  'if (c == "#" && !INTOK)' 'if (c == "#")'
mutation red lib "arithmetic is no command and its << no heredoc" \
  'if ((c == "$" && nc == "(" && substr(text, i + 2, 1) == "(") || (c == "(" && nc == "(" && !INTOK)) {' 'if (0) {'

# Command position
mutation red lib "assignments before the command" \
  'if (w ~ /^[A-Za-z_][A-Za-z0-9_]*\+?=/) { k++; continue }' ''
mutation red lib "timeout N" \
  'if (b == "timeout") {' 'if (0) {'
mutation red lib "env" \
  'if (b == "env") {' 'if (0) {'
mutation red lib "uv run" \
  '(b == "uv" || b == "poetry"' '(0 || b == "poetry"'
mutation red lib "an option that takes a value" \
  'VALOPT = " -C --prefix' 'VALOPT = " -C --prefixX'

# The gates
mutation red lib "pytest" 'if (b == "pytest" || b == "py.test") { HG' 'if (0) { HG'
mutation red lib "python -m pytest" 'if (W[j + 1] == "pytest") HG' 'if (0) HG'
mutation red lib "gate*.sh and ci-local.py" 'if (b ~ /^gate[^\/]*\.(sh|py)$/ || b == "ci-local.py") { HG' 'if (0) { HG'
mutation red lib "python3 ci-local.py" 'if (t == "ci-local.py" || t ~ /^gate[^\/]*\.(sh|py)$/) HG = t' 'if (0) HG = t'
mutation red lib "delivery.py ready" 'else if (t == "delivery.py" && first_arg(j + 1, n) == "ready")' 'else if (0)'
mutation red lib "bash gate*.sh" 'if (t ~ /^gate[^\/]*\.sh$/ || t == "ci-local.sh") HG = t' 'if (0) HG = t'
mutation red lib "npm test" 'if (a == "test" || a == "t" || a == "tst") HG' 'if (0) HG'
mutation red lib "npm run test*" 'first_arg(FA + 1, n) ~ /^test/) HG' '0) HG'
mutation red lib "make test" 'if (W[j] ~ /^(test|tests|check)([-_:].*)?$/)' 'if (0)'
mutation red lib "xcodebuild test" 'if (W[j] == "test" || W[j] == "test-without-building")' 'if (0)'
mutation red lib "cargo test" 'if (a == "test" || a == "nextest") HG' 'if (0) HG'
mutation red lib "go test" 'if (first_arg(k + 1, n) == "test") HG = "go test"' 'if (0) HG = "go test"'

# The deliveries
mutation red lib "committer" 'if (b ~ /^committer(\.sh)?$/) { HV' 'if (0) { HV'
mutation red lib "git commit / push" 'if (a == "commit" || a == "push") HV' 'if (0) HV'
mutation red lib "git -C <dir>" '      if (a == "-C" || a == "-c" || a == "--git-dir"' '      if (a == "-c" || a == "--git-dir"'
mutation red lib "gh pr merge" 'if (a == "pr" && first_arg(j + 1, n) == "merge")' 'if (0)'
mutation red lib "python3 land-pr.py" 'else if (t == "land-pr.py") HV' 'else if (0) HV'
mutation red lib "land-pr.py" 'if (b == "land-pr.py") { HV' 'if (0) { HV'

# Bounded parallelism: mutants_run starts the next mutant as soon as any one ends.
GE_JOBS=$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 2)
[[ "$GE_JOBS" =~ ^[0-9]+$ && "$GE_JOBS" -ge 1 ]] || GE_JOBS=2
[[ "$GE_JOBS" -gt 16 ]] && GE_JOBS=16
GE_SELF="$REPO_ROOT/tests/test-guard-gate-exit.sh"

run_mutant() {
  GATE_EXIT_MUTANT=1 GATE_EXIT_HOOK="${MUT_HOOKS[$1]}" with_timeout 300 bash "$GE_SELF" > "$MUT_DIR/m$1.log" 2>&1
}

# shellcheck source=lib/mutant-dispatch.sh
. "$REPO_ROOT/tests/lib/mutant-dispatch.sh"
mutants_run "$NMUT" "$GE_JOBS"

GE_I=0
while [[ "$GE_I" -lt "$NMUT" ]]; do
  GE_RC="${MUT_RCS[$GE_I]}"
  GE_FIRST=$(grep -m1 '✗' "$MUT_DIR/m$GE_I.log" 2>/dev/null | sed 's/\x1b\[[0-9;]*m//g; s/^ *✗ *//')
  TESTS_RUN=$((TESTS_RUN + 1))
  if [[ "${MUT_EXPECT[$GE_I]}" == "green" ]]; then
    if [[ "$GE_RC" -eq 0 ]]; then
      pass "control: ${MUT_NAMES[$GE_I]} leaves the suite green"
    else
      fail "control: ${MUT_NAMES[$GE_I]} leaves the suite green" "rc=$GE_RC, first failure: $GE_FIRST"
    fi
  elif [[ "$GE_RC" -ne 0 ]]; then
    pass "without ${MUT_NAMES[$GE_I]}: red — ${GE_FIRST:-rc=$GE_RC}"
  else
    fail "without ${MUT_NAMES[$GE_I]}: the suite stayed GREEN" "this guard is claimed and not checked"
  fi
  GE_I=$((GE_I + 1))
done
fi

# ─── Summary ─────────────────────────────────────────────────────────

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
if [[ $TESTS_FAILED -eq 0 ]]; then
  echo -e "  ${GREEN}ALL PASSED${NC} ($TESTS_PASSED/$TESTS_RUN)"
else
  echo -e "  ${RED}$TESTS_FAILED FAILED${NC} / $TESTS_PASSED passed / $TESTS_RUN total"
fi
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

exit "$TESTS_FAILED"
