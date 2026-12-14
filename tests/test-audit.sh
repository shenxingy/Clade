#!/usr/bin/env bash
# test-audit.sh — Tests for the auto-audit escalation path:
#   configs/hooks/auto-audit.sh (3+-hit rules → REQUIRED structural escalation)
#
# Verifies the Nth-strike doctrine: rules with 3+ effectiveness hits surface
# in AUDIT_SUMMARY as a REQUIRED action (convert to hook, retire the prose
# rule), not a take-it-or-leave-it suggestion. Uses a throwaway $HOME under
# /tmp; never touches the real ~/.claude.
#
# Usage:
#   bash tests/test-audit.sh        # Run all tests
#   bash tests/test-audit.sh -v     # Verbose mode

set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
AUTO_AUDIT="$REPO_ROOT/configs/hooks/auto-audit.sh"

# ─── Test framework (mirrors tests/test-checks.sh) ───────────────────
TESTS_RUN=0
TESTS_PASSED=0
TESTS_FAILED=0
VERBOSE="${1:-}"

RED='\033[0;31m'
GREEN='\033[0;32m'
NC='\033[0m'

pass() {
  TESTS_PASSED=$((TESTS_PASSED + 1))
  echo -e "  ${GREEN}✓${NC} $1"
}

fail() {
  TESTS_FAILED=$((TESTS_FAILED + 1))
  echo -e "  ${RED}✗${NC} $1"
  [[ -n "${2:-}" ]] && echo -e "    ${RED}→ $2${NC}"
  # `cond && fail ... || pass ...` is used throughout: without this, a fail
  # with no detail returned 1 and the `|| pass` fired as well.
  return 0
}

assert_contains() {
  local haystack="$1" needle="$2" msg="$3"
  TESTS_RUN=$((TESTS_RUN + 1))
  if grep -qF "$needle" <<< "$haystack"; then
    pass "$msg"
  else
    fail "$msg" "output does not contain '$needle'"
    [[ "$VERBOSE" == "-v" ]] && echo "    output: $(head -5 <<< "$haystack")"
  fi
}

assert_not_contains() {
  local haystack="$1" needle="$2" msg="$3"
  TESTS_RUN=$((TESTS_RUN + 1))
  if grep -qF "$needle" <<< "$haystack"; then
    fail "$msg" "output unexpectedly contains '$needle'"
  else
    pass "$msg"
  fi
}

# ─── Helpers ─────────────────────────────────────────────────────────

# Build a throwaway $HOME with 10 recent rules (recent = no promote/archive
# churn during the run) and an effectiveness file with the given JSON body.
# Echoes the fake HOME path.
make_home() {
  local effectiveness_json="$1"
  local d
  d="$(mktemp -d /tmp/clade-test-audit.XXXXXX)"
  mkdir -p "$d/.claude/corrections"
  local recent
  recent="$(date -d '2 days ago' +%Y-%m-%d 2>/dev/null || date -v-2d +%Y-%m-%d)"
  local i
  for i in $(seq 1 10); do
    echo "- [$recent] domain$i (edge-case): test rule number $i, unique text" \
      >> "$d/.claude/corrections/rules.md"
  done
  : > "$d/.claude/CLAUDE.md"
  echo "$effectiveness_json" > "$d/.claude/corrections/rule-effectiveness.json"
  echo "$d"
}

# Source auto-audit.sh under the fake HOME (must be exported BEFORE sourcing —
# rule-effectiveness.sh resolves EFFECTIVENESS_FILE at source time), run the
# global audit, and print the resulting AUDIT_SUMMARY.
run_audit() {
  local fake_home="$1"
  (
    export HOME="$fake_home"
    # shellcheck source=/dev/null
    source "$AUTO_AUDIT"
    run_auto_audit "global" 2>/dev/null
    echo -e "${AUDIT_SUMMARY:-}"
  )
}

# ─── 3+ hits → REQUIRED escalation ───────────────────────────────────
echo "── 3+ hits → REQUIRED structural escalation ──"

H="$(make_home '{"abcd1234": {"hits": 4, "misses": 0, "last_event": "2026-06-10T00:00:00Z"}}')"
OUT="$(run_audit "$H")"
assert_contains "$OUT" "[REQUIRED]" "3+-hit rule surfaces as REQUIRED, not advisory"
assert_contains "$OUT" "abcd1234" "escalation names the rule hash"
assert_contains "$OUT" "/generate-hook" "escalation instructs running /generate-hook"
assert_contains "$OUT" "retire the prose rule to retired-rules.md" "escalation instructs retiring the prose rule"
assert_contains "$OUT" "REQUIRED — escalate to structural enforcement" "summary header frames the block as required action"
rm -rf "$H"

