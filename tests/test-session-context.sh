#!/usr/bin/env bash
# test-session-context.sh — SessionStart context-budget tests, split out of
# tests/test-hooks.sh when the combined file crossed the 1500-line rule.
#
#   session-context.sh      SessionStart context BUDGET: rules tail, whole
#                           lines, drop notice, file caps, ceiling warning,
#                           conversation-mode projects
#
# Every path is redirected to throwaway dirs under /tmp; the real ~/.claude is
# never touched. No API calls.
#
# Usage:
#   bash tests/test-session-context.sh        # Run all tests
#   bash tests/test-session-context.sh -v     # Verbose mode

set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SESSION_CONTEXT="$REPO_ROOT/configs/hooks/session-context.sh"

# ─── Test framework (mirrors tests/test-hooks.sh) ────────────────────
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
# assert_line <haystack> <line> <msg> — one line of the payload is exactly <line>:
# the title, and nothing after it on that line.
assert_line() {
  local haystack="$1" line="$2" msg="$3"
  if grep -qxF -- "$line" <<< "$haystack"; then pass "$msg"
  else fail "$msg" "no line equal to '$line'"; fi
}
assert_contains() {
  local haystack="$1" needle="$2" msg="$3"
  if grep -qF -- "$needle" <<< "$haystack"; then pass "$msg"
  else
    fail "$msg" "output does not contain '$needle'"
    [[ "$VERBOSE" == "-v" ]] && echo "    output: $(head -8 <<< "$haystack")"
  fi
}
assert_not_contains() {
  local haystack="$1" needle="$2" msg="$3"
  if grep -qF -- "$needle" <<< "$haystack"; then
    fail "$msg" "output unexpectedly contains '$needle'"
    [[ "$VERBOSE" == "-v" ]] && echo "    output: $(head -8 <<< "$haystack")"
  else pass "$msg"; fi
}

# The backlog line's label, once. Every presence check below and the two
# absence checks share it, so a relabel cannot leave an absence check passing
# on a string the hook no longer prints.
NEXT_LABEL='Next TODO (backlog, not the current task):'

if ! command -v jq >/dev/null 2>&1; then
  echo "jq not found — skipping (CI installs jq)"; exit 0
fi

# ─── Sandbox ─────────────────────────────────────────────────────────
TMP_ROOT="$(mktemp -d /tmp/clade-session-context-test-XXXXXX)"
case "$TMP_ROOT" in
  /tmp/clade-session-context-test-*) : ;;
  *) echo "FATAL: sandbox '$TMP_ROOT' is not under /tmp — aborting"; exit 1 ;;
esac
trap 'rm -rf "$TMP_ROOT"' EXIT
export HOME="$TMP_ROOT/home"
mkdir -p "$HOME/.claude"

# ─── session-context.sh — SessionStart context budget ────────────────
# A real 2026-09-02 injection measured 24,057 chars, 82.7% of it the
# correction-rules block (`tail -25` of a file with no byte cap). The 20KB
# skill catalog deleted in 8406ed4 pushed hook output past the harness inline
# limit (30.8KB) and the WHOLE additionalContext was silently written to a file
# instead of entering context. These assertions are what keeps that measured.

section "session-context.sh — context budget"

BUDGET_HOME="$TMP_ROOT/budget-home"
mkdir -p "$BUDGET_HOME/.claude/corrections"
# Freeze the audit clock: run_auto_audit rewrites rules.md when .last-audit is
# stale, which would make every assertion below depend on wall time.
touch "$BUDGET_HOME/.claude/corrections/.last-audit"
GRULES="$BUDGET_HOME/.claude/corrections/rules.md"

BPROJ="$TMP_ROOT/budget-proj"
mkdir -p "$BPROJ"
git -C "$BPROJ" init -q -b main . >/dev/null 2>&1
git -C "$BPROJ" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init >/dev/null 2>&1

ctx() {  # extra env as KEY=VAL args
  echo '{}' | env "$@" HOME="$BUDGET_HOME" CLAUDE_PROJECT_DIR="$BPROJ" \
    bash "$SESSION_CONTEXT" | jq -r '.hookSpecificOutput.additionalContext // empty'
}

# 200 rules × ~500 bytes ≈ 100KB. Each ends in a unique sentinel so a
# mid-sentence cut is detectable.
: > "$GRULES"
for i in $(seq -w 1 200); do
  printf -- '- [2026-09-01] domain-%s (edge-case): %s #RULE-%s-END\n' \
    "$i" "$(head -c 440 < /dev/zero | tr '\0' 'x')" "$i" >> "$GRULES"
done

OUT=$(ctx CLADE_X=1)
assert_eq "$?" "0" "session-context exits 0 with a 100KB rules file"

