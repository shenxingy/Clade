#!/usr/bin/env bash
# monitor-preflight.sh — warn before a watcher that could fail without anyone seeing
# exists-for: a background watcher whose inline python was a SyntaxError (nested quotes) sat silent for 4+ h on 2026-12-01, one of a cluster of watchers and alarms that never fired or never reached a person (added 2026-12-08 in #PR_NUMBER) · retire-when: Claude Code's Monitor tool itself runs a probe once before arming and reports a probe that fails, or an ablation over past Monitor/background-Bash calls shows the warned shapes no longer precede a silent watcher
#
# Triggered: PreToolUse (matcher: Monitor|Bash). A Bash call is read only when
#            tool_input.run_in_background is true; every other Bash call exits
#            at the first `case`, before any process is spawned.
# Purpose:   read the watcher's shell command and warn, never deny, when it has
#            a shape that lets it fail silently:
#   1. no-state   a while/until/for loop with no unconditional echo/printf
#                 before it: the first line out should be the current state,
#                 so the first output proves the probe works
#   2. swallowed  `2>/dev/null`, `&>/dev/null`, `|| true`, `|| :`, or
#                 `|| echo 0` / `''` / `'[]'` / `{}` / null / false: a probe
#                 that fails then reads as a quiet, healthy state
#   3. inline-py  `python -c` or `python - <<` / `python <<`: quoting inside a
#                 shell string breaks without a word (the incident above)
#   4. prose      grep over the output of a tool that has structured output
#                 (gh, kubectl, docker, systemctl, aws, gcloud, curl) or over a
#                 .json/.jsonl file, with no field selector anywhere in the
#                 command: a wording change, or the matched word turning up in
#                 unrelated text such as rule text in a transcript, flips it
#   5. self-match `pgrep -f PATTERN` (without -x or a [x]yz bracket) and
#                 `ps … | grep PATTERN` (without `grep -v grep` or a bracket):
#                 the shell running the watcher carries PATTERN in its own
#                 command line, so the watched process always looks alive
# Any finding appends one line: run the probe once in the foreground first,
# and for an alert prove the delivery path reaches a human.
#
# A background Bash call counts as a watcher only when it has a loop AND a
# `sleep`, so a background test run or `for f in …; do …; done` batch is
# never read. A Monitor call is always a watcher; check 1 needs a loop.
#
# Output: {"hookSpecificOutput":{"hookEventName":"PreToolUse",
#          "additionalContext":"..."}}, no permissionDecision, so the call
#          always proceeds. No finding: exit 0 with no output. Each kind is
#          explained in full once per session; a repeat names it in one line.
#
# Fire rate, measured 2026-12-08 by replaying this hook over the distinct
# commands in the author's transcripts (all profiles, everything Claude Code
# still kept): it warns on 1,066 of 1,214 Monitor calls and 2,044 of 8,422
# background Bash calls (no-state 845 + 1,957, swallowed 588 + 769, prose
# 39 + 91, self-match 44 + 92, inline-py 25 + 141). Most are the
# `until grep -q DONE file 2>/dev/null; do sleep 5; done` waiter, which says
# nothing while it waits and nothing if the path is wrong: the shape this hook
# exists for, so it is warned, not exempted. That is why it is warn-only and
# why each kind is explained once per session: over those 166 sessions the
# 4,591 finding lines carry 417 full explanations. Whether the warnings change
# the watchers written next is not measured yet.
# Fail-open: no jq, an empty command or a Monitor `ws` source exit 0 silently.
# tests/test-monitor-preflight.sh pipes fixtures through this script and
# removes each guard below in turn, requiring the suite to go red.

set -u

INPUT=$(cat)

# Fast path: an ordinary foreground Bash call carries neither key.
case "$INPUT" in
  *'"run_in_background"'*|*'"Monitor"'*) ;;
  *) exit 0 ;;
esac

# No jq: TOOL comes back empty and the case below exits 0 (the suite pins it).
TOOL=$(printf '%s' "$INPUT" | jq -r '.tool_name // ""' 2>/dev/null)
SID=$(printf '%s' "$INPUT" | jq -r '.session_id // ""' 2>/dev/null)
case "$TOOL" in
  Monitor) KIND="Monitor" ;;
  Bash)
    BG=$(printf '%s' "$INPUT" | jq -r '.tool_input.run_in_background // false' 2>/dev/null)
    [[ "$BG" == "true" ]] || exit 0
    KIND="background Bash" ;;
  *) exit 0 ;;
esac

CMD=$(printf '%s' "$INPUT" | jq -r '.tool_input.command // ""' 2>/dev/null)
[[ -n "${CMD//[[:space:]]/}" ]] || exit 0

# Whole-line comments are prose, not code: drop them before matching.
CODE=$(printf '%s\n' "$CMD" | sed -E 's/^[[:space:]]*#.*$//')