# ─── Below threshold → no escalation ─────────────────────────────────
echo "── below threshold → no escalation ──"

# 2 total events: under the 3-event floor in get_effective_rules
H="$(make_home '{"beef0001": {"hits": 2, "misses": 0, "last_event": "2026-06-10T00:00:00Z"}}')"
OUT="$(run_audit "$H")"
assert_not_contains "$OUT" "[REQUIRED]" "2-hit rule does not trigger escalation"
assert_contains "$OUT" "Auto-audit" "audit still runs and reports without escalation"
rm -rf "$H"

# Low hit-rate rule (effective-rules filter requires >= 70% hits)
H="$(make_home '{"cafe0002": {"hits": 1, "misses": 4, "last_event": "2026-06-10T00:00:00Z"}}')"
OUT="$(run_audit "$H")"
assert_not_contains "$OUT" "[REQUIRED]" "low hit-rate rule does not trigger escalation"
rm -rf "$H"

# ─── Summary ─────────────────────────────────────────────────────────


# ─── Severity gate on CLAUDE.md promotion ────────────────────────────
# Age used to be the entire promotion test, so surviving 14 days wrote a rule
# into every future session's context. 28 of 42 promoted rules were the weakest
# class (`edge-case`) before this gate existed.
echo "── severity gate: only damaging root causes reach CLAUDE.md ──"

make_aged_home() {
  local d; d="$(mktemp -d)"
  mkdir -p "$d/.claude/corrections"
  local old ancient i
  old="$(date -d '30 days ago' +%Y-%m-%d 2>/dev/null || date -v-30d +%Y-%m-%d)"
  ancient="$(date -d '70 days ago' +%Y-%m-%d 2>/dev/null || date -v-70d +%Y-%m-%d)"
  {
    echo "- [$old] auth (security): sanitize the token before logging it"
    echo "- [$old] deploy (deploy-gap): config defined is not config loaded"
    echo "- [$old] race (async-race): kill and drain the subprocess on timeout"
    echo "- [$old] wiring (settings-disconnect): setting defined but never read"
    echo "- [$old] ui (edge-case): remember sidebar width across reloads"
    echo "- [$ancient] style (edge-case): ancient low-severity rule that ages out"
    for i in $(seq 1 8); do
      echo "- [$old] filler$i (edge-case): filler rule number $i, unique text"
    done
  } > "$d/.claude/corrections/rules.md"
  : > "$d/.claude/CLAUDE.md"
  echo "$d"
}

H="$(make_aged_home)"
OUT="$(run_audit "$H")"
PROMOTED="$(grep -cE '^- \[' "$H/.claude/CLAUDE.md" 2>/dev/null)" || PROMOTED=0

assert_contains "$OUT" "withheld (low-severity)" "reports withheld count instead of silently dropping"
[[ "$PROMOTED" -eq 4 ]] \
  && pass "exactly the 4 damaging root causes reached CLAUDE.md" \
  || fail "expected 4 promotions, got $PROMOTED"
grep -q "security" "$H/.claude/CLAUDE.md" \
  && pass "security rule promoted" || fail "security rule was not promoted"
grep -q "edge-case" "$H/.claude/CLAUDE.md" \
  && fail "edge-case rule leaked into CLAUDE.md" \
  || pass "edge-case refused, not promoted"

# Collaboration classes must promote too. Tang et al. 2026 measured constraint
# violation (38.33%) and inaccurate self-reporting (22.58%) as the two largest
# and fastest-growing real-world failures; before these were added, a correction
# about either had nowhere to go but `edge-case` — the bucket this gate withholds.
# rule-utils.sh is only sourced inside run_audit's subshell; the predicate is
# tested directly here, so bring it into scope explicitly.
# shellcheck source=../configs/hooks/lib/rule-utils.sh
. "$REPO_ROOT/configs/hooks/lib/rule-utils.sh"
# standing-preference is the class with no incident behind it: the evidence is a
# count of repeats, not a defect, and every individual answer may have been
# right. It promotes because persisting into every session IS the remedy — a
# rule that only lives in rules.md cannot stop the brief being typed again.
for cause in inaccurate-self-reporting constraint-violation standing-preference premature-action; do
  if rule_earns_promotion "$cause" 2>/dev/null; then got=promote; else got=withhold; fi
  case "$cause" in
    premature-action) want=withhold ;;   # real, but not trust-destroying on its own
    standing-preference) want=promote ;;
    *)                want=promote  ;;
  esac
  [[ "$got" == "$want" ]] \
    && pass "$cause -> $want" \
    || fail "$cause -> $got" "expected $want"
