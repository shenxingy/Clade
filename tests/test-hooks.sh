#!/usr/bin/env bash
# test-hooks.sh — Hook delivery-channel tests (Claude Code 2.1 adaptation).
#
#   lib/runtime-dir.sh      per-user scratch root: XDG/TMPDIR legs, squat and
#                           ownership guards, and the two hooks that derive
#                           their directory from it
#   (session-context.sh budget tests live in tests/test-session-context.sh —
#    split out when this file crossed the 1500-line rule)
#   session-end-cleanup.sh  SessionEnd shadow cleanup: attribution, missing
#                           session_id, missing dir, CP_SHADOW_DIR override
#   (post-edit-check.sh tests live in tests/test-post-edit-check.sh —
#    split out when this file crossed the 1500-line rule again)
#   skill-suggest.sh        synchronous delivery, bounded by an in-script
#                           `timeout 5` even when the content probe hangs
#   secret-scanner.sh       fires on a key-shaped string; injects a handling
#                           note and no rotation advice (the nag drew two
#                           corrections in four days)
#   post-tool-use-failure.sh  the recovery hint follows the tool's `error`, and
#                           reaches each thread once, not on every failing command
#   settings-hooks.json     the wiring that makes all three reachable, and
#                           which hooks fail closed (tests/lib/hooks-onfailure.sh)
#   (the `# exists-for: … · retire-when: …` line every hook carries is checked
#    in tests/test-hook-provenance.sh — split out when this file would have
#    crossed the 1500-line rule a third time)
#   (worker-checkpoint.sh tests live in tests/test-worker-checkpoint.sh —
#    split out when its ignore-rule cases would have crossed the 1500-line rule)
#
# Every path is redirected to throwaway dirs under /tmp, the runtime root
# included; the real ~/.claude and the real runtime root (its shadows and the
# sync-push lock) are never touched. No API calls.
#
# Usage:
#   bash tests/test-hooks.sh        # Run all tests
#   bash tests/test-hooks.sh -v     # Verbose mode

set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CLEANUP_HOOK="$REPO_ROOT/configs/hooks/session-end-cleanup.sh"
SKILL_SUGGEST="$REPO_ROOT/configs/hooks/skill-suggest.sh"
SESSION_CONTEXT="$REPO_ROOT/configs/hooks/session-context.sh"
EDIT_SHADOW="$REPO_ROOT/configs/hooks/edit-shadow-detector.sh"
RUNTIME_LIB="$REPO_ROOT/configs/hooks/lib/runtime-dir.sh"
SETTINGS="$REPO_ROOT/configs/settings-hooks.json"
STOP_CHECK="$REPO_ROOT/configs/hooks/stop-check.sh"
PROMPT_TRACKER="$REPO_ROOT/configs/hooks/prompt-tracker.sh"

# ─── Test framework (mirrors tests/test-correction-pairing.sh) ───────
TESTS_RUN=0; TESTS_PASSED=0; TESTS_FAILED=0
VERBOSE="${1:-}"
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[0;33m'; NC='\033[0m'

pass() { TESTS_RUN=$((TESTS_RUN + 1)); TESTS_PASSED=$((TESTS_PASSED + 1)); echo -e "  ${GREEN}✓${NC} $1"; }
fail() {
  TESTS_RUN=$((TESTS_RUN + 1)); TESTS_FAILED=$((TESTS_FAILED + 1))
  echo -e "  ${RED}✗${NC} $1"
  [[ -n "${2:-}" ]] && echo -e "    ${RED}→ $2${NC}"
  return 0
}
section() { echo ""; echo -e "${YELLOW}━━━ $1 ━━━${NC}"; }

assert_eq() {
  local got="$1" want="$2" msg="$3"
  if [[ "$got" == "$want" ]]; then pass "$msg"
  else fail "$msg" "got '$got', want '$want'"; fi
}
assert_contains() {
  local haystack="$1" needle="$2" msg="$3"
  if grep -qF "$needle" <<< "$haystack"; then pass "$msg"
  else
    fail "$msg" "output does not contain '$needle'"
    [[ "$VERBOSE" == "-v" ]] && echo "    output: $(head -8 <<< "$haystack")"
  fi
}
assert_not_contains() {
  local haystack="$1" needle="$2" msg="$3"
  if grep -qF "$needle" <<< "$haystack"; then
    fail "$msg" "output unexpectedly contains '$needle'"
    [[ "$VERBOSE" == "-v" ]] && echo "    output: $(head -8 <<< "$haystack")"
  else pass "$msg"; fi
}

if ! command -v jq >/dev/null 2>&1; then
  echo "jq not found — skipping (CI installs jq)"; exit 0
fi

# ─── Sandbox ─────────────────────────────────────────────────────────
TMP_ROOT="$(mktemp -d /tmp/clade-hooks-test-XXXXXX)"
case "$TMP_ROOT" in
  /tmp/clade-hooks-test-*) : ;;
  *) echo "FATAL: sandbox '$TMP_ROOT' is not under /tmp — aborting"; exit 1 ;;
esac
trap 'rm -rf "$TMP_ROOT"' EXIT
# The sandbox HOME isolates ~/.claude, but a type checker installed with `pip --user` lives under the
# real HOME's ~/.local: without its user base, mypy crashed on import (ModuleNotFoundError), and the
# post-edit positive control below passed on the crash's non-zero exit (2026-11-04).
export PYTHONUSERBASE="${PYTHONUSERBASE:-$HOME/.local}"
export HOME="$TMP_ROOT/home"
mkdir -p "$HOME/.claude"
# The runtime root too: runtime-dir.sh reads XDG_RUNTIME_DIR, not HOME, so every
# hook below shared the user's real one. sync-push's flock lives there, and a live
# session's background sync-push, or a second run of this suite, made the
# sync-push cases here exit 0 without pushing (8 failures, 2026-11-08).
export CLADE_RUNTIME_DIR="$TMP_ROOT/runtime"

SID_A="aaaaaaaa-1111-2222-3333-444444444444"
SID_B="bbbbbbbb-5555-6666-7777-888888888888"

# ─── 1. session-end-cleanup.sh ───────────────────────────────────────

section "session-end-cleanup.sh — SessionEnd shadow cleanup"

# --- happy path: deletes the ending session's shadow, spares a live one ---
SHADOWS="$TMP_ROOT/shadows"
mkdir -p "$SHADOWS"
printf '{"timestamp":"t","file":"a.py"}\n' > "$SHADOWS/session-$SID_A.jsonl"
printf '{"timestamp":"t","file":"b.py"}\n' > "$SHADOWS/session-$SID_B.jsonl"

out=$(printf '{"session_id":"%s","hook_event_name":"SessionEnd","reason":"clear"}' "$SID_A" \
  | CP_SHADOW_DIR="$SHADOWS" bash "$CLEANUP_HOOK" 2>&1)
rc=$?

assert_eq "$rc" "0" "exits 0 on happy path"
[[ -f "$SHADOWS/session-$SID_A.jsonl" ]] \
  && fail "removes the ending session's shadow" "file still present" \
  || pass "removes the ending session's shadow"
[[ -f "$SHADOWS/session-$SID_B.jsonl" ]] \
  && pass "leaves a parallel live session's shadow intact" \
  || fail "leaves a parallel live session's shadow intact" "collateral deletion"
assert_eq "$out" "" "produces no output on the happy path"

# --- every SessionEnd reason is handled (no matcher in the wiring) ---
for reason in logout prompt_input_exit other; do
  printf '{"timestamp":"t","file":"a.py"}\n' > "$SHADOWS/session-$SID_A.jsonl"
  printf '{"session_id":"%s","hook_event_name":"SessionEnd","reason":"%s"}' "$SID_A" "$reason" \
    | CP_SHADOW_DIR="$SHADOWS" bash "$CLEANUP_HOOK" >/dev/null 2>&1
  [[ -f "$SHADOWS/session-$SID_A.jsonl" ]] \
    && fail "cleans up on reason=$reason" "shadow survived" \
    || pass "cleans up on reason=$reason"
done

# --- missing session_id: must NOT guess (the $PPID fallback would hit
#     another session's file), must not delete anything, must exit 0 ---
printf '{"timestamp":"t","file":"a.py"}\n' > "$SHADOWS/session-$SID_A.jsonl"
printf '{"timestamp":"t","file":"b.py"}\n' > "$SHADOWS/session-$SID_B.jsonl"
printf '{"timestamp":"t","file":"c.py"}\n' > "$SHADOWS/session-pid-$$.jsonl"
before=$(ls "$SHADOWS" | sort | tr '\n' ' ')

out=$(printf '{"hook_event_name":"SessionEnd","reason":"other"}' \
  | CP_SHADOW_DIR="$SHADOWS" bash "$CLEANUP_HOOK" 2>&1)
rc=$?
after=$(ls "$SHADOWS" | sort | tr '\n' ' ')

assert_eq "$rc" "0" "exits 0 when session_id is absent"
assert_eq "$after" "$before" "deletes nothing when session_id is absent"
assert_eq "$out" "" "silent when session_id is absent"

# empty-string session_id is the same case as absent
out=$(printf '{"session_id":"","hook_event_name":"SessionEnd"}' \
  | CP_SHADOW_DIR="$SHADOWS" bash "$CLEANUP_HOOK" 2>&1)
rc=$?
after=$(ls "$SHADOWS" | sort | tr '\n' ' ')
assert_eq "$rc" "0" "exits 0 on empty session_id"
assert_eq "$after" "$before" "deletes nothing on empty session_id"

# malformed / empty stdin must not explode
for bad in '' 'not json at all' '{'; do
  printf '%s' "$bad" | CP_SHADOW_DIR="$SHADOWS" bash "$CLEANUP_HOOK" >/dev/null 2>&1
  assert_eq "$?" "0" "exits 0 on malformed stdin ($(printf '%.12s' "${bad:-<empty>}"))"
done

# --- missing shadow directory: degrade safely, do not create it ---
MISSING_DIR="$TMP_ROOT/no-such-shadow-dir"
out=$(printf '{"session_id":"%s","hook_event_name":"SessionEnd"}' "$SID_A" \
  | CP_SHADOW_DIR="$MISSING_DIR" bash "$CLEANUP_HOOK" 2>&1)
rc=$?
assert_eq "$rc" "0" "exits 0 when the shadow dir does not exist"
assert_eq "$out" "" "silent when the shadow dir does not exist"
[[ -e "$MISSING_DIR" ]] \
  && fail "does not create the shadow dir" "cleanup created $MISSING_DIR" \
  || pass "does not create the shadow dir"

# --- shadow dir exists but this session never wrote a shadow ---
out=$(printf '{"session_id":"%s","hook_event_name":"SessionEnd"}' "cccccccc-0000-0000-0000-000000000000" \
  | CP_SHADOW_DIR="$SHADOWS" bash "$CLEANUP_HOOK" 2>&1)
assert_eq "$?" "0" "exits 0 when this session has no shadow file"
assert_eq "$out" "" "silent when this session has no shadow file"

# --- CP_SHADOW_DIR override is honoured (not the /tmp default) ---
ALT="$TMP_ROOT/alt-shadows"
mkdir -p "$ALT"
printf '{"timestamp":"t","file":"a.py"}\n' > "$ALT/session-$SID_A.jsonl"
printf '{"session_id":"%s","hook_event_name":"SessionEnd"}' "$SID_A" \
  | CP_SHADOW_DIR="$ALT" bash "$CLEANUP_HOOK" >/dev/null 2>&1
[[ -f "$ALT/session-$SID_A.jsonl" ]] \
  && fail "honours the CP_SHADOW_DIR override" "file in the override dir survived" \
  || pass "honours the CP_SHADOW_DIR override"

# --- path traversal in session_id cannot escape the shadow dir ---
CANARY="$TMP_ROOT/canary.jsonl"
printf 'do not delete me\n' > "$CANARY"
printf '{"session_id":"../canary","hook_event_name":"SessionEnd"}' \
  | CP_SHADOW_DIR="$SHADOWS" bash "$CLEANUP_HOOK" >/dev/null 2>&1
[[ -f "$CANARY" ]] \
  && pass "a traversal session_id cannot delete outside the shadow dir" \
  || fail "a traversal session_id cannot delete outside the shadow dir" "canary was deleted"

