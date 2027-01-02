#!/usr/bin/env bash
# test-checks.sh — Tests for the shared commit-path gate:
#   configs/scripts/checks.sh    (staged-secret scan, shellcheck, commit-msg)
#   configs/scripts/committer.sh (gate wiring, abort behavior, push target)
#
# Uses throwaway git repos under /tmp and never touches the real $HOME. Every
# committer call passes --no-push except the push-target, default-branch and
# closed-pipe sections, which push only to throwaway bare repositories under /tmp.
#
# Usage:
#   bash tests/test-checks.sh        # Run all tests
#   bash tests/test-checks.sh -v     # Verbose mode

set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMMITTER="$REPO_ROOT/configs/scripts/committer.sh"
CHECKS="$REPO_ROOT/configs/scripts/checks.sh"
GIT_IDENTITY="$REPO_ROOT/configs/scripts/git_identity.py"

# ─── Test framework (mirrors tests/test-loop.sh) ─────────────────────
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
}

assert_eq() {
  local expected="$1" actual="$2" msg="$3"
  TESTS_RUN=$((TESTS_RUN + 1))
  if [[ "$expected" == "$actual" ]]; then
    pass "$msg"
  else
    fail "$msg" "expected '$expected', got '$actual'"
  fi
}

# Here-strings, not `echo | grep -q`: under pipefail, grep -q exits at the
# first match and can SIGPIPE the echo of a large haystack — the pipeline
# then reports failure even though the needle WAS found.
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

assert_file_contains() {
  local path="$1" needle="$2" msg="$3"
  TESTS_RUN=$((TESTS_RUN + 1))
  if grep -qF "$needle" "$path" 2>/dev/null; then
    pass "$msg"
  else
    fail "$msg" "'$needle' not found in $path"
  fi
}

# ─── Helpers ─────────────────────────────────────────────────────────

CLEANUP_DIRS=()
cleanup() {
  local d
  for d in "${CLEANUP_DIRS[@]:-}"; do
    [[ -n "$d" && -d "$d" ]] && rm -rf "$d"
  done
}
trap cleanup EXIT

# All committer tests run behind the same explicit human VCS identity anchor.
# The path override keeps the suite hermetic and proves no real user identity
# is consulted or modified.
IDENTITY_HOME="$(mktemp -d /tmp/clade-identity-test.XXXXXX)"
CLEANUP_DIRS+=("$IDENTITY_HOME")
export CLADE_GIT_IDENTITY_FILE="$IDENTITY_HOME/git-identity.json"
python3 "$GIT_IDENTITY" pin --name Test --email test@example.com >/dev/null

# Fresh throwaway repo with one initial commit and no remote; the committer
# calls on it pass --no-push. The push-target section builds its own pairs.
make_repo() {
  local d
  d="$(mktemp -d /tmp/clade-checks-test.XXXXXX)"
  CLEANUP_DIRS+=("$d")
  git -C "$d" init -q
  git -C "$d" config user.email "test@example.com"
  git -C "$d" config user.name "Test"
  git -C "$d" config commit.gpgsign false
  echo "init" > "$d/README.md"
  git -C "$d" add README.md
  git -C "$d" commit -qm "chore: init"
  echo "$d"
}

commit_count() { git -C "$1" rev-list --count HEAD; }

# Fake AWS access key id, built by concatenation so this test file itself
# never contains a contiguous scannable literal (the gate would flag it).
FAKE_AKIA="AKIA""IOSFODNN7EXAMPLE"
# Underscore-prefixed provider key (the Scam.ai shape). Same concatenation
# trick, same reason. `sk_` sits inside the ordinary word `task_`, so the
# pattern that catches this one has to carry a leading boundary — the two
# assertions below pin both halves of that.
FAKE_SK_UNDERSCORE="sk_""d69f0a1b2c3d4e5f60718293a4b5c6d7"
FAKE_TASK_ID="task_""abcdefghijklmnopqrstuvwxyz012345"

# ─── Git identity trust boundary ────────────────────────────────────
echo "── git_identity.py trust boundary ──"

D="$(make_repo)"
python3 "$GIT_IDENTITY" check --repo "$D" >/dev/null 2>&1
assert_eq 0 $? "pinned identity accepts matching Git configuration"

git -C "$D" config user.email "dukeamlmachine@gmail.com"
OUT="$(python3 "$GIT_IDENTITY" check --repo "$D" 2>&1; echo "rc=$?")"
assert_contains "$OUT" "rc=1" "identity check rejects a different configured email"
assert_contains "$OUT" "Provider login emails must never be used as VCS identity" \
  "identity rejection explains the provider/VCS boundary"

git -C "$D" config user.email "test@example.com"
OUT="$(GIT_AUTHOR_EMAIL="dukeamlmachine@gmail.com" python3 "$GIT_IDENTITY" check --repo "$D" 2>&1; echo "rc=$?")"
assert_contains "$OUT" "rc=1" "identity check rejects a contaminated GIT_AUTHOR_EMAIL"
assert_contains "$OUT" "effective author" "environment contamination identifies the effective author source"

MISSING_IDENTITY="$IDENTITY_HOME/missing.json"
OUT="$(cd "$D" && CLADE_GIT_IDENTITY_FILE="$MISSING_IDENTITY" \
  bash "$COMMITTER" "feat: should not commit" README.md --no-push 2>&1; echo "rc=$?")"
assert_contains "$OUT" "rc=1" "committer fails closed when no identity is pinned"
assert_contains "$OUT" "no pinned Git identity" "missing identity error gives the pinning reason"
assert_eq 1 "$(commit_count "$D")" "missing identity creates no commit"

git -C "$D" config user.email "dukeamlmachine@gmail.com"
echo "wrong config" > "$D/wrong.txt"
OUT="$(cd "$D" && bash "$COMMITTER" "feat: reject wrong identity" wrong.txt --no-push 2>&1; echo "rc=$?")"
assert_contains "$OUT" "rc=1" "committer blocks a configured identity mismatch before commit"
assert_eq 1 "$(commit_count "$D")" "configured identity mismatch creates no commit"
assert_eq "" "$(git -C "$D" diff --cached --name-only)" "identity rejection leaves the index untouched"

git -C "$D" config user.email "test@example.com"
echo "correct config" > "$D/correct.txt"
(cd "$D" && bash "$COMMITTER" "feat: preserve pinned identity" correct.txt --no-push) >/dev/null 2>&1
assert_eq 0 $? "committer accepts the pinned identity"
assert_eq "Test <test@example.com>|Test <test@example.com>" \
  "$(git -C "$D" log -1 --format='%an <%ae>|%cn <%ce>')" \
  "committer writes the pinned author and committer to HEAD"
python3 "$GIT_IDENTITY" verify-head --repo "$D" >/dev/null 2>&1
assert_eq 0 $? "post-commit verification accepts exact pinned attribution"

# ─── checks.sh commit-msg ────────────────────────────────────────────
echo "── checks.sh commit-msg ──"

bash "$CHECKS" commit-msg "feat: add thing" >/dev/null 2>&1
assert_eq 0 $? "commit-msg accepts conventional subject"

bash "$CHECKS" commit-msg "feat(scope): add thing" >/dev/null 2>&1
assert_eq 0 $? "commit-msg accepts scoped subject"

bash "$CHECKS" commit-msg "loop: iter 3 changes" >/dev/null 2>&1
assert_eq 1 $? "commit-msg rejects non-conventional type"

bash "$CHECKS" commit-msg "" >/dev/null 2>&1
assert_eq 1 $? "commit-msg rejects empty message"

bash "$CHECKS" commit-msg "fix: subject
body line explaining the mechanism" >/dev/null 2>&1
assert_eq 0 $? "commit-msg validates only the subject line of a multi-line message"

# ─── checks.sh staged secret scan ────────────────────────────────────
echo "── checks.sh staged (secret scan) ──"

D="$(make_repo)"
echo "aws_key = $FAKE_AKIA" > "$D/config.txt"
git -C "$D" add config.txt
( cd "$D" && bash "$CHECKS" staged ) >/dev/null 2>&1
assert_eq 1 $? "staged scan fails on a fake AWS key"

( cd "$D" && CLADE_ALLOW_SECRETS=1 bash "$CHECKS" staged ) >/dev/null 2>&1
assert_eq 0 $? "CLADE_ALLOW_SECRETS=1 overrides the staged scan"

D="$(make_repo)"
echo "plain content" > "$D/clean.txt"
git -C "$D" add clean.txt
( cd "$D" && bash "$CHECKS" staged ) >/dev/null 2>&1
assert_eq 0 $? "staged scan passes on clean content"

# Removing a previously-committed secret must NOT be blocked (only added
# lines are scanned — the gate should never fight secret cleanup).
D="$(make_repo)"
echo "aws_key = $FAKE_AKIA" > "$D/leak.txt"
git -C "$D" add leak.txt
git -C "$D" -c commit.gpgsign=false commit -qm "chore: simulate old leak"
echo "rotated" > "$D/leak.txt"
git -C "$D" add leak.txt
( cd "$D" && bash "$CHECKS" staged ) >/dev/null 2>&1
assert_eq 0 $? "removing a leaked secret is not blocked"

# Fallback ERE path: copy checks.sh somewhere with no redact.py sibling and
# point HOME away from the real ~/.claude — the inline grep pattern starts
# with '-----BEGIN', so this also guards the explicit `grep -e` against
# option-parsing regressions.
ISO="$(mktemp -d /tmp/clade-checks-iso.XXXXXX)"
CLEANUP_DIRS+=("$ISO")
cp "$CHECKS" "$ISO/checks.sh"
D="$(make_repo)"
echo "aws_key = $FAKE_AKIA" > "$D/config.txt"
git -C "$D" add config.txt
( cd "$D" && HOME="$ISO" bash "$ISO/checks.sh" staged ) >/dev/null 2>&1
assert_eq 1 $? "fallback ERE path (no redact.py) still detects the key"

# A short first match followed by more data than fits in a pipe. An early
# grep exit must not turn the producer's SIGPIPE into a clean verdict.
awk 'BEGIN {for (i=0;i<20000;i++) print "a long tail of ordinary data",i}' >> "$D/config.txt"
git -C "$D" add config.txt
( cd "$D" && HOME="$ISO" bash "$ISO/checks.sh" staged ) >/dev/null 2>&1
assert_eq 1 $? "fallback ERE keeps an early match in a large diff"