done
grep -q "sidebar width" "$H/.claude/corrections/rules.md" \
  && pass "withheld rule stays in rules.md for /audit" \
  || fail "withheld rule vanished instead of awaiting human review"
grep -q "ancient low-severity" "$H/.claude/corrections/rules-archive.md" 2>/dev/null \
  && pass "60-day withheld rule still ages out (withholding cannot pin it)" \
  || fail "withheld rule was never archived — rules.md would grow forever"
rm -rf "$H"


# ─── Cross-project promotion gate ────────────────────────────────────
# Regression guard for a real incident: `rule_text` in cross-project-rules.jsonl
# is a 120-char excerpt of the RAW USER PROMPT, not an extracted rule. The old
# guard rejected only text starting with "<", so four oracle-subagent prompts
# reached the global CLAUDE.md and became standing instructions in every
# project on the machine. A review subagent runs in more than one project,
# which is exactly what the 2-distinct-projects test rewards.
echo ""
echo "Cross-project promotion gate:"

make_cross_home() {
  local d; d="$(mktemp -d /tmp/clade-test-xproj.XXXXXX)"
  mkdir -p "$d/.claude/corrections"
  local recent i
  recent="$(date -d '2 days ago' +%Y-%m-%d 2>/dev/null || date -v-2d +%Y-%m-%d)"
  # run_auto_audit returns early below 10 rules; recent + edge-case keeps these
  # seeds from promoting or archiving and polluting the CLAUDE.md assertions.
  for i in $(seq 1 10); do
    echo "- [$recent] seed$i (edge-case): filler rule number $i, unique text" \
      >> "$d/.claude/corrections/rules.md"
  done
  : > "$d/.claude/CLAUDE.md"
  echo '{}' > "$d/.claude/corrections/rule-effectiveness.json"
  # Each excerpt in 2 DISTINCT projects, which is the promotion threshold.
  local xf="$d/.claude/corrections/cross-project-rules.jsonl"
  local text hash proj
  while IFS='|' read -r hash text; do
    [[ -z "$hash" ]] && continue
    for proj in projA projB; do
      printf '{"timestamp":"2026-08-01T00:00:00Z","domain":"d","rule_text":%s,"project":"%s","rule_hash":"%s"}\n' \
        "$(printf '%s' "$text" | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()))')" \
        "$proj" "$hash" >> "$xf"
    done
  done <<'EXCERPTS'
h1|You are a spec compliance checker. Does this diff correctly implement the required task?
h2|You are a code quality reviewer. Does this diff introduce bugs, security issues, or serious defects?
h3|[Reviewing chunk: 1/2]
h4|<task-notification><task-id>x</task-id>
h5|git pull
h6|[2026-08-04] real-lesson (deploy-gap): verify source equals deployed before reasoning about behavior
EXCERPTS
  echo "$d"
}

H="$(make_cross_home)"
OUT="$(run_audit "$H")"
CM="$(cat "$H/.claude/CLAUDE.md")"

assert_not_contains "$CM" "You are a spec compliance checker" \
  "oracle spec-checker prompt never reaches global CLAUDE.md"
assert_not_contains "$CM" "You are a code quality reviewer" \
  "oracle code-reviewer prompt never reaches global CLAUDE.md"
assert_not_contains "$CM" "[Reviewing chunk" \
  "harness chunk marker never reaches global CLAUDE.md"
assert_not_contains "$CM" "task-notification" \
  "harness markup never reaches global CLAUDE.md"
assert_not_contains "$CM" "git pull" \
  "a pasted shell command never reaches global CLAUDE.md"
# The gate must not simply reject everything: a correctly shaped rule still lands.
assert_contains "$CM" "real-lesson (deploy-gap)" \
  "a correctly shaped rule is still promoted"
# A silent refusal is indistinguishable from a rule that was never written.
assert_contains "$OUT" "withheld (not rule-shaped)" \
  "withheld excerpts are counted in the audit summary"
assert_contains "$OUT" "spec compliance checker" \
  "withheld excerpts are named, not just counted"
rm -rf "$H"