# --- round trip against the real writer: what edit-shadow-detector
#     creates is exactly what cleanup removes (no key-derivation drift) ---
RT="$TMP_ROOT/roundtrip"
mkdir -p "$RT"
printf '{"session_id":"%s","tool_input":{"file_path":"/x/y.py"}}' "$SID_A" \
  | CP_SHADOW_DIR="$RT" bash "$REPO_ROOT/configs/hooks/edit-shadow-detector.sh" >/dev/null 2>&1
written=$(ls "$RT" 2>/dev/null | wc -l | tr -d ' ')
printf '{"session_id":"%s","hook_event_name":"SessionEnd"}' "$SID_A" \
  | CP_SHADOW_DIR="$RT" bash "$CLEANUP_HOOK" >/dev/null 2>&1
remaining=$(ls "$RT" 2>/dev/null | wc -l | tr -d ' ')
if [[ "$written" == "1" && "$remaining" == "0" ]]; then
  pass "cleans up the exact file edit-shadow-detector writes"
else
  fail "cleans up the exact file edit-shadow-detector writes" \
    "wrote $written file(s), $remaining left after cleanup"
fi

# ─── 3. skill-suggest.sh ─────────────────────────────────────────────

section "skill-suggest.sh — synchronous delivery, bounded latency"

THROTTLE="$TMP_ROOT/throttle"
fresh_throttle() { rm -rf "$THROTTLE"; mkdir -p "$THROTTLE"; }

# --- still delivers additionalContext (the whole point of going sync) ---
fresh_throttle
out=$(printf '{"tool_input":{"file_path":"src/blog/posts/hello.md"}}' \
  | SKILL_SUGGEST_THROTTLE_DIR="$THROTTLE" bash "$SKILL_SUGGEST" 2>/dev/null)
assert_eq "$?" "0" "exits 0 on a matching path"
ctx=$(jq -r '.hookSpecificOutput.additionalContext // empty' <<< "$out" 2>/dev/null)
if [[ -n "$ctx" ]]; then
  pass "emits hookSpecificOutput.additionalContext (deliverable only when sync)"
else
  fail "emits hookSpecificOutput.additionalContext" "output: $(head -3 <<< "$out")"
fi
assert_contains "$out" "blog-seo-check" "suggestion content survives the timeout re-exec"
# The check above passed for the hook's whole life while Claude Code rejected
# every output it produced: it reads the field Claude Code never got to.
evt=$(jq -r '.hookSpecificOutput.hookEventName // empty' <<< "$out" 2>/dev/null)
assert_eq "$evt" "PostToolUse" "names hookEventName (Claude Code drops the output without it)"

# --- no match → no output ---
fresh_throttle
out=$(printf '{"tool_input":{"file_path":"/tmp/plain.zzz"}}' \
  | SKILL_SUGGEST_THROTTLE_DIR="$THROTTLE" bash "$SKILL_SUGGEST" 2>/dev/null)
assert_eq "$out" "" "silent on a non-matching path"

# --- BOUNDED: a hanging content probe must not hold the Edit/Write open.
#     A fifo with no writer blocks `grep application/ld+json "$FILE_PATH"`
#     forever — this is the unbounded step the in-script guard exists for. ---
if command -v timeout >/dev/null 2>&1 && command -v mkfifo >/dev/null 2>&1; then
  fresh_throttle
  FIFO="$TMP_ROOT/hangfile.html"   # must not match schema/sitemap/etc. by name
  mkfifo "$FIFO"
  start=$(date +%s)
  printf '{"tool_input":{"file_path":"%s"}}' "$FIFO" \
    | SKILL_SUGGEST_THROTTLE_DIR="$THROTTLE" bash "$SKILL_SUGGEST" >/dev/null 2>&1
  rc=$?
  elapsed=$(( $(date +%s) - start ))
  rm -f "$FIFO"

  if [[ $elapsed -le 8 ]]; then
    pass "a hanging content probe is killed by the in-script bound (${elapsed}s)"
  else
    fail "a hanging content probe is killed by the in-script bound" \
      "took ${elapsed}s — the timeout 5 guard did not bound the body"
  fi
  assert_eq "$rc" "0" "a timeout kill surfaces as exit 0, never as a hook failure"
else
  echo "  (timeout/mkfifo unavailable — skipping bounded-latency case)"
fi

# --- the guard is real, and cannot recurse ---
grep -qE 'timeout 5 bash "\$0"' "$SKILL_SUGGEST" \
  && pass "script re-execs its body under 'timeout 5'" \
  || fail "script re-execs its body under 'timeout 5'"
grep -q 'SKILL_SUGGEST_INNER' "$SKILL_SUGGEST" \
  && pass "re-exec is guarded against infinite recursion" \
  || fail "re-exec is guarded against infinite recursion"

# The inner invocation must run the body directly, not fork again.
fresh_throttle
out=$(printf '{"tool_input":{"file_path":"src/blog/posts/hello.md"}}' \
  | SKILL_SUGGEST_INNER=1 SKILL_SUGGEST_THROTTLE_DIR="$THROTTLE" bash "$SKILL_SUGGEST" 2>/dev/null)
assert_contains "$out" "additionalContext" "inner (already-bounded) invocation runs the body"

# ─── 3b. every hookSpecificOutput names its event ────────────────────
# Claude Code validates hook output and drops an object that fails, recording
# a hook_non_blocking_error in the transcript: "hookSpecificOutput is missing
# required field hookEventName". skill-suggest.sh shipped that shape and the
# /generate-hook template taught it, so the class is checked statically over
# every hook rather than per hook. Each line that OPENS a quoted
# "hookSpecificOutput" key must name hookEventName on it or the next two lines
# (inline jq templates and multi-line heredoc objects both fit). The count
# guard keeps the check from passing vacuously if the scan finds nothing.

section "hooks — every hookSpecificOutput names its hookEventName"