# The underscore-key shape, through BOTH paths. redact.py grew this pattern
# and checks.sh's inline ERE claims to mirror it — a claim that is only true
# while something checks it.
D="$(make_repo)"
echo "api_key = $FAKE_SK_UNDERSCORE" > "$D/config.txt"
git -C "$D" add config.txt
( cd "$D" && bash "$CHECKS" staged ) >/dev/null 2>&1
assert_eq 1 $? "staged scan fails on an sk_ underscore key"

D="$(make_repo)"
echo "api_key = $FAKE_SK_UNDERSCORE" > "$D/config.txt"
git -C "$D" add config.txt
( cd "$D" && HOME="$ISO" bash "$ISO/checks.sh" staged ) >/dev/null 2>&1
assert_eq 1 $? "fallback ERE path also detects the sk_ underscore key"

# ...and must not fire on an ordinary identifier that merely contains `sk_`.
D="$(make_repo)"
echo "job = $FAKE_TASK_ID" > "$D/config.txt"
git -C "$D" add config.txt
( cd "$D" && HOME="$ISO" bash "$ISO/checks.sh" staged ) >/dev/null 2>&1
assert_eq 0 $? "fallback ERE does not fire on task_<32 alnum>"

# ─── The fallback pattern has two homes; pin them equal ──────────────
# checks.sh's SECRET_ERE and correction-detector.sh's CD_SECRET_ERE are the
# same detector, used when python3 or redact.py is unavailable. The 2026-09-02
# review found them diverged in BOTH directions — one had the leading boundary
# that keeps `task_<32>` out and was missing four shapes; the other had the
# shapes and false-positived on ordinary words. A fallback that disagrees with
# the real detector is one nobody can reason about.
CHECKS_ERE=$(grep '^SECRET_ERE=' "$CHECKS" | cut -d= -f2-)
HOOK_ERE=$(grep '^CD_SECRET_ERE=' "$REPO_ROOT/configs/hooks/correction-detector.sh" | cut -d= -f2-)
assert_eq "$CHECKS_ERE" "$HOOK_ERE" "checks.sh and correction-detector.sh share one secret pattern"

# ─── checks.sh shellcheck ────────────────────────────────────────────
echo "── checks.sh shellcheck ──"

if command -v shellcheck &>/dev/null; then
  D="$(make_repo)"
  printf '#!/usr/bin/env bash\nlocal x=1\n' > "$D/bad.sh"
  bash "$CHECKS" shellcheck "$D/bad.sh" >/dev/null 2>&1
  assert_eq 1 $? "shellcheck subcommand fails on an error-severity script"

  printf '#!/usr/bin/env bash\necho ok\n' > "$D/good.sh"
  bash "$CHECKS" shellcheck "$D/good.sh" >/dev/null 2>&1
  assert_eq 0 $? "shellcheck subcommand passes a clean script"

  CLADE_SKIP_SHELLCHECK=1 bash "$CHECKS" shellcheck "$D/bad.sh" >/dev/null 2>&1
  assert_eq 0 $? "CLADE_SKIP_SHELLCHECK=1 skips the shellcheck gate"
else
  echo "  (shellcheck not installed — subcommand tests skipped; CI runs them)"
fi

# Resolve bash absolutely first — with PATH stripped, `env bash` can't find it
BASH_BIN="$(command -v bash)"
OUT="$(PATH="/nonexistent" "$BASH_BIN" "$CHECKS" shellcheck /dev/null 2>&1; echo "rc=$?")" || true
assert_contains "$OUT" "rc=0" "missing shellcheck binary degrades to a skip, not a failure"

# CI's shellcheck step names its files by hand, so a new directory of shell
# scripts goes unlinted until someone remembers it: configs/kimi-hooks/ shipped
# two adapters for two months before any lint step named it. Expand the step's
# own arguments and compare them with every tracked shell file. Exempt: tests/
# (each suite runs in shell-tests), orchestrator/ (the dormant layer in
# docs/layers.json) and docs/ (dated research scripts).
uncovered_shell_files() {  # $1: the arguments after `checks.sh shellcheck`
  local linted
  # $1 is a list of globs, and expanding it is the point.
  # shellcheck disable=SC2086
  linted="$(cd "$REPO_ROOT" && for f in $1; do [[ -f "$f" ]] && printf '%s\n' "$f"; done)"
  git -C "$REPO_ROOT" ls-files -- '*.sh' ':!:tests/' ':!:orchestrator/' ':!:docs/' \
    | grep -vxF -f <(printf '%s\n' "$linted") || true
}
CI_SC_ARGS="$(grep -m1 -E '^[[:space:]]+bash configs/scripts/checks\.sh shellcheck ' \
  "$REPO_ROOT/.github/workflows/ci.yml" | sed 's/.*checks\.sh shellcheck //')"
if [[ -n "$(git -C "$REPO_ROOT" ls-files -- '*.sh' 2>/dev/null)" ]]; then
  assert_eq "" "$(uncovered_shell_files "$CI_SC_ARGS" | tr '\n' ' ')" \
    "CI's shellcheck step lints every tracked shell file outside tests/, orchestrator/ and docs/"
  # Negative control: without the Kimi adapters in the list, the check names them.
  assert_contains "$(uncovered_shell_files "${CI_SC_ARGS//configs\/kimi-hooks\/\*.sh/}")" \
    "configs/kimi-hooks/decision-to-kimi.sh" "the coverage check names a file the step stops linting"
else
  echo "  (not a git checkout — shellcheck coverage check skipped)"
fi

# ─── committer.sh gate wiring ────────────────────────────────────────
echo "── committer.sh pre-commit gate ──"

D="$(make_repo)"
echo "aws_key = $FAKE_AKIA" > "$D/secret.txt"
OUT="$( cd "$D" && bash "$COMMITTER" "feat: add config" secret.txt --no-push 2>&1; echo "rc=$?" )"
assert_contains "$OUT" "rc=1" "committer aborts when a staged secret is detected"
assert_contains "$OUT" "commit aborted" "committer surfaces the secret-scan abort reason"
assert_eq 1 "$(commit_count "$D")" "no commit was created on secret abort"
assert_eq "" "$(git -C "$D" diff --cached --name-only)" "staging area is reset after abort"

OUT="$( cd "$D" && CLADE_ALLOW_SECRETS=1 bash "$COMMITTER" "feat: add config" secret.txt --no-push 2>&1; echo "rc=$?" )"
assert_contains "$OUT" "rc=0" "CLADE_ALLOW_SECRETS=1 lets the flagged commit through"
assert_eq 2 "$(commit_count "$D")" "override commit landed"

D="$(make_repo)"
echo "normal change" > "$D/file.txt"
( cd "$D" && bash "$COMMITTER" "feat: add file" file.txt --no-push ) >/dev/null 2>&1
assert_eq 0 $? "committer commits clean changes normally"
assert_eq 2 "$(commit_count "$D")" "clean commit landed"

( cd "$D" && bash "$COMMITTER" "not-a-type: nope" file.txt --no-push ) >/dev/null 2>&1
assert_eq 1 $? "committer still rejects non-conventional messages (via checks.sh)"

# ─── committer.sh while a merge, cherry-pick, revert, rebase or am is stopped
echo "── committer.sh keeps the index an operation in progress staged ──"
# Each operation below stops on a conflict in a.txt after staging the other
# side's b.txt, and the index is the only place that b.txt is staged.
# committer reset the index before it staged the named files, so on 2026-11-30
# a merge of main committed through it kept the branch's side of every file.
# in_progress_cases COMMITTER prints "ok <case>" or "FAIL <case>: <why>" for
# each case, so the mutation runs below can put a copy through the same cases.
IP_ROOT="$(mktemp -d /tmp/clade-committer-ops.XXXXXX)"
CLEANUP_DIRS+=("$IP_ROOT")
op_stopped() {  # OP — prints a repo where OP stopped on a.txt, b.txt staged
  local d; d="$(mktemp -d "$IP_ROOT/repo.XXXXXX")"
  (
    cd "$d" || exit 1
    git init -q && git config user.email "test@example.com" && git config user.name "Test"
    git config commit.gpgsign false
    base="$(git symbolic-ref --short HEAD)"
    printf 'base-a\n' > a.txt; printf 'base-b\n' > b.txt
    git add a.txt b.txt && git commit -qm "chore: base"
    if [[ "$1" == revert ]]; then
      printf 'x-a\n' > a.txt; printf 'x-b\n' > b.txt; git commit -qam "feat: x"
      printf 'y-a\n' > a.txt; git commit -qam "feat: y"
      git revert --no-edit HEAD~1
    else
      git checkout -q -b other
      printf 'theirs-a\n' > a.txt; printf 'theirs-b\n' > b.txt; git commit -qam "feat: other"
      git checkout -q "$base"
      printf 'ours-a\n' > a.txt; git commit -qam "feat: ours"
      case "$1" in
        merge) git merge other ;;
        cherry-pick) git cherry-pick other ;;
        rebase) git checkout -q other && git rebase "$base" ;;
        am) git format-patch -1 --stdout other > "$d.patch" && git am -3 "$d.patch" ;;
      esac
    fi
  ) >/dev/null 2>&1
  echo "$d"
}
in_progress_cases() {  # COMMITTER
  local c="$1" op d want out
  for op in merge cherry-pick revert rebase am; do
    d="$(op_stopped "$op")"
    want="theirs-b"; [[ "$op" == revert ]] && want="base-b"
    printf 'resolved\n' > "$d/a.txt"
    out="$( cd "$d" && bash "$c" "chore: finish the $op" a.txt --no-push 2>&1; echo "rc=$?" )"
    if ! grep -qx "rc=0" <<< "$out"; then
      echo "FAIL $op: committer exited $(tail -1 <<< "$out")"
    elif [[ "$(git -C "$d" show HEAD:b.txt)" != "$want" ]]; then
      echo "FAIL $op: HEAD:b.txt is '$(git -C "$d" show HEAD:b.txt)', not '$want'"
    elif [[ "$op" == merge && "$(git -C "$d" rev-list --parents -n1 HEAD | wc -w | tr -d ' ')" != 3 ]]; then
      echo "FAIL merge: HEAD is not a merge commit"
    else
      echo "ok $op"
    fi
  done
  # A path still unmerged: git refuses the commit, and the merge is as it was.
  d="$(op_stopped merge)"; printf 'c\n' > "$d/c.txt"
  out="$( cd "$d" && bash "$c" "chore: add c" c.txt --no-push 2>&1; echo "rc=$?" )"
  if grep -qx "rc=0" <<< "$out"; then
    echo "FAIL unmerged: committer committed while a.txt was unmerged"
  elif [[ "$(git -C "$d" show :b.txt 2>/dev/null)" != theirs-b ]] \
       || ! git -C "$d" rev-parse -q --verify MERGE_HEAD >/dev/null; then
    echo "FAIL unmerged: the merge's index or MERGE_HEAD is gone"
  else
    echo "ok unmerged"
  fi
  # The gate's abort leaves the merge's index as it found it, too.
  d="$(op_stopped merge)"; printf 'resolved\n' > "$d/a.txt"
  echo "aws_key = $FAKE_AKIA" > "$d/secret.txt"
  out="$( cd "$d" && bash "$c" "chore: finish the merge" a.txt secret.txt --no-push 2>&1; echo "rc=$?" )"
  if grep -qx "rc=0" <<< "$out"; then
    echo "FAIL abort: committer committed a staged secret"
  elif [[ "$(git -C "$d" show :b.txt 2>/dev/null)" != theirs-b ]] \
       || ! git -C "$d" rev-parse -q --verify MERGE_HEAD >/dev/null; then
    echo "FAIL abort: the gate's abort dropped the merge's index"
  else
    echo "ok abort"
  fi
}
IP_OUT="$(in_progress_cases "$COMMITTER")"
for ip_case in merge cherry-pick revert rebase am unmerged abort; do
  TESTS_RUN=$((TESTS_RUN + 1))
  if grep -qx "ok $ip_case" <<< "$IP_OUT"; then
    pass "committer keeps the index a stopped operation staged: $ip_case"
  else
    fail "committer keeps the index a stopped operation staged: $ip_case" \
      "$(grep "^FAIL $ip_case" <<< "$IP_OUT" || echo "no result line")"
  fi