# ─── A project is a repository, not a directory ──────────────────────
# One repository was many keys in cross-project-rules.jsonl (its main
# checkout, a subdirectory, each linked worktree), so one repository's repeat
# passed the 2-distinct-projects bar. Records now carry `repo`; an older one's
# `project` is mapped through git at read time and the file is not rewritten.
echo ""
echo "Cross-project count keys on the repository:"

# xrepo_home [auto-audit.sh] — a cross home whose h7 (legacy: project only) and
# h8 (with repo) each appear in two checkouts of ONE repository. Echoes the
# CLAUDE.md the audit leaves.
xrepo_run() {
  local hook="${1:-$AUTO_AUDIT}" h r rp xf
  h="$(make_cross_home)"; r="$h/repo"
  mkdir -p "$r/sub"; : > "$r/sub/f"
  git init -q "$r"; git -C "$r" add -A
  git -C "$r" -c user.email=t@example.invalid -c user.name=t commit -qm init
  git -C "$r" worktree add -q "$h/repo-wt" 2>/dev/null
  rp="$(cd "$r" && pwd -P)"
  xf="$h/.claude/corrections/cross-project-rules.jsonl"
  jq -nc --arg p "$r" '{rule_hash:"h7", project:$p, domain:"d",
    rule_text:"[2026-08-04] one-repo-legacy (edge-case): seen only in one repository"}' >> "$xf"
  jq -nc --arg p "$h/repo-wt" '{rule_hash:"h7", project:$p, domain:"d",
    rule_text:"[2026-08-04] one-repo-legacy (edge-case): seen only in one repository"}' >> "$xf"
  jq -nc --arg p "$r/sub" --arg rp "$rp" '{rule_hash:"h8", project:$p, repo:$rp, domain:"d",
    rule_text:"[2026-08-04] one-repo-keyed (edge-case): seen only in one repository"}' >> "$xf"
  jq -nc --arg p "$h/repo-wt" --arg rp "$rp" '{rule_hash:"h8", project:$p, repo:$rp, domain:"d",
    rule_text:"[2026-08-04] one-repo-keyed (edge-case): seen only in one repository"}' >> "$xf"
  cksum < "$xf" > "$h/xf.sum"
  AUTO_AUDIT="$hook" run_audit "$h" >/dev/null
  cat "$h/.claude/CLAUDE.md"
  cksum < "$xf" | cmp -s - "$h/xf.sum" && echo "XF-UNCHANGED"
  rm -rf "$h"
}
CM="$(xrepo_run)"
assert_not_contains "$CM" "one-repo-keyed" "two records with the same repo are one project, whatever their directories"
assert_not_contains "$CM" "one-repo-legacy" "two legacy records from one repository's worktrees are one project"
assert_contains "$CM" "real-lesson (deploy-gap)" "control: two different projects still promote"
assert_contains "$CM" "XF-UNCHANGED" "the cross-project log is read, never rewritten"
# Mutation: without the read-time map, a legacy record keeps its directory.
XM="$(mktemp -d /tmp/clade-test-xmut.XXXXXX)"
ln -s "$(dirname "$AUTO_AUDIT")/lib" "$XM/lib"
_xa='| sort -u | cp_repo_map 20)'
if [[ "$(grep -cF -- "$_xa" "$AUTO_AUDIT")" == 1 ]]; then
  awk -v a="$_xa" '{ i = index($0, a); if (i) $0 = substr($0, 1, i - 1) "| sort -u >/dev/null)" substr($0, i + length(a)); print }' \
    "$AUTO_AUDIT" > "$XM/auto-audit.sh"
  assert_contains "$(xrepo_run "$XM/auto-audit.sh")" "one-repo-legacy" \
    "mutant without the read-time map: a legacy repeat in one repository promotes"
else
  TESTS_RUN=$((TESTS_RUN + 1)); fail "mutation anchor for the read-time map no longer matches auto-audit.sh once"
fi
rm -rf "$XM"

# The same re-append on the cross-project path: the jsonl keeps the excerpt
# after /audit archives the promoted line, so the global promoted-archive.md
# must count as "already there" too.
H="$(make_cross_home)"
echo "- [2026-08-04] real-lesson (deploy-gap): verify source equals deployed before reasoning about behavior [cross-project 2026-08-10]" \
  > "$H/.claude/corrections/promoted-archive.md"
run_audit "$H" >/dev/null
grep -q "real-lesson (deploy-gap)" "$H/.claude/CLAUDE.md" \
  && fail "cross-project: archived rule re-appended to global CLAUDE.md" \
  || pass "cross-project: a rule in promoted-archive.md is not promoted again"