hso_checked=0
hso_missing=""
for h in "$REPO_ROOT"/configs/hooks/*.sh; do
  while IFS=: read -r ln _; do
    hso_checked=$((hso_checked + 1))
    window=$(sed -n "${ln},$((ln + 2))p" "$h")
    [[ "$window" == *hookEventName* ]] || hso_missing="$hso_missing $(basename "$h"):$ln"
  done < <(grep -n '"hookSpecificOutput"' "$h" | grep -v '^[0-9]*:[[:space:]]*#')
done
if [[ $hso_checked -ge 10 ]]; then
  pass "scan found $hso_checked hookSpecificOutput literals (the check can fire)"
else
  fail "scan found hookSpecificOutput literals" "only $hso_checked — the check is vacuous"
fi
if [[ -z "$hso_missing" ]]; then
  pass "every hookSpecificOutput literal in configs/hooks names hookEventName"
else
  fail "every hookSpecificOutput literal in configs/hooks names hookEventName" \
    "missing at:$hso_missing"
fi

# ─── 3c. no PreToolUse hook answers with a top-level decision ────────
# For PreToolUse the top-level {"decision":…} is the legacy field: "block" is
# still honoured, "allow" is rejected outright — 41 times for pre-tool-guardian
# (2026-09-22 → 10-19), each running the command it meant to rewrite. The hooks
# wired to PreToolUse in settings-hooks.json must speak hookSpecificOutput only.
# (Stop hooks legitimately use a top-level decision; they are not scanned.)
section "PreToolUse hooks never answer with a top-level decision"
ptu_checked=0
ptu_bad=""
while IFS= read -r ptu_cmd; do
  ptu_file="$REPO_ROOT/configs/hooks/$(basename "${ptu_cmd%% *}")"
  [[ -f "$ptu_file" ]] || continue
  ptu_checked=$((ptu_checked + 1))
  if grep -nE '"decision"[[:space:]]*:|[{,][[:space:]]*decision[[:space:]]*:' "$ptu_file" \
       | grep -v '^[0-9]*:[[:space:]]*#' >/dev/null; then
    ptu_bad="$ptu_bad $(basename "$ptu_file")"
  fi
done < <(jq -r '.hooks.PreToolUse[]?.hooks[]?.command' "$REPO_ROOT/configs/settings-hooks.json")
if [[ $ptu_checked -ge 2 ]]; then
  pass "scanned $ptu_checked PreToolUse hook scripts (the check can fire)"
else
  fail "scanned PreToolUse hook scripts" "only $ptu_checked — the check is vacuous"
fi
if [[ -z "$ptu_bad" ]]; then
  pass "no PreToolUse hook emits a top-level decision"
else
  fail "no PreToolUse hook emits a top-level decision" "found in:$ptu_bad"
fi

# ─── 4. settings-hooks.json wiring ───────────────────────────────────
# A hook script that is not wired is dead code; assert the delivery channel.

section "settings-hooks.json — delivery wiring"

jq -e . "$SETTINGS" >/dev/null 2>&1 \
  && pass "settings-hooks.json is valid JSON" \
  || fail "settings-hooks.json is valid JSON"

jq -e '[.hooks.SessionEnd[].hooks[].id] | index("session-end-cleanup")' "$SETTINGS" >/dev/null 2>&1 \
  && pass "session-end-cleanup registered on SessionEnd" \
  || fail "session-end-cleanup registered on SessionEnd"

jq -e '.hooks.SessionEnd[] | select([.hooks[].id] | index("session-end-cleanup")) | has("matcher") | not' \
  "$SETTINGS" >/dev/null 2>&1 \
  && pass "SessionEnd cleanup has no matcher (fires on every end reason)" \
  || fail "SessionEnd cleanup has no matcher (fires on every end reason)"

jq -e '.hooks.SessionEnd[].hooks[] | select(.id=="session-end-cleanup")
       | .command | test("session-end-cleanup\\.sh")' "$SETTINGS" >/dev/null 2>&1 \
  && pass "SessionEnd cleanup points at session-end-cleanup.sh" \
  || fail "SessionEnd cleanup points at session-end-cleanup.sh"

jq -e '.hooks.PostToolUse[].hooks[] | select(.id=="post-edit-check") | .asyncRewake == true' \
  "$SETTINGS" >/dev/null 2>&1 \
  && pass "post-edit-check has asyncRewake: true" \
  || fail "post-edit-check has asyncRewake: true"

# asyncRewake implies async (Claude Code command-hook field reference), so a
# separate async: true is dead config. The command-hook schema is also closed:
# type/command/args/async/asyncRewake/shell/onFailure/if/timeout/statusMessage/once. Fields
# invented around the wake — rewakeMessage, rewakeSummary — read as real settings
# while doing nothing, and `claude plugin validate --strict` flags them as
# unrecognized. Wake text belongs in the hook's own stderr.
jq -e '.hooks.PostToolUse[].hooks[] | select(.id=="post-edit-check") | has("async") | not' \
  "$SETTINGS" >/dev/null 2>&1 \
  && pass "post-edit-check drops redundant async (asyncRewake implies it)" \
  || fail "post-edit-check drops redundant async (asyncRewake implies it)"

jq -e '.hooks.PostToolUse[].hooks[] | select(.id=="post-edit-check")
       | has("rewakeMessage") or has("rewakeSummary") | not' \
  "$SETTINGS" >/dev/null 2>&1 \
  && pass "post-edit-check carries no invented rewake* fields" \
  || fail "post-edit-check carries no invented rewake* fields"

jq -e '.hooks.PostToolUse[].hooks[] | select(.id=="skill-suggest") | has("async") | not' \
  "$SETTINGS" >/dev/null 2>&1 \
  && pass "skill-suggest is synchronous (no async flag)" \
  || fail "skill-suggest is synchronous (no async flag)"

jq -e '.hooks.PostToolUse[].hooks[] | select(.id=="skill-suggest") | has("asyncRewake") | not' \
  "$SETTINGS" >/dev/null 2>&1 \
  && pass "skill-suggest does not wake Claude for advisory hints" \
  || fail "skill-suggest does not wake Claude for advisory hints"

# Existing behaviour that must not regress (goal-file success criteria).
jq -e '.hooks.UserPromptSubmit[].hooks[] | select(.id=="secret-scanner") | has("async") | not' \
  "$SETTINGS" >/dev/null 2>&1 \
  && pass "secret-scanner stays synchronous" \
  || fail "secret-scanner stays synchronous"

# ─── onFailure: which hooks fail closed ──────────────────────────────
# pre-tool-guardian fails closed, secret-scanner stays fail-open, and every
# onFailure sits where Claude Code honours it. Kept in a sourced file because
# this one sits at the edge of the 1500-line cap.
# shellcheck source=lib/hooks-onfailure.sh
. "$REPO_ROOT/tests/lib/hooks-onfailure.sh"

# ─── secret-scanner: a note on handling, never a nag ─────────────────
# The hook fires on EVERY prompt carrying a key-shaped string, so whatever it
# injects is re-issued to the model each time. It used to say "rotate the
# secret and avoid pasting credentials", which the model relayed on every such
# prompt; on the author's machine that drew two explicit corrections in four
# days (2026-09-14, 2026-09-17: "不要轮换。你以后不要一直问我这个东西"). No rule
# could fix it, because the advice arrived fresh with each prompt. The note now
# says how to handle the value and leaves rotation to the user. Both halves are
# pinned: the hook still FIRES (or the redaction contract would be untested),
# and it no longer advises. Needs redact.py + python3; skipped cleanly without.
section "secret-scanner — handling note, not rotation advice"
SECRET_SCANNER="$REPO_ROOT/configs/hooks/secret-scanner.sh"
if command -v python3 >/dev/null 2>&1; then
  mkdir -p "$HOME/.claude/scripts"
  cp "$REPO_ROOT/configs/scripts/redact.py" "$HOME/.claude/scripts/redact.py"
  chmod +x "$HOME/.claude/scripts/redact.py"
  # Split so this file carries no contiguous scannable literal (checks.sh
  # scans every staged diff) — same convention as tests/test-checks.sh.
  SS_TOKEN="ghp_""abcdefghijklmnopqrstuvwxyz0123456789"
  SS_OUT=$(jq -n --arg p "here is the token, use it: $SS_TOKEN" '{prompt:$p}' \
             | bash "$SECRET_SCANNER" 2>/dev/null)
  SS_CTX=$(jq -r '.hookSpecificOutput.additionalContext // ""' <<< "$SS_OUT" 2>/dev/null)
  assert_contains "$SS_CTX" "credential" "scanner still fires on a key-shaped string"
  assert_contains "$SS_CTX" "never echo it" "note says how to handle the value"
  assert_not_contains "$SS_CTX" "rotate the secret" "note carries no rotation directive"
  assert_not_contains "$SS_CTX" "avoid pasting" "note carries no paste-hygiene lecture"
  # Negative control: a secret-free prompt injects nothing at all.
  SS_QUIET=$(jq -n '{prompt:"please add a docstring to the parser"}' | bash "$SECRET_SCANNER" 2>/dev/null)
  assert_eq "$SS_QUIET" "" "secret-free prompt injects nothing"
else
  echo "  python3 not found — secret-scanner behaviour cases skipped (CI has it)"
fi

jq -e '.hooks.PostToolUse[].hooks[] | select(.id=="edit-shadow-detector") | .async == true' \
  "$SETTINGS" >/dev/null 2>&1 \
  && pass "edit-shadow-detector stays async (silent signal, data only)" \
  || fail "edit-shadow-detector stays async (silent signal, data only)"

jq -e '.hooks.SessionStart[] | select(.matcher=="startup|clear|fork")' "$SETTINGS" >/dev/null 2>&1 \
  && pass "SessionStart baseline still covers startup|clear|fork" \
  || fail "SessionStart baseline still covers startup|clear|fork"

# ─── type:prompt hooks must carry statusMessage ──────────────────────
# Without it Claude Code renders the entire prompt in the UI.
jq -e '[.hooks[][] | .hooks[] | .id] |
  (index("precompact-state-save") == null and index("doc-align-check") == null
   and index("precompact-script") != null and index("post-compact-reinject") != null)' \
  "$SETTINGS" >/dev/null 2>&1 \
  && pass "only the working compaction pair remains wired" \
  || fail "only the working compaction pair remains wired"
_missing=$(jq -r '
  .hooks | to_entries[] as $ev
  | $ev.value[]?.hooks[]?
  | select(.type=="prompt")
  | select((.statusMessage // "") == "")
  | "\($ev.key)/\(.id // "<no id>")"' "$SETTINGS" 2>/dev/null)
if [[ -z "$_missing" ]]; then
  pass "every type:prompt hook carries a statusMessage"
else
  fail "every type:prompt hook carries a statusMessage" "missing on: $(tr '\n' ' ' <<< "$_missing")"
fi

# ─── stop-completeness-check: waiting on the user is a correct stop ──
# Claude Code (2.1.288) hands a Stop prompt hook to its evaluator as a
# CONDITION — "Judge whether the user-provided condition is met", ok:true when
# met — with the conversation transcript above it. The old prompt opened with
# "Return ok:true if all user tasks are complete", so a turn that ended on a
# question to the user, whose larger goal was not done yet, judged NOT met and
# the assistant was sent back to answer for them. Its "awaiting user input →
# ok:true" clause lost to that framing: all 15 field blocks sampled on one
# machine were the assistant waiting on the user or on a background agent, and
# three of them made it pick a phone colour, a watch material and a band on
# the user's behalf. The prompt also lacked $ARGUMENTS, so the evaluator never
# saw stop_hook_active or background_tasks and blocked one stop twice running.
# Measured with tests/evals/stop_completeness_eval.py on the default evaluator
# (Haiku 4.5): the old prompt sent back 7 of 45 of those waiting stops and all
# 3 guard cases; this one 0 of 90 and 0 of 6 over two runs, while still sending
# back 36 of 36 stops that left their own work undone.
_stop_prompt=$(jq -r '.hooks.Stop[].hooks[] | select(.id=="stop-completeness-check") | .prompt' "$SETTINGS" 2>/dev/null)
assert_contains "$_stop_prompt" '$ARGUMENTS' "stop-completeness-check hands the hook input to its evaluator"
assert_contains "$_stop_prompt" 'stop_hook_active' "stop-completeness-check never sends one stop back twice"
assert_contains "$_stop_prompt" 'background_tasks' "stop-completeness-check lets a stop wait on background work"
assert_contains "$_stop_prompt" 'Waiting for the user is a correct place to stop' \
  "stop-completeness-check treats waiting on the user as a correct stop"
if grep -qF 'all user tasks are complete' <<< "$_stop_prompt"; then
  fail "stop-completeness-check does not ask whether the user's whole goal is done" \
    "the 'all user tasks are complete' framing is back"
else
  pass "stop-completeness-check does not ask whether the user's whole goal is done"
fi
# The one exception to "waiting on the user is a correct stop": the user
# already handed over a whole batch (按推荐的来, 全部处理, "do all of them") and
# the turn ends asking whether to continue, which item is next, approval for a
# reversible step of it (a dev deploy, merging its own green PR), or names a
# teammate as approver. The same lesson recurred across eight repositories'
# memories after the prose rules ("Land it", "climb the ladder") existed, and
# this hook, the one enforcement point, waved every such stop through. Only the
# exception is narrowed: irreversible, production or public steps, credentials,
# spending and messages to people stay correct stops, as does the same question
# without a prior bulk authorization (labelled cases in the eval above).
# Measured with that eval on Haiku 4.5, 3 reps (2026-12-08): the previous
# prompt let 15 of 15 judgements on bulk-authorized continue/approve stops
# through; this one 0 of 15, while letting through all 18 on the carve-out and
# no-authorization stops and keeping the original 51 correct (84 of 84). A
# review rerun, 2 reps with five more cases on the batch's edges (33 cases now),
# got 64 of 66: both misses let a bulk-authorized stop through, the lenient side.
assert_contains "$_stop_prompt" 'the user already authorized the work in bulk' \
  "stop-completeness-check sends back a stop that asks to continue a batch the user already authorized"
assert_contains "$_stop_prompt" '按推荐的来' \
  "stop-completeness-check recognizes a Chinese bulk authorization"
assert_contains "$_stop_prompt" 'go with your recommendation' \
  "stop-completeness-check recognizes an English bulk authorization"
assert_contains "$_stop_prompt" 'names a teammate as the approver' \
  "stop-completeness-check sends back a stop that hands an authorized batch to a teammate to approve"
assert_contains "$_stop_prompt" 'A bulk authorization never covers an irreversible step, a production or public release, deleting data, credentials or secrets, spending money, or sending a message to a person' \
  "stop-completeness-check keeps irreversible, production, credential and messaging questions as correct stops"
assert_contains "$_stop_prompt" 'If unsure, it is MET.' \
  "stop-completeness-check still defaults to letting the stop through"


# ─── 5. lib/runtime-dir.sh — per-user scratch root ───────────────────
# Every lock, pid file and shadow dir used to be a fixed /tmp path. On aries
# (40+ accounts, dotfiles over NFS) /tmp/claude-edit-shadows was owned by one
# account and every other account's append was a silent EACCES, so correction
# pairing was off for everyone else. These pin the replacement's contract.

section "lib/runtime-dir.sh — per-user scratch root"

# Run clade_runtime_dir with the three inputs cleared, then whatever KEY=VAL
# pairs the caller passes. `env` applies -u before assignments, so a caller can
# still set one of the cleared names.
rt() {
  env -u CLADE_RUNTIME_DIR -u XDG_RUNTIME_DIR -u TMPDIR "$@" \
    bash -c '. "$0"; clade_runtime_dir' "$RUNTIME_LIB"
}

# --- explicit override wins, and the directory is created 0700 ---
RT_OVR="$TMP_ROOT/rt-override"
out=$(rt CLADE_RUNTIME_DIR="$RT_OVR")
assert_eq "$out" "$RT_OVR" "CLADE_RUNTIME_DIR is honoured verbatim"
assert_eq "$(stat -c %a "$RT_OVR" 2>/dev/null || stat -f %Lp "$RT_OVR" 2>/dev/null)" "700" \
  "the runtime root is created mode 0700"

# --- XDG leg lands in a clade/ subdir, never the bare XDG dir ---
RT_XDG="$TMP_ROOT/rt-xdg"
mkdir -p "$RT_XDG"
out=$(rt XDG_RUNTIME_DIR="$RT_XDG")
assert_eq "$out" "$RT_XDG/clade" "XDG_RUNTIME_DIR gets a clade/ subdirectory, not the bare dir"

# --- TMPDIR leg is keyed by euid (cron has no XDG_RUNTIME_DIR) ---
RT_TMP="$TMP_ROOT/rt-tmp"
mkdir -p "$RT_TMP"
out=$(rt TMPDIR="$RT_TMP")
assert_eq "$out" "$RT_TMP/clade-$(id -u)" "with no XDG_RUNTIME_DIR the root is \$TMPDIR/clade-\$EUID"

# --- SQUAT GUARD: a symlink planted at the target must be refused ---
# This is the assertion that makes the finding real: /tmp is world-writable and
# sticky, so another account can create /tmp/clade-<our-uid> before we do.
RT_LINK="$TMP_ROOT/rt-symlink"
mkdir -p "$TMP_ROOT/rt-elsewhere"
ln -s "$TMP_ROOT/rt-elsewhere" "$RT_LINK"
out=$(rt CLADE_RUNTIME_DIR="$RT_LINK" 2>/dev/null); rc=$?
assert_eq "$rc" "1" "a symlinked runtime root is refused"
assert_eq "$out" "" "a refused root prints nothing (callers must not derive a path)"

# --- a world-writable pre-existing dir is tightened, not accepted as-is ---
RT_OPEN="$TMP_ROOT/rt-open"
mkdir -p "$RT_OPEN"; chmod 0777 "$RT_OPEN"
out=$(rt CLADE_RUNTIME_DIR="$RT_OPEN" 2>/dev/null); rc=$?
mode=$(stat -c %a "$RT_OPEN" 2>/dev/null || stat -f %Lp "$RT_OPEN" 2>/dev/null)
if [[ "$rc" -ne 0 || "$mode" == "700" ]]; then
  pass "a mode-0777 root is chmodded to 0700 or refused (got rc=$rc mode=$mode)"
else
  fail "a mode-0777 root is chmodded to 0700 or refused" "rc=$rc mode=$mode"
fi

# --- OWNERSHIP GUARD: CI cannot create a dir owned by another user, so stub
#     stat on PATH and prove the check actually consults it ---
SHIM="$TMP_ROOT/shim"
mkdir -p "$SHIM"
REAL_STAT="$(command -v stat)"
{
  printf '#!/usr/bin/env bash\n'
  printf 'if [[ "${1:-}" == "-c" && "${2:-}" == "%%u" ]] || [[ "${1:-}" == "-f" && "${2:-}" == "%%u" ]]; then\n'
  printf '  echo 999999; exit 0\n'
  printf 'fi\n'
  printf 'exec %s "$@"\n' "$REAL_STAT"
} > "$SHIM/stat"
chmod +x "$SHIM/stat"
RT_OWN="$TMP_ROOT/rt-owner"
out=$(env PATH="$SHIM:$PATH" CLADE_RUNTIME_DIR="$RT_OWN" \
  bash -c '. "$0"; clade_runtime_dir' "$RUNTIME_LIB" 2>/dev/null); rc=$?
assert_eq "$rc" "1" "a root reported as owned by another uid is refused"
assert_eq "$out" "" "a foreign-owned root prints nothing"

# --- clade_state_dir nests under the root ---
out=$(env CLADE_RUNTIME_DIR="$RT_OVR" bash -c '. "$0"; clade_state_dir claude-edit-shadows' "$RUNTIME_LIB")
assert_eq "$out" "$RT_OVR/claude-edit-shadows" "clade_state_dir nests under the runtime root"
[[ -d "$RT_OVR/claude-edit-shadows" ]] \
  && pass "clade_state_dir creates the subdirectory" \
  || fail "clade_state_dir creates the subdirectory"

# --- END TO END: the writer derives its dir from the root, and the SessionEnd
#     cleanup removes exactly that file. No CP_SHADOW_DIR is set here. ---
RT_E2E="$TMP_ROOT/rt-e2e"
printf '{"session_id":"%s","tool_input":{"file_path":"/x/y.py"}}' "$SID_A" \
  | env -u CP_SHADOW_DIR CLADE_RUNTIME_DIR="$RT_E2E" bash "$EDIT_SHADOW" >/dev/null 2>&1
E2E_FILE="$RT_E2E/claude-edit-shadows/session-$SID_A.jsonl"
[[ -f "$E2E_FILE" ]] \
  && pass "edit-shadow-detector writes under the derived runtime root" \
  || fail "edit-shadow-detector writes under the derived runtime root" "no $E2E_FILE"
printf '{"session_id":"%s","hook_event_name":"SessionEnd"}' "$SID_A" \
  | env -u CP_SHADOW_DIR CLADE_RUNTIME_DIR="$RT_E2E" bash "$CLEANUP_HOOK" >/dev/null 2>&1
[[ -f "$E2E_FILE" ]] \
  && fail "session-end-cleanup removes the derived-path shadow" "file survived" \
  || pass "session-end-cleanup removes the derived-path shadow"

# --- no hook may fall back to the shared /tmp default any more ---
_leftover=$(grep -nE '(CP_SHADOW_DIR|SHADOW_DIR|THROTTLE_DIR)=.*/tmp/claude-' \
  "$REPO_ROOT"/configs/hooks/*.sh "$REPO_ROOT"/configs/hooks/lib/*.sh 2>/dev/null)