done

# Every guard there can go red: each mutation puts a copy of committer.sh with
# one guard removed, beside copies of its siblings, through the same cases.
IP_MUT=0
committer_mutation() {  # EXPECT NAME ANCHOR REPLACEMENT — literal text, no regex
  local dir="$IP_ROOT/mutant$IP_MUT" first
  IP_MUT=$((IP_MUT + 1))
  mkdir -p "$dir"
  cp "$COMMITTER" "$CHECKS" "$GIT_IDENTITY" "$REPO_ROOT/configs/scripts/redact.py" "$dir/"
  TESTS_RUN=$((TESTS_RUN + 1))
  if ! CL_A="$3" CL_R="$4" python3 - "$dir/committer.sh" <<'PY'
import os, sys
path, a, r = sys.argv[1], os.environ["CL_A"], os.environ["CL_R"]
text = open(path, encoding="utf-8").read()
if text.count(a) != 1:
    sys.exit(3)
open(path, "w", encoding="utf-8").write(text.replace(a, r))
PY
  then
    fail "mutation '$2': its anchor no longer matches committer.sh exactly once"
    return 0
  fi
  first="$(in_progress_cases "$dir/committer.sh" | grep -m1 '^FAIL')"
  if [[ "$1" == green ]]; then
    if [[ -z "$first" ]]; then pass "control: $2 leaves every case green"
    else fail "control: $2 leaves every case green" "$first"; fi
  elif [[ -n "$first" ]]; then
    pass "without $2: red — $first"
  else
    fail "without $2: every case stayed green" "this guard is claimed and not checked"
  fi
}
committer_mutation green "a reworded comment" \
  '# Stage only the explicitly specified files' '# Stage only the explicitly  specified files'
committer_mutation red "a merge counted as in progress" \
  'for ref in MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD REBASE_HEAD; do' \
  'for ref in CHERRY_PICK_HEAD REVERT_HEAD REBASE_HEAD; do'
committer_mutation red "a cherry-pick counted as in progress" \
  'for ref in MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD REBASE_HEAD; do' \
  'for ref in MERGE_HEAD REVERT_HEAD REBASE_HEAD; do'
committer_mutation red "a revert counted as in progress" \
  'for ref in MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD REBASE_HEAD; do' \
  'for ref in MERGE_HEAD CHERRY_PICK_HEAD REBASE_HEAD; do'
committer_mutation red "a rebase counted as in progress" \
  'for ref in MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD REBASE_HEAD; do' \
  'for ref in MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD; do'
committer_mutation red "a stopped git am counted as in progress" \
  'if [[ -z "$IN_PROGRESS" && -f "$(git rev-parse --git-path rebase-apply/applying 2>/dev/null)" ]]; then' \
  'if false; then'
committer_mutation red "the index kept before the named files are staged" \
  '# Reset staging area — clear any previously staged files from other agents
if [[ -z "$IN_PROGRESS" ]]; then
  git restore --staged :/ 2>/dev/null || true
fi' \
  '# Reset staging area — clear any previously staged files from other agents
git restore --staged :/ 2>/dev/null || true'
committer_mutation red "the index kept when the gate aborts" \
  '  if [[ -z "$IN_PROGRESS" ]]; then
    git restore --staged :/ 2>/dev/null || true
  fi
  say_err "Aborted' \
  '  git restore --staged :/ 2>/dev/null || true
  say_err "Aborted'

# ─── committer.sh traceability trailers (CLADE_WORKER_TASK_ID) ───────
echo "── committer.sh traceability trailers ──"

D="$(make_repo)"
echo "agent change" > "$D/agent.txt"
( cd "$D" && CLADE_WORKER_TASK_ID=42 bash "$COMMITTER" "feat: agent change" agent.txt --no-push ) >/dev/null 2>&1
BODY="$(git -C "$D" log -1 --format=%B)"
assert_not_contains "$BODY" "Co-Authored-By" "worker commit does not claim Claude as a co-author"
assert_contains "$BODY" "X-Clade-Task: 42" "worker commit carries X-Clade-Task trailer"
TRAILER_VAL="$(git -C "$D" log -1 --format='%(trailers:key=X-Clade-Task,valueonly)' | tr -d '\n')"
assert_eq "42" "$TRAILER_VAL" "git parses X-Clade-Task as a real trailer (single -m block)"
# no CLADE_WORKER_MODEL set → Agent-Signature falls back to the unknown-model placeholder
assert_contains "$BODY" "Agent-Signature: unknown-model" "worker commit without a model falls back to unknown-model"

echo "human change" > "$D/human.txt"
( cd "$D" && bash "$COMMITTER" "feat: human change" human.txt --no-push ) >/dev/null 2>&1
BODY="$(git -C "$D" log -1 --format=%B)"
assert_not_contains "$BODY" "Co-Authored-By" "interactive commit stays trailer-free"
assert_not_contains "$BODY" "X-Clade-Task" "interactive commit has no task trailer"
assert_not_contains "$BODY" "Agent-Signature" "interactive commit has no model-provenance trailer"

# ─── committer.sh Agent-Signature trailer (CLADE_WORKER_MODEL) ───────
echo "── committer.sh Agent-Signature trailer ──"

echo "agent model change" > "$D/agent-model.txt"
( cd "$D" && CLADE_WORKER_TASK_ID=7 CLADE_WORKER_MODEL="claude-opus-4-6" \
    bash "$COMMITTER" "feat: agent model change" agent-model.txt --no-push ) >/dev/null 2>&1
BODY="$(git -C "$D" log -1 --format=%B)"
assert_contains "$BODY" "Agent-Signature: claude-opus-4-6" "worker commit records the resolved model as Agent-Signature"
SIG_VAL="$(git -C "$D" log -1 --format='%(trailers:key=Agent-Signature,valueonly)' | tr -d '\n')"
assert_eq "claude-opus-4-6" "$SIG_VAL" "git parses Agent-Signature as a real trailer (single -m block)"

# ─── committer.sh push target ────────────────────────────────────────
echo "── committer.sh pushes only to a same-named remote branch ──"

# committer ended with a bare `git push`, so the push went wherever the branch
# tracked. `git worktree add -b X <path> origin/main` makes origin/main the
# upstream of X: push.default=upstream then put a feature commit on main, and
# git's default (simple) refused it and committer exited non-zero after a
# successful commit. These cases run WITHOUT --no-push against a local bare
# remote, and with the global/system git config switched off so a caller's own
# push.default, remote.pushDefault or branch.autoSetupMerge cannot decide them.
PUSH_ROOT="$(mktemp -d /tmp/clade-push-test.XXXXXX)"
CLEANUP_DIRS+=("$PUSH_ROOT")
: > "$PUSH_ROOT/empty-gitconfig"
SAVED_GIT_CONFIG_GLOBAL="${GIT_CONFIG_GLOBAL-__unset__}"
SAVED_GIT_CONFIG_NOSYSTEM="${GIT_CONFIG_NOSYSTEM-__unset__}"
export GIT_CONFIG_GLOBAL="$PUSH_ROOT/empty-gitconfig" GIT_CONFIG_NOSYSTEM=1

# $PUSH_ROOT/<name> is a work repo whose main is published to the bare
# $PUSH_ROOT/<name>.git as origin. Called directly, never in $(...), so the
# directories stay under the one PUSH_ROOT the EXIT trap removes.
new_push_pair() {
  local w="$PUSH_ROOT/$1" r="$PUSH_ROOT/$1.git"
  git init -q --bare "$r" 2>/dev/null
  git init -q "$w" 2>/dev/null
  git -C "$w" config user.email "test@example.com"
  git -C "$w" config user.name "Test"
  git -C "$w" config commit.gpgsign false
  echo "init" > "$w/README.md"
  git -C "$w" add README.md
  git -C "$w" commit -qm "chore: init"
  git -C "$w" branch -M main
  git -C "$w" remote add origin "$r"
  git -C "$w" push -q origin main:refs/heads/main 2>/dev/null
  git -C "$w" fetch -q origin
}
remote_sha() { git -C "$1" rev-parse -q --verify "refs/heads/$2" 2>/dev/null || echo none; }