rm -rf "$H"

# ─── Instruction budget on CLAUDE.md promotion ───────────────────────
# Claude Code loads every instruction file whole and only warns past
# max(40000, window × 0.05 × chars/token) per file. Nothing here checked it, so
# promotion grew one project's CLAUDE.md to 127k chars and the global one to 73k.
echo ""
echo "Instruction budget gate:"

H="$(make_aged_home)"
# 200 bytes already in the target, budget 150: nothing can fit.
head -c 200 /dev/zero | tr '\0' 'x' > "$H/.claude/CLAUDE.md"
OUT="$(CLADE_CLAUDE_MD_BUDGET=150 run_audit "$H")"
PROMOTED="$(grep -cE '^- \[' "$H/.claude/CLAUDE.md" 2>/dev/null)"
[[ "${PROMOTED:-0}" -eq 0 ]] \
  && pass "over budget: no rule is appended to CLAUDE.md" \
  || fail "over budget: $PROMOTED rules appended anyway"
grep -q "config defined is not config loaded" "$H/.claude/corrections/rules.md" \
  && pass "over-budget rule stays in rules.md for /audit" \
  || fail "over-budget rule vanished from rules.md"
assert_contains "$OUT" "over the 150-byte CLAUDE.md budget" \
  "summary counts over-budget refusals and states the budget"
assert_contains "$OUT" "deploy: config defined is not config" \
  "over-budget refusals are named, not just counted"
rm -rf "$H"

# Under the default budget the same rules still promote — the gate must not
# simply refuse everything.
H="$(make_aged_home)"
run_audit "$H" >/dev/null
PROMOTED="$(grep -cE '^- \[' "$H/.claude/CLAUDE.md" 2>/dev/null)"
[[ "${PROMOTED:-0}" -eq 4 ]] \
  && pass "under the default budget the 4 damaging rules still promote" \
  || fail "default budget: expected 4 promotions, got ${PROMOTED:-0}"
rm -rf "$H"

# A non-numeric override falls back to the default rather than to 0.
H="$(make_aged_home)"
CLADE_CLAUDE_MD_BUDGET=lots run_audit "$H" >/dev/null
PROMOTED="$(grep -cE '^- \[' "$H/.claude/CLAUDE.md" 2>/dev/null)"
[[ "${PROMOTED:-0}" -eq 4 ]] \
  && pass "a non-numeric budget falls back to the default" \
  || fail "non-numeric budget: expected 4 promotions, got ${PROMOTED:-0}"
rm -rf "$H"

echo ""
echo "Promotion lands inside its section:"

# Appending at end of file put 27 promoted rules inside the global file's
# "## Internal Machine Map", the section that happened to come last.
H="$(make_aged_home)"
cat > "$H/.claude/CLAUDE.md" <<'MD'
# Agent Ground Rules

## Auto-Promoted Rules

- [2026-01-01] old (security): an earlier promoted rule

## Internal Machine Map

### Hosts
machine map text
MD
run_audit "$H" >/dev/null
CM="$H/.claude/CLAUDE.md"
NEW_LINE="$(grep -n 'sanitize the token' "$CM" | cut -d: -f1)"
OLD_LINE="$(grep -n 'an earlier promoted rule' "$CM" | cut -d: -f1)"
MAP_LINE="$(grep -n '^## Internal Machine Map' "$CM" | cut -d: -f1)"
[[ -n "$NEW_LINE" && "$NEW_LINE" -gt "${OLD_LINE:-0}" && "$NEW_LINE" -lt "${MAP_LINE:-0}" ]] \
  && pass "promoted rule is inserted after the section's last rule, before the next section" \
  || fail "promoted rule at line ${NEW_LINE:-none}; section rule at ${OLD_LINE:-?}, next section at ${MAP_LINE:-?}"
[[ "$(tail -n 1 "$CM")" == "machine map text" ]] \
  && pass "the following section is left intact at end of file" \
  || fail "file now ends with: $(tail -n 1 "$CM")"
[[ "$(grep -c '^## Auto-Promoted Rules' "$CM")" -eq 1 ]] \
  && pass "no second Auto-Promoted section is created" \
  || fail "Auto-Promoted section duplicated"
rm -rf "$H"