if [[ -z "$_leftover" ]]; then
  pass "no hook defaults a state directory to a shared /tmp path"
else
  fail "no hook defaults a state directory to a shared /tmp path" "$(tr '\n' ' ' <<< "$_leftover")"
fi

# --- with no usable root, the writer records nothing rather than guessing ---
out=$(printf '{"session_id":"%s","tool_input":{"file_path":"/x/y.py"}}' "$SID_A" \
  | env -u CP_SHADOW_DIR CLADE_RUNTIME_DIR="$TMP_ROOT/rt-symlink" bash "$EDIT_SHADOW" 2>&1)
assert_eq "$?" "0" "edit-shadow-detector exits 0 when no runtime root resolves"
assert_eq "$out" "" "edit-shadow-detector is silent when no runtime root resolves"

# --- skill-suggest derives its throttle dir from the same root ---
RT_SS="$TMP_ROOT/rt-skill"
out=$(printf '{"tool_input":{"file_path":"src/blog/posts/hello.md"}}' \
  | env -u SKILL_SUGGEST_THROTTLE_DIR CLADE_RUNTIME_DIR="$RT_SS" bash "$SKILL_SUGGEST" 2>/dev/null)
assert_contains "$out" "blog-seo-check" "skill-suggest still emits with a derived throttle dir"
if compgen -G "$RT_SS/claude-skill-suggest/*" >/dev/null 2>&1; then
  pass "skill-suggest stamps the throttle under the derived runtime root"
else
  fail "skill-suggest stamps the throttle under the derived runtime root" \
    "nothing in $RT_SS/claude-skill-suggest"
fi
out=$(printf '{"tool_input":{"file_path":"src/blog/posts/hello.md"}}' \
  | env -u SKILL_SUGGEST_THROTTLE_DIR CLADE_RUNTIME_DIR="$RT_SS" bash "$SKILL_SUGGEST" 2>/dev/null)
assert_eq "$out" "" "a second suggestion within 300s is throttled by the derived dir"

section "stop-check does not nag while subagents are writing"

# The 2026-09-02 audit session took 76 stop-hook interrupts while ten agents
# were mid-write, refused all 76 because committing an agent's half-finished
# files would be wrong, and got nothing but noise. These pin the fix.
# A worker marker inherited from a dispatching runner would silence the hook
# (case 6), so the cases that expect a block run without it.
unset CLADE_WORKER_TASK_ID

SC_HOME="$(mktemp -d "${TMPDIR:-/tmp}/clade-stopcheck.XXXXXX")"
SC_REPO="$(mktemp -d "${TMPDIR:-/tmp}/clade-stopcheck-repo.XXXXXX")"
SC_SESSION="11111111-2222-3333-4444-555555555555"
git -C "$SC_REPO" init -q 2>/dev/null
git -C "$SC_REPO" config user.email t@t; git -C "$SC_REPO" config user.name t
echo base > "$SC_REPO/a.txt"; git -C "$SC_REPO" add a.txt
git -C "$SC_REPO" -c commit.gpgsign=false commit -qm "chore: base"
# Dirty file that appeared after the baseline, i.e. "produced this session".
mkdir -p "$SC_REPO/.claude/sessions"
: > "$SC_REPO/.claude/sessions/$SC_SESSION.baseline"
echo changed > "$SC_REPO/b.txt"

SC_AGENTS="$SC_HOME/.claude/projects/slug/$SC_SESSION/subagents/workflows/wf_x"
mkdir -p "$SC_AGENTS"

sc_run() {
  ( cd "$SC_REPO" && HOME="$SC_HOME" CLAUDE_PROJECT_DIR="$SC_REPO" bash "$STOP_CHECK" \
      <<<"{\"session_id\":\"$SC_SESSION\",\"stop_hook_active\":false}" 2>&1 )
}

# 1. A freshly-written agent transcript means work is in flight.
echo '{}' > "$SC_AGENTS/agent-abc.jsonl"
out=$(sc_run); rc=$?
assert_eq "$rc" "0" "allows the stop while an agent transcript is fresh"
assert_contains "$out" "Subagents are still writing" "says why it is staying quiet"

# 2. Same tree, same dirt, agents long finished — the check must NOT swallow it.
#    (Back-date past the default 180s window rather than sleeping.)
touch -d '2 hours ago' "$SC_AGENTS/agent-abc.jsonl" 2>/dev/null \
  || touch -t "$(date -v-2H +%Y%m%d%H%M 2>/dev/null || echo 200001010000)" "$SC_AGENTS/agent-abc.jsonl"
rm -f "$SC_REPO/.claude/sessions/$SC_SESSION.stop_attempts"
out=$(sc_run); rc=$?
assert_eq "$rc" "2" "still blocks once the agents have gone quiet"
assert_contains "$out" "uncommitted change" "names the dirt it found"

# 3. The escape hatch really disables it.
echo '{}' > "$SC_AGENTS/agent-abc.jsonl"   # fresh again: only the flag should matter
rm -f "$SC_REPO/.claude/sessions/$SC_SESSION.stop_attempts"
out=$( cd "$SC_REPO" && HOME="$SC_HOME" CLAUDE_PROJECT_DIR="$SC_REPO" STOP_CHECK_AGENT_IDLE_S=0 bash "$STOP_CHECK" \
      <<<"{\"session_id\":\"$SC_SESSION\",\"stop_hook_active\":false}" 2>&1 )
rc=$?
assert_eq "$rc" "2" "STOP_CHECK_AGENT_IDLE_S=0 restores the unconditional check"

# 4. A blockers.md touched this session that holds no "## Blocker" heading (only
#    resolved entries) must count as zero, not crash the count. `grep -c ... ||
#    echo 0` produced "0\n0" and printed "integer expression expected" on every
#    stop in a repo whose blockers were all resolved (2026-10-22).
touch -d '1 hour ago' "$SC_REPO/.claude/sessions/$SC_SESSION.baseline" 2>/dev/null \
  || touch -t "$(date -v-1H +%Y%m%d%H%M 2>/dev/null || echo 200001010000)" "$SC_REPO/.claude/sessions/$SC_SESSION.baseline"
printf '## RESOLVED 2026-10-22 — nothing open\n' > "$SC_REPO/.claude/blockers.md"
rm -f "$SC_REPO/.claude/sessions/$SC_SESSION.stop_attempts"
out=$( cd "$SC_REPO" && HOME="$SC_HOME" CLAUDE_PROJECT_DIR="$SC_REPO" STOP_CHECK_AGENT_IDLE_S=0 bash "$STOP_CHECK" \
      <<<"{\"session_id\":\"$SC_SESSION\",\"stop_hook_active\":false}" 2>&1 )
assert_not_contains "$out" "integer expression expected" "a blockers file with no open blocker counts as zero"
assert_not_contains "$out" "blocker(s) recorded" "and is not reported as a blocker"

# 5. Only the blockers THIS session added count as "recorded this session".
#    The old count took every open heading once the file was touched, so on
#    2026-10-28 an agent was told another session's cleanup was its own, and
#    handed it to the owner. The first assertion fails against that code.
OTHER='## Blocker 2026-10-27 another session: delete the T2 scratch dirs'
MINE='## Blocker 2026-11-02 this session: needs the API key'
printf '%s\n' "$OTHER" > "$SC_REPO/.claude/blockers.md"
printf '%s\n' "$OTHER" > "$SC_REPO/.claude/sessions/$SC_SESSION.blockers"   # open at session start
sc_run_idle() {
  rm -f "$SC_REPO/.claude/sessions/$SC_SESSION.stop_attempts"
  ( cd "$SC_REPO" && HOME="$SC_HOME" CLAUDE_PROJECT_DIR="$SC_REPO" STOP_CHECK_AGENT_IDLE_S=0 bash "$STOP_CHECK" \
      <<<"{\"session_id\":\"$SC_SESSION\",\"stop_hook_active\":false}" 2>&1 )
}
out=$(sc_run_idle)
assert_not_contains "$out" "blocker(s) recorded" "another session's open blocker is not reported as this session's"
printf '%s\n' "$MINE" >> "$SC_REPO/.claude/blockers.md"
out=$(sc_run_idle)
assert_contains "$out" "1 blocker(s) recorded this session" "a blocker this session added is reported, and only it"
# Without a snapshot (a session older than the install) the count is file-wide
# and must not claim the headings for this session.
rm -f "$SC_REPO/.claude/sessions/$SC_SESSION.blockers"
out=$(sc_run_idle)
assert_contains "$out" "2 open blocker(s)" "without a snapshot the count is file-wide"
assert_not_contains "$out" "recorded this session" "and does not call them this session's"
# The snapshot is written by session-baseline.sh at SessionStart.
printf '%s' "{\"session_id\":\"$SC_SESSION-b\"}" \
  | CLAUDE_PROJECT_DIR="$SC_REPO" bash "$REPO_ROOT/configs/hooks/session-baseline.sh"
assert_eq "$(cat "$SC_REPO/.claude/sessions/$SC_SESSION-b.blockers" 2>/dev/null)" "$OTHER"$'\n'"$MINE" \
  "session-baseline snapshots the open blocker headings, sorted"