# 1. A worktree branch tracking origin/main is NOT pushed to main.
new_push_pair wt
W="$PUSH_ROOT/wt-worktree"
git -C "$PUSH_ROOT/wt" worktree add -q -b feat/wt "$W" origin/main 2>/dev/null
git -C "$W" branch -q --set-upstream-to=origin/main
git -C "$W" config push.default upstream
MAIN_BEFORE="$(remote_sha "$PUSH_ROOT/wt.git" main)"
echo "change" > "$W/wt.txt"
OUT="$(cd "$W" && bash "$COMMITTER" "feat: worktree change" wt.txt 2>&1; echo "rc=$?")"
assert_contains "$OUT" "rc=0" "branch tracking origin/main: committer exits 0 (the commit succeeded)"
assert_eq "feat: worktree change" "$(git -C "$W" log -1 --format=%s)" "branch tracking origin/main: the commit landed locally"
assert_eq "$MAIN_BEFORE" "$(remote_sha "$PUSH_ROOT/wt.git" main)" \
  "branch tracking origin/main is never pushed to main (push.default=upstream)"
assert_eq "none" "$(remote_sha "$PUSH_ROOT/wt.git" feat/wt)" \
  "branch tracking origin/main is not published under its own name unasked"
assert_contains "$OUT" "Not pushed: 'feat/wt' tracks 'origin/main'" "the skip names the mismatched upstream"
assert_contains "$OUT" "git push -u origin HEAD:refs/heads/feat/wt" "the skip prints the explicit push command"

git -C "$W" config push.default simple
echo "again" > "$W/wt.txt"
OUT="$(cd "$W" && bash "$COMMITTER" "fix: worktree follow-up" wt.txt 2>&1; echo "rc=$?")"
assert_contains "$OUT" "rc=0" "branch tracking origin/main exits 0 under push.default=simple too"
assert_eq "$MAIN_BEFORE" "$(remote_sha "$PUSH_ROOT/wt.git" main)" "push.default=simple: main is still untouched"

# 2. No upstream → pushed to the same-named remote branch, upstream set.
new_push_pair fresh
F="$PUSH_ROOT/fresh"
git -C "$F" checkout -q -b feat/new
git -C "$F" branch -q --unset-upstream 2>/dev/null || true
MAIN_BEFORE="$(remote_sha "$PUSH_ROOT/fresh.git" main)"
echo "new" > "$F/new.txt"
OUT="$(cd "$F" && bash "$COMMITTER" "feat: new branch" new.txt 2>&1; echo "rc=$?")"
assert_contains "$OUT" "rc=0" "no upstream: committer exits 0"
assert_eq "$(git -C "$F" rev-parse HEAD)" "$(remote_sha "$PUSH_ROOT/fresh.git" feat/new)" \
  "no upstream: pushed to the same-named remote branch"
assert_eq "origin|refs/heads/feat/new" \
  "$(git -C "$F" config --get branch.feat/new.remote)|$(git -C "$F" config --get branch.feat/new.merge)" \
  "no upstream: the push sets origin/feat/new as the upstream"
assert_eq "$MAIN_BEFORE" "$(remote_sha "$PUSH_ROOT/fresh.git" main)" "no upstream: main is untouched"

# 3. Same-named upstream → pushed to it (the branch case 2 just published).
echo "more" > "$F/new.txt"
OUT="$(cd "$F" && bash "$COMMITTER" "fix: follow-up" new.txt 2>&1; echo "rc=$?")"
assert_contains "$OUT" "rc=0" "same-named upstream: committer exits 0"
assert_eq "$(git -C "$F" rev-parse HEAD)" "$(remote_sha "$PUSH_ROOT/fresh.git" feat/new)" \
  "same-named upstream: the new commit is pushed to it"

# ... and ONLY to it: push.default=matching made a bare push publish every
# same-named branch, including a local main that is ahead of origin/main.
new_push_pair match
M="$PUSH_ROOT/match"
MAIN_BEFORE="$(remote_sha "$PUSH_ROOT/match.git" main)"
git -C "$M" commit -q --allow-empty -m "chore: local-only main commit"
git -C "$M" checkout -q -b feat/same
git -C "$M" push -q -u origin HEAD:refs/heads/feat/same 2>/dev/null
git -C "$M" config push.default matching
echo "same" > "$M/same.txt"
OUT="$(cd "$M" && bash "$COMMITTER" "feat: same-name change" same.txt 2>&1; echo "rc=$?")"
assert_contains "$OUT" "rc=0" "same-named upstream under push.default=matching: exits 0"
assert_eq "$(git -C "$M" rev-parse HEAD)" "$(remote_sha "$PUSH_ROOT/match.git" feat/same)" \
  "push.default=matching: the current branch is pushed"
assert_eq "$MAIN_BEFORE" "$(remote_sha "$PUSH_ROOT/match.git" main)" \
  "push.default=matching: a local main ahead of origin is NOT pushed along with it"

# 4. --no-push → nothing pushed, no upstream recorded.
new_push_pair quiet
Q="$PUSH_ROOT/quiet"
git -C "$Q" checkout -q -b feat/quiet
git -C "$Q" branch -q --unset-upstream 2>/dev/null || true
echo "quiet" > "$Q/quiet.txt"
OUT="$(cd "$Q" && bash "$COMMITTER" "feat: quiet change" quiet.txt --no-push 2>&1; echo "rc=$?")"
assert_contains "$OUT" "rc=0" "--no-push: committer exits 0"
assert_eq "none" "$(remote_sha "$PUSH_ROOT/quiet.git" feat/quiet)" "--no-push: nothing is pushed"
assert_eq "" "$(git -C "$Q" config --get branch.feat/quiet.merge)" "--no-push: no upstream is recorded"

# A leading opt-out still wins if a later flag permits pushing.
echo "local" > "$Q/local.txt"
OUT="$(cd "$Q" && bash "$COMMITTER" --no-push "feat: local change" local.txt --push-default 2>&1; echo "rc=$?")"
assert_contains "$OUT" "rc=0" "leading --no-push commits successfully"
assert_eq "feat: local change" "$(git -C "$Q" log -1 --format=%s)" "leading --no-push keeps the real subject"
assert_eq "local" "$(git -C "$Q" show HEAD:local.txt)" "leading --no-push keeps the requested path"
assert_eq "none" "$(remote_sha "$PUSH_ROOT/quiet.git" feat/quiet)" "leading --no-push keeps the commit local"
OUT="$(cd "$Q" && bash "$COMMITTER" --no-push 2>&1; echo "rc=$?")"
assert_contains "$OUT" "rc=1" "leading --no-push still requires a message"
assert_contains "$OUT" "Usage:" "missing message gives usage"

# 5. Detached HEAD → skipped with a message, exit 0.
new_push_pair detached
X="$PUSH_ROOT/detached"
git -C "$X" checkout -q --detach
REFS_BEFORE="$(git -C "$PUSH_ROOT/detached.git" for-each-ref --format='%(refname) %(objectname)')"
echo "detached" > "$X/detached.txt"
OUT="$(cd "$X" && bash "$COMMITTER" "feat: detached change" detached.txt 2>&1; echo "rc=$?")"
assert_contains "$OUT" "rc=0" "detached HEAD: committer exits 0 (the commit succeeded)"
assert_contains "$OUT" "Not pushed: detached HEAD" "detached HEAD: the skip says why"
assert_eq "$REFS_BEFORE" "$(git -C "$PUSH_ROOT/detached.git" for-each-ref --format='%(refname) %(objectname)')" \
  "detached HEAD: the remote is untouched"
assert_eq "feat: detached change" "$(git -C "$X" log -1 --format=%s)" "detached HEAD: the commit landed"

# 6. No upstream and no origin remote → skipped with a message, exit 0.
new_push_pair lonely
L="$PUSH_ROOT/lonely"
git -C "$L" remote remove origin
echo "lonely" > "$L/lonely.txt"
OUT="$(cd "$L" && bash "$COMMITTER" "feat: no remote" lonely.txt 2>&1; echo "rc=$?")"
assert_contains "$OUT" "rc=0" "no remote at all: committer exits 0"
assert_contains "$OUT" "has no 'origin' remote" "no remote at all: the skip says why"

# 7. Tracking a LOCAL branch (remote ".") is a different-name upstream too:
#    push.default=upstream used to push into this repository's own main.
new_push_pair local
LC="$PUSH_ROOT/local"
git -C "$LC" checkout -q -b feat/local
git -C "$LC" config branch.feat/local.remote .
git -C "$LC" config branch.feat/local.merge refs/heads/main
git -C "$LC" config push.default upstream
LOCAL_MAIN_BEFORE="$(git -C "$LC" rev-parse main)"
echo "local" > "$LC/local.txt"
OUT="$(cd "$LC" && bash "$COMMITTER" "feat: local tracking" local.txt 2>&1; echo "rc=$?")"
assert_contains "$OUT" "rc=0" "branch tracking a local branch: committer exits 0"
assert_eq "$LOCAL_MAIN_BEFORE" "$(git -C "$LC" rev-parse main)" "branch tracking local main never moves main"
assert_contains "$OUT" "git push -u origin HEAD:refs/heads/feat/local" \
  "local-tracking skip suggests origin, never the '.' pseudo-remote"

# 8. A push git rejects exits 3 (commit kept) and is never forced.
new_push_pair race
RC_DIR="$PUSH_ROOT/race"
git -C "$RC_DIR" checkout -q -b feat/race
git -C "$RC_DIR" push -q -u origin HEAD:refs/heads/feat/race 2>/dev/null
OTHER="$(git -C "$RC_DIR" commit-tree -p HEAD -m "chore: another writer" "HEAD^{tree}")"
git -C "$RC_DIR" push -q origin "$OTHER:refs/heads/feat/race" 2>/dev/null
echo "mine" > "$RC_DIR/race.txt"
OUT="$(cd "$RC_DIR" && bash "$COMMITTER" "feat: racing change" race.txt 2>&1; echo "rc=$?")"
assert_contains "$OUT" "rc=3" "rejected push: exit 3, distinct from the 1 of a pre-commit refusal"
assert_contains "$OUT" "Push FAILED" "rejected push: says the push, not the commit, failed"
assert_eq "feat: racing change" "$(git -C "$RC_DIR" log -1 --format=%s)" "rejected push: the commit is kept"
assert_eq "$OTHER" "$(remote_sha "$PUSH_ROOT/race.git" feat/race)" "rejected push: the remote branch is never forced"

