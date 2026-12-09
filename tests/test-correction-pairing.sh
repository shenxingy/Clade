#!/usr/bin/env bash
# test-correction-pairing.sh — Tests for the correction-PAIRING pipeline:
#   edit-shadow-detector.sh  (records files Claude writes, keyed by session_id)
#   revert-detector.sh       (cross-refs the shadow → reverted_files + repeat)
#   correction-detector.sh   (surfaces the rejected files on an EXPLICIT correction)
#   lib/correction-pair.sh   (shared session-key + shadow-read helpers)
#
# All state is redirected to throwaway HOME / project / shadow dirs under /tmp;
# the real ~/.claude is never touched. No API calls.
#
# Usage:
#   bash tests/test-correction-pairing.sh        # Run all tests
#   bash tests/test-correction-pairing.sh -v     # Verbose mode

set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SHADOW_HOOK="$REPO_ROOT/configs/hooks/edit-shadow-detector.sh"
REVERT_HOOK="$REPO_ROOT/configs/hooks/revert-detector.sh"
CORRECTION_HOOK="$REPO_ROOT/configs/hooks/correction-detector.sh"

# ─── Test framework (mirrors tests/test-rule-injector.sh) ────────────
TESTS_RUN=0; TESTS_PASSED=0; TESTS_FAILED=0
VERBOSE="${1:-}"
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[0;33m'; NC='\033[0m'

# TESTS_RUN is incremented HERE, not in the assert wrappers. It used to live in
# the wrappers, so a bare pass/fail — the shape you need for any check that is
# not a string comparison — recorded a result without recording that it ran, and
# the summary printed "Ran: 45  Passed: 46". test-hooks.sh already counts this
# way; this file did not, and the mismatch was invisible until the two numbers
# disagreed out loud.
pass() { TESTS_RUN=$((TESTS_RUN + 1)); TESTS_PASSED=$((TESTS_PASSED + 1)); echo -e "  ${GREEN}✓${NC} $1"; }
fail() {
  TESTS_RUN=$((TESTS_RUN + 1)); TESTS_FAILED=$((TESTS_FAILED + 1))
  echo -e "  ${RED}✗${NC} $1"
  [[ -n "${2:-}" ]] && echo -e "    ${RED}→ $2${NC}"
}
section() { echo ""; echo -e "${YELLOW}━━━ $1 ━━━${NC}"; }

assert_contains() {
  local haystack="$1" needle="$2" msg="$3"
  if grep -qF "$needle" <<< "$haystack"; then pass "$msg"
  else
    fail "$msg" "output does not contain '$needle'"
    [[ "$VERBOSE" == "-v" ]] && echo "    output: $(head -8 <<< "$haystack")"
  fi
}
# Equality, not substring. `.project` has to be exactly the repository the
# command touched: asserting that the record merely CONTAINS a path passes when
# it holds the session's project and the foreign one both. This helper did not
# exist when the project-attribution assertions were first written, so those two
# calls ran as an undefined command — bash printed to stderr, the suite counted
# nothing, and the run stayed green at the same 39 tests. A test that cannot
# fail is the defect it was written to catch.
assert_eq() {
  local got="$1" want="$2" msg="$3"
  if [[ "$got" == "$want" ]]; then pass "$msg"
  else fail "$msg" "expected '$want', got '$got'"; fi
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
TMP_ROOT="$(mktemp -d)"
trap 'rm -rf "$TMP_ROOT"' EXIT
export HOME="$TMP_ROOT/home"
export CP_SHADOW_DIR="$TMP_ROOT/shadows"
mkdir -p "$HOME/.claude" "$CP_SHADOW_DIR"
HISTORY="$HOME/.claude/corrections/history.jsonl"
# correction-detector.sh is silent inside a dispatched worker (§5b). A /loop
# worker running this suite would inherit that marker and turn every
# correction case red for a reason unrelated to the code under test.
unset CLADE_WORKER_TASK_ID
# The corrupt-stats backup goes to ${XDG_STATE_HOME:-$HOME/.local/state}; an
# inherited value would point it at the real user's state dir.
unset XDG_STATE_HOME

PROJ="$TMP_ROOT/proj"
mkdir -p "$PROJ/.git"           # makes it a "real" project (project-local rules path)
echo "# proj" > "$PROJ/CLAUDE.md"

SID="11111111-2222-3333-4444-555555555555"

shadow_in()    { jq -n --arg f "$1" --arg s "$2" '{tool_input:{file_path:$f}, session_id:$s}'; }
revert_in()    { jq -n --arg c "$1" --arg s "$2" '{tool_name:"Bash", tool_input:{command:$c}, session_id:$s}'; }
correct_in()   { jq -n --arg p "$1" --arg s "$2" '{prompt:$p, session_id:$s}'; }

# ─── 1. edit-shadow keys by session_id ───────────────────────────────
section "edit-shadow-detector — session_id keying"
shadow_in "$PROJ/src/app.py" "$SID" | bash "$SHADOW_HOOK"
shadow_in "$PROJ/src/util.py" "$SID" | bash "$SHADOW_HOOK"
SFILE="$CP_SHADOW_DIR/session-$SID.jsonl"
if [[ -f "$SFILE" ]]; then pass "shadow file created under session_id key"
else fail "shadow file created under session_id key" "missing $SFILE"; fi
assert_contains "$(cat "$SFILE" 2>/dev/null)" "src/app.py" "shadow records the written file"

# ─────────────────────────────────────────────────────────────────────

# ─── 2. revert-detector: a commit-scoped revert names no files ───────
# `git reset --hard` cannot take a pathspec (git rejects pathspec + --hard) and
# this hook is async on PreToolUse, so querying git would race the very command
# it describes. reverted_files is therefore [] and repeat is null — "not
# knowable", not "checked and found nothing". The loose session list survives
# under its true name, session_files.
section "revert-detector — commit-scoped revert (no pathspec)"
revert_in "git reset --hard HEAD~1" "$SID" | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
LAST=$(tail -n 1 "$HISTORY" 2>/dev/null)
assert_contains "$LAST" '"type":"implicit-revert"' "revert logged as implicit-revert"
assert_contains "$LAST" '"revert_scope":"commit"' "reset --hard is scope=commit"
assert_contains "$LAST" '"reverted_files":[]' "no file set is claimed for a commit-scoped revert"
assert_contains "$LAST" '"repeat":null' "repeat is null, not false, when nothing is knowable"
assert_contains "$(jq -c '.session_files' <<< "$LAST")" "src/app.py" "session_files keeps what Claude wrote (app.py)"
assert_contains "$(jq -c '.session_files' <<< "$LAST")" "src/util.py" "session_files keeps what Claude wrote (util.py)"

# ─── 3. revert-detector: reverted_files is the pathspec intersection ─
# The regression this guards: reverted_files used to be the whole session list,
# so reverting app.py also "reverted" util.py, and the NEXT revert of any file
# in the session overlapped it and came back repeat=true. Measured on a real
# history.jsonl: 21 records held exactly the 20-file cap, and 39 records carried
# repeat=true off that overlap.
section "revert-detector — reverted_files is the command's own pathspec"
revert_in "git checkout -- src/app.py" "$SID" | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
LAST=$(tail -n 1 "$HISTORY")
assert_contains "$LAST" '"revert_scope":"paths"' "checkout -- <path> is scope=paths"
assert_contains "$(jq -c '.reverted_files' <<< "$LAST")" "src/app.py" "reverted_files names the reverted file"
assert_not_contains "$(jq -c '.reverted_files' <<< "$LAST")" "src/util.py" "reverted_files excludes the file the command never named"
assert_contains "$LAST" '"repeat":false' "first pathspec revert of app.py is not a repeat"

# a genuine recurrence — same file reverted twice — is still repeat=true
revert_in "git checkout -- src/app.py" "$SID" | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
assert_contains "$(tail -n 1 "$HISTORY")" '"repeat":true' "second revert of the SAME file is a repeat"

# an unrelated file is NOT a recurrence (this returned true before the fix)
revert_in "git checkout -- src/other.py" "$SID" | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
LAST=$(tail -n 1 "$HISTORY")
assert_contains "$LAST" '"repeat":false' "reverting a DIFFERENT file is not a repeat"
assert_contains "$LAST" '"reverted_files":[]' "a path Claude never wrote intersects nothing"

# ─── 3a2. the history record carries the domain it is classified by ──
# session-scorecard.sh selects `.domain` from history.jsonl to decide which
# rules had a correction in their area. The field had never been written — 0 of
# 983 records — because domain detection ran AFTER the append and was nested
# inside the stats-file branch. Every record read back as `unknown`, so the
# domain match never fired and every rule was credited with a hit on every run.
section "correction-detector — the record carries its domain"
CD_HOOK="$REPO_ROOT/configs/hooks/correction-detector.sh"
printf '{"prompt":"no, that is wrong, you broke the build again"}' \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$CD_HOOK" >/dev/null 2>&1
CDREC=$(grep '"type":"explicit"' "$HISTORY" 2>/dev/null | tail -n 1)
assert_eq "$(jq -r 'has("domain")' <<< "${CDREC:-\{\}}" 2>/dev/null)" "true" \
  "an explicit correction record has a domain field"

# And the value has to be the DETECTED domain, not the "unknown" fallback that a
# missing field also produces downstream — asserting merely non-null would have
# passed before this fix too, since the reader defaults to unknown either way.
#
# detect_domain classifies `git diff` output, so this needs a REAL repository.
# $PROJ has only a `.git` directory, which is enough to look like a project and
# not enough for git to answer, so the fixture gets its own.
CD_REPO="$TMP_ROOT/domain-repo"
mkdir -p "$CD_REPO/src"
git -C "$CD_REPO" init -q >/dev/null 2>&1
git -C "$CD_REPO" config user.email t@example.com >/dev/null 2>&1
git -C "$CD_REPO" config user.name t >/dev/null 2>&1
echo "# repo" > "$CD_REPO/CLAUDE.md"
git -C "$CD_REPO" add -A >/dev/null 2>&1
git -C "$CD_REPO" commit -qm init >/dev/null 2>&1
: > "$CD_REPO/src/Widget.tsx"
git -C "$CD_REPO" add -A >/dev/null 2>&1
printf '{"prompt":"no, that is wrong, you broke the component again"}' \
  | CLAUDE_PROJECT_DIR="$CD_REPO" bash "$CD_HOOK" >/dev/null 2>&1
CDREC2=$(grep '"type":"explicit"' "$HISTORY" 2>/dev/null | tail -n 1)
assert_eq "$(jq -r '.domain' <<< "${CDREC2:-\{\}}" 2>/dev/null)" "frontend" \
  "the domain is the one detect_domain resolved, not the unknown fallback"


# ─── 3a2b. the domain survives a CLEAN tree ──────────────────────────
# The test above stages a file, which is why it never saw this: measured on the
# author's machine 2026-09-08, all 37 history records carrying `domain` were
# "unknown". Moving the call before the append fixed the field's ABSENCE, not
# its VALUE. The defect is the classifier's INPUT — `git diff --name-only
# --diff-filter=ACMR HEAD` exits 0 with EMPTY output on a clean tree, so the
# `||` fallbacks behind it were dead code and every grep missed. And
# UserPromptSubmit is exactly when the tree tends to be clean: the user says
# "that's wrong" after the work was committed.
section "correction-detector — domain on a clean tree"

CD_CLEAN="$TMP_ROOT/domain-clean"
mkdir -p "$CD_CLEAN/src"
git -C "$CD_CLEAN" init -q >/dev/null 2>&1
git -C "$CD_CLEAN" config user.email t@example.com >/dev/null 2>&1
git -C "$CD_CLEAN" config user.name t >/dev/null 2>&1
echo "# repo" > "$CD_CLEAN/CLAUDE.md"
: > "$CD_CLEAN/src/Widget.tsx"
git -C "$CD_CLEAN" add -A >/dev/null 2>&1
git -C "$CD_CLEAN" commit -qm "add widget" >/dev/null 2>&1
assert_eq "$(git -C "$CD_CLEAN" status --porcelain 2>/dev/null | wc -l | tr -d ' ')" "0" \
  "fixture tree is clean, the state the hook actually fires in"

# (a) with a session shadow: the files Claude WROTE decide the domain. This is
# the meaning the fix picks — a correction rejects what Claude did, and the
# shadow is the only record of that work which survives a commit.
CD_SID_A="cccccccc-1111-2222-3333-444444444444"
shadow_in "$CD_CLEAN/src/Widget.tsx" "$CD_SID_A" | bash "$SHADOW_HOOK"
correct_in "no, that is wrong, you broke the component again" "$CD_SID_A" \
  | CLAUDE_PROJECT_DIR="$CD_CLEAN" bash "$CORRECTION_HOOK" >/dev/null 2>&1
assert_eq "$(jq -r '.domain' <<< "$(grep '"type":"explicit"' "$HISTORY" | tail -n 1)")" "frontend" \
  "a clean tree still classifies, from the files Claude touched this session"

# (b) no shadow at all — an older Claude Code with no session_id, another
# machine, or a session whose first prompt is the correction. The last commit is
# the only evidence left, and it beats "unknown".
CD_SID_B="dddddddd-1111-2222-3333-444444444444"
correct_in "no, that is wrong, you broke the component again" "$CD_SID_B" \
  | CLAUDE_PROJECT_DIR="$CD_CLEAN" bash "$CORRECTION_HOOK" >/dev/null 2>&1
assert_eq "$(jq -r '.domain' <<< "$(grep '"type":"explicit"' "$HISTORY" | tail -n 1)")" "frontend" \
  "with no shadow, a clean tree falls back to the last commit, not unknown"

# (c) the priority order is the design decision, so it is pinned: when the two
# inputs disagree, what CLAUDE wrote wins over what happens to be uncommitted.
# The tree here holds a .py the user edited; the shadow holds Claude's .tsx.
CD_SID_C="eeeeeeee-1111-2222-3333-444444444444"
printf 'x = 1\n' > "$CD_CLEAN/src/user_edit.py"
shadow_in "$CD_CLEAN/src/Widget.tsx" "$CD_SID_C" | bash "$SHADOW_HOOK"
correct_in "no, that is wrong, you broke the component again" "$CD_SID_C" \
  | CLAUDE_PROJECT_DIR="$CD_CLEAN" bash "$CORRECTION_HOOK" >/dev/null 2>&1
assert_eq "$(jq -r '.domain' <<< "$(grep '"type":"explicit"' "$HISTORY" | tail -n 1)")" "frontend" \
  "the session shadow outranks the working tree when they disagree"
rm -f "$CD_CLEAN/src/user_edit.py"

# (d) the same starvation in the library itself, isolated from the hook.
# detect_domain with no argument must not answer "unknown" in a repository whose
# only evidence is its history.
section "domain-detect — a clean repository is still classifiable"
CD_LIB_OUT=$( cd "$CD_CLEAN" && source "$REPO_ROOT/configs/hooks/lib/domain-detect.sh" \
              && detect_domain && echo "$DOMAIN" )
assert_eq "$CD_LIB_OUT" "frontend" \
  "detect_domain with no argument classifies a clean tree from its last commit"

# An explicitly passed list must NOT cascade — a caller that names its own input
# gets an answer about that input, which is what tests/test-skill-routing.sh
# asserts of this same function.
CD_LIB_EXPL=$( cd "$CD_CLEAN" && source "$REPO_ROOT/configs/hooks/lib/domain-detect.sh" \
               && detect_domain "docs/readme.md" && echo "$DOMAIN" )
assert_eq "$CD_LIB_EXPL" "unknown" \
  "an explicit file list is classified as given, never widened to the repo"

# ─── 3a2c. stats.json seeds the classifier's whole vocabulary ────────
# `_STATS_SEED` listed nine of the thirteen domains detect_domain can return;
# devops, security, cli and mobile were missing, so those increments landed on a
# key nothing had ever seeded. jq's `// 0` hides it, but a fresh stats.json then
# advertises a smaller vocabulary than the classifier has — and `cli` is the
# single most likely domain for a shell-heavy repository.
section "correction-detector — the stats seed covers every domain"
CD_VOCAB=$(grep -oE 'DOMAIN="[a-z]+"' "$REPO_ROOT/configs/hooks/lib/domain-detect.sh" \
           | sed 's/^DOMAIN="//; s/"$//' | sort -u)
CD_SEED=$(grep -m1 '^_STATS_SEED=' "$CORRECTION_HOOK" | sed "s/^_STATS_SEED='//; s/'\$//")
CD_SEED_KEYS=$(jq -r 'keys[]' <<< "$CD_SEED" 2>/dev/null | sort -u)
CD_MISSING=$(comm -23 <(printf '%s\n' "$CD_VOCAB") <(printf '%s\n' "$CD_SEED_KEYS") | tr '\n' ' ' | sed 's/ *$//')
assert_eq "$CD_MISSING" "" "no domain detect_domain can return is missing from the stats seed"

# ─── 3a3. a corrupt stats.json self-heals instead of no-opping forever ─
# The increment is `jq … file > tmp && mv || rm -f tmp`, which fails silently on
# invalid JSON. The real file on the author's machine held two nested sets of
# unresolved git conflict markers, so every increment had been discarded for an
# unknown length of time — and a counter that stops counting looks exactly like
# a quiet week.
section "correction-detector — a corrupt stats.json is repaired, not ignored"
CD_STATS="$HOME/.claude/corrections/stats.json"
CD_RUNTIME="$TMP_ROOT/corrupt-runtime"
CD_STATE="$TMP_ROOT/corrupt-state"
CD_CONFLICT_LINES=('<<<<<<< Updated upstream' '{"frontend": 3}' '=======' '{"frontend": 9}' '>>>>>>> Stashed changes')
cd_corrupt_run() {   # cd_corrupt_run <XDG_STATE_HOME or ""> <CLADE_RUNTIME_DIR>
  printf '%s\n' "${CD_CONFLICT_LINES[@]}" > "$CD_STATS"
  printf '{"prompt":"no, that is wrong, you broke the component again"}' \
    | env ${1:+XDG_STATE_HOME="$1"} CLAUDE_PROJECT_DIR="$CD_REPO" CLADE_RUNTIME_DIR="$2" \
      bash "$CD_HOOK" >/dev/null 2>&1
}
cd_count() { find "$1" -type f -name 'stats.json.corrupt.*' -print 2>/dev/null | wc -l | tr -d ' '; }
cd_corrupt_run "$CD_STATE" "$CD_RUNTIME"
assert_eq "$(jq -e . "$CD_STATS" >/dev/null 2>&1 && echo valid || echo invalid)" "valid" \
  "a stats.json full of conflict markers is rebuilt into valid JSON"
CD_BUMPED=$(jq -r '.frontend // 0' "$CD_STATS" 2>/dev/null)
if [[ "${CD_BUMPED:-0}" -ge 1 ]]; then
  pass "the correction that found it is still counted (frontend=$CD_BUMPED)"
else
  fail "the correction that found it is still counted" "frontend=$CD_BUMPED"
fi
assert_eq "$(cd_count "$HOME/.claude/corrections")" "0" "no corrupt backup is left in the synced corrections directory"
# T3644: the runtime root is $XDG_RUNTIME_DIR or /tmp, both cleared at boot, and
# the backup may be the only copy of the learning file. It must survive a reboot.
assert_eq "$(cd_count "$CD_STATE/clade/corrupt-backups")" "1" \
  "the unreadable file is kept under the persistent state dir (\$XDG_STATE_HOME/clade)"
assert_eq "$(cd_count "$CD_RUNTIME")" "0" "the backup does not land under the runtime dir, which a reboot clears"
CD_BACKUP=$(find "$CD_STATE/clade/corrupt-backups" -type f -name 'stats.json.corrupt.*' -print 2>/dev/null | head -n 1)
assert_contains "$(cat "$CD_BACKUP" 2>/dev/null)" '<<<<<<< Updated upstream' \
  "the persistent backup preserves the unreadable original"
assert_eq "$(stat -c %a "$CD_STATE/clade" 2>/dev/null || stat -f %Lp "$CD_STATE/clade" 2>/dev/null)" "700" \
  "the persistent state root is private (0700)"

# Unset XDG_STATE_HOME means $HOME/.local/state, per the XDG spec; so does a
# relative one, which the spec says to ignore.
cd_corrupt_run "" "$CD_RUNTIME"
assert_eq "$(cd_count "$HOME/.local/state/clade/corrupt-backups")" "1" \
  "with XDG_STATE_HOME unset the backup goes to \$HOME/.local/state/clade"
(cd "$TMP_ROOT" && cd_corrupt_run "rel-state" "$CD_RUNTIME")
assert_eq "$(cd_count "$TMP_ROOT/rel-state")" "0" "a relative XDG_STATE_HOME is ignored"
assert_eq "$(cd_count "$HOME/.local/state/clade/corrupt-backups")" "2" \
  "a relative XDG_STATE_HOME falls back to \$HOME/.local/state/clade"

# A squatted state root (a symlink to a directory someone else can read) is
# refused like a squatted runtime root; the runtime root takes the backup.
CD_SQUAT_TARGET="$TMP_ROOT/squat-target"; mkdir -p "$CD_SQUAT_TARGET" "$TMP_ROOT/squat-state"
ln -s "$CD_SQUAT_TARGET" "$TMP_ROOT/squat-state/clade"
CD_RT2="$TMP_ROOT/corrupt-runtime-2"
cd_corrupt_run "$TMP_ROOT/squat-state" "$CD_RT2"
assert_eq "$(cd_count "$CD_SQUAT_TARGET")" "0" "a symlinked state root is refused"
assert_eq "$(cd_count "$CD_RT2/corrupt-backups")" "1" \
  "with no usable state dir the backup falls back to the runtime dir"

# An XDG_STATE_HOME inside the synced corrections directory must not route the
# backup into the sync store; the runtime root takes it instead.
CD_RT3="$TMP_ROOT/corrupt-runtime-3"
cd_corrupt_run "$HOME/.claude/corrections" "$CD_RT3"
assert_eq "$(cd_count "$HOME/.claude/corrections")" "0" \
  "a state dir that resolves inside corrections/ is refused"
assert_eq "$(cd_count "$CD_RT3/corrupt-backups")" "1" \
  "a state dir refused for being inside corrections/ falls back to the runtime dir"

# Neither dir usable must disable only the backup, never move it back into the
# sync store. Rebuilding and counting the stats still happens.
CD_BLOCKED="$TMP_ROOT/runtime-unavailable"
printf 'not a directory\n' > "$CD_BLOCKED"
cd_corrupt_run "$CD_BLOCKED" "$CD_BLOCKED"
assert_eq "$(jq -e . "$CD_STATS" >/dev/null 2>&1 && echo valid || echo invalid)" "valid" \
  "stats still self-heal when no backup directory is available"
assert_eq "$(cd_count "$HOME/.claude/corrections")" "0" \
  "an unavailable state and runtime directory skips the backup without using the synced directory"

# ─── 3b. the field-data record that motivated the fix ────────────────
# Verbatim shape from history.jsonl: a revert in ANOTHER repo, filed under this
# project, carrying 20 session files none of which the command named.
section "revert-detector — cd into a foreign repo"
revert_in "cd /tmp/other-repo && git checkout -- codex-rs/Cargo.lock" "$SID" \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
LAST=$(tail -n 1 "$HISTORY")
assert_contains "$LAST" '"reverted_files":[]' "a foreign-repo revert claims none of this session's files"
assert_contains "$LAST" "codex-rs/Cargo.lock" "revert_paths keeps the raw pathspec for audit"

# The record must be filed under the repository the command touched, not the
# session's. 68 of 92 informative records on the author's machine began `cd
# <other repo> &&` and every one was filed under the session's project, so
# `repeat` compared a file against reverts in a repository it had never been in.
assert_eq "$(jq -r '.project' <<< "$LAST")" "/tmp/other-repo" \
  "the record is filed under the repo the command operated on"

# With no `cd`, the session's own directory is still the right answer.
revert_in "git checkout -- src/util.py" "$SID" \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
assert_eq "$(jq -r '.project' <<< "$(tail -n 1 "$HISTORY")")" "$PROJ" \
  "a plain revert is still filed under the session's project"

# ─── 3c. flag parsing and compound commands ──────────────────────────
section "revert-detector — pathspec parsing"
# --worktree: `--staged` alone touches only the index and is not a revert (§3j).
revert_in "git restore --staged --worktree --source=HEAD~1 -- src/util.py" "$SID" \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
LAST=$(tail -n 1 "$HISTORY")
assert_contains "$(jq -c '.revert_paths' <<< "$LAST")" "src/util.py" "git restore: the path is kept"
assert_not_contains "$(jq -c '.revert_paths' <<< "$LAST")" "staged" "git restore: --staged is not a path"
assert_not_contains "$(jq -c '.revert_paths' <<< "$LAST")" "worktree" "git restore: --worktree is not a path"
assert_not_contains "$(jq -c '.revert_paths' <<< "$LAST")" "HEAD~1" "git restore: --source's value is not a path"

revert_in 'git status --short | grep py; git checkout -- src/app.py' "$SID" \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
assert_contains "$(jq -c '.revert_paths' <<< "$(tail -n 1 "$HISTORY")")" "src/app.py" \
  "compound command: only the git segment contributes a path"

revert_in "git checkout -- ." "$SID" | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
LAST=$(jq -c '.reverted_files' <<< "$(tail -n 1 "$HISTORY")")
assert_contains "$LAST" "src/app.py" "checkout -- . matches everything under the base (app.py)"
assert_contains "$LAST" "src/util.py" "checkout -- . matches everything under the base (util.py)"

# ─── 3d. a shell redirection is plumbing, not a pathspec ─────────────
# Field data: 4 of the 7 real `revert_scope:"paths"` records on the author's
# machine filed a redirection token as a reverted path — `2>/dev/null`,
# `>/dev/null`, `2>`. Same defect class as workflow-scorecard.py's mutation
# guard matching the `>/` of `2>/dev/null` (CLAUDE.md), which is why it is
# pinned here rather than left to review.
section "revert-detector — redirections are not pathspecs"

revert_in 'git checkout -- .claude-plugin/ 2>/dev/null' "$SID" \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
LAST=$(jq -c '.revert_paths' <<< "$(tail -n 1 "$HISTORY")")
assert_contains "$LAST" ".claude-plugin/" "attached redirect: the real pathspec survives"
assert_not_contains "$LAST" "2>/dev/null" "attached redirect: 2>/dev/null is not a path"

revert_in 'git restore --staged --worktree :/ >/dev/null 2>&1' "$SID" \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
LAST=$(jq -c '.revert_paths' <<< "$(tail -n 1 "$HISTORY")")
assert_not_contains "$LAST" "/dev/null" "restore: >/dev/null is not a path"
assert_not_contains "$LAST" '"2>"' "restore: a bare 2> operator is not a path"

# The case that makes this a correctness bug and not just noise: a SEPARATED
# redirect target is a real filename, so the old parser could match it against
# the shadow and name a file the revert never touched.
revert_in 'git checkout -- src/app.py > src/util.py' "$SID" \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
LAST=$(tail -n 1 "$HISTORY")
assert_contains "$(jq -c '.reverted_files' <<< "$LAST")" "src/app.py" \
  "separated redirect: the reverted file is still found"
assert_not_contains "$(jq -c '.reverted_files' <<< "$LAST")" "src/util.py" \
  "separated redirect: the redirect TARGET is never reported as reverted"
assert_not_contains "$(jq -c '.revert_paths' <<< "$LAST")" "src/util.py" \
  "separated redirect: the redirect target is not a pathspec"

# ─── 3e. a mutation probe is the agent's own test, not a rejection ──
# The global CLAUDE.md requires deleting a guard and watching the test go red.
# Agents do it in one command — save the diff, `git checkout -- src`, test,
# `git apply` it back — and every one was recorded as an implicit-revert with
# its session files attached: seven on 2026-09-23 alone, two `repeat:true`, and
# correction-detector.sh surfaces those files to the next explicit correction.
section "revert-detector — a mutation probe carries no rejection evidence"

revert_in 'git diff -- src > /tmp/p.patch && git checkout -- src/app.py && npm test; git apply /tmp/p.patch' "$SID" \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
LAST=$(tail -n 1 "$HISTORY")
assert_contains "$LAST" '"revert_scope":"probe"' "revert then git apply is a probe"
assert_contains "$LAST" '"reverted_files":[]' "probe: no file is claimed as rejected"
assert_contains "$LAST" '"session_files":[]' "probe: the session list is not offered as evidence"
assert_contains "$LAST" '"repeat":null' "probe: repeat is not computed"
assert_contains "$(jq -c '.revert_paths' <<< "$LAST")" "src/app.py" "probe: the raw pathspec is still kept"

revert_in 'git stash && git checkout -- src/app.py && make test; git stash pop' "$SID" \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
assert_contains "$(tail -n 1 "$HISTORY")" '"revert_scope":"probe"' "revert then git stash pop is a probe"

# The sed-then-restore shape has no restore step after the revert — the revert
# IS the restore. The label identifies it; so, since §3h, does the edit itself.
revert_in 'echo "=== MUTATION A ==="; sed -i s/x/y/ src/app.py && npm test; git checkout -- src/app.py' "$SID" \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
assert_contains "$(tail -n 1 "$HISTORY")" '"revert_scope":"probe"' "a MUTATION-labelled command is a probe"
revert_in 'echo "=== MUTATION A ==="; git checkout -- src/app.py' "$SID" \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
assert_contains "$(tail -n 1 "$HISTORY")" '"revert_scope":"probe"' "the MUTATION label alone still marks a probe"

# Controls. A restore BEFORE the revert is not a round-trip, and a lowercase
# `mutation` in a real filename is not the label.
revert_in 'git apply fix.patch; git checkout -- src/app.py' "$SID" \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
LAST=$(tail -n 1 "$HISTORY")
assert_contains "$LAST" '"revert_scope":"paths"' "git apply BEFORE the revert: still a real revert"
assert_contains "$(jq -c '.reverted_files' <<< "$LAST")" "src/app.py" "git apply BEFORE the revert: evidence kept"
revert_in 'git checkout -- orchestrator/task_factory/mutation_scan.py' "$SID" \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
assert_contains "$(tail -n 1 "$HISTORY")" '"revert_scope":"paths"' "a file named mutation_*.py is not a probe"

# ─── 3f. the project is where the revert ran, not the text of a `cd` ──
# Field data 2026-09-21 → 09-28: records filed under the literal projects `$WT`
# and `$SCR/repo`, one under `~/projects/Clade`, and a `cd` AFTER the revert
# deciding the project of a revert that ran before it.
section "revert-detector — the cd target is resolved, not copied"

revert_in 'WT=/tmp/wt-a && cd "$WT" && git checkout -- src/app.py' "$SID" \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
assert_eq "$(jq -r '.project' <<< "$(tail -n 1 "$HISTORY")")" "/tmp/wt-a" \
  "a variable the command assigns is resolved"

revert_in 'WT=/tmp/wt-b; cd ${WT}/sub && git checkout -- src/app.py' "$SID" \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
assert_eq "$(jq -r '.project' <<< "$(tail -n 1 "$HISTORY")")" "/tmp/wt-b/sub" \
  "\${NAME}/suffix is resolved with its suffix"

revert_in 'cd "$UNSET_ELSEWHERE" && git checkout -- src/app.py' "$SID" \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
assert_eq "$(jq -r '.project' <<< "$(tail -n 1 "$HISTORY")")" "$PROJ" \
  "an unresolvable variable falls back to the session dir, never the raw text"

revert_in 'cd ~/repo-x && git checkout -- src/app.py' "$SID" \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
assert_eq "$(jq -r '.project' <<< "$(tail -n 1 "$HISTORY")")" "$HOME/repo-x" \
  "a leading ~ is expanded"

revert_in 'cd /tmp/svc && git checkout -- src/app.py && cd /tmp && echo done' "$SID" \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
assert_eq "$(jq -r '.project' <<< "$(tail -n 1 "$HISTORY")")" "/tmp/svc" \
  "a cd AFTER the revert does not decide where it ran"

revert_in 'cd /tmp/mono && cd backend && git checkout -- src/app.py' "$SID" \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
assert_eq "$(jq -r '.project' <<< "$(tail -n 1 "$HISTORY")")" "/tmp/mono/backend" \
  "a relative cd is joined to the directory before it"

# ─── 3g. a heredoc body is data, not a command ───────────────────────
# Field data 2026-09-28 21:48Z: a python heredoc rewriting a README that
# DOCUMENTED `git checkout -- …` and `cd ~/code/… && git pull` was logged as a
# revert, under a project taken from the README's own text. Nothing was reverted.
section "revert-detector — heredoc bodies are not parsed as commands"

# BSD wc pads its count with spaces; compare bare numbers.
hist_lines() { wc -l < "$HISTORY" | tr -d ' '; }
_before=$(hist_lines)
revert_in "cd /tmp/docs-repo && python3 - <<'EOF'
s = '''To ship it:
cd ~/code/elsewhere && git pull
git checkout -- site/static/palette.json
'''
open('README.md', 'w').write(s)
EOF
git status --short" "$SID" | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
assert_eq "$(hist_lines)" "$_before" "git text inside a heredoc body writes no record"

# A real revert AFTER the heredoc still counts, and the heredoc's `cd` text does
# not decide where it ran. The persisted prompt keeps the whole raw command.
revert_in "cd /tmp/svc-h && cat > notes.md <<EOF
cd ~/somewhere-else
EOF
git checkout -- src/app.py" "$SID" | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
LAST=$(tail -n 1 "$HISTORY")
assert_eq "$(jq -r '.project' <<< "$LAST")" "/tmp/svc-h" "a cd inside a heredoc body is not a cd"
assert_contains "$(jq -c '.revert_paths' <<< "$LAST")" "src/app.py" "a revert after the heredoc keeps its pathspec"
assert_contains "$(jq -r '.prompt' <<< "$LAST")" "somewhere-else" "the record keeps the raw command, body included"

# Controls. A here-string `<<<` is not a heredoc, so a revert after it on the
# next line still counts; and a `<<-` terminator may be tab-indented.
_before=$(hist_lines)
revert_in "jq -r .x <<< '{}'
git checkout -- src/app.py" "$SID" | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
assert_eq "$(hist_lines)" "$((_before + 1))" "a here-string does not swallow the next line"
_before=$(hist_lines)
revert_in "cat <<-END
	git checkout -- inside/body.py
	END
git checkout -- src/app.py" "$SID" | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
assert_eq "$(hist_lines)" "$((_before + 1))" "<<- ends at a tab-indented terminator"
assert_not_contains "$(jq -c '.revert_paths' <<< "$(tail -n 1 "$HISTORY")")" "inside/body.py" \
  "<<- body text is not read as a pathspec"

# ─── 3h. a revert of a file the same command edits is a probe ───────
# Field data 2026-10-05 → 10-12: 115 implicit-revert records, 0 marked probe,
# 64 of them edit-then-revert (or revert-then-edit) one file in one command with
# no label and no `git apply` — the dominant shape is `python3 - "$f" <<'EOF'`.
section "revert-detector — an edit and a revert of the same file in one command"

revert_in 'sed -i s/x/y/ src/app.py && npm test; git checkout -- src/app.py' "$SID" \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
LAST=$(tail -n 1 "$HISTORY")
assert_contains "$LAST" '"revert_scope":"probe"' "sed -i then revert of the same file is a probe"
assert_contains "$LAST" '"reverted_files":[]' "edit probe: no file is claimed as rejected"

revert_in 'F=src/app.py; sed -E -i "s/x/y/" "$F"; npm test; git checkout -- "$F"' "$SID" \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
assert_contains "$(tail -n 1 "$HISTORY")" '"revert_scope":"probe"' "a \$VAR pathspec matches the edit of \$VAR"

revert_in "f=src/app.py
python3 - \"\$f\" <<'EOF'
import sys
p = sys.argv[1]
open(p, 'a').write('#')
EOF
npm test
git checkout -- \$f" "$SID" | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
assert_contains "$(tail -n 1 "$HISTORY")" '"revert_scope":"probe"' "python3 - \"\$f\" <<EOF is an edit of \$f"

revert_in "git checkout -- src/app.py && python3 - <<'EOF'
p = 'src/app.py'
open(p, 'a').write('#')
EOF
npm test" "$SID" | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
assert_contains "$(tail -n 1 "$HISTORY")" '"revert_scope":"probe"' "restore then re-mutate via an interpreter body is a probe"

# Controls: an edit of ANOTHER file, a read-only sed, and a non-interpreter
# heredoc that merely names the file are not edits of what was reverted.
revert_in 'sed -i s/x/y/ src/other.py; git checkout -- src/app.py' "$SID" \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
LAST=$(tail -n 1 "$HISTORY")
assert_contains "$LAST" '"revert_scope":"paths"' "an edit of a different file is not a probe"
assert_contains "$(jq -c '.reverted_files' <<< "$LAST")" "src/app.py" "an edit of a different file: evidence kept"
revert_in 'sed -n 1,5p src/app.py; git checkout -- src/app.py' "$SID" \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
assert_contains "$(tail -n 1 "$HISTORY")" '"revert_scope":"paths"' "a read-only sed is not an edit"
revert_in "cat > notes.md <<EOF
see src/app.py
EOF
git checkout -- src/app.py" "$SID" | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
assert_contains "$(tail -n 1 "$HISTORY")" '"revert_scope":"paths"' "a cat heredoc naming the file is prose, not an edit"
revert_in "python3 - <<'EOF'
print('unrelated')
EOF
git checkout -- src/app.py" "$SID" | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
assert_contains "$(tail -n 1 "$HISTORY")" '"revert_scope":"paths"' "an interpreter body that never names the file is not an edit of it"
# The revert segment names the file by definition, so it must never be read as
# the edit: a comment about an EARLIER `sed -i` is a real revert of that edit.
revert_in 'git checkout -- src/app.py  # undo the earlier sed -i experiment' "$SID" \
  | CLAUDE_PROJECT_DIR="$PROJ" bash "$REVERT_HOOK"
assert_contains "$(tail -n 1 "$HISTORY")" '"revert_scope":"paths"' "the revert segment itself is never read as the edit"

# ─── 3i. only the main thread's reverts are the owner's signal ───────
# Field data 2026-09-22 → 10-22: 172 of 220 implicit-revert records were issued
# by Workflow subagents inside their own runs — mutation probes, worktree resets,
# cleanup — and every reader of history.jsonl counted them as the owner
# rejecting a change. Claude Code puts `agent_id` in the hook input exactly when
# the call runs inside a subagent; `agent_type` alone is the main thread of a
# `--agent` session. A dispatched worker carries CLADE_WORKER_TASK_ID instead.
section "revert-detector — a subagent's or worker's revert is not a correction"
revert_in_as() {   # <command> <session> <extra-json-object>
  jq -n --arg c "$1" --arg s "$2" --argjson x "$3" \
    '{tool_name:"Bash", tool_input:{command:$c}, session_id:$s} + $x'
}
# reverts_recorded <hook> <extra-json> [env-assignment] — how many records one
# revert of src/app.py adds. Shared with the mutation suite (§8).
reverts_recorded() {
  local hook="$1" extra="$2" before after
  before=$(hist_lines)
  revert_in_as 'git checkout -- src/app.py' "$SID" "$extra" \
    | env ${3:+"$3"} CLAUDE_PROJECT_DIR="$PROJ" bash "$hook"
  after=$(hist_lines)
  echo $(( after - before ))
}
assert_eq "$(reverts_recorded "$REVERT_HOOK" '{"agent_id":"a1b2c3d4e5f60718"}')" "0" \
  "a revert inside a subagent (agent_id set) writes no record"
assert_eq "$(reverts_recorded "$REVERT_HOOK" '{}' CLADE_WORKER_TASK_ID=batch-20261023-1)" "0" \
  "a revert inside a dispatched worker writes no record"
# Controls: the same revert on the main thread, a main thread started with
# --agent (agent_type, no agent_id), and a null agent_id are all recorded.
assert_eq "$(reverts_recorded "$REVERT_HOOK" '{}')" "1" \
  "control: the same revert on the main thread is recorded"
assert_eq "$(reverts_recorded "$REVERT_HOOK" '{"agent_type":"code-reviewer"}')" "1" \
  "control: agent_type without agent_id is the main thread, still recorded"
assert_eq "$(reverts_recorded "$REVERT_HOOK" '{"agent_id":null}')" "1" \
  "control: a null agent_id is the main thread, still recorded"

# scope_via <hook> <command> — the revert_scope of the record ONE command adds,
# or "none" when it adds no record (tail -n 1 alone would read an older one).
scope_via() {
  local before after
  before=$(hist_lines)
  revert_in "$2" "$SID" | CLAUDE_PROJECT_DIR="$PROJ" bash "$1"
  after=$(hist_lines)
  if [[ "$after" -gt "$before" ]]; then jq -r '.revert_scope' <<< "$(tail -n 1 "$HISTORY")"
  else echo none; fi
}

# ─── 3j. an index-only restore reverts nothing ───────────────────────
# Field data 2026-09-02 → 10-26: 37 records whose only "revert" was `git
# restore --staged` — unstaging before a re-commit, which leaves every file as
# it was — 34 of them filed as `paths`, one naming 14 files as rejected.
section "revert-detector — git restore --staged changes no file"
assert_eq "$(scope_via "$REVERT_HOOK" 'git reset --soft HEAD~2 && git restore --staged . && git status --short')" "none" \
  "reset --soft + restore --staged . writes no record"
assert_eq "$(scope_via "$REVERT_HOOK" 'git restore -S src/app.py')" "none" "restore -S <path> writes no record"
# Controls: the working tree IS restored by default, by --worktree and by -SW,
# and an unstage beside a real revert keeps the real revert, alone.
assert_eq "$(scope_via "$REVERT_HOOK" 'git restore src/app.py')" "paths" "control: plain restore is a revert"
assert_eq "$(scope_via "$REVERT_HOOK" 'git restore --staged --worktree src/app.py')" "paths" \
  "control: --staged --worktree is a revert"
assert_eq "$(scope_via "$REVERT_HOOK" 'git restore -SW src/app.py')" "paths" "control: -SW is a revert"
assert_eq "$(scope_via "$REVERT_HOOK" 'git restore --staged src/util.py && git checkout -- src/app.py')" "paths" \
  "control: an unstage beside a real revert is still recorded"
LAST=$(tail -n 1 "$HISTORY")
assert_contains "$(jq -c '.revert_paths' <<< "$LAST")" "src/app.py" "the real revert's path is kept"
assert_not_contains "$(jq -c '.revert_paths' <<< "$LAST")" "src/util.py" "the unstaged path is not a reverted path"

# ─── 3k. a write into the reverted file, or a saved diff re-applied ──
# Two probe shapes the earlier signals missed: the mutation is a redirect (`git
# show REV:f > f`, `echo … >> f`, `| tee f`), or the change is saved, applied
# in another worktree, and only then cleaned from this one (2026-10-21: two
# files filed as rejected, `repeat:true`).
section "revert-detector — redirect-written probes and moved changes"
assert_eq "$(scope_via "$REVERT_HOOK" 'git show HEAD~1:src/app.py > src/app.py && npm test; git checkout -- src/app.py')" "probe" \
  "git show REV:f > f, then revert f, is a probe"
assert_eq "$(scope_via "$REVERT_HOOK" 'echo "x" >>src/app.py; make test; git checkout -- src/app.py')" "probe" \
  "an attached >> into the reverted file is a probe"
assert_eq "$(scope_via "$REVERT_HOOK" 'printf x | tee -a ./src/app.py; git checkout -- src/app.py')" "probe" \
  "tee into the reverted file is a probe"
assert_eq "$(scope_via "$REVERT_HOOK" 'F=src/app.py; echo x > "$F"; npm test; git checkout -- "$F"')" "probe" \
  "a redirect into \$F, then revert \$F, is a probe"
assert_eq "$(scope_via "$REVERT_HOOK" 'S=/tmp/s && git diff -- src/app.py > $S/move.patch && git -C /tmp/wt apply $S/move.patch && git restore -- src/app.py')" "probe" \
  "a diff saved, applied elsewhere, then restored here is a move, not a rejection"
# Controls: a backup that only shares the basename, a redirect into ANOTHER
# file, and a diff saved but never applied are still real reverts.
assert_eq "$(scope_via "$REVERT_HOOK" 'git show HEAD:src/app.py > /tmp/app.py; git checkout -- src/app.py')" "paths" \
  "control: a backup to /tmp/<same name> is not an edit of the file"
assert_eq "$(scope_via "$REVERT_HOOK" 'echo x > src/other.py; git checkout -- src/app.py')" "paths" \
  "control: a redirect into another file is not an edit of the reverted one"
assert_eq "$(scope_via "$REVERT_HOOK" 'git diff -- src/app.py > /tmp/backup.patch; git checkout -- src/app.py')" "paths" \
  "control: a diff saved before a discard is still a discard"
assert_contains "$(jq -c '.reverted_files' <<< "$(tail -n 1 "$HISTORY")")" "src/app.py" \
  "control: and it keeps its rejection evidence"

# ─── 3l. one repository is one key, however many checkouts ───────────
# history.jsonl filed every record under the raw directory, so one repository
# was many projects (main checkout, a subdirectory, linked worktrees).
# `repeat` needed `project` equality, so the same file reverted in
# three worktrees read as three first offences. Records now carry `repo` (main
# worktree) and `worktree`; repeat compares repo-relative paths within a repo.
section "revert-detector — repo key across worktrees and subdirectories"
RK_MAIN="$TMP_ROOT/rk-main"; RK_WT="$TMP_ROOT/rk-wt"; RK_WT2="$TMP_ROOT/rk-wt2"
mkdir -p "$RK_MAIN/src"; printf 'a\n' > "$RK_MAIN/src/a.py"
git init -q "$RK_MAIN"; git -C "$RK_MAIN" add -A
git -C "$RK_MAIN" -c user.email=t@example.invalid -c user.name=t commit -qm init
git -C "$RK_MAIN" worktree add -q "$RK_WT" 2>/dev/null; git -C "$RK_MAIN" worktree add -q "$RK_WT2" 2>/dev/null
RK_REPO=$(cd "$RK_MAIN" && pwd -P)       # physical: macOS /tmp is /private/tmp
# One session per checkout, as in real use: rd_match_shadow also matches a
# shadow path by suffix, so one session holding both copies would pair them
# by absolute path and hide whether the repo-relative compare works.
RK_SM="33333333-4444-5555-6666-777777777777"; RK_SW="33333333-4444-5555-6666-888888888888"
for _f in "$RK_MAIN/src/a.py" "$RK_MAIN/src/c.py"; do shadow_in "$_f" "$RK_SM" | bash "$SHADOW_HOOK"; done
for _f in "$RK_WT/src/a.py" "$RK_WT/src/b.py"; do shadow_in "$_f" "$RK_SW" | bash "$SHADOW_HOOK"; done
rk_legacy() {   # a record written before `repo` existed: project only
  jq -nc --arg p "$1" --arg f "$1/src/c.py" '{timestamp:"2026-09-01T00:00:00Z", project:$p,
    type:"implicit-revert", reverted_files:[$f], revert_scope:"paths"}'; }
# rk_scenario <revert hook> <tag> → "label=repeat …", on a fresh history that
# starts with one legacy record from the second worktree.
rk_scenario() {
  local h="$TMP_ROOT/rk-home-$2" out="" step d c l sid
  mkdir -p "$h/.claude/corrections"; rk_legacy "$RK_WT2" > "$h/.claude/corrections/history.jsonl"
  for step in "$RK_MAIN|$RK_SM|git checkout -- src/a.py|a-main" "$RK_WT|$RK_SW|git checkout -- src/a.py|a-wt" \
              "$RK_WT|$RK_SW|git checkout -- src/b.py|b-wt" "$RK_WT|$RK_SW|cd $RK_WT/src && git checkout -- a.py|a-sub" \
              "$RK_MAIN|$RK_SM|git checkout -- src/c.py|c-legacy"; do
    IFS='|' read -r d sid c l <<< "$step"
    revert_in "$c" "$sid" | HOME="$h" CLAUDE_PROJECT_DIR="$d" bash "$1"
    out="$out $l=$(tail -n 1 "$h/.claude/corrections/history.jsonl" | jq -r '.repeat')"
  done
  printf '%s' "${out# }"
}
RK_WANT="a-main=false a-wt=true b-wt=false a-sub=true c-legacy=true"
# Read as: a first revert is not a repeat; the same file in another worktree,
# or from a subdirectory of one, is; a file never reverted is not, though other
# files were (the old compare called index() on $now with itself); a legacy
# record from another worktree is mapped to its repo when read.
assert_eq "$(rk_scenario "$REVERT_HOOK" real)" "$RK_WANT" "repeat is keyed on the repository and the repo-relative file"
RK_H="$TMP_ROOT/rk-home-real/.claude/corrections/history.jsonl"
assert_eq "$(head -n 1 "$RK_H")" "$(rk_legacy "$RK_WT2")" "the legacy record on disk is left byte-for-byte"
rk_field() { jq -r --arg l "$1" "select(.prompt | endswith(\$l)) | .$2" "$RK_H" | tail -n 1; }
assert_eq "$(rk_field 'cd '"$RK_WT"'/src && git checkout -- a.py' repo)" "$RK_REPO" "a linked worktree's record names the MAIN worktree as repo"
assert_eq "$(rk_field 'cd '"$RK_WT"'/src && git checkout -- a.py' worktree)" "$RK_WT" "and its checkout root as worktree"
assert_eq "$(rk_field 'cd '"$RK_WT"'/src && git checkout -- a.py' project)" "$RK_WT/src" "while project stays the directory (the fields are additive)"
LAST=$(revert_in "git checkout -- src/a.py" "$RK_SM" | CLAUDE_PROJECT_DIR="$TMP_ROOT/rk-other" bash "$REVERT_HOOK"; tail -n 1 "$HISTORY")
assert_eq "$(jq -r '.repo + "|" + .worktree' <<< "$LAST")" "$TMP_ROOT/rk-other|$TMP_ROOT/rk-other" "outside a repository, repo and worktree are the directory"

# correction-detector writes the same key into both of its logs.
RK_CROSS="$HOME/.claude/corrections/cross-project-rules.jsonl"
correct_in "no, that's wrong, use the RK value instead" "$RK_SW" \
  | CLAUDE_PROJECT_DIR="$RK_WT/src" bash "$CORRECTION_HOOK" >/dev/null
assert_eq "$(jq -r 'select(.type=="explicit") | .repo' "$HISTORY" | tail -n 1)" "$RK_REPO" \
  "an explicit correction from a worktree subdirectory is filed under the repo"
assert_eq "$(tail -n 1 "$RK_CROSS" | jq -r '.repo + "|" + .project')" "$RK_REPO|$RK_WT/src" \
  "and so is its cross-project marker, project unchanged"

# ─── 4. explicit correction surfaces the concrete pair (gate: open) ──
section "correction-detector — concrete signal on explicit correction"
OUT=$(correct_in "no, that's wrong — revert it, use the config value instead" "$SID" \
        | CLAUDE_PROJECT_DIR="$PROJ" bash "$CORRECTION_HOOK")
CTX=$(jq -r '.hookSpecificOutput.additionalContext // ""' <<< "$OUT" 2>/dev/null)
assert_contains "$CTX" "Concrete signal" "explicit correction injects the concrete-signal block"
assert_contains "$CTX" "src/app.py" "concrete signal lists the rejected file"

# ─── 5. GATE: no recent rejected change → no concrete signal (no noise) ─
section "correction-detector — gate stays shut without a rejected change"
PROJ2="$TMP_ROOT/proj2"; mkdir -p "$PROJ2/.git"; echo "# p2" > "$PROJ2/CLAUDE.md"
OUT2=$(correct_in "no, use tabs instead" "no-shadow-session-xyz" \
        | CLAUDE_PROJECT_DIR="$PROJ2" bash "$CORRECTION_HOOK")
CTX2=$(jq -r '.hookSpecificOutput.additionalContext // ""' <<< "$OUT2" 2>/dev/null)
assert_contains "$CTX2" "A possible correction was detected" "correction still fires normally"
assert_not_contains "$CTX2" "Concrete signal" "no concrete-signal block when nothing was rejected"

# ─── 5b. precision: the user's own words, not hedges or pastes ───────
# Field data from one machine (230 explicit records, 19 projects): bare 应该
# ("probably") was the ONLY trigger for 80 of them, 要不要 ("whether") for 7,
# and in one project 25 of 83 came from text the user pasted or quoted. Each
# false fire told the model "a user correction was detected — write a rule".
section "correction-detector — fires on the user's words, not hedges or pastes"
fires() {
  correct_in "$1" "sess-precision" | CLAUDE_PROJECT_DIR="$PROJ2" bash "$CORRECTION_HOOK" 2>/dev/null \
    | jq -r '.hookSpecificOutput.additionalContext // ""' 2>/dev/null
}
_hist_before="$(wc -l < "$HISTORY" 2>/dev/null || echo 0)"
assert_eq "$(fires '应该是我起了一个头，他才发现已经毕业七年了')" "" "bare 应该 (probably) is not a correction"
assert_eq "$(fires '到底要不要买这个新手机？')" "" "要不要 (whether) is not a correction"
assert_eq "$(fires '帮我看看 <pasted_content id="ab12">Go back to filtering menu. Actually the X is better instead. 不对的尺码请退货</pasted_content>')" "" \
  "words inside a paste are not the user correcting"
assert_eq "$(fires '看看这个 <pasted_content id="u1">wrong, revert it, 不对')" "" "an unterminated paste is still a paste"
assert_eq "$(wc -l < "$HISTORY" 2>/dev/null || echo 0)" "$_hist_before" "none of those leaves a history record"
assert_contains "$(fires '你应该先读一下配置文件')" "keyword: '你应该'" "你应该 still fires, and the notice names the keyword"
assert_contains "$(fires '这个开关不应该放在最上面')" "keyword: '不应该'" "不应该 still fires"
assert_contains "$(fires '要不要加测试？不要用 mock')" "keyword: '不要'" "a real 不要 beside 要不要 still fires"
assert_contains "$(fires '不对，<pasted_content id="x1">plain page text</pasted_content> 用另一个')" "keyword: '不对'" \
  "a correction typed outside a paste still fires"
_ctx_en="$(fires 'no, that is wrong')"
assert_contains "$_ctx_en" "keyword: 'wrong'" "an English keyword is named without its boundary characters"
assert_contains "$_ctx_en" "First decide whether the user is rejecting something you did" \
  "the notice asks for a judgement before any rule is written"

# ─── 5c. conversation-mode projects ──────────────────────────────────
# A repository that is a conversation rather than a codebase (.claude/
# conversation-mode) gets a notice that asks for a one-line fix instead of a
# rule, and its text stays out of the cross-project log, which lives in the
# sync store with its own remote: one machine's copy already held 87 previews
# from such a repository.
section "correction-detector — conversation-mode projects"
_lines() { if [[ -f "$1" ]]; then wc -l < "$1" | tr -d ' '; else echo 0; fi; }
CROSS="$HOME/.claude/corrections/cross-project-rules.jsonl"
PROJC="$TMP_ROOT/proj-conv"; mkdir -p "$PROJC/.git" "$PROJC/.claude"; echo "# c" > "$PROJC/CLAUDE.md"
touch "$PROJC/.claude/conversation-mode"
_cross0=$(_lines "$CROSS"); _hist0=$(_lines "$HISTORY")
CTXC=$(correct_in "不对，是我起的头" "sess-conv" | CLAUDE_PROJECT_DIR="$PROJC" bash "$CORRECTION_HOOK" 2>/dev/null \
  | jq -r '.hookSpecificOutput.additionalContext // ""')
assert_contains "$CTXC" "This project is in conversation mode" "conversation mode gets the conversation notice"
assert_contains "$CTXC" "fix it in your reply in one plain sentence" "the notice asks for a one-line fix"
assert_not_contains "$CTXC" "Append a rule to" "conversation mode is not told to append a rule"
assert_not_contains "$CTXC" "Defect classes" "conversation mode does not get the code root-cause taxonomy"
assert_eq "$(_lines "$CROSS")" "$_cross0" "conversation text stays out of the synced cross-project log"
assert_eq "$(_lines "$HISTORY")" "$(( _hist0 + 1 ))" "the local history still counts it"
# Control: the same words in an ordinary project get the old notice and log.
CTXN=$(correct_in "不对，是我起的头" "sess-conv" | CLAUDE_PROJECT_DIR="$PROJ2" bash "$CORRECTION_HOOK" 2>/dev/null \
  | jq -r '.hookSpecificOutput.additionalContext // ""')
assert_contains "$CTXN" "Append a rule to" "control: an ordinary project still gets the rule-writing notice"
assert_eq "$(_lines "$CROSS")" "$(( _cross0 + 1 ))" "control: an ordinary project still feeds the cross-project log"
# A session marked private (a personal-mode skill touches the marker) behaves
# the same wherever it was started, here in an ordinary project.
mkdir -p "$HOME/.claude/private-sessions"; touch "$HOME/.claude/private-sessions/sess-private"
_cross1=$(_lines "$CROSS")
CTXP=$(correct_in "不对，你说反了" "sess-private" | CLAUDE_PROJECT_DIR="$PROJ2" bash "$CORRECTION_HOOK" 2>/dev/null \
  | jq -r '.hookSpecificOutput.additionalContext // ""')
assert_contains "$CTXP" "This project is in conversation mode" "a private session gets the conversation notice"
assert_contains "$CTXP" "write nothing about this conversation under ~/.claude" "the notice keeps the session out of the synced directory"
assert_eq "$(_lines "$CROSS")" "$_cross1" "a private session writes nothing to the cross-project log"

# ─── 5d. GATE: a dispatched worker's brief is not a correction ────────
# run-tasks-parallel.sh pipes the task brief into `claude -p` with
# CLADE_WORKER_TASK_ID exported; that brief is the worker's one and only
# "user prompt". Measured 2026-09-21: 13 of a fortnight's 72 explicit records
# were /loop briefs, logged once per retry. The SAME prompt that fires in
# case 5 must persist nothing and inject nothing here — the control is the
# env var alone, so deleting the guard turns both assertions red.
section "correction-detector — a worker session records no corrections"
BEFORE_W="$(wc -l < "$HISTORY" 2>/dev/null || echo 0)"
OUTW=$(correct_in "no, use tabs instead" "worker-session-abc" \
        | CLADE_WORKER_TASK_ID="batch-20260921-1" CLAUDE_PROJECT_DIR="$PROJ2" bash "$CORRECTION_HOOK")
AFTER_W="$(wc -l < "$HISTORY" 2>/dev/null || echo 0)"
if [[ "$BEFORE_W" == "$AFTER_W" ]]; then
  pass "worker brief persists no history record"
else fail "worker brief persists no history record" "history grew $BEFORE_W → $AFTER_W"; fi
assert_eq "$(jq -r '.hookSpecificOutput.additionalContext // ""' <<< "$OUTW" 2>/dev/null)" "" \
  "worker brief injects no rule-extraction context"

# ─── 5e. recall: rejections the keyword list missed; precision: tags ──
# Hand-labelled set, 364 owner messages typed after Workflow runs: the hook as
# of 2026-10-22 fired on 32 and caught 13 of the 37 rejections (precision 41%,
# recall 35%). 9 of its 19 false fires were a 对不对 tag question ("…, right?"),
# which carries 不对 inside it; the strip alone gives precision 57%. The added
# phrasings are measured only in-sample (see the hook's comment). The prompts
# below are synthetic, one per shape — the owner's own messages stay out of this
# public repository.
section "correction-detector — missed rejection phrasings, and tag questions"
# fires_with <hook> <prompt> — like fires(), against any copy of the hook.
fires_with() {
  correct_in "$2" "sess-recall" | CLAUDE_PROJECT_DIR="$PROJ2" bash "$1" 2>/dev/null \
    | jq -r '.hookSpecificOutput.additionalContext // ""' 2>/dev/null
}
assert_contains "$(fires '这个结果不太对，再查一下')" "keyword: '不太对'" "不太对 (not quite right) fires"
assert_contains "$(fires '你理解错我的意思')" "keyword: '理解错'" "理解错 (misunderstood) fires"
assert_contains "$(fires '你这里没懂我要什么')" "keyword: '没懂'" "没懂 (did not get it) fires"
assert_contains "$(fires '这两版我都不满意')" "keyword: '不满意'" "不满意 (not satisfied) fires"
assert_contains "$(fires '手机上还是打不开')" "keyword: '打不开'" "打不开 (will not open) fires"
assert_contains "$(fires '这几个任务做多了')" "keyword: '做多了'" "做多了 (did too much) fires"
assert_contains "$(fires '改完变成四不像了')" "keyword: '四不像'" "四不像 (neither one thing nor the other) fires"
assert_contains "$(fires '这一页说得太多了')" "keyword: '说得太多'" "说得太多 (says too much) fires"
_hist_tag="$(wc -l < "$HISTORY" 2>/dev/null || echo 0)"
assert_eq "$(fires '所以我们已经有单独的仓库了，对不对？')" "" "a 对不对 tag question is not a correction"
assert_eq "$(fires '你算一下这几个数对不对得上')" "" "对不对 inside a question is not a correction"
assert_eq "$(wc -l < "$HISTORY" 2>/dev/null || echo 0)" "$_hist_tag" "neither tag question leaves a history record"
# Controls: the strip ignores word boundaries, so it must not eat a real 不对
# that sits beside another 对 — after a word ending in 对, after another 不对,
# or after a tag in unpunctuated dictation — nor one the tag merely follows.
assert_contains "$(fires '不对不对，换一个方案')" "keyword: '不对'" "不对不对 (no, no) is still a rejection"
assert_contains "$(fires '不对不对不对')" "keyword: '不对'" "a longer run of 不对 is still a rejection"
assert_contains "$(fires '不对，我们只要第二版，对不对？')" "keyword: '不对'" "a rejection followed by a tag still fires"
assert_contains "$(fires '这个结论绝对不对')" "keyword: '不对'" "绝对不对 (absolutely wrong) is still a rejection"
assert_contains "$(fires '两份表的比对不对，数据错位了')" "keyword: '不对'" "比对不对 (the comparison is wrong) is still a rejection"
assert_contains "$(fires '这是同一个库对不对不对是两个库')" "keyword: '不对'" "a tag running into 不对 still fires"
assert_contains "$(fires '是这样对不对不对不对换一个')" "keyword: '不对'" "a tag running into 不对不对 still fires"
# ...while a tag after a word ending in 对 is still only a tag.
assert_eq "$(fires '这次的比对对不对？')" "" "a tag after a word ending in 对 is not a correction"

# ─── 6. session-key fallback when session_id absent ──────────────────
section "lib — \$PPID fallback when session_id missing"
echo '{"tool_input":{"file_path":"/tmp/x/nokey.py"}}' | bash "$SHADOW_HOOK"
if ls "$CP_SHADOW_DIR"/session-pid-*.jsonl >/dev/null 2>&1; then
  pass "falls back to a pid-keyed shadow file without session_id"
else fail "falls back to a pid-keyed shadow file without session_id" "no session-pid-* file"; fi

# ─── 7. prompt redaction before persistence ──────────────────────────
# history.jsonl and cross-project-rules.jsonl are appended to disk and may sit
# on a shared mount at 0664. A credential pasted into a correction must never
# reach either file — the model still sees the prompt, the disk copy does not.
section "correction-detector — secrets masked before any disk write"

PROJ3="$TMP_ROOT/proj3"; mkdir -p "$PROJ3/.git"; echo "# p3" > "$PROJ3/CLAUDE.md"
CROSS="$HOME/.claude/corrections/cross-project-rules.jsonl"

# Fake credentials, split so this file carries no contiguous scannable
# literal — checks.sh scans every staged diff and would block the commit
# that adds these very tests. Same convention as tests/test-checks.sh.
GH_TOKEN="ghp_""abcdefghijklmnopqrstuvwxyz0123456789"
correct_in "no, that's wrong, my token is $GH_TOKEN, put it back" "sess-redact-1" \
  | CLAUDE_PROJECT_DIR="$PROJ3" bash "$CORRECTION_HOOK" >/dev/null
REC="$(tail -n 1 "$HISTORY" 2>/dev/null)"
assert_contains "$REC" "<redacted:github_token>" "history.jsonl prompt field is masked"
assert_not_contains "$REC" "ghp_abcdefghijkl" "history.jsonl never holds the raw github token"
XREC="$(tail -n 1 "$CROSS" 2>/dev/null)"
assert_contains "$XREC" "<redacted:github_token>" "cross-project-rules.jsonl preview is masked"
assert_not_contains "$XREC" "ghp_abcdefghijkl" "cross-project preview never holds the raw token"

# Pairs the redact.py pattern widening with this write path: `sk_<hex>` is the
# shape that matched nothing before, and it only matters once the hook calls
# the redactor at all.
SK_KEY="sk_""d69f1a2b3c4d5e6f7081920a1b2c3d4e5f60718293a4b5c6"
correct_in "no, that's wrong, the key is $SK_KEY" "sess-redact-2" \
  | CLAUDE_PROJECT_DIR="$PROJ3" bash "$CORRECTION_HOOK" >/dev/null
REC2="$(tail -n 1 "$HISTORY" 2>/dev/null)"
assert_contains "$REC2" "<redacted:generic_secret_key>" "underscore-prefixed key masked end-to-end"
assert_not_contains "$REC2" "sk_d69f1a" "history.jsonl never holds the raw sk_ key"

# The redactor must not fail open when python3 is missing or broken — the
# documented failure mode is a malformed pattern raising at import. The
# degraded path detects and withholds rather than substituting, because a
# fixed-length substitution leaves the token's tail behind.
STUB="$TMP_ROOT/stub-nopy"; mkdir -p "$STUB"
printf '#!/bin/sh\nexit 1\n' > "$STUB/python3"; chmod +x "$STUB/python3"
AKIA_KEY="AKIA""IOSFODNN7EXAMPLE"
correct_in "no, that's wrong, the aws id is $AKIA_KEY" "sess-redact-3" \
  | PATH="$STUB:$PATH" CLAUDE_PROJECT_DIR="$PROJ3" bash "$CORRECTION_HOOK" >/dev/null
REC3="$(tail -n 1 "$HISTORY" 2>/dev/null)"
assert_contains "$REC3" "prompt withheld" "record is withheld when python3 is unavailable"
assert_not_contains "$REC3" "AKIAIOSFODNN7" "raw AWS key absent on the fallback path"

# ... and no tail of the key survives either. This is the assertion that a
# sed-substitution fallback would fail: it masks 32 of 48 chars and keeps 16.
correct_in "no, that's wrong, the key is $SK_KEY" "sess-redact-4" \
  | PATH="$STUB:$PATH" CLAUDE_PROJECT_DIR="$PROJ3" bash "$CORRECTION_HOOK" >/dev/null
REC4="$(tail -n 1 "$HISTORY" 2>/dev/null)"
assert_not_contains "$REC4" "5f60718293a4b5c6" "no trailing fragment of the key survives the fallback"

# The fallback must not over-withhold: a secret-free correction still keeps its
# text, which is the whole learning signal.
correct_in "no, that's wrong, use the config value instead" "sess-redact-5" \
  | PATH="$STUB:$PATH" CLAUDE_PROJECT_DIR="$PROJ3" bash "$CORRECTION_HOOK" >/dev/null
REC5="$(tail -n 1 "$HISTORY" 2>/dev/null)"
assert_contains "$REC5" "use the config value instead" "secret-free prompt keeps its text on the fallback path"

# Redaction sits BELOW the correction gate, so a non-correction prompt must
# still persist nothing at all. Pins the placement against a future move up.
BEFORE_N="$(wc -l < "$HISTORY" 2>/dev/null || echo 0)"
correct_in "please add a docstring to the parser" "sess-redact-6" \
  | CLAUDE_PROJECT_DIR="$PROJ3" bash "$CORRECTION_HOOK" >/dev/null
AFTER_N="$(wc -l < "$HISTORY" 2>/dev/null || echo 0)"
if [[ "$BEFORE_N" == "$AFTER_N" ]]; then
  pass "non-correction prompt persists nothing"
else fail "non-correction prompt persists nothing" "history grew $BEFORE_N → $AFTER_N"; fi

# ─── 7b. every record links back to its session and transcript ───────
# A corrected session is a ready-made eval only while its transcript can be
# found, and Claude Code deletes transcripts after 30 days. None of the 1,636
# records in the author's history.jsonl on 2026-11-05 carried a session field:
# correction-detector.sh resolved the id only after its append, and
# revert-detector.sh never did. Every assertion reads the record the hook
# APPENDED — `tail -n 1` alone would hand back the previous case's record when a
# call wrote nothing — and covers both hooks and both write paths: the lib's
# cp_append_history, and the plain `jq >>` used when lib/correction-pair.sh is
# missing.
section "both detectors — every record carries session_id and transcript_path"

# wrote_record <hook> <stdin-json> — the record this one call appended, or
# NO-RECORD when it appended none.
wrote_record() {
  local before after
  before=$(hist_lines)
  printf '%s' "$2" | CLAUDE_PROJECT_DIR="$PROJ2" bash "$1" >/dev/null 2>&1
  after=$(hist_lines)
  if [[ "$after" -eq $(( before + 1 )) ]]; then tail -n 1 "$HISTORY"; else echo "NO-RECORD"; fi
}
# link_input <cd|rd> <extra-json> [prompt-or-command] — a hook input for one
# detector: a correction prompt, or a Bash revert of src/app.py.
link_input() {
  if [[ "$1" == cd ]]; then
    jq -nc --arg p "${3:-no, that is wrong, use the config value instead}" --argjson x "$2" '{prompt:$p} + $x'
  else
    jq -nc --arg c "${3:-git checkout -- src/app.py}" --argjson x "$2" \
      '{tool_name:"Bash", tool_input:{command:$c}} + $x'
  fi
}
# link_of <cd|rd> <hook> <extra-json> — [session_id, transcript_path] as written;
# a missing key reads "<absent>", so an old record is not mistaken for a null one.
link_of() {
  local rec
  rec=$(wrote_record "$2" "$(link_input "$1" "$3")")
  if [[ "$rec" == NO-RECORD ]]; then echo NO-RECORD; return; fi
  jq -c '[(if has("session_id") then .session_id else "<absent>" end),
          (if has("transcript_path") then .transcript_path else "<absent>" end)]' <<< "$rec"
}
LINK_SID="99999999-8888-7777-6666-555555555555"
LINK_TP="$HOME/.claude/projects/-proj/$LINK_SID.jsonl"
link_both() { jq -nc --arg s "$LINK_SID" --arg t "$LINK_TP" '{session_id:$s, transcript_path:$t}'; }
LINK_WANT=$(jq -nc --arg s "$LINK_SID" --arg t "$LINK_TP" '[$s, $t]')

# The fallback write path: a copy of each hook beside every lib file EXCEPT
# correction-pair.sh, so cp_append_history is undefined. Shared with §8.
NOLIB_ROOT="$TMP_ROOT/nolib"
mkdir -p "$NOLIB_ROOT/configs/hooks/lib"
for _lf in "$REPO_ROOT"/configs/hooks/lib/*.sh; do
  [[ "${_lf##*/}" == correction-pair.sh ]] || ln -s "$_lf" "$NOLIB_ROOT/configs/hooks/lib/${_lf##*/}"
done
ln -s "$REPO_ROOT/configs/scripts" "$NOLIB_ROOT/configs/scripts"
CD_NOLIB="$NOLIB_ROOT/configs/hooks/correction-detector.sh"
RD_NOLIB="$NOLIB_ROOT/configs/hooks/revert-detector.sh"
cp "$CORRECTION_HOOK" "$CD_NOLIB"; cp "$REVERT_HOOK" "$RD_NOLIB"

# Both write paths, each proven to be the path it claims. The lib path clips a
# prompt past 1,800 characters and the fallback does not, so a long prompt is the
# witness: without it a missing lib that still loaded would pass as "fallback".
LINK_FILL=$(printf '%*s' 1900 '' | tr ' ' x)
link_write_path() {   # <cd|rd> <hook> <lib|fallback> <long prompt-or-command>
  local rec clip=false
  [[ "$3" == lib ]] && clip=true
  rec=$(wrote_record "$2" "$(link_input "$1" "$(link_both)" "$4")")
  assert_eq "$(jq -r '.prompt | contains("[clipped")' <<< "$rec" 2>/dev/null)" "$clip" \
    "$1/$3: the record came through the $3 write path"
  assert_eq "$(jq -c '[.session_id, .transcript_path]' <<< "$rec" 2>/dev/null)" "$LINK_WANT" \
    "$1/$3: the record carries the session id and transcript path it was given"
  rec=$(wrote_record "$2" "$(link_input "$1" '{}')")
  assert_eq "$(jq -c '[has("session_id"), .session_id, has("transcript_path"), .transcript_path]' <<< "$rec" 2>/dev/null)" \
    '[true,null,true,null]' "$1/$3: with no session in the input both fields are null, not absent"
}
link_write_path cd "$CORRECTION_HOOK" lib      "no, that is wrong: $LINK_FILL"
link_write_path cd "$CD_NOLIB"        fallback "no, that is wrong: $LINK_FILL"
link_write_path rd "$REVERT_HOOK"     lib      "echo $LINK_FILL; git checkout -- src/app.py"
link_write_path rd "$RD_NOLIB"        fallback "echo $LINK_FILL; git checkout -- src/app.py"

# The same inputs to both detectors, so the shared filter cannot diverge in
# behaviour. The id keeps only [A-Za-z0-9_-], the character set of the
# private-session marker check plus Kimi's session_ prefix; a transcript path is dropped, never trimmed,
# when it holds a control character, runs past 1,024 characters or is not a
# string.
LINK_1024="/$(printf '%*s' 1023 '' | tr ' ' a)"
LINK_1025="/$(printf '%*s' 1024 '' | tr ' ' a)"
link_cases() {   # <label> <extra-json> <expected [session_id, transcript_path]>
  local k h
  for k in cd rd; do
    if [[ "$k" == cd ]]; then h="$CORRECTION_HOOK"; else h="$REVERT_HOOK"; fi
    assert_eq "$(link_of "$k" "$h" "$2")" "$3" "$k: $1"
  done
}
link_cases "a hostile session id keeps only [A-Za-z0-9_-]" \
  "$(jq -nc --arg t "$LINK_TP" '{session_id:"../../a b;c\u0007", transcript_path:$t}')" \
  "$(jq -nc --arg t "$LINK_TP" '["abc", $t]')"
link_cases "a Kimi session id keeps its underscores" \
  "$(jq -nc --arg t "$LINK_TP" '{session_id:"session_kimi_01", transcript_path:$t}')" \
  "$(jq -nc --arg t "$LINK_TP" '["session_kimi_01", $t]')"
link_cases "a newline in the transcript path drops it" \
  "$(jq -nc --arg s "$LINK_SID" '{session_id:$s, transcript_path:"/tmp/a\nb.jsonl"}')" "[\"$LINK_SID\",null]"
link_cases "a tab in the transcript path drops it" \
  "$(jq -nc --arg s "$LINK_SID" '{session_id:$s, transcript_path:"/tmp/a\tb.jsonl"}')" "[\"$LINK_SID\",null]"
link_cases "DEL in the transcript path drops it" \
  "$(jq -nc --arg s "$LINK_SID" '{session_id:$s, transcript_path:"/tmp/a\u007fb.jsonl"}')" "[\"$LINK_SID\",null]"
link_cases "a C1 control (U+0085, NEL) in the transcript path drops it" \
  "$(jq -nc --arg s "$LINK_SID" '{session_id:$s, transcript_path:"/tmp/a\u0085b.jsonl"}')" "[\"$LINK_SID\",null]"
link_cases "a non-string transcript path is dropped" \
  "$(jq -nc --arg s "$LINK_SID" '{session_id:$s, transcript_path:5}')" "[\"$LINK_SID\",null]"
link_cases "a 1,025-character transcript path is dropped" \
  "$(jq -nc --arg s "$LINK_SID" --arg t "$LINK_1025" '{session_id:$s, transcript_path:$t}')" "[\"$LINK_SID\",null]"
link_cases "a 1,024-character transcript path is kept" \
  "$(jq -nc --arg s "$LINK_SID" --arg t "$LINK_1024" '{session_id:$s, transcript_path:$t}')" \
  "$(jq -nc --arg s "$LINK_SID" --arg t "$LINK_1024" '[$s, $t]')"
link_cases "a non-ASCII transcript path is not a control character" \
  "$(jq -nc --arg s "$LINK_SID" '{session_id:$s, transcript_path:"/tmp/项目/a.jsonl"}')" \
  "[\"$LINK_SID\",\"/tmp/项目/a.jsonl\"]"

# A mutation probe drops its rejection evidence, not its link: it is still a
# record of that session.
assert_eq "$(jq -c '[.revert_scope, .session_id]' <<< "$(wrote_record "$REVERT_HOOK" \
  "$(link_input rd "$(link_both)" 'git checkout -- src/app.py; git apply /tmp/p.patch')")")" \
  "[\"probe\",\"$LINK_SID\"]" "rd: a probe record keeps its session link"

# The filter is stated twice, once per hook; revert-detector.sh says it is
# correction-detector.sh's character for character. Pinned, with a guard
# against both extractions coming back empty and comparing equal.
link_filter() { sed -n '/(\.session_id \/\/ "" | tostring/,/| join("\\t")/p' "$1"; }
_lf_cd=$(link_filter "$CORRECTION_HOOK"); _lf_rd=$(link_filter "$REVERT_HOOK")
assert_contains "$_lf_cd" "transcript_path" "the session-link filter is found in correction-detector.sh"
assert_eq "$_lf_rd" "$_lf_cd" "revert-detector.sh carries correction-detector.sh's session-link filter verbatim"

# ─── 7c. a closed decision is appended to the decisions-of-record ledger ──
# "不要再提…", "别再问", "我说过了", "I already told you", "it is paused": the owner
# closing a question. It lived in one repository's memory and came back in
# another (14 re-raises over 8 repositories, measured 2026-12-07), so the hook
# appends one line to ~/.claude/decisions-of-record.md, which session-context.sh
# loads in every later session whose directory the line's scope names. Vendor
# names and paths are synthetic.
section "correction-detector — a closed decision goes to the decisions ledger"
LEDGER="$HOME/.claude/decisions-of-record.md"
PROJD="$HOME/work/app-d"; mkdir -p "$PROJD/.git"; echo "# d" > "$PROJD/CLAUDE.md"
# decide <prompt> [hook] [dir] — the injected notice for a prompt typed in <dir>.
decide() {
  correct_in "$1" "sess-decide" | CLAUDE_PROJECT_DIR="${3:-$PROJD}" bash "${2:-$CORRECTION_HOOK}" 2>/dev/null \
    | jq -r '.hookSpecificOutput.additionalContext // ""' 2>/dev/null
}
dec_lines() { if [[ -f "$LEDGER" ]]; then grep -c '^[0-9]\{4\}-' "$LEDGER" | tr -d ' '; else echo 0; fi; }
rm -f "$LEDGER"
CTXD=$(decide '我之前跟你说过了，不要再提 VendorQ 了')
assert_eq "$(dec_lines)" "1" "a closed decision appends one ledger line"
assert_contains "$(tail -1 "$LEDGER")" " | ~/work/app-d | (auto, unreviewed) 我之前跟你说过了，不要再提 VendorQ 了 |" \
  "the line is dated, scoped to this project with ~ for HOME, and marked unreviewed"
assert_contains "$CTXD" "one line was appended to $LEDGER" "the notice names the ledger"
assert_contains "$CTXD" "If the owner is not closing a question, delete the line" "the notice asks for a review of the guess"
assert_eq "$(stat -c %a "$LEDGER" 2>/dev/null || stat -f %Lp "$LEDGER")" "600" "a new ledger is private (0600)"
assert_contains "$(head -2 "$LEDGER")" "YYYY-MM-DD | scope | decision | never-mention terms" "a new ledger opens with its format"
CTXD=$(decide '我之前跟你说过了，不要再提 VendorQ 了')
assert_eq "$(dec_lines)" "1" "the same decision again is not appended twice"
assert_contains "$CTXD" "is already in $LEDGER for this project" "a repeat says the line is already there"
# 别再问 and 我说过 hold no PATTERNS trigger: the decision opens the gate itself.
_h0=$(_lines "$HISTORY")
assert_contains "$(decide '这个别再问了')" "keyword: '别再问'" "别再问 (stop asking) fires on its own"
assert_eq "$(_lines "$HISTORY")" "$(( _h0 + 1 ))" "and is recorded in the history like any correction"
assert_contains "$(decide 'stop asking about the old site, I already told you')" "keyword: 'stop asking'" "an English closing phrase fires"
assert_contains "$(decide 'that project is paused')" "keyword: 'project is paused'" "a paused workstream fires"
assert_eq "$(dec_lines)" "4" "each of those appended its own line"
_n0=$(dec_lines)
assert_eq "$(decide '我说过的那个文件在哪')" "" "我说过的 (the one I mentioned) refers back and does not fire"
assert_eq "$(decide '我又提交了一次')" "" "又提交 (committed again) is not 又提 (raised again)"
assert_eq "$(decide '训练暂停了，看看日志')" "" "a paused job is a status, not a decision"
assert_not_contains "$(decide '不要用 mock，用真实数据')" "decisions-of-record" "an ordinary correction gets no ledger notice"
assert_eq "$(dec_lines)" "$_n0" "neither of those touches the ledger"
# What is persisted: redacted, paste stripped, one line, `|` replaced, bounded.
_key="sk-ant-$(head -c 48 < /dev/zero | tr '\0' 'k')"
decide "不要再提醒我换 key 了 $_key" >/dev/null
assert_not_contains "$(cat "$LEDGER")" "$_key" "a credential in the prompt never reaches the ledger"
assert_contains "$(tail -1 "$LEDGER")" "不要再提醒我换 key 了" "the rest of that prompt does"
decide "$(printf '别再问 a|b <pasted_content id="p1">PASTE-SENTINEL</pasted_content>\nsecond line')" >/dev/null
_last=$(tail -1 "$LEDGER")
assert_not_contains "$_last" "PASTE-SENTINEL" "pasted content stays out of the ledger"
assert_contains "$_last" "别再问 a/b second line |" "a multi-line prompt is one line, its | replaced"
assert_eq "$(tr -cd '|' <<< "$_last" | wc -c | tr -d ' ')" "3" "the line keeps exactly the three field separators"
decide "别再问 $(head -c 1000 < /dev/zero | tr '\0' 'w')" >/dev/null
_text=$(tail -1 "$LEDGER" | awk -F' [|] ' '{print $3}')
if [[ ${#_text} -gt 150 && ${#_text} -le 225 ]]; then pass "a long prompt is clipped (${#_text} characters with the marker)"
else fail "a long prompt is clipped" "got ${#_text} characters"; fi
# Bounded file; private conversations and workers never write.
_n1=$(dec_lines)
PROJDC="$HOME/work/app-conv"; mkdir -p "$PROJDC/.git" "$PROJDC/.claude"; touch "$PROJDC/.claude/conversation-mode"
decide '别再问这个了，CONV-SENTINEL' "" "$PROJDC" >/dev/null
assert_not_contains "$(cat "$LEDGER")" "CONV-SENTINEL" "a conversation-mode project writes nothing to the ledger"
correct_in '别再问这个了，WORKER-SENTINEL' "sess-w" | CLADE_WORKER_TASK_ID=batch-1 CLAUDE_PROJECT_DIR="$PROJD" \
  bash "$CORRECTION_HOOK" >/dev/null 2>&1
assert_not_contains "$(cat "$LEDGER")" "WORKER-SENTINEL" "a dispatched worker writes nothing to the ledger"
cp "$LEDGER" "$TMP_ROOT/ledger.keep"
head -c 70000 < /dev/zero | tr '\0' '#' >> "$LEDGER"
decide '别再问这个了，FULL-SENTINEL' >/dev/null
assert_not_contains "$(cat "$LEDGER")" "FULL-SENTINEL" "a ledger past 64 KiB takes no more lines"
rm -f "$LEDGER"
# The seam: the line one hook appends, the other shows, in this project only.
rm -rf "${PROJD:?}/.git"; git init -q "$PROJD" >/dev/null 2>&1   # a real repository now: session-context.sh needs one
PROJO="$HOME/work/app-o"; git init -q "$PROJO" >/dev/null 2>&1
decide '我之前跟你说过了，不要再提 VendorS 了' >/dev/null
sc_out() { echo '{}' | CLAUDE_PROJECT_DIR="$1" bash "$REPO_ROOT/configs/hooks/session-context.sh" 2>/dev/null \
  | jq -r '.hookSpecificOutput.additionalContext // ""'; }
assert_contains "$(sc_out "$PROJD")" "(auto, unreviewed) 我之前跟你说过了，不要再提 VendorS 了" \
  "the next session in this project is shown the decision"
assert_not_contains "$(sc_out "$PROJO")" "VendorS" "a session in another project is not"

# ─── 7c. a file written from the shell enters the shadow ─────────────
# The shadow heard only Edit|Write, so `sed -i`, `cat > f` and heredoc scripts
# never reached it and every reader was blind to those files. The hook now
# snapshots `git status` + blob ids on PreToolUse Bash and records what changed
# on PostToolUse Bash. Each case runs Pre → the write → Post through the hook.
section "edit-shadow-detector — writes made through Bash"
SETTINGS="$REPO_ROOT/configs/settings-hooks.json"
_wired() { jq -r --arg ev "$1" '.hooks[$ev][] | select(.matcher == "Bash") | .hooks[]
  | select(.command | endswith("/edit-shadow-detector.sh")) | (.async // false)' "$SETTINGS"; }
assert_eq "$(_wired PreToolUse)" "false" "wired on PreToolUse Bash, sync: the snapshot must exist before the command runs"
assert_eq "$(_wired PostToolUse)" "true" "wired on PostToolUse Bash, async: data only"
assert_eq "$(_wired PostToolUseFailure)" "true" "wired on PostToolUseFailure Bash, async: a command that exits non-zero fires only that event"
BR="$TMP_ROOT/bashrepo"; BSID="bash-shadow-session"; BSF="$CP_SHADOW_DIR/session-$BSID.jsonl"
mkdir -p "$BR" && git -C "$BR" init -q
printf 'one\n' > "$BR/a.txt"; printf 'two\n' > "$BR/b.txt"; printf 'three\n' > "$BR/c.txt"
git -C "$BR" add . && git -C "$BR" -c user.name=t -c user.email=t@t commit -qm init
bash_call() {  # <hook> <tool_use_id> <shell command run between Pre and Post> [env...]
  local h="$1" id="$2" cmd="$3"; shift 3
  local in='{"hook_event_name":$e,"tool_name":"Bash","tool_use_id":$i,"cwd":$c,"session_id":$s,"tool_input":{"command":$x}}'
  jq -nc --arg e PreToolUse --arg i "$id" --arg c "$BR" --arg s "$BSID" --arg x "$cmd" "$in" | env "$@" bash "$h"
  (cd "$BR" && eval "$cmd") >/dev/null 2>&1
  jq -nc --arg e "${POST_EVENT:-PostToolUse}" --arg i "$id" --arg c "$BR" --arg s "$BSID" --arg x "$cmd" "$in" | env "$@" bash "$h"
}
bash_recorded() { [[ -f "$BSF" ]] && jq -r 'select(.via == "bash") | .file' "$BSF" | sed "s|^$BR/||" | sort | tr '\n' ' '; }
printf 'dirty before\n' >> "$BR/c.txt"
bash_call "$SHADOW_HOOK" t1 "sed -i.bak 's/one/ONE/' a.txt && rm a.txt.bak && printf x >> c.txt && printf n > new.txt"
assert_eq "$(bash_recorded)" "a.txt c.txt new.txt " "sed -i, an append to an already-dirty file and a new file are recorded"
assert_eq "$(ls "$CP_SHADOW_DIR" | grep -c '^pre-')" "0" "the PostToolUse run removes its snapshot"
rm -f "$BSF"
bash_call "$SHADOW_HOOK" t2 "git add -A && ls >/dev/null"
assert_eq "$(bash_recorded)" "" "staging and reading change no file, so nothing is recorded"
git -C "$BR" -c user.name=t -c user.email=t@t commit -qm two
bash_call "$SHADOW_HOOK" t3 "git reset -q --soft HEAD~1"
assert_eq "$(bash_recorded)" "" "a change only to the index (reset --soft) is not a write"
bash_call "$SHADOW_HOOK" t4 "for i in 1 2 3; do echo \$i > bulk\$i.txt; done" CP_BASH_SHADOW_MAX=2
assert_eq "$(bash_recorded)" "" "a command that changes more paths than the cap records none"
bash_call "$SHADOW_HOOK" t5 "printf y > d.txt" CP_BASH_DIRTY_MAX=2
assert_eq "$(bash_recorded)" "" "past the dirty-path limit no snapshot is taken, so nothing is diffed"
rm -f "$BSF"; POST_EVENT=PostToolUseFailure bash_call "$SHADOW_HOOK" t5f "printf 'f\n' > a.txt && false"
assert_eq "$(bash_recorded)" "a.txt " "a write followed by a failing step is recorded from PostToolUseFailure"
rm -f "$BSF"
jq -nc --arg c "$BR" --arg s "$BSID" '{hook_event_name:"PostToolUse",tool_name:"Bash",tool_use_id:"t6",cwd:$c,session_id:$s,tool_input:{command:"x"}}' | bash "$SHADOW_HOOK"
assert_eq "$(bash_recorded)" "" "a PostToolUse with no snapshot records nothing"
# What the readers receive: revert-detector pairs the revert with the Bash write.
bash_call "$SHADOW_HOOK" t7 "printf 'rewritten\n' > b.txt"
revert_in "git checkout -- b.txt" "$BSID" | CLAUDE_PROJECT_DIR="$BR" bash "$REVERT_HOOK"
assert_eq "$(tail -n 1 "$HISTORY" | jq -c '.reverted_files')" "[\"$BR/b.txt\"]" "revert-detector pairs a revert with a file Bash wrote"
OUT=$(correct_in "no, that's wrong — put b back" "$BSID" | CLAUDE_PROJECT_DIR="$BR" bash "$CORRECTION_HOOK")
assert_contains "$(jq -r '.hookSpecificOutput.additionalContext // ""' <<< "$OUT")" "b.txt" "correction-detector lists the Bash-written file in its concrete signal"

# ─── 8. mutations: each guard of §3i–§3k and §5e, removed, turns its case red ──
# A case that cannot fail is not evidence. Each mutant below is a copy of the
# hook with ONE guard deleted, placed beside the real lib/ and scripts/ so it
# still runs; the case that pins that guard is re-run against it and must see
# the old behaviour. The control rewords a comment and must stay correct. An
# anchor that no longer occurs exactly once is a failure, not a skip.
section "mutations — each new guard, removed, turns its case red"
MUT_ROOT="$TMP_ROOT/mut"
mkdir -p "$MUT_ROOT/configs/hooks"
ln -s "$REPO_ROOT/configs/hooks/lib" "$MUT_ROOT/configs/hooks/lib"
ln -s "$REPO_ROOT/configs/scripts" "$MUT_ROOT/configs/scripts"
# mutant <src> <name> <anchor> <replacement> [root] — literal text, not a regex.
# [root] defaults to MUT_ROOT; §7b's NOLIB_ROOT puts the mutant on the fallback
# write path instead.
mutant() {
  local out="${5:-$MUT_ROOT}/configs/hooks/$2"
  MUT_A="$3" MUT_R="$4" awk '
    { buf = buf (NR > 1 ? "\n" : "") $0 }
    END {
      a = ENVIRON["MUT_A"]; r = ENVIRON["MUT_R"]; s = buf; out = ""; n = 0
      while ((i = index(s, a)) > 0) { out = out substr(s, 1, i - 1) r; s = substr(s, i + length(a)); n++ }
      if (n != 1) exit 3
      printf "%s\n", out s
    }' "$1" > "$out" || return 1
  printf '%s' "$out"
}
anchor_lost() { fail "mutation '$1': its anchor no longer matches the hook exactly once"; }

_m="the agent_id guard"
if M=$(mutant "$REVERT_HOOK" m-agent.sh 'if [[ -n "$AGENT_ID" ]]; then' 'if false; then'); then
  assert_eq "$(reverts_recorded "$M" '{"agent_id":"a1b2c3d4e5f60718"}')" "1" "mutant without $_m: a subagent revert is recorded again"
else anchor_lost "$_m"; fi

_m="the worker guard"
if M=$(mutant "$REVERT_HOOK" m-worker.sh 'if [[ -n "${CLADE_WORKER_TASK_ID:-}" ]]; then' 'if false; then'); then
  assert_eq "$(reverts_recorded "$M" '{}' CLADE_WORKER_TASK_ID=batch-20261023-1)" "1" "mutant without $_m: a worker revert is recorded again"
else anchor_lost "$_m"; fi

_m="the added phrasings"
if M=$(mutant "$CORRECTION_HOOK" m-phrasings.sh '|不太对|理解错|没懂|不满意|打不开|做多了|四不像|说的太多|说得太多'\''' "'"); then
  assert_eq "$(fires_with "$M" '这个结果不太对，再查一下')" "" "mutant without $_m: 不太对 no longer fires"
else anchor_lost "$_m"; fi

_m="the 对不对 strip"
if M=$(mutant "$CORRECTION_HOOK" m-tag.sh 'SCAN="${SCAN//对不对/}"' ':'); then
  assert_contains "$(fires_with "$M" '所以我们已经有单独的仓库了，对不对？')" "keyword: '不对'" "mutant without $_m: the tag question fires again"
else anchor_lost "$_m"; fi

_m="the 不对不对 split"
if M=$(mutant "$CORRECTION_HOOK" m-double.sh 'while [[ "$SCAN" == *不对不对* ]]; do SCAN="${SCAN//不对不对/不对 不对}"; done' ':'); then
  assert_eq "$(fires_with "$M" '不对不对，换一个方案')" "" "mutant without $_m: 不对不对 is swallowed by the strip"
else anchor_lost "$_m"; fi

# One pass leaves a pair when a tag runs into 不对不对: the shortest input that
# tells the loop from a single substitution (found by enumerating every string
# of up to 10 characters over 不/对/绝/X).
_m="the split loop"
if M=$(mutant "$CORRECTION_HOOK" m-once.sh 'while [[ "$SCAN" == *不对不对* ]]; do SCAN="${SCAN//不对不对/不对 不对}"; done' 'SCAN="${SCAN//不对不对/不对 不对}"'); then
  assert_eq "$(fires_with "$M" '是这样对不对不对不对换一个')" "" "mutant splitting once instead of $_m: a tag running into 不对不对 is swallowed"
else anchor_lost "$_m"; fi

_m="the 对-word split"
if M=$(mutant "$CORRECTION_HOOK" m-word.sh 'for _w in 绝对 比对 核对 校对 相对 针对 配对; do SCAN="${SCAN//${_w}不对/${_w} 不对}"; done' ':'); then
  assert_eq "$(fires_with "$M" '这个结论绝对不对')" "" "mutant without $_m: 绝对不对 is swallowed by the strip"
else anchor_lost "$_m"; fi

# §7b — the session link. Each mutant restores one way the old hooks lost it.
NL=$'\n'
_m="the session fields in correction-detector's record"
if M=$(mutant "$CORRECTION_HOOK" m-cd-fields.sh ",${NL}            session_id: (\$sid | if . == \"\" then null else . end),${NL}            transcript_path: (\$tp | if . == \"\" then null else . end)}'" "}'"); then
  assert_eq "$(link_of cd "$M" "$(link_both)")" '["<absent>","<absent>"]' "mutant without $_m: the record has no session link again"
else anchor_lost "$_m"; fi

_m="the session fields in revert-detector's record"
if M=$(mutant "$REVERT_HOOK" m-rd-fields.sh ",${NL}         session_id:(\$sid | if . == \"\" then null else . end),${NL}         transcript_path:(\$tp | if . == \"\" then null else . end)}'" "}'"); then
  assert_eq "$(link_of rd "$M" "$(link_both)")" '["<absent>","<absent>"]' "mutant without $_m: the record has no session link again"
else anchor_lost "$_m"; fi

# Each write path binds the resolved values itself; an empty binding on one path
# leaves the other path green, so each is mutated on its own root.
_m="correction-detector's lib-path binding"
if M=$(mutant "$CORRECTION_HOOK" m-cd-bind-lib.sh "--arg sid \"\$_CD_SID\" \\${NL}    --arg tp \"\$_CD_TRANSCRIPT\" \\${NL}    \"\$CD_RECORD\"${NL}else" "--arg sid \"\" \\${NL}    --arg tp \"\" \\${NL}    \"\$CD_RECORD\"${NL}else"); then
  assert_eq "$(link_of cd "$M" "$(link_both)")" '[null,null]' "mutant without $_m: the lib path writes no link"
else anchor_lost "$_m"; fi

_m="correction-detector's fallback-path binding"
if M=$(mutant "$CORRECTION_HOOK" m-cd-bind-fb.sh "--arg sid \"\$_CD_SID\" \\${NL}    --arg tp \"\$_CD_TRANSCRIPT\" \\${NL}    \"\$CD_RECORD\" >>" "--arg sid \"\" \\${NL}    --arg tp \"\" \\${NL}    \"\$CD_RECORD\" >>" "$NOLIB_ROOT"); then
  assert_eq "$(link_of cd "$M" "$(link_both)")" '[null,null]' "mutant without $_m: the fallback path writes no link"
else anchor_lost "$_m"; fi

_m="revert-detector's lib-path binding"
if M=$(mutant "$REVERT_HOOK" m-rd-bind-lib.sh "--arg sid \"\$SESSION_ID\" \\${NL}    --arg tp \"\$TRANSCRIPT_PATH\" \\${NL}    \"\$RECORD\"${NL}else" "--arg sid \"\" \\${NL}    --arg tp \"\" \\${NL}    \"\$RECORD\"${NL}else"); then
  assert_eq "$(link_of rd "$M" "$(link_both)")" '[null,null]' "mutant without $_m: the lib path writes no link"
else anchor_lost "$_m"; fi

_m="revert-detector's fallback-path binding"
if M=$(mutant "$REVERT_HOOK" m-rd-bind-fb.sh "--arg sid \"\$SESSION_ID\" \\${NL}    --arg tp \"\$TRANSCRIPT_PATH\" \\${NL}    \"\$RECORD\" \\" "--arg sid \"\" \\${NL}    --arg tp \"\" \\${NL}    \"\$RECORD\" \\" "$NOLIB_ROOT"); then
  assert_eq "$(link_of rd "$M" "$(link_both)")" '[null,null]' "mutant without $_m: the fallback path writes no link"
else anchor_lost "$_m"; fi

# The filter's three guards, removed from each hook in turn.
_LINK_CTRL=$(jq -nc --arg s "$LINK_SID" '{session_id:$s, transcript_path:"/tmp/a\nb.jsonl"}')
_LINK_LONG=$(jq -nc --arg s "$LINK_SID" --arg t "$LINK_1025" '{session_id:$s, transcript_path:$t}')
_LINK_HOST=$(jq -nc --arg t "$LINK_TP" '{session_id:"../../a b;c\u0007", transcript_path:$t}')
_LINK_KIMI=$(jq -nc --arg t "$LINK_TP" '{session_id:"session_kimi_01", transcript_path:$t}')
for _k in cd rd; do
  if [[ "$_k" == cd ]]; then _src="$CORRECTION_HOOK"; else _src="$REVERT_HOOK"; fi
  _m="$_k's control-character guard"
  if M=$(mutant "$_src" "m-$_k-ctrl.sh" 'and (explode | all(. >= 32 and . != 127 and (. < 128 or . > 159)))' 'and true'); then
    assert_eq "$(link_of "$_k" "$M" "$_LINK_CTRL")" "[\"$LINK_SID\",\"/tmp/a\\nb.jsonl\"]" "mutant without $_m: a newline reaches the record"
  else anchor_lost "$_m"; fi
  _m="$_k's length cap"
  if M=$(mutant "$_src" "m-$_k-len.sh" 'type == "string" and length <= 1024' 'type == "string"'); then
    assert_eq "$(link_of "$_k" "$M" "$_LINK_LONG")" "$(jq -nc --arg s "$LINK_SID" --arg t "$LINK_1025" '[$s, $t]')" "mutant without $_m: a 1,025-character path is kept"
  else anchor_lost "$_m"; fi
  _m="$_k's session-id character set"
  if M=$(mutant "$_src" "m-$_k-sid.sh" 'map(select((. >= 48 and . <= 57) or (. >= 65 and . <= 90) or (. >= 97 and . <= 122) or . == 45 or . == 95))' 'map(.)'); then
    assert_eq "$(link_of "$_k" "$M" "$_LINK_HOST")" "$(jq -nc --arg t "$LINK_TP" '["../../a b;c\u0007", $t]')" "mutant without $_m: a hostile id reaches the record unfiltered"
  else anchor_lost "$_m"; fi
  _m="$_k's Kimi session-id underscore preservation"
  if M=$(mutant "$_src" "m-$_k-kimi-sid.sh" ' or . == 95' ''); then
    assert_eq "$(link_of "$_k" "$M" "$_LINK_KIMI")" "$(jq -nc --arg t "$LINK_TP" '["sessionkimi01", $t]')" "mutant without $_m: the underscores are stripped again"
  else anchor_lost "$_m"; fi
done

# The private-session check now reads the id resolved before the append. Cut
# that and a session marked private gets the rule-writing notice again (§5c).
fires_with_sid() {   # <hook> <prompt> <session_id>
  correct_in "$2" "$3" | CLAUDE_PROJECT_DIR="$PROJ2" bash "$1" 2>/dev/null \
    | jq -r '.hookSpecificOutput.additionalContext // ""' 2>/dev/null
}
assert_contains "$(fires_with_sid "$CORRECTION_HOOK" "不对，你说反了" sess-private)" "This project is in conversation mode" \
  "control: the real hook still recognises the private session"
_m="the id the private-session check reuses"
if M=$(mutant "$CORRECTION_HOOK" m-cd-private.sh '_CD_SID="${_CD_LINK%%"$_CD_TAB"*}"' '_CD_SID=""'); then
  assert_not_contains "$(fires_with_sid "$M" "不对，你说反了" sess-private)" "This project is in conversation mode" \
    "mutant without $_m: a private session is no longer recognised"
else anchor_lost "$_m"; fi

_m="the index-only restore guard"
if M=$(mutant "$REVERT_HOOK" m-index.sh 'rd_restore_index_only "$seg" && return 1' ':'); then
  _s=$(scope_via "$M" 'git restore --staged .')
  assert_eq "$([[ "$_s" != none ]] && echo recorded || echo none)" "recorded" \
    "mutant without $_m: an unstage is filed as a revert again"
else anchor_lost "$_m"; fi

_m="the index-only pathspec skip"
if M=$(mutant "$REVERT_HOOK" m-index-paths.sh 'rd_restore_index_only "$seg" && continue' ':'); then
  scope_via "$M" 'git restore --staged src/util.py && git checkout -- src/app.py' >/dev/null
  assert_contains "$(jq -c '.revert_paths' <<< "$(tail -n 1 "$HISTORY")")" "src/util.py" \
    "mutant without $_m: the unstaged path is listed as reverted again"
else anchor_lost "$_m"; fi

_m="the redirect-into-the-file edit"
if M=$(mutant "$REVERT_HOOK" m-redirect.sh 'rd_redirects_into "$seg" "$p" "$var" && return 0' ':'); then
  assert_eq "$(scope_via "$M" 'git show HEAD~1:src/app.py > src/app.py; git checkout -- src/app.py')" "paths" \
    "mutant without $_m: a redirect-written probe is a rejection again"
else anchor_lost "$_m"; fi

_m="the saved-diff-applied signal"
if M=$(mutant "$REVERT_HOOK" m-moved.sh '[[ -n "$t" && "$seg" == *"$t"* ]] && return 0' ':'); then
  assert_eq "$(scope_via "$M" 'git diff -- src/app.py > /tmp/m.patch && git -C /tmp/wt apply /tmp/m.patch && git restore -- src/app.py')" "paths" \
    "mutant without $_m: a moved change is a rejection again"
else anchor_lost "$_m"; fi

_m="a reworded comment (no-op control)"
if M=$(mutant "$CORRECTION_HOOK" m-noop.sh 'A tag question asks; it does not reject' 'A tag question asks, it does not reject'); then
  assert_eq "$(fires_with "$M" '所以我们已经有单独的仓库了，对不对？')" "" "control mutant ($_m): the tag question stays silent"
else anchor_lost "$_m"; fi

# §7c: each decisions-ledger guard, removed, turns its case red.
rm -f "$LEDGER"
_m="the decision opening the gate"
if M=$(mutant "$CORRECTION_HOOK" m-dgate.sh '  MATCHED=true
  MATCHED_TERM="$DECISION_TERM"' ':'); then
  assert_eq "$(fires_with "$M" '这个别再问了')" "" "mutant without $_m: 别再问 is silent again"
else anchor_lost "$_m"; fi
_m="the ledger append"
if M=$(mutant "$CORRECTION_HOOK" m-dappend.sh '_dline=$(_cd_append_decision "$DECISIONS_FILE"' '_dline=$(: "$DECISIONS_FILE"'); then
  decide '不要再提 VendorM 了' "$M" >/dev/null
  assert_eq "$(dec_lines)" "0" "mutant without $_m: nothing reaches the ledger"
else anchor_lost "$_m"; fi
_m="the duplicate check"
if M=$(mutant "$CORRECTION_HOOK" m-ddup.sh 'grep -qF -- " | ${scope} | ${text} |" "$f" 2>/dev/null && return 2' ':'); then
  decide '不要再提 VendorM 了' "$M" >/dev/null; decide '不要再提 VendorM 了' "$M" >/dev/null
  assert_eq "$(dec_lines)" "2" "mutant without $_m: the same decision is appended twice"
else anchor_lost "$_m"; fi
rm -f "$LEDGER"
_m="the size cap"
if M=$(mutant "$CORRECTION_HOOK" m-dcap.sh '[[ "${size:-0}" -lt 65536 ]] || return 1' ':'); then
  head -c 70000 < /dev/zero | tr '\0' '#' > "$LEDGER"
  decide '别再问这个了，CAP-SENTINEL' "$M" >/dev/null
  assert_contains "$(cat "$LEDGER")" "CAP-SENTINEL" "mutant without $_m: a full ledger keeps growing"
else anchor_lost "$_m"; fi
rm -f "$LEDGER"
_m="the field-separator replacement"
if M=$(mutant "$CORRECTION_HOOK" m-dpipe.sh '  _dtext="${_dtext//|//}"' ':'); then
  decide '别再问 a|b' "$M" >/dev/null
  assert_eq "$(tail -1 "$LEDGER" | tr -cd '|' | wc -c | tr -d ' ')" "4" "mutant without $_m: a | in the prompt adds a field"
else anchor_lost "$_m"; fi
_m="the paste strip"
if M=$(mutant "$CORRECTION_HOOK" m-dpaste.sh '_dtext="$(_strip_pasted "$PROMPT_SAFE")"' '_dtext="$PROMPT_SAFE"'); then
  decide '别再问 <pasted_content id="p2">PASTE2-SENTINEL</pasted_content>' "$M" >/dev/null
  assert_contains "$(cat "$LEDGER")" "PASTE2-SENTINEL" "mutant without $_m: pasted text reaches the ledger"
else anchor_lost "$_m"; fi
_m="the redaction"
if M=$(mutant "$CORRECTION_HOOK" m-dredact.sh '_dtext="$(_strip_pasted "$PROMPT_SAFE")"' '_dtext="$(_strip_pasted "$PROMPT")"'); then
  decide "不要再提醒我换 key 了 $_key" "$M" >/dev/null
  assert_contains "$(cat "$LEDGER")" "$_key" "mutant without $_m: the credential reaches the ledger"
else anchor_lost "$_m"; fi
_m="the 200-character clip"
if M=$(mutant "$CORRECTION_HOOK" m-dclip.sh '[[ ${#_dtext} -gt 200 ]] && _dtext="${_dtext:0:200}…"' ':'); then
  decide "别再问 $(head -c 1000 < /dev/zero | tr '\0' 'v')" "$M" >/dev/null
  _t=$(tail -1 "$LEDGER" | awk -F' [|] ' '{print $3}')
  if [[ ${#_t} -gt 225 ]]; then pass "mutant without $_m: the whole prompt reaches the ledger (${#_t})"
  else fail "mutant without $_m: the whole prompt reaches the ledger" "got ${#_t}"; fi
else anchor_lost "$_m"; fi
_m="the append sitting below the conversation-mode exit"
if M=$(mutant "$CORRECTION_HOOK" m-dconv.sh 'if [[ -f "$PROJECT/.claude/conversation-mode" ]] \' 'if false \'); then
  decide '别再问这个了，CONV2-SENTINEL' "$M" "$PROJDC" >/dev/null
  assert_contains "$(cat "$LEDGER")" "CONV2-SENTINEL" "mutant without $_m: a conversation reaches the ledger"
else anchor_lost "$_m"; fi
_m="the 提交 deletion"
if M=$(mutant "$CORRECTION_HOOK" m-dcommit.sh '"${SCAN//提交/}"' '"$SCAN"'); then
  assert_contains "$(fires_with "$M" '我又提交了一次')" "keyword: '又提'" "mutant without $_m: 又提交 fires as a closed decision"
else anchor_lost "$_m"; fi
_m="the particle after 我说过"
if M=$(mutant "$CORRECTION_HOOK" m-dshuo.sh '说过(了|啊|吧|，|,|。|[.]|!|！| |$)' '说过'); then
  assert_contains "$(fires_with "$M" '我说过的那个文件在哪')" "keyword: '我说过'" "mutant without $_m: a back-reference fires"
else anchor_lost "$_m"; fi

# §3l: the repo key, the read-time map, the repo-relative compare, the
# file-by-file match, and correction-detector's key.
rk_mut() {   # rk_mut <guard> <mutant name> <anchor> <replacement> <expected token>
  if M=$(mutant "$REVERT_HOOK" "$2" "$3" "$4"); then
    assert_contains "$(rk_scenario "$M" "$2")" "$5" "mutant without $1: $5"
  else anchor_lost "$1"; fi
}
rk_mut "the repo key" m-rkey.sh 'if declare -f cp_repo_info >/dev/null 2>&1; then' 'if false; then' "a-wt=false"
rk_mut "the read-time map" m-rmap.sh '| sort -u | cp_repo_map 10)' '| sort -u >/dev/null)' "c-legacy=false"
rk_mut "the repo-relative compare" m-rrel.sh '| (.reverted_files // [])[] | cp_rel($k.worktree) ]' \
  '| (.reverted_files // [])[] ]' "a-wt=false"
rk_mut "the file-by-file match" m-rany.sh 'any($mine[]; . as $f | any($past[]; . == $f))' \
  'any($past[]; ($mine | index(.)) != null)' "b-wt=true"
_m="correction-detector's repo key"
if M=$(mutant "$CORRECTION_HOOK" m-crepo.sh '  REPO=$(cp_repo_key "$PROJECT")' '  :'); then
  correct_in "no, that's wrong, use the RK2 value instead" "$RK_SW" | CLAUDE_PROJECT_DIR="$RK_WT/src" bash "$M" >/dev/null
  assert_eq "$(tail -n 1 "$RK_CROSS" | jq -r '.repo')" "$RK_WT/src" "mutant without $_m: the marker is filed under the subdirectory"
else anchor_lost "$_m"; fi
_m="the Bash branch of the shadow hook"
if M=$(mutant "$SHADOW_HOOK" m-sbash.sh '[[ "$TOOL" == "Bash" ]] || exit 0' 'exit 0'); then
  rm -f "$BSF"; bash_call "$M" m1 "printf 'm1\n' > a.txt"
  assert_eq "$(bash_recorded)" "" "mutant without $_m: a Bash write is invisible again"
  rm -f "$BSF"; bash_call "$SHADOW_HOOK" m1c "printf 'm1c\n' > a.txt"
  assert_eq "$(bash_recorded)" "a.txt " "control: the real hook records the same write"
else anchor_lost "$_m"; fi
_m="the PostToolUseFailure arm of the shadow hook"
if M=$(mutant "$SHADOW_HOOK" m-sfail.sh 'PostToolUse|PostToolUseFailure)' 'PostToolUse)'); then
  rm -f "$BSF"; POST_EVENT=PostToolUseFailure bash_call "$M" m1f "printf 'm1f\n' > a.txt && false"
  assert_eq "$(bash_recorded)" "" "mutant without $_m: a write before a failing step is invisible"
else anchor_lost "$_m"; fi
_m="the per-command path cap"
if M=$(mutant "$SHADOW_HOOK" m-scap.sh '-le ${CP_BASH_SHADOW_MAX:-20} ]]' '-le 100000 ]]'); then
  rm -f "$BSF"; bash_call "$M" m2 "for i in 4 5 6; do echo \$i > bulk\$i.txt; done" CP_BASH_SHADOW_MAX=2
  assert_eq "$(bash_recorded)" "bulk4.txt bulk5.txt bulk6.txt " "mutant without $_m: a bulk command floods the shadow"
else anchor_lost "$_m"; fi
# The fingerprint and index-only guards live in lib/correction-pair.sh, so their
# mutants need a hook beside a mutated copy of lib/.
LMUT="$TMP_ROOT/libmut"; mkdir -p "$LMUT/configs/hooks"
cp -R "$REPO_ROOT/configs/hooks/lib" "$LMUT/configs/hooks/lib"; cp "$SHADOW_HOOK" "$LMUT/configs/hooks/"
lib_mutant() {  # <name> <anchor> <replacement> — mutates LMUT's lib in place from the real one
  local real="$REPO_ROOT/configs/hooks/lib/correction-pair.sh"
  M=$(mutant "$real" "$1" "$2" "$3" "$LMUT") || return 1
  mv "$M" "$LMUT/configs/hooks/lib/correction-pair.sh"
}
_m="the fingerprint comparison"
if lib_mutant m-lfp.sh 'if ($2 != pre[$3]) print $3' ''; then
  rm -f "$BSF"; git -C "$BR" reset -q --hard; printf 'dirty\n' >> "$BR/c.txt"
  bash_call "$LMUT/configs/hooks/edit-shadow-detector.sh" m3 "printf more >> c.txt"
  assert_eq "$(bash_recorded)" "" "mutant without $_m: a rewrite of an already-dirty file is missed"
else anchor_lost "$_m"; fi
_m="the worktree-side test for a newly dirty path"
if lib_mutant m-lidx.sh 'if (substr($1, 2, 1) != " ") print $3' 'print $3'; then
  rm -f "$BSF"; git -C "$BR" reset -q --hard; printf 'staged\n' >> "$BR/a.txt"
  git -C "$BR" -c user.name=t -c user.email=t@t commit -qam three
  bash_call "$LMUT/configs/hooks/edit-shadow-detector.sh" m4 "git reset -q --soft HEAD~1"
  assert_eq "$(bash_recorded)" "a.txt " "mutant without $_m: reset --soft reads as a write"
else anchor_lost "$_m"; fi
cp "$REPO_ROOT/configs/hooks/lib/correction-pair.sh" "$LMUT/configs/hooks/lib/correction-pair.sh"

# ─── Summary ─────────────────────────────────────────────────────────
echo ""
echo -e "${YELLOW}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "  Ran: $TESTS_RUN  ${GREEN}Passed: $TESTS_PASSED${NC}  ${RED}Failed: $TESTS_FAILED${NC}"
[[ "$TESTS_FAILED" -eq 0 ]] && { echo -e "  ${GREEN}ALL PASSED${NC}"; exit 0; } || { echo -e "  ${RED}FAILURES${NC}"; exit 1; }