# ─── Check 1: is there a state line before the first loop? ───────────
# Splits the command into simple commands on newline ; & && | || { } ( ),
# outside quotes, and walks them in order. Prints "noloop", "echo" or
# "noecho". "echo" means an unconditional echo/printf to stdout runs before the
# first output could be anything else: before the first while/until/for, or at
# the top level of that loop's own body (it runs on the first pass). if/case
# raise a depth, so an echo inside them does not count, nor does one after &&
# or ||, one redirected with > (a file, or >&2, which is no Monitor event), one
# inside a nested loop, or one after the first loop's `done`.
loop_state() {
  printf '%s\n' "$1" | awk '
    function flush(   s, w, parts, isecho) {
      s = seg; seg = ""
      gsub(/^[ \t]+|[ \t]+$/, "", s)
      while (s != "") {
        split(s, parts, /[ \t]+/); w = parts[1]
        if (w == "do" || w == "then" || w == "else" || w == "!" || w == "time") { sub(/^[^ \t]+[ \t]*/, "", s); continue }
        break
      }
      if (s == "" || phase == 2) return
      if (w == "while" || w == "until" || w == "for") {
        if (phase == 0) { phase = 1; base = depth; nest = 0 } else nest++
        return
      }
      if (w == "done") { if (phase == 1) { if (nest == 0) phase = 2; else nest-- }; return }
      if (w == "if" || w == "case") { depth++; return }
      if (w == "fi" || w == "esac") { if (depth > 0) depth--; return }
      isecho = ((w == "echo" || w == "printf") && prevsep != "&&" && prevsep != "||" && s !~ />/)
      if (isecho && ((phase == 0 && depth == 0) || (phase == 1 && nest == 0 && depth == base))) echoed = 1
    }
    { text = text $0 "\n" }
    END {
      q = ""; n = length(text); i = 1
      while (i <= n) {
        c = substr(text, i, 1)
        if (q != "") {
          if (c == "\\" && q == "\"") { seg = seg c substr(text, i + 1, 1); i += 2; continue }
          if (c == q) q = ""
          seg = seg c; i++; continue
        }
        if (c == "\047" || c == "\"") { q = c; seg = seg c; i++; continue }
        if (c == "\\") { seg = seg c substr(text, i + 1, 1); i += 2; continue }
        two = substr(text, i, 2)
        if (two == "&&" || two == "||") { flush(); prevsep = two; i += 2; continue }
        if (c == "\n" || c == ";" || c == "|" || c == "&" || c == "{" || c == "}" || c == "(" || c == ")") { flush(); prevsep = c; i++; continue }
        seg = seg c; i++
      }
      flush()
      print (phase == 0 ? "noloop" : (echoed ? "echo" : "noecho"))
    }'
}

LOOP=$(loop_state "$CODE")

if [[ "$KIND" == "background Bash" ]]; then
  # A background job that is not polling is not a watcher.
  [[ "$LOOP" != "noloop" ]] || exit 0
  printf '%s\n' "$CODE" | grep -qE '(^|[^A-Za-z0-9_-])sleep([[:space:]]|$)' || exit 0
fi

# ─── Findings, explained once per session per kind ───────────────────
# The first finding of a kind in a session carries its full explanation; a
# repeat carries its label and detail only, so a session that arms many
# watchers is not handed the same paragraph each time. The marks are empty
# files under the per-user runtime dir (configs/hooks/lib/runtime-dir.sh),
# keyed by a session id that must match [A-Za-z0-9_-]; marks older than 7 days
# are pruned when a new one is written. No usable id or dir: always in full.
SEEN_DIR=""
if [[ "$SID" =~ ^[A-Za-z0-9_-]{1,128}$ && -f "$(dirname "$0")/lib/runtime-dir.sh" ]]; then
  # shellcheck source=lib/runtime-dir.sh
  . "$(dirname "$0")/lib/runtime-dir.sh"
  SEEN_DIR=$(clade_state_dir monitor-preflight) || SEEN_DIR=""
fi
FINDINGS=""
add() {  # add <kind> <detail for a repeat> <full explanation>
  local mark=""
  [[ -n "$SEEN_DIR" ]] && mark="$SEEN_DIR/$SID.$1"
  if [[ -n "$mark" && -e "$mark" ]]; then
    FINDINGS="${FINDINGS}- $1: $2 (explained earlier this session)"$'\n'
    return 0
  fi
  FINDINGS="${FINDINGS}- $1: $3"$'\n'
  if [[ -n "$mark" ]]; then
    find "$SEEN_DIR" -type f -mtime +7 -exec rm -f {} + 2>/dev/null
    { : > "$mark"; } 2>/dev/null
  fi
  return 0
}
first_match() {  # first_match <ERE> <text> → the first match, cut to 80 chars
  printf '%s\n' "$2" | grep -oE -- "$1" | head -n 1 | sed -E 's/^[[:space:]]+//; s/[[:space:];)}]+$//' | cut -c1-80
}

SQ="'"

# 1. state line
if [[ "$LOOP" == "noecho" ]]; then
  add no-state "no state line before the loop" "nothing prints the current state before the loop. Make the first line an unconditional echo/printf of the state the probe reads, so the first output proves the probe works; a watcher that prints nothing until it fires looks exactly like one that is broken."
fi