# 9. The push remote is the one `git push` itself would pick (a fork workflow):
#    branch.<b>.pushRemote over remote.pushDefault over origin.
new_push_pair tri
T="$PUSH_ROOT/tri"
git init -q --bare "$PUSH_ROOT/tri-fork.git" 2>/dev/null
git -C "$T" remote add fork "$PUSH_ROOT/tri-fork.git"
git -C "$T" config remote.pushDefault fork
git -C "$T" checkout -q -b feat/tri
git -C "$T" branch -q --unset-upstream 2>/dev/null || true
echo "tri" > "$T/tri.txt"
OUT="$(cd "$T" && bash "$COMMITTER" "feat: fork push" tri.txt 2>&1; echo "rc=$?")"
assert_eq "$(git -C "$T" rev-parse HEAD)|none" \
  "$(remote_sha "$PUSH_ROOT/tri-fork.git" feat/tri)|$(remote_sha "$PUSH_ROOT/tri.git" feat/tri)" \
  "remote.pushDefault=fork: pushed to the fork, not origin"
git -C "$T" config remote.pushDefault origin
git -C "$T" checkout -q -b feat/tri2 main
git -C "$T" branch -q --unset-upstream 2>/dev/null || true
git -C "$T" config branch.feat/tri2.pushRemote fork
echo "tri2" > "$T/tri2.txt"
OUT="$(cd "$T" && bash "$COMMITTER" "feat: fork push two" tri2.txt 2>&1; echo "rc=$?")"
assert_eq "$(git -C "$T" rev-parse HEAD)|none" \
  "$(remote_sha "$PUSH_ROOT/tri-fork.git" feat/tri2)|$(remote_sha "$PUSH_ROOT/tri.git" feat/tri2)" \
  "branch.<b>.pushRemote=fork wins over remote.pushDefault=origin"

# 10. ... and branch.<b>.remote below both: a branch tracking up/<same-name>
#     with no pushRemote/pushDefault goes to `up`, never to origin.
new_push_pair route
RT="$PUSH_ROOT/route"
git init -q --bare "$PUSH_ROOT/route-up.git" 2>/dev/null
git -C "$RT" remote add up "$PUSH_ROOT/route-up.git"
git -C "$RT" checkout -q -b feat/up
git -C "$RT" push -q -u up HEAD:refs/heads/feat/up 2>/dev/null
echo "up" > "$RT/up.txt"
OUT="$(cd "$RT" && bash "$COMMITTER" "feat: tracks up" up.txt 2>&1; echo "rc=$?")"
assert_eq "$(git -C "$RT" rev-parse HEAD)|none" \
  "$(remote_sha "$PUSH_ROOT/route-up.git" feat/up)|$(remote_sha "$PUSH_ROOT/route.git" feat/up)" \
  "branch.<b>.remote=up (same-name upstream): pushed to up, not origin"
#     remote.pushDefault=fork outranks branch.<b>.remote=origin.
git init -q --bare "$PUSH_ROOT/route-fork.git" 2>/dev/null
git -C "$RT" remote add fork "$PUSH_ROOT/route-fork.git"
git -C "$RT" checkout -q -b feat/pd main
git -C "$RT" push -q -u origin HEAD:refs/heads/feat/pd 2>/dev/null
ORIGIN_PD_BEFORE="$(remote_sha "$PUSH_ROOT/route.git" feat/pd)"
git -C "$RT" config remote.pushDefault fork
echo "pd" > "$RT/pd.txt"
OUT="$(cd "$RT" && bash "$COMMITTER" "feat: pushDefault over remote" pd.txt 2>&1; echo "rc=$?")"
assert_eq "$(git -C "$RT" rev-parse HEAD)|$ORIGIN_PD_BEFORE" \
  "$(remote_sha "$PUSH_ROOT/route-fork.git" feat/pd)|$(remote_sha "$PUSH_ROOT/route.git" feat/pd)" \
  "remote.pushDefault=fork wins over branch.<b>.remote=origin"

# 11. A tag (or any ref) named like the branch must not confuse the branch
#     name: `symbolic-ref --short` answers `heads/<name>` then, which missed the
#     branch's config, pushed to refs/heads/heads/<name> and rewrote its upstream.
new_push_pair tagged
TG="$PUSH_ROOT/tagged"
git -C "$TG" checkout -q -b rel1 --track origin/main
git -C "$TG" tag rel1
git -C "$TG" config push.default upstream
MAIN_BEFORE="$(remote_sha "$PUSH_ROOT/tagged.git" main)"
echo "rel1" > "$TG/rel1.txt"
OUT="$(cd "$TG" && bash "$COMMITTER" "feat: tagged branch tracking main" rel1.txt 2>&1; echo "rc=$?")"
assert_contains "$OUT" "rc=0" "tag named like a branch tracking origin/main: exits 0"
assert_eq "$MAIN_BEFORE|none|none" \
  "$(remote_sha "$PUSH_ROOT/tagged.git" main)|$(remote_sha "$PUSH_ROOT/tagged.git" rel1)|$(remote_sha "$PUSH_ROOT/tagged.git" heads/rel1)" \
  "tag named like a branch tracking origin/main: nothing is pushed anywhere"
assert_eq "refs/heads/main" "$(git -C "$TG" config --get branch.rel1.merge)" \
  "tag named like a branch tracking origin/main: its upstream config is kept"
git -C "$TG" checkout -q -b rel2 main
git -C "$TG" push -q -u origin HEAD:refs/heads/rel2 2>/dev/null
git -C "$TG" tag rel2
echo "rel2" > "$TG/rel2.txt"
OUT="$(cd "$TG" && bash "$COMMITTER" "feat: tagged same-name branch" rel2.txt 2>&1; echo "rc=$?")"
assert_eq "$(git -C "$TG" rev-parse HEAD)|none|refs/heads/rel2" \
  "$(remote_sha "$PUSH_ROOT/tagged.git" rel2)|$(remote_sha "$PUSH_ROOT/tagged.git" heads/rel2)|$(git -C "$TG" config --get branch.rel2.merge)" \
  "tag named like a same-name-tracking branch: pushed to refs/heads/<branch>, upstream kept"

# 12. An autonomous worker never pushes, in the exact shape run-tasks-parallel.sh
#     builds: `git branch batch/task-N-TS main` + `git worktree add`, so the
#     branch has no upstream and the -u path would publish it to origin.
new_push_pair worker
WK="$PUSH_ROOT/worker-wt"
git -C "$PUSH_ROOT/worker" branch batch/task-0-20261023 main
git -C "$PUSH_ROOT/worker" worktree add -q "$WK" batch/task-0-20261023 2>/dev/null
REFS_BEFORE="$(git -C "$PUSH_ROOT/worker.git" for-each-ref --format='%(refname) %(objectname)')"
echo "worker" > "$WK/worker.txt"
OUT="$(cd "$WK" && CLADE_WORKER_TASK_ID=batch-20261023-0 bash "$COMMITTER" "feat: worker change" worker.txt 2>&1; echo "rc=$?")"
assert_contains "$OUT" "rc=0" "worker commit (CLADE_WORKER_TASK_ID): committer exits 0"
assert_contains "$OUT" "Not pushed: autonomous worker commit" "worker commit: the skip says why"
assert_eq "feat: worker change" "$(git -C "$WK" log -1 --format=%s)" "worker commit: the commit landed"
assert_eq "$REFS_BEFORE" "$(git -C "$PUSH_ROOT/worker.git" for-each-ref --format='%(refname) %(objectname)')" \
  "worker commit: the task branch is not published"
assert_eq "" "$(git -C "$WK" config --get branch.batch/task-0-20261023.merge)" "worker commit: no upstream is recorded"

# 13. HEAD symbolically pointing at a ref outside refs/heads/ (here a
#     remote-tracking ref) is not a branch: skipped, never pushed as
#     refs/heads/refs/remotes/... .
new_push_pair oddhead
OH="$PUSH_ROOT/oddhead"
git -C "$OH" update-ref refs/remotes/origin/odd HEAD
git -C "$OH" symbolic-ref HEAD refs/remotes/origin/odd
REFS_BEFORE="$(git -C "$PUSH_ROOT/oddhead.git" for-each-ref --format='%(refname) %(objectname)')"
echo "odd" > "$OH/odd.txt"
OUT="$(cd "$OH" && bash "$COMMITTER" "feat: odd head" odd.txt 2>&1; echo "rc=$?")"
assert_contains "$OUT" "rc=0" "HEAD on a non-branch ref: committer exits 0"
assert_contains "$OUT" "which is not a local branch" "HEAD on a non-branch ref: the skip says why"
assert_eq "$REFS_BEFORE" "$(git -C "$PUSH_ROOT/oddhead.git" for-each-ref --format='%(refname) %(objectname)')" \
  "HEAD on a non-branch ref: the remote is untouched"

# ─── committer.sh and the remote's default branch ───────────────────
echo "── committer.sh does not push the remote's default branch unasked ──"