# BUDGET HOLDS — without the fix this is ~24,000 and the assertion fails by an
# order of magnitude.
if [[ ${#OUT} -lt 12000 ]]; then
  pass "a 100KB rules.md yields an injection under 12,000 chars (${#OUT})"
else
  fail "a 100KB rules.md yields an injection under 12,000 chars" "got ${#OUT}"
fi

# WHOLE LINES ONLY: every rule that starts also ends. A byte cut would leave a
# started rule with no sentinel.
starts=$(grep -o -- '- \[2026-09-01\] domain-[0-9]*' <<< "$OUT" | wc -l | tr -d ' ')
ends=$(grep -o '#RULE-[0-9]*-END' <<< "$OUT" | wc -l | tr -d ' ')
assert_eq "$ends" "$starts" "every emitted rule is a whole line (no mid-rule byte cut)"
[[ "$ends" -gt 0 ]] \
  && pass "the budget keeps at least one rule ($ends kept)" \
  || fail "the budget keeps at least one rule" "kept none"

# NEWEST KEPT: recency is the whole point of a tail.
assert_contains "$OUT" "#RULE-200-END" "the newest rule survives the budget"
if grep -q '#RULE-001-END' <<< "$OUT"; then
  fail "the oldest rule is dropped" "RULE-001 is still injected"
else
  pass "the oldest rule is dropped"
fi

# DROP NOTICE, with the count and the tool that fixes the cause.
notice=$(grep -oE '\([0-9]+ older rules not shown[^)]*\)' <<< "$OUT" | head -1)
if [[ -n "$notice" ]]; then
  pass "the dropped rules are reported, not silently discarded"
else
  fail "the dropped rules are reported, not silently discarded" "no notice in output"
fi
assert_contains "$notice" "/audit" "the drop notice names the tool that fixes the cause"
dropped=$(sed -E 's/^\(([0-9]+).*/\1/' <<< "$notice")
assert_eq "$dropped" "$(( 200 - ends ))" "the reported drop count matches what was withheld"

# ENV OVERRIDE is wired (settings/wiring is the failure pattern this repo keeps hitting).
OUT_SMALL=$(ctx CLADE_RULES_BUDGET_BYTES=800)
small_ends=$(grep -o '#RULE-[0-9]*-END' <<< "$OUT_SMALL" | wc -l | tr -d ' ')
if [[ "$small_ends" -lt "$ends" && "$small_ends" -gt 0 ]]; then
  pass "CLADE_RULES_BUDGET_BYTES=800 shrinks the block ($ends → $small_ends rules)"
else
  fail "CLADE_RULES_BUDGET_BYTES=800 shrinks the block" "$ends → $small_ends"
fi

# NO NOTICE WHEN IT FITS, and every rule is verbatim.
: > "$GRULES"
for i in 1 2 3; do
  printf -- '- [2026-09-01] tiny-%s (edge-case): short rule %s #RULE-00%s-END\n' "$i" "$i" "$i" >> "$GRULES"
done
OUT=$(ctx CLADE_X=1)
if grep -q 'older rules not shown' <<< "$OUT"; then
  fail "no drop notice when everything fits" "notice present with only 3 rules"
else
  pass "no drop notice when everything fits"
fi
for i in 1 2 3; do
  assert_contains "$OUT" "#RULE-00$i-END" "small rules.md is injected in full (rule $i)"
done

# BOTH SOURCES REPRESENTED: the project file must not starve the global one.
mkdir -p "$BPROJ/.claude/corrections"
touch "$BPROJ/.claude/corrections/.last-audit"
: > "$GRULES"
: > "$BPROJ/.claude/corrections/rules.md"
for i in $(seq -w 1 60); do
  printf -- '- [2026-09-01] g-%s (edge-case): %s #RULE-%s-END\n' \
    "$i" "$(head -c 440 < /dev/zero | tr '\0' 'g')" "$i" >> "$GRULES"
  printf -- '- [2026-09-01] p-%s (edge-case): %s #PROJ-%s-END\n' \
    "$i" "$(head -c 440 < /dev/zero | tr '\0' 'p')" "$i" >> "$BPROJ/.claude/corrections/rules.md"
done
OUT=$(ctx CLADE_X=1)
assert_contains "$OUT" "#PROJ-60-END" "the newest project rule is injected"
assert_contains "$OUT" "#RULE-60-END" "the global file is not starved to zero by the project half"

# HANDOFF CAP: an unbounded handoff was the next overflow waiting to happen.
# The /pickup imperative is appended AFTER the body, so it must survive.
mkdir -p "$BPROJ/.claude"
head -c 40000 < /dev/zero | tr '\0' 'y' > "$BPROJ/.claude/handoff-2026-09-02.md"
printf '\nHANDOFF-TAIL-SENTINEL\n' >> "$BPROJ/.claude/handoff-2026-09-02.md"
OUT=$(ctx CLADE_X=1)
if [[ ${#OUT} -lt 12000 ]]; then
  pass "a 40KB handoff stays inside the ceiling (${#OUT} chars)"
else
  fail "a 40KB handoff stays inside the ceiling" "got ${#OUT}"
fi
assert_contains "$OUT" "/pickup" "the /pickup imperative survives handoff truncation"
assert_contains "$OUT" "truncated:" "truncation is marked, not silent"
if grep -q 'HANDOFF-TAIL-SENTINEL' <<< "$OUT"; then
  fail "the handoff body is actually capped" "the 40KB tail was injected in full"
else
  pass "the handoff body is actually capped"
fi
rm -f "$BPROJ/.claude/handoff-2026-09-02.md"

# COMPACT SNAPSHOT: one that records no task is orientation, not "resume from
# here". 25 of 25 field snapshots (2026-09-18 → 10-26) recorded none, so a new
# session within 2h of another's compaction was told to resume a TODO backlog.
printf '# Pre-compact State: x\n\n## Current Task\n(none recorded — this snapshot carries no task)\n\n## Open TODO Items (backlog, not the current task)\n- [ ] COMPACT-BACKLOG-SENTINEL\n' \
  > "$BPROJ/.claude/compact-state.md"
OUT=$(ctx CLADE_X=1)
assert_contains "$OUT" "COMPACT-BACKLOG-SENTINEL" "a fresh compact snapshot is still loaded"
assert_contains "$OUT" "it records no task" "a snapshot with no recorded task is framed as orientation"
assert_not_contains "$OUT" "resume from here" "and is not framed as work to resume"
printf '# Pre-compact State: x\n\n## Current Task\nShip GOAL-42\n' > "$BPROJ/.claude/compact-state.md"
OUT=$(ctx CLADE_X=1)
assert_contains "$OUT" "resume from here" "control: a snapshot that records a task still says resume"
rm -f "$BPROJ/.claude/compact-state.md"

# CEILING WARNING: warn, never truncate — the guidance blocks are appended last.
OUT=$(ctx CLADE_CTX_CEILING_BYTES=100)
assert_contains "$OUT" "over the 100 budget" "an over-ceiling payload says so"
assert_contains "$OUT" "Close the loop" "the ceiling warning does not truncate the trailing sections"
# First, not last: past 10,000 characters Claude Code shows a 2,000-character
# preview, and a notice at the end was the first thing it dropped.
assert_contains "$(head -1 <<< "$OUT")" "(session-context:" "the over-ceiling notice is the first line"

# CONVERSATION MODE: a repository that is a conversation, not a codebase,
# declares it with .claude/conversation-mode. It keeps its own lessons and the
# language rule and loses the engineering scaffolding, other projects' rules and
# automatic promotion. Measured on one such repository before the marker
# existed: 103 promoted rules (90,172 chars) loaded into every chat.
section "session-context.sh — conversation-mode projects"
printf -- '- [2026-09-01] g-1 (edge-case): a global engineering rule #GLOBAL-RULE-END\n' > "$GRULES"
# Ten rules: run_auto_audit does nothing below ten (auto-audit.sh, count_rules).
: > "$BPROJ/.claude/corrections/rules.md"
for i in $(seq -w 1 10); do
  printf -- '- [2020-01-01] p-old-%s (deploy-gap): an old project lesson #PROJECT-RULE-END\n' "$i" \
    >> "$BPROJ/.claude/corrections/rules.md"
done
rm -f "$BPROJ/.claude/corrections/.last-audit"   # the project audit is due
printf '# proj\n' > "$BPROJ/CLAUDE.md"
printf 'Tailscale IP: 100.64.0.99\n' > "$BUDGET_HOME/.claude/.env-fingerprint"   # fresh cache
touch "$BPROJ/.claude/conversation-mode"
OUT=$(ctx CLADE_X=1)
assert_contains "$OUT" "#PROJECT-RULE-END" "conversation mode keeps the project's own lessons"
assert_contains "$OUT" "same language the user writes in" "conversation mode keeps the language rule"
if grep -qxF "$BPROJ" "$BUDGET_HOME/.claude/private-projects" 2>/dev/null; then
  pass "conversation mode registers the project as private for sync-push"
else
  fail "conversation mode registers the project as private for sync-push" "not in ~/.claude/private-projects"
fi
for absent in "#GLOBAL-RULE-END" "Model guide" "Close the loop" "Recommended workflow" "Environment Fingerprint"; do
  if grep -qF "$absent" <<< "$OUT"; then
    fail "conversation mode leaves out: $absent" "still injected"
  else
    pass "conversation mode leaves out: $absent"
  fi
done
if grep -q 'Auto-Promoted Rules' "$BPROJ/CLAUDE.md"; then
  fail "conversation mode does not promote project rules into CLAUDE.md" "CLAUDE.md gained the block"
else
  pass "conversation mode does not promote project rules into CLAUDE.md"
fi
# Control: the same tree without the marker gets all of it back, so the
# assertions above cannot pass because the sections were simply absent.
rm -f "$BPROJ/.claude/conversation-mode"
OUT=$(ctx CLADE_X=1)
assert_contains "$OUT" "#GLOBAL-RULE-END" "control: without the marker, other projects' rules are injected"
assert_contains "$OUT" "Close the loop" "control: without the marker, the engineering guidance is back"
assert_contains "$OUT" "Environment Fingerprint" "control: without the marker, the host fingerprint is back"
assert_contains "$OUT" "#PROJECT-RULE-END" "control: existing project rules stay readable"
if [[ "$(cat "$BPROJ/CLAUDE.md")" == "# proj" && ! -f "$BPROJ/.claude/corrections/.last-audit" ]]; then
  pass "legacy project rules stay read-only even when the audit would be due"
else
  fail "legacy project rules stay read-only" "project instructions or audit marker changed"
fi

# shellcheck source=SCRIPTDIR/lib/session-todo.sh
source "$REPO_ROOT/tests/lib/session-todo.sh"

# ─── What the model reads: line breaks and the auto-pull notice ──────
# Every assertion above is a substring match, which passes whether sections are
# separated by a newline or by the two characters backslash and n — the shape
# 131 of 155 real SessionStart payloads had (2026-11-02). And the auto-pull
# notice was overwritten by the "Recent commits" assignment in every repository
# with a commit, so no test that used a repo with commits could have seen it.
# Both cases below fail against the pre-2026-11-02 hook.
section "session-context.sh — what the model reads"
PULL_REMOTE="$TMP_ROOT/pull-remote.git"
PULL_UP="$TMP_ROOT/pull-upstream"
PULL_PROJ="$TMP_ROOT/pull-proj"
gitq() { git -c user.email=t@t -c user.name=t -c init.defaultBranch=main "$@" >/dev/null 2>&1; }
gitq init -q --bare "$PULL_REMOTE"
gitq init -q "$PULL_UP"
gitq -C "$PULL_UP" commit -q --allow-empty -m "first upstream commit"
gitq -C "$PULL_UP" push -q "$PULL_REMOTE" HEAD:refs/heads/main
gitq clone -q -b main "$PULL_REMOTE" "$PULL_PROJ"
gitq -C "$PULL_UP" commit -q --allow-empty -m "PULLED-COMMIT-SENTINEL"
gitq -C "$PULL_UP" push -q "$PULL_REMOTE" HEAD:refs/heads/main

if [[ "$(git -C "$PULL_PROJ" rev-parse --abbrev-ref '@{u}' 2>/dev/null)" != "origin/main" ]]; then
  fail "fixture: a clean clone tracking a remote one commit ahead" "no upstream — setup failed, cases below skipped"
else
  printf 'Tailscale IP: 100.64.0.99\n' > "$BUDGET_HOME/.claude/.env-fingerprint"   # fresh cache, no host probes
  OUT=$(echo '{}' | env HOME="$BUDGET_HOME" CLAUDE_PROJECT_DIR="$PULL_PROJ" \
    bash "$SESSION_CONTEXT" | jq -r '.hookSpecificOutput.additionalContext // empty')
  rm -f "$BUDGET_HOME/.claude/.env-fingerprint"
  assert_contains "$OUT" "Auto-pulled 1 new commit(s) from origin/main" \
    "the auto-pull notice survives the Recent commits section"
  assert_contains "$OUT" "PULLED-COMMIT-SENTINEL" "the pulled commit is listed"
  if grep -qF '\n' <<< "$OUT"; then
    fail "sections are separated by real line breaks" \
      "$(grep -oF '\n' <<< "$OUT" | wc -l | tr -d ' ') literal backslash-n sequences delivered"
  else
    pass "sections are separated by real line breaks (no literal backslash-n)"
  fi
  if grep -qx 'Recent commits:' <<< "$OUT"; then
    pass "a section header occupies its own line"
  else
    fail "a section header occupies its own line" "no line equal to 'Recent commits:'"
  fi
fi


# ─── Current work: docs/NOW.md, ahead of the backlog ─────────────────
# The repository's pointer file for what is in flight. Red against the hook
# before it, which read no such file and printed the backlog head as a bare
# "Next TODO:".
section "session-context.sh — current work (docs/NOW.md)"

NOW_HOME="$TMP_ROOT/now-home"
NOW_PROJ="$TMP_ROOT/now-proj"
mkdir -p "$NOW_HOME/.claude" "$NOW_PROJ/.claude" "$NOW_PROJ/docs" "$NOW_PROJ/sub/.claude"
touch "$NOW_PROJ/.claude/conversation-mode" "$NOW_PROJ/sub/.claude/conversation-mode"
git -C "$NOW_PROJ" init -q -b main . >/dev/null 2>&1
nowgit() { git -C "$NOW_PROJ" -c user.email=t@t -c user.name=t "$@" >/dev/null 2>&1; }
now_ctx() {  # [dir] [KEY=VAL ...]
  local dir="${1:-$NOW_PROJ}"; shift || true
  echo '{}' | env "$@" HOME="$NOW_HOME" CLAUDE_PROJECT_DIR="$dir" \
    bash "$SESSION_CONTEXT" | jq -r '.hookSpecificOutput.additionalContext // empty'
}
nowgit commit -q --allow-empty -m init
printf -- '- [ ] 🟠 Backlog item the session did not ask for\n' > "$NOW_PROJ/TODO.md"

OUT=$(now_ctx)
assert_not_contains "$OUT" "## Current work" "no current-work file, no current-work section"

printf '# Now\n\n| Workstream | Owner |\n|---|---|\n| NOW-SENTINEL ship the fix | alex |\n' > "$NOW_PROJ/docs/NOW.md"
OUT=$(now_ctx)
assert_line "$OUT" "## Current work — docs/NOW.md (not committed yet)" \
  "an uncommitted docs/NOW.md is injected under a header saying so"
assert_contains "$OUT" "| NOW-SENTINEL ship the fix | alex |" "its content is delivered"
assert_contains "$OUT" "Everything else this session reads is reference, roadmap or history." \
  "the header says what the rest of the context is"

nowgit add docs/NOW.md TODO.md
nowgit commit -q -m "current work"
OUT=$(now_ctx)
assert_line "$OUT" "## Current work — docs/NOW.md (last changed $(git -C "$NOW_PROJ" log -1 --format=%cs))" \
  "a committed docs/NOW.md is dated by its last commit"
assert_not_contains "$OUT" "has not changed for" "a fresh file carries no staleness note"
NOW_AT=$(grep -n '^## Current work' <<< "$OUT" | head -1 | cut -d: -f1)
NEXT_AT=$(grep -nF "$NEXT_LABEL" <<< "$OUT" | head -1 | cut -d: -f1)
if [[ -n "$NOW_AT" && -n "$NEXT_AT" && "$NOW_AT" -lt "$NEXT_AT" ]]; then
  pass "current work comes before the backlog line"
else
  fail "current work comes before the backlog line" "current work at line '${NOW_AT}', backlog at '${NEXT_AT}'"
fi

OUT=$(now_ctx "$NOW_PROJ/sub")
assert_contains "$OUT" "NOW-SENTINEL ship the fix" "a session started in a subdirectory finds it at the repository root"

printf '# Now\n\n| NOW-STALE-SENTINEL | alex |\n' > "$NOW_PROJ/docs/NOW.md"
nowgit add docs/NOW.md
GIT_COMMITTER_DATE="@$(( $(date +%s) - 30 * 86400 )) +0000" nowgit commit -q -m "a month-old update"
OUT=$(now_ctx)
assert_contains "$OUT" "(docs/NOW.md has not changed for 30 days: confirm it with the user before relying on it.)" \
  "a file unchanged for 30 days carries a staleness note"
OUT=$(now_ctx "$NOW_PROJ" CLADE_NOW_STALE_DAYS=45)
assert_not_contains "$OUT" "has not changed for" "CLADE_NOW_STALE_DAYS moves the threshold"

{ printf '# Now\n'; for i in $(seq 1 40); do printf '| workstream %02d | owner |\n' "$i"; done
  printf 'NOW-TAIL-SENTINEL\n'; } > "$NOW_PROJ/docs/NOW.md"
OUT=$(now_ctx "$NOW_PROJ" CLADE_NOW_BUDGET_BYTES=200)
assert_contains "$OUT" "truncated: 200 of" "a file past its budget is cut with a marker"
assert_not_contains "$OUT" "NOW-TAIL-SENTINEL" "and its tail is not delivered"

mv "$NOW_PROJ/docs/NOW.md" "$NOW_PROJ/docs/NOW.md.off"
printf '# Now\n\n| ROOT-NOW-SENTINEL | alex |\n' > "$NOW_PROJ/NOW.md"
OUT=$(now_ctx)
assert_contains "$OUT" "## Current work — NOW.md (" "NOW.md at the root is the fallback"
assert_contains "$OUT" "ROOT-NOW-SENTINEL" "and its content is delivered"
mv "$NOW_PROJ/docs/NOW.md.off" "$NOW_PROJ/docs/NOW.md"
OUT=$(now_ctx)
assert_contains "$OUT" "## Current work — docs/NOW.md (" "docs/NOW.md wins when both exist"
assert_not_contains "$OUT" "ROOT-NOW-SENTINEL" "and the root file is not delivered beside it"

# ─── A pull the hook cannot make names a stale checkout ──────────────
# The old notice said only "skipped auto-pull", and announced "Auto-pulled"
# when a fast-forward failed. Both cases are red against it.
section "session-context.sh — a skipped or failed pull names a stale checkout"

ST_ROOT="$TMP_ROOT/stale"
ST_HOME="$ST_ROOT/home"
mkdir -p "$ST_HOME/.claude"
sgit() { git -c user.email=t@t -c user.name=t -c init.defaultBranch=main "$@" >/dev/null 2>&1; }
sgit init -q --bare "$ST_ROOT/remote.git"
sgit init -q "$ST_ROOT/upstream"
printf 'base\n' > "$ST_ROOT/upstream/tracked.txt"
sgit -C "$ST_ROOT/upstream" add tracked.txt
sgit -C "$ST_ROOT/upstream" commit -q -m "base commit"
sgit -C "$ST_ROOT/upstream" push -q "$ST_ROOT/remote.git" HEAD:refs/heads/main
sgit clone -q -b main "$ST_ROOT/remote.git" "$ST_ROOT/dirty"
sgit clone -q -b main "$ST_ROOT/remote.git" "$ST_ROOT/diverged"
sgit -C "$ST_ROOT/upstream" commit -q --allow-empty -m "UPSTREAM-ONLY-SENTINEL"
sgit -C "$ST_ROOT/upstream" push -q "$ST_ROOT/remote.git" HEAD:refs/heads/main
# Four local changes, so the list of paths is cut at three.
printf 'local edit\n' >> "$ST_ROOT/dirty/tracked.txt"
for f in a b c; do printf 'x\n' > "$ST_ROOT/dirty/untracked-$f.txt"; done
# A clean tree with a commit its upstream does not have.
sgit -C "$ST_ROOT/diverged" commit -q --allow-empty -m "local-only commit"
st_ctx() {
  printf 'Tailscale IP: 100.64.0.99\n' > "$ST_HOME/.claude/.env-fingerprint"   # fresh cache, no host probes
  echo '{}' | env HOME="$ST_HOME" CLAUDE_PROJECT_DIR="$1" \
    bash "$SESSION_CONTEXT" | jq -r '.hookSpecificOutput.additionalContext // empty'
}

if [[ "$(git -C "$ST_ROOT/dirty" rev-parse --abbrev-ref '@{u}' 2>/dev/null)" != "origin/main" ]]; then
  fail "fixture: clones tracking a remote one commit ahead" "no upstream — setup failed, cases below skipped"
else
  OUT=$(st_ctx "$ST_ROOT/dirty")
  assert_contains "$OUT" "⚠ STALE CHECKOUT: HEAD ($(git -C "$ST_ROOT/dirty" log -1 --format=%cs)) is 1 commit(s) behind origin/main." \
    "a dirty checkout behind its upstream is named stale, with its HEAD date"
  assert_contains "$OUT" "The auto-pull was skipped: local changes are present (tracked.txt, untracked-a.txt, untracked-b.txt, and 1 more)." \
    "it names the first three local changes and counts the rest"
  assert_contains "$OUT" "Tell the user before relying on files here" "it says what to do about it"
  assert_not_contains "$OUT" "Auto-pulled" "nothing claims a pull"
  assert_eq "$(git -C "$ST_ROOT/dirty" log -1 --format=%s)" "base commit" "the dirty checkout is not pulled"

  OUT=$(st_ctx "$ST_ROOT/diverged")
  assert_contains "$OUT" "⚠ STALE CHECKOUT: HEAD (" "a diverged checkout is named stale"
  assert_contains "$OUT" "The auto-pull was skipped: the fast-forward failed (" "with the failed fast-forward as the reason"
  assert_not_contains "$OUT" "Auto-pulled" "a failed fast-forward is not announced as a pull"
fi

# ─── A handoff is one session's snapshot ─────────────────────────────
# It used to end "IMPORTANT: Before doing anything else, run /pickup ... Do NOT
# start new work until pickup completes", whatever the new request was.
section "session-context.sh — a handoff is a snapshot, not an order"

HO_PROJ="$TMP_ROOT/handoff-proj"
mkdir -p "$HO_PROJ/.claude"
touch "$HO_PROJ/.claude/conversation-mode"
git -C "$HO_PROJ" init -q -b main . >/dev/null 2>&1
hogit() { git -C "$HO_PROJ" -c user.email=t@t -c user.name=t "$@" >/dev/null 2>&1; }
HO_T=$(date +%s)
GIT_COMMITTER_DATE="@$(( HO_T - 3600 )) +0000" hogit commit -q --allow-empty -m "before the handoff"
printf '# Handoff\n## Now\nPR #9 is open (HANDOFF-SENTINEL)\n' > "$HO_PROJ/.claude/handoff-2026-01-01-0000.md"
# Two commits dated after the file was written: the work that landed since.
GIT_COMMITTER_DATE="@$(( HO_T + 60 )) +0000" hogit commit -q --allow-empty -m "after the handoff 1"
GIT_COMMITTER_DATE="@$(( HO_T + 120 )) +0000" hogit commit -q --allow-empty -m "after the handoff 2"
OUT=$(echo '{}' | env HOME="$NOW_HOME" CLAUDE_PROJECT_DIR="$HO_PROJ" \
  bash "$SESSION_CONTEXT" | jq -r '.hookSpecificOutput.additionalContext // empty')
assert_contains "$OUT" "HANDOFF-SENTINEL" "a fresh handoff is still delivered"
assert_contains "$OUT" "; 2 commit(s) on HEAD since) — a snapshot, not the current state" \
  "its header counts the commits that landed after it was written"
assert_contains "$OUT" 'If the user'"'"'s request continues this work, run `/pickup` first; if it does not, leave the handoff alone.' \
  "/pickup is conditional on the request"
assert_contains "$OUT" "check every PR and branch it names" "it asks for the PRs and branches it names to be checked"
assert_not_contains "$OUT" "Do NOT start new work" "it no longer forbids new work until /pickup completes"

# ─── Decisions of record ─────────────────────────────────────────────
# A question the owner closed lived in one repository's memory, so a session in
# another repository asked it again (14 re-raises over 8 repositories, measured
# 2026-12-07). ~/.claude/decisions-of-record.md is one ledger for all of them;
# the hook injects only the lines whose scope is `global` or names the session
# directory or a directory above it, in at most 600 bytes. The vendor names and
# paths below are synthetic.
section "session-context.sh — decisions of record"
DEC_HOME="$TMP_ROOT/dec-home"
mkdir -p "$DEC_HOME/.claude/corrections"
touch "$DEC_HOME/.claude/corrections/.last-audit"
DEC_LEDGER="$DEC_HOME/.claude/decisions-of-record.md"
decgit() { git -C "$1" -c user.email=t@t -c user.name=t -c init.defaultBranch=main "${@:2}" >/dev/null 2>&1; }
DEC_PROJ="$DEC_HOME/work/app-one"      # under HOME, so a ~ scope can name it
DEC_SIB="$DEC_HOME/work/app-one-other" # shares app-one as a string prefix
DEC_FAR="$TMP_ROOT/dec-far"            # nothing but `global` names it
for _d in "$DEC_PROJ" "$DEC_SIB" "$DEC_FAR"; do
  mkdir -p "$_d"; decgit "$_d" init -q; decgit "$_d" commit -q --allow-empty -m init
done
mkdir -p "$DEC_PROJ/sub"
# dec_ctx <hook> <dir> [KEY=VAL ...] — the payload for a session opened in <dir>.
dec_ctx() {
  local hook="$1" dir="$2"; shift 2
  echo '{}' | env ${@+"$@"} HOME="$DEC_HOME" CLAUDE_PROJECT_DIR="$dir" bash "$hook" 2>/dev/null \
    | jq -r '.hookSpecificOutput.additionalContext // empty'
}
# dec_block <payload> — the decisions block alone, header to the blank line.
dec_block() { awk '/^## Decisions of record/ { on = 1 } on && /^$/ { exit } on' <<< "$1"; }
dec_bytes() { printf '%s\n' "$1" | LC_ALL=C wc -c | tr -d ' '; }

write_scope_ledger() {
  printf '%s\n' \
    '# Decisions of record — a comment | global | COMMENT-DEC |' \
    '2026-01-01 | global | GLOBAL-DEC | VendorQ, VendorQ Labs' \
    '2026-01-02 | ~/work/app-one | TILDE-DEC |' \
    '2026-01-03 | */elsewhere,  */app-one | GLOB-DEC |' \
    '2026-01-04 | ~/work | PARENT-DEC |' \
    '2026-01-05 | ~/work/app-one/sub | SUBDIR-ONLY-DEC |' \
    '2026-01-06 | ~/work/app-two | OTHER-DEC |' \
    '2026-01-07 | ~/work/app-one-other | SIBLING-DEC |' \
    'someday | global | NODATE-DEC |' \
    '2026-01-08 | global |   |' \
    "2026-01-09 | global | CTRL-DEC$(printf '\033')[31m red |" > "$DEC_LEDGER"
}
write_scope_ledger
OUT=$(dec_ctx "$SESSION_CONTEXT" "$DEC_PROJ")
BLOCK=$(dec_block "$OUT")
assert_contains "$BLOCK" "## Decisions of record" "a matching ledger line brings the block"
assert_contains "$BLOCK" "- 2026-01-01: GLOBAL-DEC (never mention: VendorQ, VendorQ Labs)" "a global decision is injected with its never-mention terms"
assert_contains "$BLOCK" "TILDE-DEC" "a ~ scope naming the session directory matches"
assert_contains "$BLOCK" "GLOB-DEC" "a glob in a comma-separated scope matches"
assert_contains "$BLOCK" "PARENT-DEC" "a scope naming a directory above the session matches"
for _absent in SUBDIR-ONLY-DEC OTHER-DEC SIBLING-DEC COMMENT-DEC NODATE-DEC; do
  assert_not_contains "$OUT" "$_absent" "$_absent is not injected in app-one"
done
assert_not_contains "$BLOCK" "- 2026-01-08:" "a line with an empty decision is skipped"
assert_contains "$BLOCK" "CTRL-DEC" "a decision holding an escape sequence is still shown"
assert_not_contains "$OUT" "$(printf '\033')" "the escape byte itself never reaches the context"
assert_contains "$(dec_ctx "$SESSION_CONTEXT" "$DEC_PROJ/sub")" "SUBDIR-ONLY-DEC" \
  "a session in the scoped subdirectory gets its decision"
OUT_SIB=$(dec_ctx "$SESSION_CONTEXT" "$DEC_SIB")
assert_contains "$OUT_SIB" "SIBLING-DEC" "the sibling project gets its own decision"
assert_not_contains "$OUT_SIB" "TILDE-DEC" "a scope is a directory, not a string prefix: app-one does not match app-one-other"
OUT_FAR=$(dec_ctx "$SESSION_CONTEXT" "$DEC_FAR")
assert_contains "$OUT_FAR" "GLOBAL-DEC" "a project outside every scope still gets the global decisions"
assert_not_contains "$OUT_FAR" "PARENT-DEC" "and none of the scoped ones"
printf '%s\n' '2026-01-06 | ~/work/app-two | OTHER-DEC |' > "$DEC_LEDGER"
assert_not_contains "$(dec_ctx "$SESSION_CONTEXT" "$DEC_PROJ")" "## Decisions of record" "no matching line, no header"
rm -f "$DEC_LEDGER"
assert_not_contains "$(dec_ctx "$SESSION_CONTEXT" "$DEC_PROJ")" "## Decisions of record" "no ledger, no header"

# The cap is BYTES, and the entries are Chinese so a character count would let
# about twice as many through. Newest whole lines first; what does not fit is
# counted, never cut mid-line.
write_cap_ledger() {
  : > "$DEC_LEDGER"
  for _i in $(seq -w 1 40); do
    printf '2026-02-%s | global | 第%s条：这是一个用来测试字节预算的中文决定 #DEC-%s-END |\n' "$_i" "$_i" "$_i" >> "$DEC_LEDGER"
  done
}
write_cap_ledger
BLOCK=$(dec_block "$(dec_ctx "$SESSION_CONTEXT" "$DEC_PROJ")")
_bytes=$(dec_bytes "$BLOCK")
if [[ "$_bytes" -le 600 ]]; then pass "40 decisions inject at most 600 bytes ($_bytes)"
else fail "40 decisions inject at most 600 bytes" "got $_bytes"; fi
_starts=$(grep -c '^- 2026-02-' <<< "$BLOCK"); _ends=$(grep -c -- '-END$' <<< "$BLOCK")
assert_eq "$_ends" "$_starts" "every injected decision is a whole line"
assert_contains "$BLOCK" "#DEC-40-END" "the newest decision is kept"
assert_not_contains "$BLOCK" "#DEC-01-END" "the oldest is dropped first"
assert_contains "$BLOCK" "($(( 40 - _starts )) more not shown: read decisions-of-record.md)" "the dropped count is named"
_big=$(grep -c '^- 2026-02-' <<< "$(dec_block "$(dec_ctx "$SESSION_CONTEXT" "$DEC_PROJ" CLADE_DECISIONS_BUDGET_BYTES=2000)")")
if [[ "$_big" -gt "$_starts" ]]; then pass "CLADE_DECISIONS_BUDGET_BYTES widens the block ($_starts → $_big)"
else fail "CLADE_DECISIONS_BUDGET_BYTES widens the block" "$_starts → $_big"; fi
# A newest line too long for the budget is skipped, not allowed to crowd out
# every older decision.
write_long_ledger() {
  printf '%s\n' '2026-03-01 | global | SHORT-A |' '2026-03-02 | global | SHORT-B |' > "$DEC_LEDGER"
  printf '2026-03-03 | global | LONG %s |\n' "$(head -c 700 < /dev/zero | tr '\0' 'z')" >> "$DEC_LEDGER"
}
write_long_ledger
BLOCK=$(dec_block "$(dec_ctx "$SESSION_CONTEXT" "$DEC_PROJ")")
assert_contains "$BLOCK" "SHORT-A" "an over-long newest line does not hide the older ones"
assert_contains "$BLOCK" "(1 more not shown" "the skipped line is counted"

# A line scoped to this project claims room before the global ones, however
# much newer they are: the seeded ledger lost exactly its one scoped line.
write_priority_ledger() {
  printf '%s\n' '2026-04-01 | ~/work/app-one | SCOPED-OLD-DEC |' > "$DEC_LEDGER"
  for _i in $(seq -w 2 12); do
    printf '2026-04-%s | global | newer global decision number %s, padded to claim room #G%s |\n' "$_i" "$_i" "$_i" >> "$DEC_LEDGER"
  done
}
write_priority_ledger
BLOCK=$(dec_block "$(dec_ctx "$SESSION_CONTEXT" "$DEC_PROJ")")
assert_contains "$BLOCK" "SCOPED-OLD-DEC" "an old scoped decision outranks newer global ones for room"
assert_contains "$BLOCK" "#G12" "the newest global decision fills the room left"
assert_contains "$BLOCK" "more not shown" "the global ones that did not fit are counted"

# The 600 bytes came out of the rules block: the two learned-feedback blocks
# share the 4,000 the rules had alone.
write_rules_100k() {
  : > "$DEC_HOME/.claude/corrections/rules.md"
  for _i in $(seq -w 1 200); do
    printf -- '- [2026-09-01] domain-%s (edge-case): %s\n' "$_i" "$(head -c 440 < /dev/zero | tr '\0' 'x')" \
      >> "$DEC_HOME/.claude/corrections/rules.md"
  done
}
write_rules_100k; write_cap_ledger
rules_bytes() { grep -- '^- \[2026-09-01\]' <<< "$1" | LC_ALL=C wc -c | tr -d ' '; }
OUT=$(dec_ctx "$SESSION_CONTEXT" "$DEC_PROJ")
_rb=$(rules_bytes "$OUT"); _db=$(dec_bytes "$(dec_block "$OUT")")
if [[ "$_rb" -gt 0 && "$_rb" -le 3400 ]]; then pass "the rules block defaults to 3,400 bytes ($_rb)"
else fail "the rules block defaults to 3,400 bytes" "got $_rb"; fi
if [[ $(( _rb + _db )) -le 4000 ]]; then pass "rules and decisions together stay within the old 4,000 ($_rb + $_db)"
else fail "rules and decisions together stay within the old 4,000" "$_rb + $_db"; fi
rm -f "$DEC_HOME/.claude/corrections/rules.md"

# Each guard above, removed from a copy of the hook, must turn its case red. An
# anchor that no longer occurs exactly once is a failure, not a skip.
DEC_MUT="$TMP_ROOT/dec-mut"; mkdir -p "$DEC_MUT"
for _f in "$REPO_ROOT"/configs/hooks/*; do
  [[ "${_f##*/}" == session-context.sh ]] || ln -s "$_f" "$DEC_MUT/${_f##*/}"
done
# dec_mutant <name> <anchor> <replacement> — literal text, exactly once.
dec_mutant() {
  local out="$DEC_MUT/$1"
  MUT_A="$2" MUT_R="$3" awk '
    { buf = buf (NR > 1 ? "\n" : "") $0 }
    END {
      a = ENVIRON["MUT_A"]; r = ENVIRON["MUT_R"]; s = buf; o = ""; n = 0
      while ((i = index(s, a)) > 0) { o = o substr(s, 1, i - 1) r; s = substr(s, i + length(a)); n++ }
      if (n != 1) exit 3
      printf "%s\n", o s
    }' "$SESSION_CONTEXT" > "$out" || return 1
  printf '%s' "$out"
}
dec_lost() { fail "mutation '$1': its anchor no longer matches session-context.sh exactly once"; }

write_scope_ledger
if M=$(dec_mutant m-scope.sh '_decision_scope_matches "$scope" "$@" || continue' ':'); then
  assert_contains "$(dec_ctx "$M" "$DEC_PROJ")" "OTHER-DEC" "mutant without the scope check: another project's decision leaks in"
else dec_lost "the scope check"; fi
if M=$(dec_mutant m-parent.sh '[[ "$p" == $g || "$p" == $g/* ]]' '[[ "$p" == $g ]]'); then
  assert_not_contains "$(dec_ctx "$M" "$DEC_PROJ/sub")" "TILDE-DEC" "mutant without the parent clause: a subdirectory loses its project's decision"
else dec_lost "the parent clause"; fi
if M=$(dec_mutant m-prefix.sh '[[ "$p" == $g || "$p" == $g/* ]]' '[[ "$p" == $g || "$p" == $g* ]]'); then
  assert_contains "$(dec_ctx "$M" "$DEC_SIB")" "TILDE-DEC" "mutant matching on a string prefix: the sibling gets app-one's decision"
else dec_lost "the directory boundary"; fi
if M=$(dec_mutant m-date.sh '[[ "$line" =~ $re ]] || continue' '[[ "$line" == *"|"* ]] || continue'); then
  assert_contains "$(dec_ctx "$M" "$DEC_PROJ")" "NODATE-DEC" "mutant without the date gate: an undated line is injected"
else dec_lost "the date gate"; fi
if M=$(dec_mutant m-ctrl.sh "| LC_ALL=C tr -d '\\000-\\011\\013-\\037\\177'" ''); then
  assert_contains "$(dec_ctx "$M" "$DEC_PROJ")" "$(printf '\033')" "mutant without the control-character strip: the escape byte reaches the context"
else dec_lost "the control-character strip"; fi
if M=$(dec_mutant m-call.sh '[[ -n "$DECISIONS_BLOCK" ]] && CONTEXT="${CONTEXT}${DECISIONS_BLOCK}\n"' ':'); then
  assert_not_contains "$(dec_ctx "$M" "$DEC_PROJ")" "GLOBAL-DEC" "mutant without the call site: nothing is injected"
else dec_lost "the call site"; fi
write_cap_ledger
if M=$(dec_mutant m-bytes.sh '_blen() { local LC_ALL=C; printf' '_blen() { printf'); then
  _mb=$(dec_bytes "$(dec_block "$(dec_ctx "$M" "$DEC_PROJ")")")
  if [[ "$_mb" -gt 600 ]]; then pass "mutant counting characters, not bytes: the block overruns 600 ($_mb)"
  else fail "mutant counting characters, not bytes: the block overruns 600" "got $_mb"; fi
else dec_lost "the byte count"; fi
if M=$(dec_mutant m-budget.sh 'if [[ $(( used + need + note_room )) -le $budget ]]; then' 'if true; then'); then
  _mb=$(dec_bytes "$(dec_block "$(dec_ctx "$M" "$DEC_PROJ")")")
  if [[ "$_mb" -gt 600 ]]; then pass "mutant without the budget check: the block overruns 600 ($_mb)"
  else fail "mutant without the budget check: the block overruns 600" "got $_mb"; fi
else dec_lost "the budget check"; fi
write_long_ledger
if M=$(dec_mutant m-break.sh 'dropped=$(( dropped + 1 ))' 'dropped=1; break'); then
  assert_not_contains "$(dec_block "$(dec_ctx "$M" "$DEC_PROJ")")" "SHORT-A" "mutant that stops at the first misfit: the long line hides the older ones"
else dec_lost "the skip-not-stop fit"; fi
write_priority_ledger
if M=$(dec_mutant m-priority.sh 'then globals+=("$entry"); else scoped+=("$entry"); fi' 'then globals+=("$entry"); else globals+=("$entry"); fi'); then
  assert_not_contains "$(dec_block "$(dec_ctx "$M" "$DEC_PROJ")")" "SCOPED-OLD-DEC" "mutant without the scoped-first claim: newer global lines crowd the project's own out"
else dec_lost "the scoped-first claim"; fi
write_rules_100k
if M=$(dec_mutant m-rules.sh 'CLADE_RULES_BUDGET_BYTES:-3400' 'CLADE_RULES_BUDGET_BYTES:-4000'); then
  _mr=$(rules_bytes "$(dec_ctx "$M" "$DEC_PROJ")")
  if [[ "$_mr" -gt 3400 ]]; then pass "mutant with the old 4,000 rules budget: the rules block passes 3,400 ($_mr)"
  else fail "mutant with the old 4,000 rules budget: the rules block passes 3,400" "got $_mr"; fi
else dec_lost "the rules budget"; fi
rm -f "$DEC_HOME/.claude/corrections/rules.md"
write_scope_ledger
if M=$(dec_mutant m-noop.sh '# ─── Decisions of record ───' '# ─── Decisions of record (control) ───'); then
  _mo=$(dec_ctx "$M" "$DEC_PROJ")
  assert_contains "$_mo" "TILDE-DEC" "control mutant (a reworded comment): the scoped decision is still injected"
  assert_not_contains "$_mo" "OTHER-DEC" "control mutant: another project's decision still stays out"
else dec_lost "the no-op control"; fi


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