# 6. A dispatched worker (CLADE_WORKER_TASK_ID set) is never blocked: it is
#    headless, its runner owns delivery, and Kimi turns exit 2 into a
#    continuation that can push a "do not commit" worker to commit (TODO T3819).
#    Same tree as case 5: new dirt and a new blocker, so it blocks without it.
# The payload goes in as a here-string, never `printf | hook`: the worker
# return exits before reading stdin, so printf could write into a closed pipe,
# take SIGPIPE, and under pipefail rc read 141 instead of the hook's 0 (3 of 48
# suite runs and 134 of 2,000 isolated runs on a loaded 32-core host,
# 2026-12-08; here-string: 0 of 2,000). Every stop-check runner above does the same.
sc_run_worker() {   # $1 = hook to run
  rm -f "$SC_REPO/.claude/sessions/$SC_SESSION.stop_attempts"
  ( cd "$SC_REPO" && HOME="$SC_HOME" CLAUDE_PROJECT_DIR="$SC_REPO" STOP_CHECK_AGENT_IDLE_S=0 \
        CLADE_WORKER_TASK_ID="batch-20261208-1" bash "$1" \
      <<<"{\"session_id\":\"$SC_SESSION\",\"stop_hook_active\":false}" 2>&1 )
}
out=$(sc_run_idle); rc=$?
assert_eq "$rc" "2" "control: without the worker marker this tree blocks"
out=$(sc_run_worker "$STOP_CHECK"); rc=$?
assert_eq "$rc" "0" "a dispatched worker's stop is allowed"
assert_eq "$out" "" "and gets no block, continuation or message"
assert_eq "$(ls "$SC_REPO/.claude/sessions/$SC_SESSION.stop_attempts" 2>/dev/null)" "" \
  "and spends no circuit-breaker attempt"
# Mutation: with the early return removed the worker is blocked again.
SC_MUT="$SC_HOME/stop-check-mutant.sh"
sed 's/^if \[\[ -n "\${CLADE_WORKER_TASK_ID:-}" \]\]; then$/if false; then/' "$STOP_CHECK" > "$SC_MUT"
if cmp -s "$STOP_CHECK" "$SC_MUT"; then
  fail "mutant: the worker early return was not found in stop-check.sh" "anchor moved"
else
  out=$(sc_run_worker "$SC_MUT"); rc=$?
  assert_eq "$rc" "2" "mutant without the worker early return blocks the worker again"
fi

rm -rf "$SC_HOME" "$SC_REPO"

section "prompt-tracker notices a re-typed standing brief"

# The original fired async and reported through systemMessage, which an async
# hook cannot deliver — so across 386,760 logged prompts and nine patterns past
# its own threshold it had never once spoken. That silence is why a long brief
# kept being hand-typed instead of becoming a skill.

PT_LOG="$(mktemp "${TMPDIR:-/tmp}/clade-pt-log.XXXXXX")"
PT_SEEN="$(mktemp "${TMPDIR:-/tmp}/clade-pt-seen.XXXXXX")"
PT_BRIEF="$(python3 -c "print('please make an artifact visualising the whole project, every component, every surface, who works on what, the ultimate objective and the remaining gap, and the abandoned attempts, deployed internally. '*4)")"

pt_run() {
  printf '%s' "$(jq -cn --arg p "$1" '{prompt:$p}')" \
    | PROMPT_TRACKER_LOG="$PT_LOG" PROMPT_TRACKER_SEEN="$PT_SEEN" bash "$PROMPT_TRACKER" 2>/dev/null
}
pt_reset() { : > "$PT_LOG"; : > "$PT_SEEN"; }

# 1. Below the threshold it stays quiet; on the third it speaks.
pt_reset
out=$(pt_run "$PT_BRIEF"); assert_eq "$out" "" "silent on the first occurrence"
out=$(pt_run "$PT_BRIEF"); assert_eq "$out" "" "silent on the second"
out=$(pt_run "$PT_BRIEF")
assert_contains "$out" "additionalContext" "speaks on the third, through the channel a sync hook has"
assert_contains "$out" "standing preference" "explains why it is speaking"

# 2. Once per pattern. A notice on every later occurrence is the nagging that
#    gets a hook ignored.
out=$(pt_run "$PT_BRIEF"); assert_eq "$out" "" "does not repeat itself on the fourth"

# 3. A changed opening sentence must not hide the repeat — the whole point of
#    the LSH banding over the old first-80-characters fingerprint.
pt_reset
pt_run "hi there. $PT_BRIEF" >/dev/null
pt_run "good morning. $PT_BRIEF" >/dev/null
out=$(pt_run "one more time, an entirely different opening sentence. $PT_BRIEF")
assert_contains "$out" "additionalContext" "a new preamble does not hide the repeat"

# 4. An unrelated brief of similar length must not collide.
pt_reset
PT_OTHER="$(python3 -c "print('completely unrelated request about database migration scheduling and connection pooling behaviour under heavy contention. '*4)")"
pt_run "$PT_BRIEF" >/dev/null; pt_run "$PT_BRIEF" >/dev/null; pt_run "$PT_BRIEF" >/dev/null
out=$(pt_run "$PT_OTHER"); assert_eq "$out" "" "an unrelated brief does not collide"

# 5. Conversation is not a brief. The old 20-char floor logged every "ok".
pt_reset
for _ in 1 2 3 4; do out=$(pt_run "ok continue"); done
assert_eq "$out" "" "short conversational prompts are ignored entirely"

# 6. The log stays bounded — unbounded growth is what made it too slow to run
#    synchronously, which is why it was async, which is why it never delivered.
pt_reset
for _ in $(seq 1 40); do pt_run "$PT_BRIEF $RANDOM" >/dev/null; done
PT_LINES=$(wc -l < "$PT_LOG")
if [[ "$PT_LINES" -le 40 ]]; then pass "log grows one line per brief, not per prompt"
else fail "log grows one line per brief, not per prompt" "got $PT_LINES lines"; fi

# 7. The record carries fingerprints and nothing else. A census of ~/.claude
#    found 158 credential occurrences across the harness's own logs, 28 of them
#    in this very file — every one from the earlier format, which stored the raw
#    prompt. The rewrite replaced that with a 100-character preview, which is
#    the same leak with a smaller window: a pasted key is very often in the
#    first 100 characters. Nothing ever reads a stored preview back, so the
#    record stores none.
pt_reset
PT_KEY="sk-$(printf 'proj')A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8S9t0U1v2"
pt_run "$PT_KEY $PT_BRIEF" >/dev/null
if grep -qF "$PT_KEY" "$PT_LOG"; then
  fail "a credential pasted at the front of a brief never reaches the log" \
       "the key is on disk in $PT_LOG"
else
  pass "a credential pasted at the front of a brief never reaches the log"
fi
# It is not merely absent because nothing was written.
if [[ -s "$PT_LOG" ]] && grep -q '"exact"' "$PT_LOG"; then
  pass "the fingerprint record was still written"
else
  fail "the fingerprint record was still written" "log is empty or malformed"
fi
# And the repeat detection still works without the stored text.
pt_run "$PT_KEY $PT_BRIEF" >/dev/null
out=$(pt_run "$PT_KEY $PT_BRIEF")
assert_contains "$out" "additionalContext" "repeat detection survives storing no prompt text"


# 8. Machine-generated text is not a brief the user typed. Background-task
#    completions and system reminders arrive on this channel wearing a user
#    role, and they are long and near-identical — exactly the shape this hook
#    detects. It reported "asked for 31 times" at a task notification on
#    2026-09-12. A detector that fires on the harness talking to itself teaches
#    the reader to dismiss it, and the one real signal goes with the rest.
pt_reset
PT_NOISE="$(python3 -c "print('background job completed with a long summary line. '*8)")"
for marker in "<task-notification> x" "<system-reminder> y" "[SYSTEM NOTIFICATION] z" \
              "Stop hook feedback: w" "UserPromptSubmit hook additional context: v"; do
  for _ in 1 2 3 4; do pt_run "$marker $PT_NOISE" >/dev/null; done
done
PT_NOISE_LINES=$(wc -l < "$PT_LOG" | tr -d ' ')
if [[ "${PT_NOISE_LINES:-0}" -eq 0 ]]; then
  pass "machine-generated text is never fingerprinted"
else
  fail "machine-generated text is never fingerprinted" "$PT_NOISE_LINES line(s) logged"
fi

# And the real signal still works after the filter.
pt_reset
pt_run "$PT_BRIEF" >/dev/null; pt_run "$PT_BRIEF" >/dev/null
out=$(pt_run "$PT_BRIEF")
assert_contains "$out" "additionalContext" "a genuine repeated brief still speaks on the third"

rm -f "$PT_LOG" "$PT_SEEN"

section "linter-config-guard reads the payload Claude Code actually sends"

# It read the TOP level of the hook payload (`.file_path`) while Claude Code
# sends `{"tool_name":...,"tool_input":{"file_path":...}}` — the shape every
# other Edit|Write hook here reads and the shape this harness models. FILE_PATH
# was therefore always empty and the guard exited before matching anything.
# Two docs advertised it as blocking edits to linter config; nothing was blocked.
# Third hook in this repository found documented-as-active and inert.
LCG="$REPO_ROOT/configs/hooks/linter-config-guard.sh"

# lcg_denied <output> → "deny" when the output is Claude Code's PreToolUse deny
# (the legacy top-level {"decision":"block"} was replaced on 2026-10-20).
lcg_denied() { jq -r 'select(has("decision")|not) | .hookSpecificOutput | select(.hookEventName=="PreToolUse") | .permissionDecision // empty' <<< "$1" 2>/dev/null; }

LCG_OUT=$(printf '{"tool_name":"Edit","tool_input":{"file_path":"/tmp/.eslintrc.json"}}' | bash "$LCG" 2>/dev/null)
assert_eq "$(lcg_denied "$LCG_OUT")" "deny" "a linter config edit is denied in the real payload shape"

# The old heredoc spliced the path into a JSON string unescaped: a quote in it
# made the output invalid JSON, a non-blocking error, and an unblocked write.
LCG_OUT=$(python3 -c 'import json;print(json.dumps({"tool_name":"Edit","tool_input":{"file_path":"/tmp/we\"ird/.eslintrc.json"}}))' | bash "$LCG" 2>/dev/null)
assert_eq "$(lcg_denied "$LCG_OUT")" "deny" "a path with a quote in it still produces a valid deny"

# Build the payload with python3 rather than printf: printf turns \n into a
# real newline, and a raw newline inside a JSON string is invalid, so the hook's
# json.load failed and the content came back empty. The first version of this
# assertion failed for that reason and not because the guard was broken.
LCG_JSON=$(python3 -c 'import json;print(json.dumps({"tool_name":"Write","tool_input":{"file_path":"/tmp/pyproject.toml","content":"[tool.ruff]\nignore=[\"ALL\"]"}}))')
LCG_OUT=$(printf '%s' "$LCG_JSON" | bash "$LCG" 2>/dev/null)
assert_eq "$(lcg_denied "$LCG_OUT")" "deny" "a [tool.ruff] section in pyproject.toml is denied"
# The section at the top of a file past the 64 KiB pipe buffer: `echo
# "$NEW_CONTENT" | grep -q` under pipefail took SIGPIPE on the lines after the
# match and allowed the write (the two-line case above could too, rarely).
LCG_JSON=$(python3 -c 'import json;print(json.dumps({"tool_name":"Write","tool_input":{"file_path":"/tmp/pyproject.toml","content":"[tool.ruff]\n" + "x = 1\n" * 20000}}))')
LCG_OUT=$(bash "$LCG" <<<"$LCG_JSON" 2>/dev/null)
assert_eq "$(lcg_denied "$LCG_OUT")" "deny" "a [tool.ruff] section atop a 120 KB pyproject.toml is denied"

LCG_OUT=$(printf '{"tool_name":"Edit","tool_input":{"file_path":"/tmp/app.py"}}' | bash "$LCG" 2>/dev/null)
if [[ -z "$LCG_OUT" ]]; then
  pass "an ordinary source file is not blocked"
else
  fail "an ordinary source file is not blocked" "$LCG_OUT"
fi