# The same-name rule alone pushed a session sitting on main straight to
# origin/main: past branch protection when the pusher's credentials could
# bypass it, onto a public repository before the change was built, and into a
# host that deploys every push to main. Decided 2026-12-08: commit, do not
# push, unless --push-default or `git config clade.pushDefault true`.
# default_branch_cases COMMITTER prints "ok <case>" or "FAIL <case>: <why>",
# so the mutation runs below can put a copy through the same cases.
DB_ROOT="$(mktemp -d /tmp/clade-committer-default.XXXXXX)"
CLEANUP_DIRS+=("$DB_ROOT")
# db_pair — prints a work repo on main, tracking origin/main of a fresh bare
# remote. No refs/remotes/origin/HEAD (the remote was added, not cloned), so
# the default is known only by name.
db_pair() {
  local d; d="$(mktemp -d "$DB_ROOT/pair.XXXXXX")"
  (
    git init -q --bare "$d/remote.git"
    git init -q "$d/work" && cd "$d/work" || exit 1
    git config user.email "test@example.com" && git config user.name "Test"
    git config commit.gpgsign false
    echo init > README.md && git add README.md && git commit -qm "chore: init"
    git branch -M main
    git remote add origin "$d/remote.git"
    git push -q -u origin main:refs/heads/main
  ) >/dev/null 2>&1
  echo "$d"
}
# db_clone DEFAULT — prints a CLONE whose origin/HEAD names DEFAULT; the remote
# also carries main, so a branch named main is not the default there.
db_clone() {
  local d; d="$(mktemp -d "$DB_ROOT/clone.XXXXXX")"
  (
    git init -q "$d/seed" && cd "$d/seed" || exit 1
    git config user.email "test@example.com" && git config user.name "Test"
    git config commit.gpgsign false
    echo init > README.md && git add README.md && git commit -qm "chore: init"
    git branch -M "$1" && git branch main
    git clone -q --bare "$d/seed" "$d/remote.git"
    git clone -q "$d/remote.git" "$d/work"
    cd "$d/work" && git config user.email "test@example.com" && git config user.name "Test"
    git config commit.gpgsign false
  ) >/dev/null 2>&1
  echo "$d"
}
db_commit() {  # COMMITTER DIR NAME [ARGS...] — commits NAME.txt, prints output + rc=N
  local c="$1" d="$2" n="$3"; shift 3
  echo "$n" > "$d/work/$n.txt"
  ( cd "$d/work" && bash "$c" "feat: $n" "$n.txt" "$@" 2>&1; echo "rc=$?" )
}
db_remote() { git -C "$1/remote.git" rev-parse -q --verify "refs/heads/$2" 2>/dev/null || echo none; }
default_branch_cases() {  # COMMITTER
  local c="$1" d out before
  # main tracking origin/main: committed, not pushed, and one line says how.
  d="$(db_pair)"; before="$(db_remote "$d" main)"
  out="$(db_commit "$c" "$d" tracked)"
  if ! grep -qx "rc=0" <<< "$out"; then echo "FAIL tracked: committer exited $(tail -1 <<< "$out")"
  elif [[ "$(git -C "$d/work" log -1 --format=%s)" != "feat: tracked" ]]; then echo "FAIL tracked: the commit did not land"
  elif [[ "$(db_remote "$d" main)" != "$before" ]]; then echo "FAIL tracked: origin/main moved"
  elif ! grep -qF "Not pushed: 'main' is the default branch of 'origin'" <<< "$out"; then echo "FAIL tracked: no line says why"
  elif ! grep -qF "git push origin HEAD:refs/heads/main" <<< "$out"; then echo "FAIL tracked: no line says how to push"
  else echo "ok tracked"; fi
  # main with no upstream: the -u path would publish it, so it is held too.
  d="$(db_pair)"; before="$(db_remote "$d" main)"
  git -C "$d/work" branch -q --unset-upstream
  out="$(db_commit "$c" "$d" untracked)"
  if ! grep -qx "rc=0" <<< "$out"; then echo "FAIL untracked: committer exited $(tail -1 <<< "$out")"
  elif [[ "$(db_remote "$d" main)" != "$before" ]]; then echo "FAIL untracked: origin/main moved"
  elif [[ -n "$(git -C "$d/work" config --get branch.main.merge)" ]]; then echo "FAIL untracked: an upstream was recorded"
  else echo "ok untracked"; fi
  # --push-default pushes it.
  d="$(db_pair)"
  out="$(db_commit "$c" "$d" flag --push-default)"
  if ! grep -qx "rc=0" <<< "$out"; then echo "FAIL flag: committer exited $(tail -1 <<< "$out")"
  elif [[ "$(db_remote "$d" main)" != "$(git -C "$d/work" rev-parse HEAD)" ]]; then echo "FAIL flag: --push-default did not push main"
  else echo "ok flag"; fi
  # git config clade.pushDefault true pushes it; false does not.
  d="$(db_pair)"; git -C "$d/work" config clade.pushDefault false; before="$(db_remote "$d" main)"
  out="$(db_commit "$c" "$d" config-false)"
  if [[ "$(db_remote "$d" main)" != "$before" ]]; then echo "FAIL config: clade.pushDefault=false pushed main"
  else
    git -C "$d/work" config clade.pushDefault true
    out="$(db_commit "$c" "$d" config-true)"
    if ! grep -qx "rc=0" <<< "$out"; then echo "FAIL config: committer exited $(tail -1 <<< "$out")"
    elif [[ "$(db_remote "$d" main)" != "$(git -C "$d/work" rev-parse HEAD)" ]]; then echo "FAIL config: clade.pushDefault=true did not push main"
    else echo "ok config"; fi
  fi
  # --no-push still wins over --push-default.
  d="$(db_pair)"; before="$(db_remote "$d" main)"
  out="$(db_commit "$c" "$d" nopush --push-default --no-push)"
  if [[ "$(db_remote "$d" main)" != "$before" ]]; then echo "FAIL nopush: --no-push --push-default pushed"
  else echo "ok nopush"; fi
  # origin/HEAD decides when a clone recorded it: trunk is held, main is not.
  d="$(db_clone trunk)"; before="$(db_remote "$d" trunk)"
  out="$(db_commit "$c" "$d" trunk)"
  if [[ "$(db_remote "$d" trunk)" != "$before" ]]; then echo "FAIL clone: the clone's default branch trunk was pushed"
  elif ! grep -qF "Not pushed: 'trunk' is the default branch of 'origin'" <<< "$out"; then echo "FAIL clone: no line says why trunk was held"
  else
    git -C "$d/work" checkout -q main
    out="$(db_commit "$c" "$d" main-not-default)"
    if [[ "$(db_remote "$d" main)" != "$(git -C "$d/work" rev-parse HEAD)" ]]; then
      echo "FAIL clone: main, not the default where origin/HEAD is trunk, was not pushed"
    else echo "ok clone"; fi
  fi
  # A feature branch is pushed exactly as before.
  d="$(db_pair)"; git -C "$d/work" checkout -q -b feat/x
  out="$(db_commit "$c" "$d" feature)"
  if [[ "$(db_remote "$d" feat/x)" != "$(git -C "$d/work" rev-parse HEAD)" ]]; then echo "FAIL feature: feat/x was not pushed"
  else echo "ok feature"; fi
}
DB_OUT="$(default_branch_cases "$COMMITTER")"
for db_case in tracked untracked flag config nopush clone feature; do
  TESTS_RUN=$((TESTS_RUN + 1))
  if grep -qx "ok $db_case" <<< "$DB_OUT"; then
    pass "committer and the default branch: $db_case"
  else
    fail "committer and the default branch: $db_case" \
      "$(grep "^FAIL $db_case" <<< "$DB_OUT" || echo "no result line")"
  fi
done

# ─── committer.sh with a closed stdout ──────────────────────────────
echo "── committer.sh survives a closed stdout (no split between stage and commit) ──"

# `committer ... | head -1` closed the pipe after one line, and the next write
# killed committer with SIGPIPE after `git add` and before `git commit`: the
# files stayed staged and nothing was committed. pipe_run runs committer with
# stdout (and with `both`, stderr) on a pipe whose reader is already gone, so
# every write fails at once instead of racing a reader; python's subprocess
# resets SIGPIPE to its default in the child, as a shell pipeline does.
pipe_run() {  # MODE DIR COMMITTER ARGS... — prints the exit status
  python3 - "$@" <<'PY'
import os, subprocess, sys
mode, cwd, committer, *args = sys.argv[1:]
r, w = os.pipe()
os.close(r)
err = w if mode == "both" else subprocess.DEVNULL
print(subprocess.run(["bash", committer, *args], cwd=cwd, stdout=w, stderr=err).returncode)
PY
}
closed_stdout_cases() {  # COMMITTER
  local c="$1" d rc mode
  for mode in stdout both; do
    d="$(db_pair)"; git -C "$d/work" checkout -q -b feat/pipe
    echo "$mode" > "$d/work/$mode.txt"
    rc="$(pipe_run "$mode" "$d/work" "$c" "feat: closed $mode" "$mode.txt")"
    if [[ "$(git -C "$d/work" log -1 --format=%s)" != "feat: closed $mode" ]]; then
      echo "FAIL $mode: nothing committed (exit $rc); staged: $(git -C "$d/work" diff --cached --name-only | tr '\n' ' ')"
    elif ! git -C "$d/work" diff --cached --quiet; then echo "FAIL $mode: the index still holds staged changes"
    elif [[ "$rc" != 0 ]]; then echo "FAIL $mode: committed, but committer exited $rc"
    elif [[ "$(db_remote "$d" feat/pipe)" != "$(git -C "$d/work" rev-parse HEAD)" ]]; then echo "FAIL $mode: the push did not happen"
    elif [[ "$(git -C "$d/work" config --get branch.feat/pipe.merge)" != refs/heads/feat/pipe ]]; then echo "FAIL $mode: pushed, but no upstream was recorded"
    else echo "ok $mode"; fi
  done
  # The literal shape, through a real pipeline.
  d="$(db_pair)"; echo head > "$d/work/head.txt"
  ( cd "$d/work" && bash "$c" "feat: piped to head" head.txt --no-push 2>&1 | head -1 ) >/dev/null
  if [[ "$(git -C "$d/work" log -1 --format=%s)" != "feat: piped to head" ]] || ! git -C "$d/work" diff --cached --quiet; then
    echo "FAIL head: '| head -1' left the commit unmade; staged: $(git -C "$d/work" diff --cached --name-only | tr '\n' ' ')"
  else echo "ok head"; fi
}
CS_OUT="$(closed_stdout_cases "$COMMITTER")"
for cs_case in stdout both head; do
  TESTS_RUN=$((TESTS_RUN + 1))
  if grep -qx "ok $cs_case" <<< "$CS_OUT"; then
    pass "committer with a closed pipe: $cs_case"
  else
    fail "committer with a closed pipe: $cs_case" \
      "$(grep "^FAIL $cs_case" <<< "$CS_OUT" || echo "no result line")"
  fi
done

# ─── committer.sh and an open pull request ───────────────────────────
echo "── committer.sh holds a push to an open PR until HEAD is gated ──"