# 2. swallowed errors. `kill -0 PID 2>/dev/null` and `ps -p PID >/dev/null 2>&1`
#    are exempt: their only error is the answer itself (no such process).
SW_CODE=$(printf '%s\n' "$CODE" | sed -E 's/kill[[:space:]]+-0[^;&|)]*//g; s/ps[[:space:]]+-p[^;&|)]*//g')
SW_DEFAULT="(-?[0-9]+|${SQ}${SQ}|\"\"|${SQ}\\[\\]${SQ}|\"\\[\\]\"|\\[\\]|${SQ}\\{\\}${SQ}|\"\\{\\}\"|\\{\\}|null|none|false|${SQ}0${SQ}|\"0\")"
SW_RE="(2>[[:space:]]*/dev/null|&>[[:space:]]*/dev/null|\\|\\|[[:space:]]*(true|:)([[:space:];)}]|$)|\\|\\|[[:space:]]*echo[[:space:]]+${SW_DEFAULT}([[:space:];)}]|$))"
SW=$(first_match "$SW_RE" "$SW_CODE")
if [[ -n "$SW" ]]; then
  add swallowed "\`${SW}\`" "an error is thrown away (\`${SW}\`). A probe that fails then reads as an empty, zero or healthy state and the loop waits forever. Let stderr through, or turn a failure into its own visible line (\`|| echo \"probe failed rc=\$?\"\`)."
fi

# 3. inline python
PY_RE='(^|[^A-Za-z0-9_./-])python(3(\.[0-9]+)?)?([[:space:]]+-[A-Za-z]+)*[[:space:]]+(-c([[:space:]]|$)|-[[:space:]]*<<|<<)'
PY=$(first_match "$PY_RE" "$CODE")
if [[ -n "$PY" ]]; then
  add inline-py "\`${PY}\`" "the probe is inline Python (\`${PY}\`). Quoting inside a shell string breaks without a word (a nested-quote SyntaxError once kept a watcher silent for 4+ hours). Put the probe in a script file and run it once by hand."
fi

# 4. grep on prose where a structured field exists
if printf '%s\n' "$CODE" | grep -qE '(^|[^A-Za-z0-9_-])grep([[:space:]]|$)' \
   && printf '%s\n' "$CODE" | grep -qE "(^|[^A-Za-z0-9_./-])(gh|kubectl|docker|systemctl|aws|gcloud|curl)[[:space:]]|\\.jsonl?([[:space:]\"${SQ})|;]|$)" \
   && ! printf '%s\n' "$CODE" | grep -qE '(^|[^A-Za-z0-9_-])(jq|python3?|node|yq)([[:space:]]|$)|--json|--jq|jsonpath|-o[[:space:]]*json|--output[= ]json|--format|--template|is-active|is-failed|show[[:space:]]+-p|--property'; then
  add prose "grep on prose" "grep reads free text where the source has a structured field. Select the field instead (gh --json/--jq, kubectl -o jsonpath, systemctl is-active or show -p, jq over JSON/JSONL): prose changes wording, and the word you grep for can turn up in unrelated text, such as rule text quoted into a transcript."
fi

# 5. pgrep -f / ps | grep matching the watcher's own command line
SM=""
PG=$(printf '%s\n' "$CODE" | grep -oE '(^|[^A-Za-z0-9_-])pgrep[[:space:]][^;&|)]*')
while IFS= read -r seg; do
  [[ -n "$seg" ]] || continue
  printf '%s\n' "$seg" | grep -qE '[[:space:]]-[A-Za-z]*f' || continue
  printf '%s\n' "$seg" | grep -qE '[[:space:]]-[A-Za-z]*x' && continue
  case "$seg" in *'['*) continue ;; esac
  SM="$seg"; break
done <<EOF
$PG
EOF
if [[ -z "$SM" ]] && ! printf '%s\n' "$CODE" | grep -qE 'grep[[:space:]]+-v[[:space:]]+["'"$SQ"']?grep'; then
  PS=$(first_match '(^|[^A-Za-z0-9_-])ps([[:space:]][^|;&]*)?\|[[:space:]]*grep[[:space:]][^|;&)]*' "$CODE")
  case "$PS" in *'['*|'') ;; *) SM="$PS" ;; esac
fi
if [[ -n "$SM" ]]; then
  SM=$(printf '%s' "$SM" | sed -E 's/^[^A-Za-z]+//' | cut -c1-80)
  add self-match "\`${SM}\`" "\`${SM}\` matches the watcher itself, because the shell running this command carries the pattern in its own command line, so the process always looks alive. Use pgrep -fx, a [x]yz bracket pattern, or watch a PID with kill -0."
fi

[[ -n "$FINDINGS" ]] || exit 0

MSG="monitor-preflight (warn only; this ${KIND} call goes ahead): the watcher can fail without anyone seeing it.
${FINDINGS}Run the probe once in the foreground first and read what it prints; for an alert, prove the delivery path reaches a human (PushNotification or a notifier, not only a file)."

jq -n --arg ctx "$MSG" '{hookSpecificOutput: {hookEventName: "PreToolUse", additionalContext: $ctx}}'
exit 0