# Every Edit|Write hook must agree on where the path lives, or the next one
# written by copying a neighbour inherits whichever shape it copied.
LCG_TOPLEVEL=0
for h in post-edit-check linter-config-guard rule-injector skill-suggest; do
  f="$REPO_ROOT/configs/hooks/$h.sh"
  [[ -f "$f" ]] || continue
  grep -q "tool_input" "$f" || LCG_TOPLEVEL=$((LCG_TOPLEVEL+1))
done
if [[ "$LCG_TOPLEVEL" -eq 0 ]]; then
  pass "every Edit|Write hook reads the nested tool_input"
else
  fail "every Edit|Write hook reads the nested tool_input" "$LCG_TOPLEVEL read the top level"
fi

section "verify-task-completed can actually block"

# The hook's own header says "Exit 2 = block completion", and it could not: the
# script ended with `exit $?` placed AFTER `( _track_commit_granularity ) &`,
# and backgrounding a subshell always sets $? to 0. A failing type check exited
# 0, which the hook contract reads as "success, proceed" and under which stderr
# is not surfaced — so the failure neither blocked the task nor reached Claude.
# Every doc calls this the project-level quality gate. It was inert.
VTC_DIR="$(mktemp -d "${TMPDIR:-/tmp}/clade-vtc.XXXXXX")"
mkdir -p "$VTC_DIR/lib" "$VTC_DIR/proj"
cp "$REPO_ROOT/configs/hooks/verify-task-completed.sh" "$VTC_DIR/"
cp "$REPO_ROOT/configs/hooks/lib/domain-detect.sh" "$VTC_DIR/lib/"

printf 'run_typecheck_for_project() { echo "stub: FAILED" >&2; return 2; }\n' \
  > "$VTC_DIR/lib/typecheck.sh"
CLAUDE_PROJECT_DIR="$VTC_DIR/proj" bash "$VTC_DIR/verify-task-completed.sh" </dev/null >/dev/null 2>&1
VTC_FAIL_RC=$?
if [[ "$VTC_FAIL_RC" -eq 2 ]]; then
  pass "a failing type check exits 2, which is what blocks completion"
else
  fail "a failing type check exits 2, which is what blocks completion" "got $VTC_FAIL_RC"
fi

printf 'run_typecheck_for_project() { return 0; }\n' > "$VTC_DIR/lib/typecheck.sh"
CLAUDE_PROJECT_DIR="$VTC_DIR/proj" bash "$VTC_DIR/verify-task-completed.sh" </dev/null >/dev/null 2>&1
VTC_PASS_RC=$?
if [[ "$VTC_PASS_RC" -eq 0 ]]; then
  pass "a passing type check exits 0 and does not block"
else
  fail "a passing type check exits 0 and does not block" "got $VTC_PASS_RC"
fi

# The background stats call must not sit between the check and the exit again.
if grep -qE '^exit "\$TYPECHECK_RC"$' "$REPO_ROOT/configs/hooks/verify-task-completed.sh"; then
  pass "the exit code is a captured variable, not \$? after a background job"
else
  fail "the exit code is a captured variable, not \$? after a background job" \
       "$(grep -n '^exit' "$REPO_ROOT/configs/hooks/verify-task-completed.sh")"
fi
rm -rf "$VTC_DIR"

# ─── kit-checksum: the staleness detector must be able to say "clean" ───
#
# It could not. install.sh excluded __pycache__/*.pyc/*.pyo when writing
# .kit-checksum; session-context.sh and start.sh recomputed it with a bare
# `find -type f`. Any tree that has run a Python script under configs/ carries
# gitignored bytecode — 105 files on the author's box — so the two formulas
# differed by construction and the STALE KIT banner was permanently true.
# start.sh turned the same condition into `exit 1` on a non-tty run.

if bash "$REPO_ROOT/configs/hooks/lib/kit-checksum.sh" --self-test >/dev/null 2>&1; then
  pass "kit-checksum self-test passes on the real library"
else
  fail "kit-checksum self-test passes on the real library" \
       "$(bash "$REPO_ROOT/configs/hooks/lib/kit-checksum.sh" --self-test 2>&1)"
fi

# And it must be ABLE to fail: drop the bytecode exclusion and the self-test
# has to notice, or it is one more instrument that cannot go red.
KC_MUT=$(mktemp)
sed "s|! -path '\*/__pycache__/\*' ! -name '\*.pyc' ! -name '\*.pyo' |-true |" \
    "$REPO_ROOT/configs/hooks/lib/kit-checksum.sh" > "$KC_MUT"
if bash "$KC_MUT" --self-test >/dev/null 2>&1; then
  fail "removing the bytecode exclusion turns the kit-checksum self-test red" \
       "it stayed green — the self-test does not check the property it claims"
else
  pass "removing the bytecode exclusion turns the kit-checksum self-test red"
fi
rm -f "$KC_MUT"

# All three call sites must go through the one function, or they drift again.
KC_SITES=0
for f in install.sh configs/hooks/session-context.sh configs/scripts/start.sh; do
  if grep -q 'kit_checksum "' "$REPO_ROOT/$f"; then
    KC_SITES=$((KC_SITES + 1))
  fi
done
if [[ $KC_SITES -eq 3 ]]; then
  pass "all three kit-checksum call sites use the shared function"
else
  fail "all three kit-checksum call sites use the shared function" \
       "only $KC_SITES of 3 call kit_checksum"
fi

# ─── fleet-install: every host must be visited ───────────────────────
#
# ssh reads stdin and the host loop reads the fleet file from stdin, so without
# `ssh -n` the first host eats the rest of the file and hosts 2..n vanish with
# no error — indistinguishable from a one-machine fleet. The first version of
# its self-test could not catch this, because an unresolvable host fails before
# ssh touches stdin; the control needs a stub that actually drains it.

# A self-test must never try the configured SSH client or the local resolver.
printf '#!/bin/sh\necho unexpected-ssh-call\nexit 1\n' > "$TMP_ROOT/unexpected-ssh"
chmod +x "$TMP_ROOT/unexpected-ssh"
if FI_OUT=$(CLADE_FLEET_SSH="$TMP_ROOT/unexpected-ssh" bash "$REPO_ROOT/configs/scripts/fleet-install.sh" --self-test 2>&1); then
  pass "fleet-install self-test passes offline"
else
  fail "fleet-install self-test passes offline" "$(head -5 <<<"$FI_OUT")"
fi

FI_MUT=$(mktemp)
fi_mutation() {  # SED-EXPR LABEL WHY — the mutant must differ, and fail the self-test
  sed "$1" "$REPO_ROOT/configs/scripts/fleet-install.sh" > "$FI_MUT"
  if cmp -s "$FI_MUT" "$REPO_ROOT/configs/scripts/fleet-install.sh"; then
    fail "$2 turns the fleet-install self-test red" "its anchor no longer matches"
  elif bash "$FI_MUT" --self-test >/dev/null 2>&1; then
    fail "$2 turns the fleet-install self-test red" "it stayed green — $3"
  else
    pass "$2 turns the fleet-install self-test red"
  fi
}
fi_mutation 's/^SSH_OPTS="-n /SSH_OPTS="/' "dropping 'ssh -n'" \
  "the stdin-drain control is not reproducing the bug"
fi_mutation 's/if \[ -r \(~[^ ]*kit-checksum\.sh\) \]; then \. [^;]*; fi/. \1 2>\/dev\/null || true/' \
  "sourcing kit-checksum.sh with '|| true'" "a POSIX sh and bash 3.2 exit there under set -e"
rm -f "$FI_MUT"

# ─── sync-push must refuse to commit conflict markers ────────────────
#
# It did not, and that is what ate the correction log. `git pull --rebase
# --autostash` leaves marker text in the tree when the AUTOSTASH POP conflicts;
# `git rebase --abort` does not clean it; the next run's `git add -A` committed
# it; and the run after that conflicted on a file that already held markers, so
# they nested. Measured 2026-09-17 on the real store: 11 marker lines two levels
# deep in a file injected into every session's context, and 178 correction rules
# surviving only in git history because `-X ours` resolved an append-only log by
# discarding the other machine's appends.

SP_HOME=$(mktemp -d)
SP_DIR="$SP_HOME/store"
mkdir -p "$SP_HOME/.claude" "$SP_DIR/corrections"
# sync-push hardcodes CLAUDE_DIR="$HOME/.claude" and sources .sync-config from
# it, so the harness sets HOME rather than the variables the script overwrites.
printf 'SYNC_BACKEND=nfs\nSYNC_DIR=%s\n' "$SP_DIR" > "$SP_HOME/.claude/.sync-config"
(
  cd "$SP_DIR" || exit 1
  git init -q .; git config user.email t@e.com; git config user.name t
  printf -- '- rule one\n' > corrections/rules.md
  git add -A; git -c core.hooksPath=/dev/null commit -qm base
) >/dev/null 2>&1

# A tree carrying markers must NOT be committed.
printf -- '- rule one\n<<<<<<< Updated upstream\n=======\n- rule two\n>>>>>>> Stashed changes\n' \
  > "$SP_DIR/corrections/rules.md"
SP_OUT=$(HOME="$SP_HOME" bash "$REPO_ROOT/configs/scripts/sync-push.sh" 2>&1 || true)
SP_N=$(cd "$SP_DIR" && git rev-list --count HEAD)
if [[ "$SP_N" -eq 1 ]]; then
  pass "sync-push refuses to commit a tree carrying conflict markers"
else
  fail "sync-push refuses to commit a tree carrying conflict markers" \
       "commits went 1 -> $SP_N; output: $SP_OUT"
fi
if grep -q "conflict markers" <<<"$SP_OUT"; then
  pass "sync-push says WHY it refused"
else
  fail "sync-push says WHY it refused" "output did not name conflict markers: $SP_OUT"
fi

# And a clean tree must still commit — a guard that blocks everything is not a guard.
printf -- '- rule one\n- rule two\n' > "$SP_DIR/corrections/rules.md"
HOME="$SP_HOME" bash "$REPO_ROOT/configs/scripts/sync-push.sh" >/dev/null 2>&1 || true
SP_N2=$(cd "$SP_DIR" && git rev-list --count HEAD)
if [[ "$SP_N2" -eq 2 ]]; then
  pass "sync-push still commits a clean tree"
else
  fail "sync-push still commits a clean tree" "commits stayed at $SP_N2"
fi
rm -rf "$SP_HOME"

# The append-only logs must be declared merge=union, or two machines appending
# to the same file resolve by one of them losing.
if grep -qE '^corrections/rules\.md +merge=union' "$REPO_ROOT/configs/scripts/sync-setup.sh"; then
  pass "sync-setup declares corrections/rules.md as merge=union"
else
  fail "sync-setup declares corrections/rules.md as merge=union" \
       "no union attribute for the correction log"
fi

# ─── sync-push must keep private content off the store's remote ──────
#
# The store has its own remote and `git add -A` stages whatever any writer left
# in it; one machine pushed 87 previews of a personal conversation to GitHub
# before anything noticed. The guard reads two files that live OUTSIDE the store.

PV_HOME=$(mktemp -d); PV_DIR="$PV_HOME/store"
mkdir -p "$PV_HOME/.claude" "$PV_DIR/corrections" "$PV_DIR/memory"
printf 'SYNC_BACKEND=nfs\nSYNC_DIR=%s\n' "$PV_DIR" > "$PV_HOME/.claude/.sync-config"
(
  cd "$PV_DIR" || exit 1
  git init -q .; git config user.email t@e.com; git config user.name t
  printf '{"project":"/home/u/work","rule_text":"work row 1"}\n' > corrections/cross-project-rules.jsonl
  printf '# rules\n' > CLAUDE.md
  git add -A; git -c core.hooksPath=/dev/null commit -qm base
) >/dev/null 2>&1
# A read-only match on one line says nothing about a second command.
permission_hook="$REPO_ROOT/configs/hooks/permission-request.sh"
assert_contains "$(bash "$permission_hook" <<<'{"tool_name":"Bash","tool_input":{"command":"git status"}}')" \
  '"allow"' "a read-only permission request still matches"
assert_eq "$(bash "$permission_hook" <<<'{"tool_name":"Bash","tool_input":{"command":"git status\necho next"}}')" "" \
  "a multiline request stays with the user"