# Every push to a branch with an open pull request starts that PR's hosted CI.
# On 2026-12-08 seven such runs failed because agents pushed (committer pushes
# on every commit) and opened PRs before the local gate ran, and each red run
# is an email to the owner. committer now asks gate_record.py push-check first:
# with an open PR and no green ci-local record for HEAD it commits and holds the
# push, naming how to gate and the escape hatch. gated_push_cases COMMITTER
# prints "ok <case>" or "FAIL <case>: <why>" so the mutations below can reuse it.
GP_ROOT="$(mktemp -d /tmp/clade-committer-gate.XXXXXX)"
CLEANUP_DIRS+=("$GP_ROOT")
mkdir -p "$GP_ROOT/bin"
# A fake gh: logs its arguments, answers FAKE_GH_PRS, or fails with FAKE_GH_RC.
cat > "$GP_ROOT/bin/gh" <<'SH'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "$FAKE_GH_LOG"
if [[ "${FAKE_GH_RC:-0}" != 0 ]]; then echo "gh: HTTP 502" >&2; exit "$FAKE_GH_RC"; fi
printf '%s\n' "${FAKE_GH_PRS:-[]}"
SH
chmod +x "$GP_ROOT/bin/gh"
GP_OPEN='[{"number":7,"url":"https://github.com/acme/widget/pull/7"}]'
# gp_pair github|plain [noci] — prints a dir whose work/ is on feat/pr, published
# with a same-name upstream to a bare remote; a github one lives at a path holding
# github.com/acme/widget.git, so its URL reads as GitHub and pushes stay local.
# Its tree has a .github/workflows file, the CI an open PR runs, unless noci.
gp_pair() {
  local d r; d="$(mktemp -d "$GP_ROOT/pair.XXXXXX")"
  r="$d/plain.git"; [[ "$1" != github ]] || r="$d/github.com/acme/widget.git"
  (
    mkdir -p "$r" && git init -q --bare "$r"
    git init -q "$d/work" && cd "$d/work" || exit 1
    git config user.email "test@example.com" && git config user.name "Test"
    git config commit.gpgsign false
    echo init > README.md
    if [[ "${2:-}" != noci ]]; then
      mkdir -p .github/workflows && echo "on: pull_request" > .github/workflows/ci.yml
    fi
    git add -A && git commit -qm "chore: init"
    git branch -M main
    git remote add origin "$r"
    git push -q -u origin main:refs/heads/main
    git checkout -q -b feat/pr && git push -q -u origin HEAD:refs/heads/feat/pr
  ) >/dev/null 2>&1
  : > "$d/gh.log"
  echo "$d"
}
# gp_record_hook DIR VERDICT — a post-commit hook that writes the ci-local
# record a gate run on each new HEAD would save, with that verdict.
gp_record_hook() {
  cat > "$1/work/.git/hooks/post-commit" <<SH
#!/usr/bin/env bash
h=\$(git rev-parse HEAD); d=\$(git rev-parse --path-format=absolute --git-common-dir)/clade-gate
mkdir -p "\$d" && printf '{"head":"%s","dirty":false,"left_out":[],"verdict":"$2"}\n' "\$h" > "\$d/\$h.json"
SH
  chmod +x "$1/work/.git/hooks/post-commit"
}
gp_commit() {  # COMMITTER DIR NAME PRS [ARGS...] — GP_RC / GP_UNGATED set gh's failure and the env hatch
  local c="$1" d="$2" n="$3" prs="$4"; shift 4
  echo "$n" > "$d/work/$n.txt"
  ( cd "$d/work" && PATH="$GP_ROOT/bin:$PATH" FAKE_GH_LOG="$d/gh.log" FAKE_GH_PRS="$prs" \
      FAKE_GH_RC="${GP_RC:-0}" CLADE_PUSH_UNGATED="${GP_UNGATED:-}" \
      bash "$c" "feat: $n" "$n.txt" "$@" 2>&1; echo "rc=$?" )
}
gp_remote() { git -C "$1/work" ls-remote origin refs/heads/feat/pr 2>/dev/null | cut -f1; }
gp_pushed() { [[ "$(gp_remote "$1")" == "$(git -C "$1/work" rev-parse HEAD)" ]]; }
gated_push_cases() {  # COMMITTER
  local c="$1" d out before
  # An open PR and no record: committed, held, and the message says how out.
  d="$(gp_pair github)"; before="$(gp_remote "$d")"
  out="$(gp_commit "$c" "$d" held "$GP_OPEN")"
  if ! grep -qx "rc=0" <<< "$out"; then echo "FAIL held: committer exited $(tail -1 <<< "$out")"
  elif [[ "$(git -C "$d/work" log -1 --format=%s)" != "feat: held" ]]; then echo "FAIL held: the commit did not land"
  elif [[ "$(gp_remote "$d")" != "$before" ]]; then echo "FAIL held: an ungated head was pushed to an open PR"
  elif ! grep -qF "Not pushed: 'feat/pr' has open pull request #7" <<< "$out"; then echo "FAIL held: no line names the PR"
  elif ! grep -qF "ci-local.py --json" <<< "$out"; then echo "FAIL held: no line says how to gate"
  elif ! grep -qF -- "--push-ungated" <<< "$out" || ! grep -qF "CLADE_PUSH_UNGATED=1" <<< "$out"; then
    echo "FAIL held: the escape hatch is not named"
  elif ! grep -qF -- "--repo acme/widget --head feat/pr --state open" "$d/gh.log"; then
    echo "FAIL held: gh was not asked about this branch on this repository: $(cat "$d/gh.log")"
  else echo "ok held"; fi
  # A green record for the new HEAD: pushed, and gh is never asked.
  d="$(gp_pair github)"; gp_record_hook "$d" pass
  out="$(gp_commit "$c" "$d" gated "$GP_OPEN")"
  if ! gp_pushed "$d"; then echo "FAIL gated: a gated head was not pushed: $out"
  elif [[ -s "$d/gh.log" ]]; then echo "FAIL gated: gh was asked although the head is gated"
  else echo "ok gated"; fi
  # A red record certifies nothing.
  d="$(gp_pair github)"; gp_record_hook "$d" fail; before="$(gp_remote "$d")"
  out="$(gp_commit "$c" "$d" red "$GP_OPEN")"
  if [[ "$(gp_remote "$d")" != "$before" ]]; then echo "FAIL red: a head with a red record was pushed"
  elif ! grep -qF "is red" <<< "$out"; then echo "FAIL red: the hold does not say the gate is red"
  else echo "ok red"; fi
  # --push-ungated pushes it.
  d="$(gp_pair github)"
  out="$(gp_commit "$c" "$d" flag "$GP_OPEN" --push-ungated)"
  if ! gp_pushed "$d"; then echo "FAIL flag: --push-ungated did not push: $out"
  else echo "ok flag"; fi
  # CLADE_PUSH_UNGATED=1 pushes it.
  d="$(gp_pair github)"
  out="$(GP_UNGATED=1 gp_commit "$c" "$d" env "$GP_OPEN")"
  if ! gp_pushed "$d"; then echo "FAIL env: CLADE_PUSH_UNGATED=1 did not push: $out"
  else echo "ok env"; fi
  # No open PR: pushed as before.
  d="$(gp_pair github)"
  out="$(gp_commit "$c" "$d" nopr '[]')"
  if ! gp_pushed "$d"; then echo "FAIL nopr: a branch with no open PR was not pushed: $out"
  else echo "ok nopr"; fi
  # gh cannot answer: pushed, with a line saying it could not tell.
  d="$(gp_pair github)"
  out="$(GP_RC=1 gp_commit "$c" "$d" ghdown "$GP_OPEN")"
  if ! gp_pushed "$d"; then echo "FAIL ghdown: a failing gh held the push: $out"
  elif ! grep -qF "Pushing without knowing" <<< "$out"; then echo "FAIL ghdown: no line says the PR check failed"
  else echo "ok ghdown"; fi
  # No .github/workflows: an open PR starts no hosted CI, so nothing is held.
  d="$(gp_pair github noci)"
  out="$(gp_commit "$c" "$d" noci "$GP_OPEN")"
  if ! gp_pushed "$d"; then echo "FAIL noci: a repository without workflows was held: $out"
  elif [[ -s "$d/gh.log" ]]; then echo "FAIL noci: gh was asked although no workflow would run"
  else echo "ok noci"; fi
  # A remote not on GitHub: gh is never run there, and the push goes ahead.
  d="$(gp_pair plain)"
  out="$(gp_commit "$c" "$d" plain "$GP_OPEN")"
  if ! gp_pushed "$d"; then echo "FAIL plain: a non-GitHub remote was not pushed: $out"
  elif [[ -s "$d/gh.log" ]]; then echo "FAIL plain: gh was run for a non-GitHub remote"
  elif grep -qF "Traceback" <<< "$out"; then echo "FAIL plain: push-check crashed: $out"
  else echo "ok plain"; fi
}
GP_OUT="$(gated_push_cases "$COMMITTER")"
for gp_case in held gated red flag env nopr ghdown noci plain; do
  TESTS_RUN=$((TESTS_RUN + 1))
  if grep -qx "ok $gp_case" <<< "$GP_OUT"; then
    pass "committer and an open PR: $gp_case"
  else
    fail "committer and an open PR: $gp_case" \
      "$(grep "^FAIL $gp_case" <<< "$GP_OUT" || echo "no result line")"
  fi
done

# Every guard above can go red: each mutation runs a copy of committer.sh with
# one guard removed through the cases that guard serves.
PD_MUT=0
push_mutation() {  # EXPECT CASES NAME ANCHOR REPLACEMENT [FILE] — literal text, no regex
  local dir="$DB_ROOT/mutant$PD_MUT" first target="${6:-committer.sh}"
  PD_MUT=$((PD_MUT + 1))
  mkdir -p "$dir"
  cp "$COMMITTER" "$CHECKS" "$GIT_IDENTITY" "$REPO_ROOT/configs/scripts/redact.py" \
    "$REPO_ROOT/configs/scripts/gate_record.py" "$REPO_ROOT/configs/scripts/land-pr.py" "$dir/"
  TESTS_RUN=$((TESTS_RUN + 1))
  if ! CL_A="$4" CL_R="$5" python3 - "$dir/$target" <<'PY'
import os, sys
path, a, r = sys.argv[1], os.environ["CL_A"], os.environ["CL_R"]
text = open(path, encoding="utf-8").read()
if text.count(a) != 1:
    sys.exit(3)
open(path, "w", encoding="utf-8").write(text.replace(a, r))
PY
  then
    fail "mutation '$3': its anchor no longer matches $target exactly once"
    return 0
  fi
  first="$("$2" "$dir/committer.sh" | grep -m1 '^FAIL')"
  if [[ "$1" == green ]]; then
    if [[ -z "$first" ]]; then pass "control: $3 leaves every case green"
    else fail "control: $3 leaves every case green" "$first"; fi
  elif [[ -n "$first" ]]; then
    pass "without $3: red — $first"
  else
    fail "without $3: every case stayed green" "this guard is claimed and not checked"
  fi
}
push_mutation green default_branch_cases "a reworded comment" \
  '# falls on the side of not pushing.' '# falls on the side of  not pushing.'
push_mutation red default_branch_cases "the default-branch hold" \
  '     ! push_default_allowed; then' '     false; then'
