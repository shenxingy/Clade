#!/usr/bin/env bash
# test-monitor-preflight.sh — end-to-end tests for configs/hooks/monitor-preflight.sh
#   (PreToolUse Monitor|Bash, warn-only)
#
# Every case pipes a hook-input fixture through the real hook script and reads
# the answer against the schema Claude Code accepts — never by substring:
#   WARN   hookSpecificOutput.additionalContext and NO permissionDecision
#   ALLOW  exit 0, no output
#   CRASH  any non-zero exit (the hook must never fail a call)
# A WARN case also names the finding it expects ("- no-state:" and so on) and
# requires the closing delivery line, so a warning for the wrong reason fails.
#
# Hermetic: HOME points at a temp dir; nothing touches the network.
#
# The last section removes each guard of the hook in turn and requires the
# cases to go red, beside a no-op control that must stay green. A mutation
# whose anchor no longer matches the hook exactly once is a failure.
#
# Usage:
#   bash tests/test-monitor-preflight.sh
#   MONITOR_PREFLIGHT_HOOK=/path/to/other.sh bash tests/test-monitor-preflight.sh
#                                   # run against another hook (a no-op goes red)

set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOOK="${MONITOR_PREFLIGHT_HOOK:-$REPO_ROOT/configs/hooks/monitor-preflight.sh}"