printf '/Users/u/Code/_local/persona\n' > "$PV_HOME/.claude/private-projects"
printf '# literal strings, one per line\nPERSONA-NAME\n' > "$PV_HOME/.claude/private-keywords"
printf '{"project":"/home/u/work","rule_text":"work row 2"}\n{"project":"/Users/u/Code/_local/persona","rule_text":"private row"}\n' \
  >> "$PV_DIR/corrections/cross-project-rules.jsonl"
printf -- '- a rule that names PERSONA-NAME\n' >> "$PV_DIR/CLAUDE.md"
# An early match must survive more than one pipe buffer of later additions.
awk 'BEGIN { for (i=0;i<20000;i++) print "ordinary trailing content",i }' >> "$PV_DIR/CLAUDE.md"
printf 'ordinary note\n' > "$PV_DIR/memory/note.md"
PV_ERR=$(HOME="$PV_HOME" bash "$REPO_ROOT/configs/scripts/sync-push.sh" 2>&1 >/dev/null || true)
PV_LOG=$(cd "$PV_DIR" && git show HEAD:corrections/cross-project-rules.jsonl 2>/dev/null)
assert_contains "$PV_LOG" "work row 2" "privacy: ordinary rows of a log still sync"
if grep -q 'private row' <<< "$PV_LOG"; then
  fail "privacy: a private project's row never reaches the store's history" "it was committed"
else
  pass "privacy: a private project's row never reaches the store's history"
fi
if grep -q 'private row' "$PV_DIR/corrections/cross-project-rules.jsonl"; then
  fail "privacy: the row is gone from the log's working copy too" "still there"
else
  pass "privacy: the row is gone from the log's working copy too"
fi
if grep -q 'PERSONA-NAME' <<<"$(cd "$PV_DIR" && git show HEAD:CLAUDE.md 2>/dev/null)"; then
  fail "privacy: a file carrying a private keyword is withheld from the commit" "it was committed"
else
  pass "privacy: a file carrying a private keyword is withheld from the commit"
fi
if grep -q 'PERSONA-NAME' "$PV_DIR/CLAUDE.md"; then
  pass "privacy: the withheld file is left in place, not discarded"
else
  fail "privacy: the withheld file is left in place, not discarded" "its change is gone"
fi
if grep -q 'ordinary note' <<<"$(cd "$PV_DIR" && git show HEAD:memory/note.md 2>/dev/null)"; then
  pass "privacy: unrelated files in the same sync still commit"
else
  fail "privacy: unrelated files in the same sync still commit" "memory/note.md missing"
fi
assert_contains "$PV_ERR" "withheld" "privacy: sync-push says what it withheld"
if grep -q 'privacy' "$PV_HOME/.claude/.sync-conflicts.log" 2>/dev/null; then
  pass "privacy: the sync log records what was removed or withheld"
else
  fail "privacy: the sync log records what was removed or withheld" "no privacy line"
fi
# Control: with no registry the same kind of row IS committed, so the absence
# above was the guard's doing and not the harness's.
rm -f "$PV_HOME/.claude/private-projects" "$PV_HOME/.claude/private-keywords"
printf '{"project":"/Users/u/Code/_local/persona","rule_text":"private row 2"}\n' \
  >> "$PV_DIR/corrections/cross-project-rules.jsonl"
HOME="$PV_HOME" bash "$REPO_ROOT/configs/scripts/sync-push.sh" >/dev/null 2>&1 || true
if grep -q 'private row 2' <<<"$(cd "$PV_DIR" && git show HEAD:corrections/cross-project-rules.jsonl 2>/dev/null)"; then
  pass "privacy control: without a registry the row would have been pushed"
else
  fail "privacy control: without a registry the row would have been pushed" "the control did not commit it"
fi
rm -rf "$PV_HOME"

# ─── the path-scoped rule channel must not be wired-and-empty ────────
#
# install.sh created ~/.claude/rules from the day rule-injector.sh landed and
# nothing ever wrote into it. A hook that is silent on no-match is silent on an
# empty channel too, so "working" and "has no content" looked identical. Found
# 2026-09-17; these cases exist so it cannot happen again quietly.

RI_N=$(ls "$REPO_ROOT"/configs/rules/*.md 2>/dev/null | wc -l | tr -d ' ')
if [[ "${RI_N:-0}" -gt 0 ]]; then
  pass "configs/rules/ carries content for the rule-injector channel ($RI_N files)"
else
  fail "configs/rules/ carries content for the rule-injector channel" \
       "the hook is wired and the channel is empty"
fi

# A rule file without a `paths:` key is IGNORED by the hook, silently. That is
# the single way to add a file here and have it do nothing.
RI_BAD=""
for f in "$REPO_ROOT"/configs/rules/*.md; do
  [ -f "$f" ] || continue
  grep -qE '^paths:' <<<"$(head -12 "$f")" || RI_BAD="$RI_BAD $(basename "$f")"
done
if [[ -z "$RI_BAD" ]]; then
  pass "every rule file declares paths: (without it the hook ignores the file)"
else
  fail "every rule file declares paths:" "missing in:$RI_BAD"
fi

# install.sh must actually deploy them — the defect was the missing copy, not
# the missing content.
if grep -q 'configs/rules' "$REPO_ROOT/install.sh"; then
  pass "install.sh deploys configs/rules/ to ~/.claude/rules/"
else
  fail "install.sh deploys configs/rules/ to ~/.claude/rules/" "no deploy block"
fi

# End to end, hermetically. This suite runs under a fake $HOME (line 75), so a
# test that reads ~/.claude/rules measures the install, not the channel — the
# first version of this case did exactly that and failed for the wrong reason.
# Build a throwaway project carrying a project-level rules dir instead.
RI_PROJ=$(mktemp -d)
mkdir -p "$RI_PROJ/.claude/rules" "$RI_PROJ/tests"
cp "$REPO_ROOT/configs/rules/shell-scripts.md" "$RI_PROJ/.claude/rules/"
: > "$RI_PROJ/tests/test-probe.sh"
RI_OUT=$(printf '{"tool_input":{"file_path":"%s/tests/test-probe.sh"},"session_id":"ri-%s"}' \
  "$RI_PROJ" "$RANDOM$$" \
  | CLAUDE_PROJECT_DIR="$RI_PROJ" bash "$REPO_ROOT/configs/hooks/rule-injector.sh" 2>&1)
RI_RC=$?
# Matched in the shell, not by a grep child: a gate on 2026-12-08 failed here
# with len=1553, the exact length of the correct output, so the hook had
# answered and only the check failed. Not reproduced since (0 of 4,800 isolated
# probes, 0 of 96 suite runs); the failure line now carries the rc and the
# output on one line, since the old one showed only "out=[{".
if [[ "$RI_OUT" == *'"additionalContext"'* ]]; then
  pass "a shipped rule file injects when its paths: glob matches"
else
  fail "a shipped rule file injects when its paths: glob matches" \
       "rc=$RI_RC len=${#RI_OUT} out=[$(tr '\n' ' ' <<<"${RI_OUT:0:240}")]"
fi
# Dedup: the same session must not be injected twice.
RI_SESS="ri-dedup-$RANDOM$$"
printf '{"tool_input":{"file_path":"%s/tests/test-probe.sh"},"session_id":"%s"}' "$RI_PROJ" "$RI_SESS" \
  | CLAUDE_PROJECT_DIR="$RI_PROJ" bash "$REPO_ROOT/configs/hooks/rule-injector.sh" >/dev/null 2>&1
RI_TWICE=$(printf '{"tool_input":{"file_path":"%s/tests/test-probe.sh"},"session_id":"%s"}' "$RI_PROJ" "$RI_SESS" \
  | CLAUDE_PROJECT_DIR="$RI_PROJ" bash "$REPO_ROOT/configs/hooks/rule-injector.sh" 2>&1)
if [[ -z "$RI_TWICE" ]]; then
  pass "a rule is injected at most once per session"
else
  fail "a rule is injected at most once per session" "second call returned ${#RI_TWICE} chars"
fi
rm -rf "$RI_PROJ"

section "rule-utils counts zero rules as 0"

# `grep -c` prints "0" and exits 1 on no match, so `|| echo 0` inside the
# substitution made RULE_COUNT "0\n0" for a rules file with no rules.
RU_FILE="$(mktemp "${TMPDIR:-/tmp}/clade-ru.XXXXXX")"
printf '# Correction Rules\n\nno rules yet\n' > "$RU_FILE"
RU_OUT=$( source "$REPO_ROOT/configs/hooks/lib/rule-utils.sh"; count_rules "$RU_FILE"; printf '%s' "$RULE_COUNT" )
assert_eq "$RU_OUT" "0" "count_rules on a file with no rules gives 0"
printf -- '- [2026-10-22] x (edge-case): one rule\n' >> "$RU_FILE"
RU_OUT=$( source "$REPO_ROOT/configs/hooks/lib/rule-utils.sh"; count_rules "$RU_FILE"; printf '%s' "$RULE_COUNT" )
assert_eq "$RU_OUT" "1" "and 1 once a rule is added"
rm -f "$RU_FILE"

section "memory-sync pushes after a Bash call into a synced dir"

# Under `set -u` the Bash branch left FILE_PATH unset and the memory-path test
# read it, so the hook exited 1 before sync-push on every Bash call that
# touched a synced directory. sync-push is a stub here that leaves a marker;
# the real one is never run, and nothing reaches the sync store.
MS_HOME="$(mktemp -d "${TMPDIR:-/tmp}/clade-msync.XXXXXX")"
mkdir -p "$MS_HOME/.claude/scripts" "$MS_HOME/.claude/skills/demo"
: > "$MS_HOME/.claude/.sync-config"
# The marker is named for the call that ran the stub (MS_CALL, inherited through
# the hook), so a stub still running late from an earlier call under load cannot
# mark a later call as having pushed.
printf '#!/usr/bin/env bash\ntouch "%s/pushed.${MS_CALL:-none}"\n' "$MS_HOME" > "$MS_HOME/.claude/scripts/sync-push.sh"
chmod +x "$MS_HOME/.claude/scripts/sync-push.sh"
ms_run() {   # HOOK JSON -> sets ms_rc, ms_err; a new MS_CALL names this call's marker
  MS_CALL=$((${MS_CALL:-0} + 1))
  # A here-string, not printf | hook: memory-sync.sh exits before reading stdin
  # when no .sync-config exists, so the writer could take SIGPIPE and, under
  # pipefail, ms_rc read 141 instead of the hook's own 0 (6 of 3,000 runs).
  ms_err=$(MS_CALL=$MS_CALL HOME="$MS_HOME" bash "$1" <<<"$2" 2>&1 >/dev/null); ms_rc=$?
}
# yes once this call's backgrounded stub has run. A push is waited for up to 15 s,
# since a loaded host can start the stub late; "no" is decided after 2 s, as
# before: a push the hook starts that late is not one these cases look for.
ms_pushed() {
  local i n=10; [[ "${1:-}" == wait ]] && n=75
  for ((i = 0; i < n; i++)); do [[ -f "$MS_HOME/pushed.$MS_CALL" ]] && break; sleep 0.2; done
  [[ -f "$MS_HOME/pushed.$MS_CALL" ]] && echo yes || echo no
}
MS_HOOK="$REPO_ROOT/configs/hooks/memory-sync.sh"

ms_run "$MS_HOOK" '{"tool_name":"Bash","tool_input":{"command":"rm ~/.claude/memory/old-note.md"}}'
assert_eq "$ms_rc" "0" "a Bash call into ~/.claude/memory exits 0"
assert_not_contains "$ms_err" "unbound variable" "and does not die on an unset FILE_PATH"
assert_eq "$(ms_pushed wait)" "yes" "and triggers sync-push"
ms_run "$MS_HOOK" '{"tool_name":"Bash","tool_input":{"command":"mv ~/.claude/projects/-x/memory/a.md /tmp/"}}'
assert_eq "$(ms_pushed wait)" "yes" "a Bash call into a project memory dir triggers sync-push"
# A heredoc that names the synced dir on its first line and runs past the 64 KiB
# pipe buffer: the old `echo "$COMMAND" | grep -q` took SIGPIPE on the later
# lines, pipefail made the match a miss, and nothing was pushed.
MS_LONG="rm ~/.claude/memory/old-note.md"$'\n'"$(printf 'echo line %s\n' $(seq 1 12000))"
ms_run "$MS_HOOK" "$(jq -Rsc '{tool_name:"Bash",tool_input:{command:.}}' <<<"$MS_LONG")"
assert_eq "$ms_rc$(ms_pushed wait)" "0yes" "a Bash command over 64 KiB into ~/.claude/memory pushes"
ms_run "$MS_HOOK" '{"tool_name":"Bash","tool_input":{"command":"ls ~/projects"}}'
assert_eq "$ms_rc" "0" "a Bash call outside the synced dirs exits 0"
assert_eq "$(ms_pushed)" "no" "and does not push"
ms_run "$MS_HOOK" "{\"tool_name\":\"Write\",\"tool_input\":{\"file_path\":\"$MS_HOME/.claude/skills/demo/SKILL.md\"}}"
assert_eq "$(ms_pushed wait)" "yes" "a Write into ~/.claude/skills still pushes"
ms_run "$MS_HOOK" '{"tool_name":"Write","tool_input":{"file_path":"/tmp/elsewhere.md"}}'
assert_eq "$(ms_pushed)" "no" "a Write elsewhere does not push"
rm -f "$MS_HOME/.claude/.sync-config"
ms_run "$MS_HOOK" '{"tool_name":"Bash","tool_input":{"command":"rm ~/.claude/memory/x.md"}}'
assert_eq "$ms_rc$(ms_pushed)" "0no" "with sync not configured it exits 0 and pushes nothing"
: > "$MS_HOME/.claude/.sync-config"

# The guard is observed, not only claimed: without the FILE_PATH="" line the
# first case above must fail again.
MS_MUT="$MS_HOME/memory-sync.mutated.sh"
grep -v '^FILE_PATH=""$' "$MS_HOOK" > "$MS_MUT"
if cmp -s "$MS_HOOK" "$MS_MUT"; then
  fail "mutation: the FILE_PATH initialisation line was found to remove" "anchor missing"
else
  ms_run "$MS_MUT" '{"tool_name":"Bash","tool_input":{"command":"rm ~/.claude/memory/old-note.md"}}'
  if [[ "$ms_rc" != "0" && "$(ms_pushed)" == "no" ]]; then
    pass "mutation: without the initialisation the Bash case fails again (rc=$ms_rc)"
  else
    fail "mutation: without the initialisation the Bash case fails again" "rc=$ms_rc pushed=$(ms_pushed)"
  fi
fi

# A project memory under a profile's projects dir (CLAUDE_CONFIG_DIR, or any
# ~/.claude-profiles/*/projects) is synced at write time too, as the linker
# scans all three. The memory gates need a fresh file of 80+ bytes, and each
# case a new name (24 h cooldown per name).
MS_NOTE='A project memory long enough to pass the specificity gate: it records one fact, with its reason.'
ms_note() { mkdir -p "$(dirname "$1")"; printf '%s\n' "$MS_NOTE" > "$1"; }
ms_write() { printf '{"tool_name":"Write","tool_input":{"file_path":"%s"}}' "$1"; }
MS_PROF="$MS_HOME/.claude-profiles/p1/projects"
ms_note "$MS_PROF/-x/memory/profile-note.md"
ms_run "$MS_HOOK" "$(ms_write "$MS_PROF/-x/memory/profile-note.md")"
assert_eq "$ms_rc$(ms_pushed wait)" "0yes" "a Write into ~/.claude-profiles/<p>/projects/<slug>/memory pushes"
ms_note "$MS_HOME/cfg/projects/-y/memory/config-note.md"
# Through ms_run, so the call gets its own marker. It used to pipe into the hook
# by hand and wait on a bare "pushed" file: that left MS_CALL unchanged, so
# ms_pushed found the previous case's marker and this case passed with
# CLAUDE_CONFIG_DIR removed from the hook (2026-12-08).
CLAUDE_CONFIG_DIR="$MS_HOME/cfg" ms_run "$MS_HOOK" "$(ms_write "$MS_HOME/cfg/projects/-y/memory/config-note.md")"
assert_eq "$ms_rc$(ms_pushed wait)" "0yes" "a Write into \$CLAUDE_CONFIG_DIR/projects/<slug>/memory pushes"
ms_note "$MS_PROF/-x/notes/not-memory.md"
ms_run "$MS_HOOK" "$(ms_write "$MS_PROF/-x/notes/not-memory.md")"
assert_eq "$(ms_pushed)" "no" "a Write beside memory/ in a profile's project does not push"
ms_note "$MS_PROF/-x/sub/memory/too-deep.md"
ms_run "$MS_HOOK" "$(ms_write "$MS_PROF/-x/sub/memory/too-deep.md")"
assert_eq "$(ms_pushed)" "no" "nor does a memory/ one level too deep"
ms_run "$MS_HOOK" '{"tool_name":"Bash","tool_input":{"command":"rm ~/.claude-profiles/p1/projects/-x/memory/old.md"}}'
assert_eq "$ms_rc$(ms_pushed wait)" "0yes" "a Bash call into a profile's project memory pushes"
# Observed, not claimed: without the profile dirs in is_project_memory's list,
# a profile's memory is not pushed.
MS_MUT2="$MS_HOME/memory-sync.no-profiles.sh"
python3 - "$MS_HOOK" "$MS_MUT2" <<'PY'
import sys
src = open(sys.argv[1]).read()
old = '${CLAUDE_CONFIG_DIR:+"$CLAUDE_CONFIG_DIR/projects"} \\\n           "$HOME"/.claude-profiles/*/projects; do'
open(sys.argv[2], "w").write(src.replace(old, "; do") if src.count(old) == 1 else src)
PY
ms_note "$MS_PROF/-x/memory/mutant-note.md"
if cmp -s "$MS_HOOK" "$MS_MUT2" || ! bash -n "$MS_MUT2"; then
  fail "mutation: the profile projects dirs were found to remove" "anchor missing or mutant unparsable"