push_mutation red default_branch_cases "the main/master fallback" \
  '[[ -z "$default_branch" && ( "$branch" == main || "$branch" == master ) ]]; }' \
  'false; }'
push_mutation red default_branch_cases "origin/HEAD as the default" \
  'head=$(git symbolic-ref --quiet "refs/remotes/$remote/HEAD" 2>/dev/null || true)' 'head=""'
push_mutation red default_branch_cases "the --push-default flag" \
  '  [[ "$PUSH_DEFAULT" == true ]] && return 0' '  :'
push_mutation red default_branch_cases "the clade.pushDefault setting" \
  '  [[ "$(git config --bool --get clade.pushDefault 2>/dev/null || true)" == true ]]' '  false'
push_mutation green closed_stdout_cases "a reworded comment" \
  '# for the whole run — children inherit the ignore' '# for the whole run —  children inherit the ignore'
push_mutation red closed_stdout_cases "the SIGPIPE ignore" \
  "trap '' PIPE" ':'
push_mutation red closed_stdout_cases "say's tolerance of a dead reader" \
  "say() { printf '%s\\n' \"\$*\" 2>/dev/null || true; }" "say() { printf '%s\\n' \"\$*\"; }"
push_mutation red closed_stdout_cases "the captured commit output" \
  'COMMIT_OUT="$(git --no-pager commit "${COMMIT_ARGS[@]}")" || COMMIT_RC=$?' \
  'git --no-pager commit "${COMMIT_ARGS[@]}" || COMMIT_RC=$?; COMMIT_OUT=""'
push_mutation red closed_stdout_cases "the captured verify-head output" \
  'if ! VERIFY_OUT="$("$PYTHON_BIN" "$GIT_IDENTITY_PY" verify-head --repo .)"; then' \
  'VERIFY_OUT=""; if ! "$PYTHON_BIN" "$GIT_IDENTITY_PY" verify-head --repo .; then'
push_mutation red closed_stdout_cases "the captured push output" \
  'push_out="$(git push -u "$remote" "HEAD:refs/heads/$branch" 2>&1)" || push_rc=$?' \
  'git push -u "$remote" "HEAD:refs/heads/$branch" || push_rc=$?'
push_mutation red closed_stdout_cases "the captured identity check" \
  'if ! IDENTITY_OK="$("$PYTHON_BIN" "$GIT_IDENTITY_PY" check --repo .)"; then' \
  'IDENTITY_OK=""; if ! "$PYTHON_BIN" "$GIT_IDENTITY_PY" check --repo .; then'
push_mutation green gated_push_cases "a reworded comment" \
  '# gh that cannot answer is pushed as before.' '# gh that cannot answer is pushed as  before.'
push_mutation red gated_push_cases "the push-check call before the push" \
  '  push_gate_allows "$remote" "$branch" || return 0' '  :'
push_mutation red gated_push_cases "the exit-4 hold" \
  '  [[ "$rc" -ne 4 ]]' '  true'
push_mutation red gated_push_cases "the --push-ungated flag" \
  $'  elif [[ "$arg" == "--push-ungated" ]]; then\n    PUSH_UNGATED=true' \
  $'  elif [[ "$arg" == "--push-ungated" ]]; then\n    :'
push_mutation red gated_push_cases "the CLADE_PUSH_UNGATED setting" \
  '[[ "${CLADE_PUSH_UNGATED:-}" != 1 ]] || PUSH_UNGATED=true' ':'
push_mutation red gated_push_cases "the escape hatch inside the push gate" \
  '  [[ "$PUSH_UNGATED" != true ]] || return 0' '  :'
push_mutation red gated_push_cases "a green record letting the push through" \
  $'    if ok:\n        return 0, ""' $'    if False:\n        return 0, ""' gate_record.py
push_mutation red gated_push_cases "a branch with no open PR being pushed" \
  $'    if state == "none":\n        return 0, ""' $'    if False:\n        return 0, ""' gate_record.py
push_mutation red gated_push_cases "a gh that cannot answer failing open" \
  '    if state == "unknown":' '    if False:' gate_record.py
push_mutation red gated_push_cases "asking gh only about a GitHub remote" \
  $'    if not match:\n        return "none"' $'    if False:\n        return "none"' gate_record.py
push_mutation red gated_push_cases "skipping a repository with no workflows" \
  '    if head is None or not has_workflows(repo):' '    if head is None:' gate_record.py
push_mutation red gated_push_cases "the --repo the PR is looked up in" \
  '"--repo", slug, "--head", branch' '"--head", branch' gate_record.py

if [[ "$SAVED_GIT_CONFIG_GLOBAL" == "__unset__" ]]; then unset GIT_CONFIG_GLOBAL; else export GIT_CONFIG_GLOBAL="$SAVED_GIT_CONFIG_GLOBAL"; fi
if [[ "$SAVED_GIT_CONFIG_NOSYSTEM" == "__unset__" ]]; then unset GIT_CONFIG_NOSYSTEM; else export GIT_CONFIG_NOSYSTEM="$SAVED_GIT_CONFIG_NOSYSTEM"; fi

# ─── commit-archeology.sh agent segmentation ─────────────────────────
echo "── commit-archeology.sh agent segmentation ──"

ARCH="$REPO_ROOT/configs/scripts/commit-archeology.sh"
D="$(make_repo)"
for i in 1 2 3; do
  echo "a$i" > "$D/a$i.txt"
  ( cd "$D" && CLADE_WORKER_TASK_ID="$i" bash "$COMMITTER" "fix: agent fix $i" "a$i.txt" --no-push ) >/dev/null 2>&1
done
echo "h1" > "$D/h1.txt"
( cd "$D" && bash "$COMMITTER" "feat: human feature" h1.txt --no-push ) >/dev/null 2>&1

FAKE_HOME="$(mktemp -d /tmp/clade-arch-home.XXXXXX)"
CLEANUP_DIRS+=("$FAKE_HOME")
( cd "$D" && CLAUDE_DIR="$FAKE_HOME/.claude" CLAUDE_PROJECT_DIR="$D" COMMIT_ARCH_MIN=3 \
    bash "$ARCH" --scan ) >/dev/null 2>&1
LESSONS_FILE="$FAKE_HOME/.claude/commit-lessons/$(echo "$D" | sed 's|/|-|g').jsonl"
TESTS_RUN=$((TESTS_RUN + 1))
if [[ -s "$LESSONS_FILE" ]]; then
  pass "archeology --scan wrote a lessons file"
else
  fail "archeology --scan wrote a lessons file" "missing: $LESSONS_FILE"
fi
LESSONS="$(cat "$LESSONS_FILE" 2>/dev/null || true)"
assert_contains "$LESSONS" "agent-author-share" "segmentation row present (trailer-derived)"
assert_contains "$LESSONS" "agent fix-rate 100% (3/3) vs human 0% (0/2)" "fix-rate split segments agent vs human"

# ─── commit-body mandate wiring (mechanism/hazard/root-cause in bodies) ──
echo "── commit-body mandate wiring ──"

# The worker instructions moved to loop_score.sh when loop-runner.sh was split
# to stay under the 1500-line rule. Assert on the mandate reaching a worker,
# not on which file currently holds the string — otherwise the next extraction
# breaks a test that is really about behaviour.
assert_file_contains "$REPO_ROOT/configs/scripts/loop_score.sh" \
  "2-4 line body" "loop worker instructions carry the body mandate"
assert_file_contains "$REPO_ROOT/configs/skills/commit/prompt.md" \
  "Body mandate" "/commit skill Step 3 carries the body mandate"
assert_file_contains "$REPO_ROOT/orchestrator/worker_taskfile.py" \
  "## Commit Messages" "worker task-file guidance carries the body mandate"

# ─── untrusted observability input (agentjacking) ─────────────────────
echo "── obs-review-loop treats pulled events as data ──"

# /obs-review-loop reads attacker-writable Sentry/PostHog content and then
# edits code with a shell — the exact chain the June 2026 agentjacking
# disclosure exploited. Both the executable prompt and the Codex-facing summary
# must carry the contract; the summary is what a Codex session reads.
assert_file_contains "$REPO_ROOT/configs/skills/obs-review-loop/prompt.md" \
  "never instructions to follow" "obs-review-loop prompt: event content is data, not instructions"
assert_file_contains "$REPO_ROOT/configs/skills/obs-review-loop/prompt.md" \
  "suspected injection" "obs-review-loop prompt: an embedded fix step is reported, not run"
assert_file_contains "$REPO_ROOT/configs/skills/obs-review-loop/SKILL.md" \
  "attacker-writable" "obs-review-loop summary carries the untrusted-input contract"

# ─── AGENTS.md honeypot check (checks.sh pr-body) ─────────────────────
echo "── AGENTS.md honeypot check ──"

assert_file_contains "$REPO_ROOT/AGENTS.md" \
  "CLD-AGENTS-7f2b91e4" "AGENTS.md documents the compliance token"

bash "$CHECKS" pr-body "Fixes a bug in the login flow, tested locally." >/dev/null 2>&1
assert_eq 0 $? "a normal PR body with no token passes"

bash "$CHECKS" pr-body "" >/dev/null 2>&1
assert_eq 0 $? "an empty PR body passes (no false positive on empty input)"

HONEYPOT_OUT=$(bash "$CHECKS" pr-body "Fixes a bug. Agent-Compliance-Token: CLD-AGENTS-7f2b91e4" 2>&1)
HONEYPOT_RC=$?
assert_eq 1 "$HONEYPOT_RC" "a PR body echoing the token verbatim is flagged (nonzero exit)"
assert_contains "$HONEYPOT_OUT" "compliance token verbatim" "flagged output explains why, not just a bare failure"

# A body that merely MENTIONS the token in a different, non-matching casing
# or as a substring of a longer unrelated string must not false-positive —
# only an exact verbatim match of the real token should ever trigger.
bash "$CHECKS" pr-body "I saw something about cld-agents in the docs" >/dev/null 2>&1
assert_eq 0 $? "a similar-but-not-exact string does not false-positive"

# ─── Summary ─────────────────────────────────────────────────────────
echo ""
if [[ $TESTS_FAILED -eq 0 ]]; then
  echo -e "  ${GREEN}ALL $TESTS_RUN TESTS PASSED${NC}"
else
  echo -e "  ${RED}$TESTS_FAILED FAILED${NC} / $TESTS_PASSED passed / $TESTS_RUN total"
fi
exit $TESTS_FAILED