TESTS_RUN=0; TESTS_PASSED=0; TESTS_FAILED=0
GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[0;33m'; NC='\033[0m'
pass() { TESTS_RUN=$((TESTS_RUN + 1)); TESTS_PASSED=$((TESTS_PASSED + 1)); printf "  ${GREEN}✓${NC} %s\n" "$1"; }
fail() {
  TESTS_RUN=$((TESTS_RUN + 1)); TESTS_FAILED=$((TESTS_FAILED + 1))
  printf "  ${RED}✗${NC} %s\n" "$1"
  [[ -n "${2:-}" ]] && printf "    ${RED}→ %s${NC}\n" "$2"
  return 0
}
section() { printf "\n${YELLOW}━━━ %s ━━━${NC}\n" "$1"; }

if ! command -v python3 >/dev/null 2>&1 || ! command -v jq >/dev/null 2>&1; then
  echo "SKIP: python3 and jq are required"
  exit 0
fi

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
export HOME="$TMP/home"
export CLADE_RUNTIME_DIR="$TMP/rt"
mkdir -p "$HOME"

DELIVERY_LINE='Run the probe once in the foreground first'

# payload <tool_name> <command> [run_in_background: 1|0|absent] [session_id]
# A fresh random session id unless one is given, so the once-per-session
# explanation never shortens an unrelated case.
payload() {
  python3 -c '
import json, sys, uuid
name, cmd, bg, sid = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
if sid == "fresh":
    sid = uuid.uuid4().hex
ti = {"command": cmd, "description": "fixture"}
if name == "Monitor":
    ti["timeout_ms"] = 300000
if bg == "1":
    ti["run_in_background"] = True
elif bg == "0":
    ti["run_in_background"] = False
d = {"transcript_path": "/dev/null", "cwd": "/tmp",
     "hook_event_name": "PreToolUse", "tool_name": name, "tool_input": ti}
if sid != "none":
    d["session_id"] = sid
print(json.dumps(d))
' "$1" "$2" "${3:-absent}" "${4:-fresh}"
}

# run_hook <stdin-text> → sets OUT, ERR and RC
run_hook() {
  OUT=$(printf '%s' "$1" | bash "$HOOK" 2>"$TMP/stderr")
  RC=$?
  ERR=$(cat "$TMP/stderr")
}

verdict() {
  if [[ "$RC" != 0 ]]; then echo CRASH; return; fi
  if [[ -z "${OUT//[[:space:]]/}" ]]; then echo ALLOW; return; fi
  jq -r '
    if type != "object" then "UNPARSED"
    elif has("decision") or has("reason") then "LEGACY"
    else (.hookSpecificOutput // {}) as $h
    | if $h.hookEventName != "PreToolUse" then "NO-EVENT"
      elif ($h | has("permissionDecision")) then "DECISION"
      elif (($h.additionalContext // "") != "") then "WARN"
      else "EMPTY" end
    end' <<<"$OUT" 2>/dev/null || echo UNPARSED
}

context_of() { jq -r '.hookSpecificOutput.additionalContext // ""' <<<"$OUT" 2>/dev/null; }

# kinds_of → the finding labels, comma-separated, in order ("no-state,swallowed")
kinds_of() { context_of | grep -oE '^- [a-z-]+:' | sed -E 's/^- //; s/:$//' | paste -sd, -; }

# expect_warn <name> <tool> <command> <bg> <kinds exactly, comma-separated>
expect_warn() {
  local got kinds
  run_hook "$(payload "$2" "$3" "$4")"
  got=$(verdict)
  if [[ "$got" != WARN ]]; then fail "$1" "verdict $got, want WARN; out: ${OUT:0:300}"; return; fi
  kinds=$(kinds_of)
  if [[ "$kinds" != "$5" ]]; then fail "$1" "findings '$kinds', want '$5'"; return; fi
  if ! context_of | grep -qF -- "$DELIVERY_LINE"; then fail "$1" "no delivery line in: $(context_of | head -c 300)"; return; fi
  pass "$1"
}

# expect_allow <name> <tool> <command> <bg>
expect_allow() {
  local got
  run_hook "$(payload "$2" "$3" "$4")"
  got=$(verdict)
  if [[ "$got" != ALLOW ]]; then fail "$1" "verdict $got, want ALLOW; context: $(context_of | head -c 300)"; return; fi
  pass "$1"
}

STATE='echo "state: $(gh run view 1 --json status -q .status)"'
LOOP_TAIL='until [ "$(gh run view 1 --json status -q .status)" = completed ]; do sleep 30; done'

# ─── Cases (a function, so the mutation section can rerun them) ──────
all_cases() {
  section "Clean watchers pass silently"
  expect_allow "Monitor: state line, structured probe, no swallow" Monitor "$STATE
$LOOP_TAIL" absent
  expect_allow "background Bash: same watcher" Bash "$STATE; $LOOP_TAIL" 1
  expect_allow "Monitor without a loop needs no state line (tail -f | grep on a log)" Monitor \
    'tail -f run.log | grep --line-buffered -E "elapsed_steps=|Traceback|Killed"' absent
  expect_allow "a failure turned into its own line is not a swallow" Monitor \
    "$STATE; while true; do s=\$(gh run view 1 --json status -q .status || echo \"probe failed rc=\$?\"); echo \"\$s\"; sleep 30; done" absent
  expect_allow "kill -0 PID 2>/dev/null is exempt (its error is the answer)" Monitor \
    'echo "pid $P alive"; while kill -0 "$P" 2>/dev/null; do sleep 5; done; echo gone' absent
  expect_allow "ps -p PID 2>/dev/null is exempt" Monitor \
    'echo "pid $P alive"; while ps -p "$P" 2>/dev/null; do sleep 5; done; echo gone' absent
  expect_allow "pgrep -fx is an exact match, not a self-match" Monitor \
    'echo start; while pgrep -fx "python train.py"; do sleep 60; done' absent
  expect_allow "pgrep -f with a [x]yz bracket pattern" Monitor \
    'echo start; while pgrep -f "[t]rain.py"; do sleep 60; done' absent
  expect_allow "ps | grep -v grep | grep" Monitor \
    'echo start; while ps aux | grep -v grep | grep -q worker; do sleep 60; done' absent
  expect_allow "ps | grep with a bracket pattern" Monitor \
    'echo start; while ps aux | grep -q "[w]orker"; do sleep 60; done' absent
  expect_allow "grep after a gh --json selector" Monitor \
    'echo start; until gh pr view 1 --json state --jq .state | grep -q MERGED; do sleep 30; done' absent
  expect_allow "a whole-line comment is prose, not code" Monitor \
    "# never write 2>/dev/null or python3 -c here
$STATE; $LOOP_TAIL" absent
  expect_allow "a loop keyword inside quotes is not the loop" Monitor \
    "msg=\"x; while y\"; echo \"\$msg\"; while true; do sleep 1; done" absent
  expect_allow "an unconditional echo at the top of the loop body runs on the first pass" Monitor \
    'while true; do s=$(gh run view 1 --json status -q .status); echo "state: $s"; [ "$s" = completed ] && break; sleep 30; done' absent
  expect_allow "an echo in the body after a nested loop has closed" Monitor \
    'while true; do for r in 1 2; do sleep 1; done; echo "state: $(gh run view 1 --json status -q .status)"; sleep 30; done' absent
  expect_allow "echo inside a function defined before the loop" Monitor \
    'probe() { s=$(gh run view 1 --json status -q .status); echo "state: $s"; }; probe; until [ "$s" = completed ]; do sleep 30; probe; done' absent

  section "Calls that are not watchers are never read"
  expect_allow "foreground Bash with every bad shape" Bash \
    'while pgrep -f x; do python3 -c "print(1)" 2>/dev/null || true; sleep 1; done' absent
  expect_allow "foreground Bash, run_in_background false" Bash \
    'while pgrep -f x; do python3 -c "print(1)" 2>/dev/null || true; sleep 1; done' 0
  expect_allow "background Bash with no loop (a long job, not a watcher)" Bash 'pytest -q 2>/dev/null || true' 1
  expect_allow "background Bash with a sleep but no loop (a delayed job)" Bash 'sleep 600; pytest -q 2>/dev/null || true' 1
  expect_allow "background Bash loop without sleep (a batch, not a watcher)" Bash \
    'for f in *.py; do python3 -c "import $f" 2>/dev/null; done' 1
  expect_allow "another tool" Read 'while pgrep -f x; do sleep 1; done' absent
  run_hook '{"tool_name":"Monitor","tool_input":{"ws":{"url":"wss://example.invalid"},"description":"d","timeout_ms":1000}}'
  [[ "$(verdict)" == ALLOW ]] && pass "Monitor ws source (no command)" || fail "Monitor ws source (no command)" "$(verdict): $OUT"
  run_hook 'not json "Monitor"'
  [[ "$(verdict)" == ALLOW ]] && pass "malformed input exits 0 silently" || fail "malformed input exits 0 silently" "$(verdict): $OUT"

  section "1. no-state: nothing prints the current state before the loop"
  expect_warn "until-loop whose probe is the condition" Monitor \
    'until [ "$(gh run view 1 --json status -q .status)" = completed ]; do sleep 30; done' absent no-state
  expect_warn "background Bash until-loop" Bash \
    'until [ "$(gh run view 1 --json status -q .status)" = completed ]; do sleep 30; done' 1 no-state
  expect_warn "an echo inside an if is conditional" Monitor \
    "if [ -f x ]; then echo has-x; fi; $LOOP_TAIL" absent no-state
  expect_warn "an echo after && is conditional" Monitor \
    "test -f x && echo has-x; $LOOP_TAIL" absent no-state
  expect_warn "an echo redirected to a file prints nothing" Monitor \
    "echo start > watch.log; $LOOP_TAIL" absent no-state
  expect_warn "an echo only after the loop ends" Monitor \
    "$LOOP_TAIL; echo finished" absent no-state
  expect_warn "an echo inside an if in the loop body" Monitor \
    'while true; do s=$(gh run view 1 --json status -q .status); if [ "$s" = completed ]; then echo done; break; fi; sleep 30; done' absent no-state
  expect_warn "an echo to stderr is no Monitor event" Monitor \
    'while true; do echo "$(gh run view 1 --json status -q .status)" >&2; sleep 30; done' absent no-state
  expect_warn "an echo inside a nested loop" Monitor \
    'while true; do for r in 1 2; do echo "$r: $(gh run view $r --json status -q .status)"; done; sleep 30; done' absent no-state
  expect_warn "a for-loop poll" Monitor \
    'for i in $(seq 100); do gh run view 1 --json status -q .status; sleep 30; done' absent no-state

  section "2. swallowed: errors thrown away on the probe"
  expect_warn "2>/dev/null" Monitor "$STATE; until [ \"\$(gh run view 1 --json status -q .status 2>/dev/null)\" = completed ]; do sleep 30; done" absent swallowed
  expect_warn "&>/dev/null" Monitor "$STATE; until gh run view 1 --json status &>/dev/null; do sleep 30; done" absent swallowed
  expect_warn "|| true" Monitor "$STATE; while true; do gh run view 1 --json status -q .status || true; sleep 30; done" absent swallowed
  expect_warn "|| :" Monitor "$STATE; while true; do gh run view 1 --json status -q .status || :; sleep 30; done" absent swallowed
  expect_warn "|| echo 0" Monitor "$STATE; while true; do n=\$(gh pr list --json number -q length || echo 0); echo \$n; sleep 30; done" absent swallowed
  expect_warn "|| echo '[]'" Monitor "$STATE; while true; do j=\$(gh pr list --json number || echo '[]'); echo \$j; sleep 30; done" absent swallowed
  expect_warn '|| echo ""' Monitor "$STATE; while true; do j=\$(gh pr list --json number || echo \"\"); echo \$j; sleep 30; done" absent swallowed
  expect_warn "|| echo {}" Monitor "$STATE; while true; do j=\$(gh pr view 1 --json state || echo {}); echo \$j; sleep 30; done" absent swallowed
  expect_warn "kill -0 elsewhere does not excuse another 2>/dev/null" Monitor \
    "$STATE; while kill -0 \$P 2>/dev/null; do gh run view 1 --json status -q .status 2>/dev/null; sleep 30; done" absent swallowed

  section "3. inline-py: an inline Python probe"
  expect_warn "python3 -c" Monitor "$STATE; while true; do python3 -c 'import json; print(1)'; sleep 30; done" absent inline-py
  expect_warn "python - <<EOF" Monitor "$STATE; while true; do python - <<'EOF'
print(1)
EOF
sleep 30; done" absent inline-py
  expect_warn "python3 <<EOF" Monitor "$STATE; while true; do python3 <<EOF
print(1)
EOF
sleep 30; done" absent inline-py
  expect_warn "python3.11 -I -c" Monitor "$STATE; while true; do python3.11 -I -c 'print(1)'; sleep 30; done" absent inline-py
  expect_allow "a script file is fine" Monitor "$STATE; while true; do python3 probe.py --json; sleep 30; done" absent

  section "4. prose: grep where a structured field exists"
  expect_warn "gh pr checks | grep" Monitor 'echo start; until gh pr checks 1 | grep -q pass; do sleep 30; done' absent prose
  expect_warn "kubectl get | grep" Monitor 'echo start; until kubectl get pods | grep -q Running; do sleep 10; done' absent prose
  expect_warn "systemctl status | grep" Monitor 'echo start; while systemctl status app | grep -q running; do sleep 10; done' absent prose
  expect_warn "grep over a .jsonl transcript" Monitor 'echo start; until grep -q "DONE" ~/t/session.jsonl; do sleep 10; done' absent prose
  expect_allow "systemctl is-active is a field" Monitor 'echo start; while systemctl is-active app | grep -q active; do sleep 10; done' absent
  expect_allow "jq over the JSON" Monitor 'echo start; until jq -r .state s.json | grep -q done; do sleep 10; done' absent

  section "5. self-match: the watcher matches its own command line"
  expect_warn "pgrep -f" Monitor 'echo start; while pgrep -f train.py; do sleep 60; done; echo gone' absent self-match
  expect_warn "pgrep -af" Monitor 'echo start; while pgrep -af train.py; do sleep 60; done; echo gone' absent self-match
  expect_warn "ps aux | grep" Monitor 'echo start; while ps aux | grep -q worker; do sleep 60; done; echo gone' absent self-match

  section "Several findings at once, in order, with one delivery line"
  expect_warn "background Bash watcher with four findings" Bash \
    'while pgrep -f train.py; do python3 -c "print(1)" 2>/dev/null; sleep 60; done' 1 "no-state,swallowed,inline-py,self-match"
  if [[ "$(context_of | grep -cF -- "$DELIVERY_LINE")" == 1 ]]; then pass "the delivery line appears exactly once"
  else fail "the delivery line appears exactly once" "$(context_of)"; fi
  context_of | grep -qF 'background Bash call goes ahead' && pass "the warning names the tool kind" \
    || fail "the warning names the tool kind" "$(context_of | head -c 200)"

  section "Each kind is explained in full once per session"
  local W='while pgrep -f train.py; do sleep 60; done'
  run_hook "$(payload Monitor "$W" absent sess-A)"
  if [[ "$(verdict)" == WARN ]] && context_of | grep -qF 'the shell running this command carries the pattern'; then
    pass "first warning in a session: the full explanation"
  else fail "first warning in a session: the full explanation" "$(context_of | head -c 300)"; fi
  run_hook "$(payload Monitor "$W" absent sess-A)"
  if [[ "$(verdict)" == WARN && "$(kinds_of)" == "no-state,self-match" ]] \
     && context_of | grep -qF 'explained earlier this session' \
     && ! context_of | grep -qF 'the shell running this command carries the pattern' \
     && context_of | grep -qF -- "$DELIVERY_LINE"; then
    pass "a repeat in the same session: label, detail and the delivery line, no paragraph"
  else fail "a repeat in the same session: label, detail and the delivery line, no paragraph" "$(context_of | head -c 400)"; fi
  run_hook "$(payload Monitor "echo start; while true; do python3 -c 'print(1)'; sleep 9; done" absent sess-A)"
  if context_of | grep -qF 'Quoting inside a shell string breaks'; then pass "a new kind in that session is explained in full"
  else fail "a new kind in that session is explained in full" "$(context_of | head -c 300)"; fi
  run_hook "$(payload Monitor "$W" absent sess-B)"
  if context_of | grep -qF 'the shell running this command carries the pattern'; then pass "another session gets the full explanation"
  else fail "another session gets the full explanation" "$(context_of | head -c 300)"; fi
  for sid in none '../escape' 'a b'; do
    run_hook "$(payload Monitor "$W" absent "$sid")"; run_hook "$(payload Monitor "$W" absent "$sid")"
    if context_of | grep -qF 'the shell running this command carries the pattern'; then
      pass "session id '$sid' (missing or unsafe): always in full, never a mark"
    else fail "session id '$sid' (missing or unsafe): always in full, never a mark" "$(context_of | head -c 300)"; fi
  done
  if [[ ! -e "$CLADE_RUNTIME_DIR/escape.self-match" && ! -e "$CLADE_RUNTIME_DIR/monitor-preflight/../escape.self-match" ]]; then
    pass "an unsafe session id writes nothing outside the state dir"
  else fail "an unsafe session id writes nothing outside the state dir"; fi

  section "Cost and fail-open"
  # A fake jq that leaves a marker shows a foreground Bash call spawns no jq.
  mkdir -p "$TMP/fakebin"
  cat > "$TMP/fakebin/jq" <<EOF
#!/usr/bin/env bash
: > "$TMP/jq-ran"
exec "$(command -v jq)" "\$@"
EOF
  chmod +x "$TMP/fakebin/jq"
  rm -f "$TMP/jq-ran"
  printf '%s' "$(payload Bash 'while pgrep -f x; do sleep 1; done' absent)" | PATH="$TMP/fakebin:$PATH" bash "$HOOK" >/dev/null 2>&1
  [[ ! -e "$TMP/jq-ran" ]] && pass "a foreground Bash call spawns no jq (string fast path)" \
    || fail "a foreground Bash call spawns no jq (string fast path)"
  # No jq at all: exit 0, no output, nothing on stderr.
  mkdir -p "$TMP/nojq"
  for b in bash cat sed awk grep head cut paste; do
    p=$(command -v "$b") && ln -sf "$p" "$TMP/nojq/$b"
  done
  OUT=$(printf '%s' "$(payload Monitor 'while pgrep -f x; do sleep 1; done' absent)" \
        | PATH="$TMP/nojq" "$TMP/nojq/bash" "$HOOK" 2>"$TMP/stderr"); RC=$?; ERR=$(cat "$TMP/stderr")
  if [[ "$RC" == 0 && -z "$OUT" && -z "$ERR" ]]; then pass "no jq: exit 0, silent, nothing on stderr"
  else fail "no jq: exit 0, silent, nothing on stderr" "rc=$RC out=${OUT:0:100} err=${ERR:0:200}"; fi
}

all_cases

# ─── Wiring ──────────────────────────────────────────────────────────
section "Wiring"
SETTINGS="$REPO_ROOT/configs/settings-hooks.json"
jq -e '[.hooks.PreToolUse[] | select(.matcher | split("|") | (index("Monitor") and index("Bash")))
        | .hooks[] | select(.id=="monitor-preflight")
        | (.command | test("monitor-preflight\\.sh$")) and (has("async") | not) and (has("onFailure") | not)]
       | length == 1' "$SETTINGS" >/dev/null 2>&1 \
  && pass "settings-hooks.json wires monitor-preflight once on PreToolUse Monitor|Bash, sync, fail-open" \
  || fail "settings-hooks.json wires monitor-preflight once on PreToolUse Monitor|Bash, sync, fail-open"
[[ -x "$REPO_ROOT/configs/hooks/monitor-preflight.sh" ]] && pass "the hook is executable" || fail "the hook is executable"
if grep -nE 'permissionDecision' "$REPO_ROOT/configs/hooks/monitor-preflight.sh" | grep -vE '^[0-9]+:[[:space:]]*#' | grep -q .; then
  fail "the hook never emits a permissionDecision (warn-only)"
else
  pass "the hook never emits a permissionDecision (warn-only)"
fi

# ─── Mutations: each guard must be observed ──────────────────────────
section "Each guard turns the cases red when removed"
REAL_HOOK="$HOOK"
MUT_ROOT="$TMP/mut"
NMUT=0; MUT_NAMES=(); MUT_WANT=()
# mutation <red|green> <name> <anchor> <replacement> — writes mutant m<N>: a
# copy of the hook with the one change, its own lib/ link, TMP and runtime dir.
mutation() {
  local dir="$MUT_ROOT/m$NMUT"
  mkdir -p "$dir/tmp"
  ln -sfn "$(dirname "$REAL_HOOK")/lib" "$dir/lib"
  if ! python3 - "$REAL_HOOK" "$dir/monitor-preflight.sh" "$3" "$4" <<'PY'
import sys
src = open(sys.argv[1], encoding="utf-8").read()
if src.count(sys.argv[3]) != 1:
    sys.exit(3)
open(sys.argv[2], "w", encoding="utf-8").write(src.replace(sys.argv[3], sys.argv[4], 1))
PY
  then
    fail "mutation '$2': its anchor no longer matches the hook exactly once"
    rm -rf "$dir"
    return 0
  fi
  MUT_WANT[NMUT]="$1"; MUT_NAMES[NMUT]="$2"; NMUT=$((NMUT + 1))
}
# run_mutant I — all_cases against mutant I in its own TMP and runtime dir;
# it writes the failure count, and a run that dies writes none (a failure).
# The output stays in m<I>/log: a control that turns red names its failed case.
run_mutant() {
  local dir="$MUT_ROOT/m$1"
  (
    TMP="$dir/tmp"; HOOK="$dir/monitor-preflight.sh"
    export CLADE_RUNTIME_DIR="$TMP/rt"
    TESTS_RUN=0; TESTS_PASSED=0; TESTS_FAILED=0
    all_cases >"$dir/log" 2>&1
    echo "$TESTS_FAILED" > "$dir/failed"
  )
}
if [[ -z "${MONITOR_PREFLIGHT_HOOK:-}" ]]; then
mutation green "a comment reworded" '# Fast path: an ordinary foreground Bash call' '# Fast path:  an ordinary foreground Bash call'
mutation red "the string fast path" "  *'\"run_in_background\"'*|*'\"Monitor\"'*) ;;
  *) exit 0 ;;" "  *) ;;"
mutation red "the run_in_background check" '[[ "$BG" == "true" ]] || exit 0' ':'
mutation red "the comment-line strip" "sed -E 's/^[[:space:]]*#.*\$//'" "cat"
mutation red "the background loop requirement" '[[ "$LOOP" != "noloop" ]] || exit 0' ':'
mutation red "the background sleep requirement" "grep -qE '(^|[^A-Za-z0-9_-])sleep([[:space:]]|\$)' || exit 0" ':'
mutation red "check 1 (no-state)" 'if [[ "$LOOP" == "noecho" ]]; then' 'if false; then'
mutation red "if/case depth" 'if (w == "if" || w == "case") { depth++; return }' 'if (w == "if" || w == "case") { return }'
mutation red "the && / || conditional echo rule" 'prevsep != "&&" && prevsep != "||" && ' ''
mutation red "the redirected-echo rule" ' && s !~ />/)' ')'
mutation red "the loop-body state line" ' || (phase == 1 && nest == 0 && depth == base)' ''
mutation red "nested-loop tracking" 'if (phase == 0) { phase = 1; base = depth; nest = 0 } else nest++' 'if (phase == 0) { phase = 1; base = depth; nest = 0 }'
mutation red "the end of the first loop" 'if (nest == 0) phase = 2; else nest--' 'if (nest > 0) nest--'
mutation red "quote tracking in the splitter" 'if (c == "\047" || c == "\"") { q = c; seg = seg c; i++; continue }' ''
mutation red "check 2 (swallowed)" 'if [[ -n "$SW" ]]; then' 'if false; then'
mutation red "the kill -0 exemption" 's/kill[[:space:]]+-0[^;&|)]*//g; ' ''
mutation red "the ps -p exemption" '; s/ps[[:space:]]+-p[^;&|)]*//g' ''
mutation red "the || true / || : pattern" '|\\|\\|[[:space:]]*(true|:)([[:space:];)}]|$)' ''
mutation red "the || echo <default> pattern" '|\\|\\|[[:space:]]*echo[[:space:]]+${SW_DEFAULT}([[:space:];)}]|$)' ''
mutation red "check 3 (inline-py)" 'if [[ -n "$PY" ]]; then' 'if false; then'
mutation red "check 4 (prose)" "if printf '%s\\n' \"\$CODE\" | grep -qE '(^|[^A-Za-z0-9_-])grep([[:space:]]|\$)' \\" "if false \\"
mutation red "the field-selector exemption" "   && ! printf '%s\\n' \"\$CODE\" | grep -qE '(^|[^A-Za-z0-9_-])(jq|python3?|node|yq)" "   && : '(^|[^A-Za-z0-9_-])(jq|python3?|node|yq)"
mutation red "check 5 (self-match)" 'if [[ -n "$SM" ]]; then' 'if false; then'
mutation red "the pgrep -x exemption" "grep -qE '[[:space:]]-[A-Za-z]*x' && continue" ':'
mutation red "the pgrep bracket exemption" "  case \"\$seg\" in *'['*) continue ;; esac" ''
mutation red "the grep -v grep exemption" "if [[ -z \"\$SM\" ]] && ! printf" "if [[ -z \"\$SM\" ]] && printf"
mutation red "the ps | grep bracket exemption" "case \"\$PS\" in *'['*|'') ;; *) SM=\"\$PS\" ;; esac" "case \"\$PS\" in '') ;; *) SM=\"\$PS\" ;; esac"
mutation red "the once-per-session check" '  if [[ -n "$mark" && -e "$mark" ]]; then' '  if false; then'
mutation red "the mark write" '    { : > "$mark"; } 2>/dev/null' '    :'
mutation red "the session id check" '[[ "$SID" =~ ^[A-Za-z0-9_-]{1,128}$ && ' '[[ '
mutation red "the delivery line" 'Run the probe once in the foreground first and read' 'Read'
mutation red "the unconditional exit 0" 'additionalContext: $ctx}}'"'"'
exit 0' 'additionalContext: $ctx}}'"'"'
exit 1'
# A shared host and a 4-core hosted runner both run this: at most 4 at once.
MP_JOBS=$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 2)
[[ "$MP_JOBS" =~ ^[0-9]+$ && "$MP_JOBS" -ge 1 ]] || MP_JOBS=2
[[ "$MP_JOBS" -gt 4 ]] && MP_JOBS=4
# shellcheck source=lib/mutant-dispatch.sh
. "$REPO_ROOT/tests/lib/mutant-dispatch.sh"
mutants_run "$NMUT" "$MP_JOBS"
MP_I=0
while [[ "$MP_I" -lt "$NMUT" ]]; do
  MP_FAILED=$(cat "$MUT_ROOT/m$MP_I/failed" 2>/dev/null)
  MP_NAME="${MUT_NAMES[$MP_I]}"
  if [[ ! "$MP_FAILED" =~ ^[0-9]+$ ]]; then
    fail "mutation '$MP_NAME': the run left no failure count"
  elif [[ "${MUT_WANT[$MP_I]}" == red && "$MP_FAILED" -gt 0 ]]; then
    pass "removing $MP_NAME turns the cases red ($MP_FAILED failed)"
  elif [[ "${MUT_WANT[$MP_I]}" == green && "$MP_FAILED" -eq 0 ]]; then
    pass "no-op control stays green: $MP_NAME"
  else
    fail "mutation '$MP_NAME' (want ${MUT_WANT[$MP_I]})" "$MP_FAILED case(s) failed"
    grep -A1 -F '✗' "$MUT_ROOT/m$MP_I/log" | sed 's/^/    /'
  fi
  MP_I=$((MP_I + 1))
done
else
  echo "  SKIP: mutations run only against the repository's hook"
fi
HOOK="$REAL_HOOK"

# ─── Summary ─────────────────────────────────────────────────────────
printf "\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
if [[ "$TESTS_FAILED" -eq 0 ]]; then
  printf "  ${GREEN}ALL PASSED${NC} (%d/%d)\n" "$TESTS_PASSED" "$TESTS_RUN"
else
  printf "  ${RED}FAILED${NC} (%d/%d passed, %d failed)\n" "$TESTS_PASSED" "$TESTS_RUN" "$TESTS_FAILED"
fi
printf "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
[[ "$TESTS_FAILED" -eq 0 ]]