# A symlinked CLAUDE.md (profiles link it) must stay a symlink.
H="$(make_aged_home)"
mkdir -p "$H/real"
: > "$H/real/CLAUDE.md"
rm -f "$H/.claude/CLAUDE.md"
ln -s "$H/real/CLAUDE.md" "$H/.claude/CLAUDE.md"
run_audit "$H" >/dev/null
[[ -L "$H/.claude/CLAUDE.md" ]] && grep -q 'sanitize the token' "$H/real/CLAUDE.md" \
  && pass "a symlinked CLAUDE.md stays a symlink and its target receives the rule" \
  || fail "symlinked CLAUDE.md was replaced or not written"
rm -rf "$H"

echo ""
echo "A rule archived in promoted-archive.md is redundant:"

# /audit rewrites a promoted rule into a path rule and archives the original
# verbatim in the scope's corrections/promoted-archive.md, leaving CLAUDE.md
# without its text. The REDUNDANT check read CLAUDE.md only, so the 14-day
# promotion appended the same rule word for word again.
check_archived_redundant() {  # $1 = scope label, $2 = rules dir, $3 = CLAUDE.md, $4 = scope arg, $5 = fake HOME
  local dir="$2" cm="$3" scope="$4" home="$5"
  grep -F 'sanitize the token' "$dir/rules.md" > "$dir/promoted-archive.md"
  (
    export HOME="$home"
    # shellcheck source=/dev/null
    source "$AUTO_AUDIT"
    run_auto_audit "$scope" 2>/dev/null
  )
  grep -q 'sanitize the token' "$cm" \
    && fail "$1: archived rule re-appended to CLAUDE.md" \
    || pass "$1: archived rule is not appended to CLAUDE.md again"
  grep -q 'sanitize the token' "$dir/rules.md" \
    && fail "$1: archived rule left in rules.md" \
    || pass "$1: archived rule is removed from rules.md as redundant"
  if [[ "$scope" == global ]]; then
    grep -q 'config defined is not config loaded' "$cm" \
      && pass "$1: a rule absent from both files is still promoted" \
      || fail "$1: a rule absent from both files was not promoted"
  else
    if [[ ! -s "$cm" && -f "$dir/.last-audit" ]] && grep -q 'config defined is not config loaded' "$dir/rules.md"; then
      pass "$1: mature personal rule is retained for explicit review and the checkout is untouched"
    else
      fail "$1: lost a personal rule or wrote to the checkout"
    fi
  fi
}

H="$(make_aged_home)"
check_archived_redundant "global" "$H/.claude/corrections" "$H/.claude/CLAUDE.md" global "$H"
rm -rf "$H"

private_fixture() {
  local file
  mkdir -p "$P/.git"
  file=$(export HOME="$H"; source "$(dirname "$AUTO_AUDIT")/lib/private-rules.sh"; clade_project_rules "$P" create)
  PRIVATE_DIR="${file%/*}"
  [[ "$PRIVATE_DIR" == "$H/.local/share/clade/private/project-rules/"* ]] || return 1
  cp "$H/.claude/corrections/"* "$PRIVATE_DIR/"
}

H="$(make_aged_home)"
P="$H/proj"
mkdir -p "$P/.claude"
private_fixture
: > "$P/CLAUDE.md"
check_archived_redundant "project" "$PRIVATE_DIR" "$P/CLAUDE.md" "$P" "$H"
rm -rf "$H"

echo ""
echo "No promotion target:"

# The old branch wrote nowhere when the target was missing and still removed
# the line from rules.md, so a project without a CLAUDE.md lost the rule.
H="$(make_aged_home)"
P="$H/proj"
mkdir -p "$P/.claude"
private_fixture
OUT="$(
  export HOME="$H"
  # shellcheck source=/dev/null
  source "$AUTO_AUDIT"
  run_auto_audit "$P" 2>/dev/null
  echo -e "${AUDIT_SUMMARY:-}"
)"
grep -q "config defined is not config loaded" "$PRIVATE_DIR/rules.md" \
  && pass "with no CLAUDE.md the rule stays in rules.md" \
  || fail "rule was removed from rules.md although nothing received it"
assert_contains "$OUT" "kept in rules.md (no $P/CLAUDE.md)" \
  "summary says why the rule was kept"
rm -rf "$H"

echo ""
if [[ $TESTS_FAILED -eq 0 ]]; then
  echo -e "  ${GREEN}ALL $((TESTS_PASSED + TESTS_FAILED)) TESTS PASSED${NC}"
else
  echo -e "  ${RED}$TESTS_FAILED FAILED${NC} / $TESTS_PASSED passed / $((TESTS_PASSED + TESTS_FAILED)) total"
fi
exit $TESTS_FAILED