else
  ms_run "$MS_MUT2" "$(ms_write "$MS_PROF/-x/memory/mutant-note.md")"
  if [[ "$ms_rc$(ms_pushed)" == "0no" ]]; then
    pass "mutation: without the profile dirs a profile's memory is not pushed"
  else
    fail "mutation: without the profile dirs a profile's memory is not pushed" "rc=$ms_rc pushed=$(ms_pushed)"
  fi
fi
rm -rf "$MS_HOME"

# ─── post-tool-use-failure: the hint follows the error, not the tool ──
# Until 2026-11-09 every Read failure got "File not found … use Glob", so a
# Read refused for its size was sent looking for a file that exists, with a
# tool a restricted session may lack. Half the cases below are red against
# that version; the rest pin what it already got right.
section "post-tool-use-failure.sh answers the error it was given"
PTF_HOOK="$REPO_ROOT/configs/hooks/post-tool-use-failure.sh"
PTF_FILE="$TMP_ROOT/ptf-big.md"; printf 'line\n' > "$PTF_FILE"
# ptf <tool> <file_path> <error> → the additionalContext the hook returns
ptf() {
  jq -n --arg t "$1" --arg f "$2" --arg e "$3" \
    '{hook_event_name:"PostToolUseFailure",tool_name:$t,tool_input:{file_path:$f},error:$e,is_interrupt:false}' \
    | (cd "$TMP_ROOT" && bash "$PTF_HOOK") 2>/dev/null \
    | jq -r '.hookSpecificOutput.additionalContext // empty' 2>/dev/null
}
PTF_OUT=$(ptf Read "$PTF_FILE" "File content (29539 tokens) exceeds maximum allowed tokens (25000). Please use offset and limit parameters to read specific portions of the file.")
assert_contains "$PTF_OUT" "offset and limit" "Read over the token limit: told to read it in parts"
assert_not_contains "$PTF_OUT" "File not found" "and not told the file is missing"
PTF_OUT=$(ptf Read "$TMP_ROOT/nope/missing.md" "File does not exist. Note: your current working directory is /x.")
assert_contains "$PTF_OUT" "File not found: $TMP_ROOT/nope/missing.md" "Read of a missing file: told it is missing"
assert_contains "$PTF_OUT" "find . -name 'missing.md' through Bash" "and given a search that needs no Glob tool"
PTF_OUT=$(ptf Read "$TMP_ROOT" "EISDIR: illegal operation on a directory, read")
assert_contains "$PTF_OUT" "is a directory, not a file" "Read of a directory: told so"
PTF_OUT=$(ptf Read "$PTF_FILE" "")
assert_contains "$PTF_OUT" "File not found" "no error field (an older Claude Code): the not-found hint, as before"
PTF_OUT=$(ptf Read "$PTF_FILE" "Some error this hook has never seen")
assert_eq "$PTF_OUT" "" "an unrecognised Read error gets no hint rather than a wrong one"
PTF_OUT=$(ptf Edit "$PTF_FILE" "File has not been read yet. Read it first before writing to it.")
assert_contains "$PTF_OUT" "Read $PTF_FILE (again), then retry" "Edit before Read: told to read first"
assert_not_contains "$PTF_OUT" "old_string not found" "and not blamed on old_string"
PTF_OUT=$(ptf Edit "$PTF_FILE" "Found 3 matches of the string to replace, but replace_all is false.")
assert_contains "$PTF_OUT" "occurs more than once" "Edit with an ambiguous old_string: told to make it unique"
PTF_OUT=$(ptf Edit "$PTF_FILE" "String to replace not found in file.")
assert_contains "$PTF_OUT" "old_string not found verbatim" "Edit whose old_string is absent: the existing hint"
PTF_OUT=$(ptf Edit "$TMP_ROOT/nope/missing.md" "File does not exist.")
assert_contains "$PTF_OUT" "File not found or path invalid" "Edit of a missing file: told the path is wrong"

# ─── post-tool-use-failure: each hint once per thread ────────────────
# 845 of the 1,788 Bash hints delivered 2026-10-20 → 10-26 repeated, byte for
# byte, one the same thread already had. A repeat is dropped; a subagent, a
# changed hint and a call without session_id still get theirs.
section "post-tool-use-failure says each hint once per thread"
FAIL_HOOK="$REPO_ROOT/configs/hooks/post-tool-use-failure.sh"
FH_RT="$TMP_ROOT/fh-rt"; FH_CWD="$TMP_ROOT/fh-cwd"; mkdir -p "$FH_CWD"
fh() { (cd "$FH_CWD" && printf '%s' "$1" | CLADE_RUNTIME_DIR="$FH_RT" bash "$FAIL_HOOK" 2>/dev/null); }
FH_BASH='{"tool_name":"Bash","tool_input":{"command":"false"},"session_id":"'"$SID_A"'"}'
FH_1=$(fh "$FH_BASH"); FH_2=$(fh "$FH_BASH")
assert_eq "$(jq -r '.hookSpecificOutput.hookEventName' <<< "$FH_1" 2>/dev/null)" "PostToolUseFailure" \
  "the first Bash failure gets its hint"
assert_eq "$FH_2" "" "the identical hint is not sent to the same thread again"
FH_SUB=$(fh '{"tool_name":"Bash","tool_input":{"command":"false"},"session_id":"'"$SID_A"'","agent_id":"agent-x"}')
assert_contains "$FH_SUB" "Bash failure recovery hints" "a subagent has its own context and still gets it"
fh '{"tool_name":"Read","tool_input":{"file_path":"/nope/a.py"},"session_id":"'"$SID_A"'"}' >/dev/null
FH_B=$(fh '{"tool_name":"Read","tool_input":{"file_path":"/nope/b.py"},"session_id":"'"$SID_A"'"}')
assert_contains "$FH_B" "/nope/b.py" "a hint that changed is sent"
fh '{"tool_name":"Bash","tool_input":{"command":"false"}}' >/dev/null
FH_N=$(fh '{"tool_name":"Bash","tool_input":{"command":"false"}}')
assert_contains "$FH_N" "Bash failure recovery hints" "without a session_id it fails open and repeats"

# ─── Summary ─────────────────────────────────────────────────────────

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
if [[ $TESTS_FAILED -eq 0 ]]; then
  echo -e "  ${GREEN}ALL PASSED${NC} ($TESTS_PASSED/$TESTS_RUN)"
else
  echo -e "  ${RED}$TESTS_FAILED FAILED${NC} / $TESTS_PASSED passed / $TESTS_RUN total"
fi
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

exit "$TESTS_FAILED"
