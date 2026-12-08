#!/usr/bin/env bash
# test-publish-check.sh — Tests for configs/scripts/publish-check.py
#   (the publish boundary: secrets over the full history, a private denylist
#   that refuses to run when missing, empty or stale, cross-repository
#   references in PR text, and the read-every-entry inventory before a
#   repository is flipped to public)
#
# Every case builds its own throwaway git repository and runs the script with a
# PATH this suite builds: git and python3 only, plus a fake `gitleaks` when a
# case wants one. A gitleaks installed on the host is never on that PATH, so
# "not installed" is tested even where it is installed. HOME points into the
# sandbox, so the default denylist path and git's global config are the
# sandbox's, never the operator's.
#
# The fake gitleaks records its argv and exits FAKE_GITLEAKS_RC. When a real
# gitleaks is available (GITLEAKS_REAL=/path/to/gitleaks, or one on the host
# PATH), one case also runs it against a secret that exists only in history.
#
# Runs under bash 3.2 (macOS /bin/bash) as well as 5.x.
#
# The last suite removes each guard of the script in turn and requires this
# suite to go red, with a no-op control that must stay green. A mutation whose
# anchor no longer matches is a failure, not a skip.
#
# Usage:
#   bash tests/test-publish-check.sh        # run everything
# Internal (the mutation suite sets these for each mutant run):
#   PC_SCRIPT     test this file instead of the repository's
#   PC_MUTANT=1   stop at the first failure; skip the real-gitleaks case and mutations

set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT="${PC_SCRIPT:-$REPO_ROOT/configs/scripts/publish-check.py}"
PC_MUTANT="${PC_MUTANT:-}"

# ─── Test framework (mirrors tests/test-ask-while-live.sh) ───────────
TESTS_RUN=0
TESTS_PASSED=0
TESTS_FAILED=0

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
  [[ -n "$PC_MUTANT" ]] && exit 1
  return 0
}

section() { echo ""; echo -e "${YELLOW}━━━ $1 ━━━${NC}"; }

# expect MSG WANT_RC [NEEDLE...] — checks the last run's exit code, and that
# its output contains every NEEDLE (fixed strings). A NEEDLE starting with "!"
# must NOT appear.
expect() {
  local msg="$1" want="$2" needle
  shift 2
  TESTS_RUN=$((TESTS_RUN + 1))
  if [[ "$RC" != "$want" ]]; then
    fail "$msg" "exit $RC, want $want; output: $(printf '%s' "$OUT" | tail -6 | tr '\n' '|')"
    return 0
  fi
  for needle in "$@"; do
    if [[ "$needle" == "!"* ]]; then
      if printf '%s' "$OUT" | grep -qF -- "${needle#!}"; then
        fail "$msg" "output contains '${needle#!}'"
        return 0
      fi
    elif ! printf '%s' "$OUT" | grep -qF -- "$needle"; then
      fail "$msg" "output lacks '$needle': $(printf '%s' "$OUT" | tail -6 | tr '\n' '|')"
      return 0
    fi
  done
  pass "$msg"
}

# ─── Sandbox ─────────────────────────────────────────────────────────

SANDBOX="$(mktemp -d "${TMPDIR:-/tmp}/clade-test-publish-check-XXXXXX")"
trap 'rm -rf "$SANDBOX"' EXIT
export HOME="$SANDBOX/home"
mkdir -p "$HOME"
export GIT_CONFIG_NOSYSTEM=1
export GIT_AUTHOR_NAME="Test Author" GIT_AUTHOR_EMAIL="author@example.invalid"
export GIT_COMMITTER_NAME="Test Author" GIT_COMMITTER_EMAIL="author@example.invalid"
unset CLADE_PUBLISH_DENYLIST

GIT_BIN="$(command -v git)"
PY_BIN="$(command -v python3)"
BASE_BIN="$SANDBOX/bin-base"
FAKE_BIN="$SANDBOX/bin-fake"
mkdir -p "$BASE_BIN" "$FAKE_BIN"
ln -s "$GIT_BIN" "$BASE_BIN/git"
ln -s "$PY_BIN" "$BASE_BIN/python3"
FAKE_LOG="$SANDBOX/gitleaks-argv.log"
cat > "$FAKE_BIN/gitleaks" <<'EOF'
#!/bin/sh
printf '%s\n' "$*" >> "$FAKE_LOG"
echo "fake gitleaks: $*"
exit "${FAKE_GITLEAKS_RC:-0}"
EOF
chmod +x "$FAKE_BIN/gitleaks"
export FAKE_LOG

NO_GL_PATH="$BASE_BIN"
GL_PATH="$FAKE_BIN:$BASE_BIN"

# run PATHVAR ARGS... — sets OUT and RC
run() {
  local p="$1"
  shift
  OUT=$(PATH="$p" "$PY_BIN" "$SCRIPT" "$@" 2>&1)
  RC=$?
}

age_file() {  # age_file FILE DAYS — set mtime DAYS days in the past
  "$PY_BIN" -c 'import os,sys,time; t=time.time()-float(sys.argv[2])*86400; os.utime(sys.argv[1],(t,t))' "$1" "$2"
}

DENY="$SANDBOX/deny"
cat > "$DENY" <<'EOF'
# private denylist fixture
acmecorp
build-host-7     # a hostname
[internal]
privrepo
EOF

new_repo() {  # new_repo DIR — a repository with one clean commit
  rm -rf "$1"
  mkdir -p "$1"
  "$GIT_BIN" -C "$1" -c init.defaultBranch=main init -q
  printf 'hello world\n' > "$1/README.md"
  "$GIT_BIN" -C "$1" add README.md
  "$GIT_BIN" -C "$1" commit -qm "init"
}
commit_file() {  # commit_file REPO PATH CONTENT [MESSAGE]
  mkdir -p "$(dirname "$1/$2")"
  printf '%s\n' "$3" > "$1/$2"
  "$GIT_BIN" -C "$1" add -- "$2"
  "$GIT_BIN" -C "$1" commit -qm "${4:-add $2}"
}

CLEAN="$SANDBOX/clean"
new_repo "$CLEAN"

# ─── 1. Secret scan over the full history ─────────────────────────────

section "gitleaks layer: never a silent pass"

run "$NO_GL_PATH" --repo "$CLEAN" --denylist "$DENY"
expect "gitleaks not installed: NOT RUN, exit 2" 2 "NOT RUN — gitleaks is not installed" "verdict: NOT RUN (exit 2)"

: > "$FAKE_LOG"
FAKE_GITLEAKS_RC=0 run "$GL_PATH" --repo "$CLEAN" --denylist "$DENY"
expect "gitleaks clean + denylist clean: PASS, exit 0" 0 "verdict: PASS (exit 0)"
TESTS_RUN=$((TESTS_RUN + 1))
if grep -qF -- "git --log-opts=--all $CLEAN" "$FAKE_LOG" && grep -qF -- "--exit-code 10" "$FAKE_LOG" \
   && grep -qF -- "--redact" "$FAKE_LOG"; then
  pass "gitleaks runs as 'git --log-opts=--all', redacted, with its own leak exit code"
else
  fail "gitleaks runs as 'git --log-opts=--all', redacted, with its own leak exit code" "argv: $(cat "$FAKE_LOG")"
fi

export FAKE_GITLEAKS_RC=10
run "$GL_PATH" --repo "$CLEAN" --denylist "$DENY"
expect "gitleaks leak exit: FAIL, exit 1" 1 "gitleaks found leaks" "does not remove them from pushed history"

export FAKE_GITLEAKS_RC=1
run "$GL_PATH" --repo "$CLEAN" --denylist "$DENY"
expect "gitleaks error exit: NOT RUN, never PASS" 2 "gitleaks exited 1 (an error, not a result)"
export FAKE_GITLEAKS_RC=0

# ─── 2. Denylist fails closed ─────────────────────────────────────────

section "denylist: missing, empty, stale or malformed refuses"

run "$GL_PATH" --repo "$CLEAN" --denylist "$SANDBOX/nope"
expect "missing denylist: NOT RUN, exit 2" 2 "is missing"

printf '# only a comment\n\n' > "$SANDBOX/empty"
run "$GL_PATH" --repo "$CLEAN" --denylist "$SANDBOX/empty"
expect "empty denylist: NOT RUN, exit 2" 2 "has no term that applies"

cp "$DENY" "$SANDBOX/old"
age_file "$SANDBOX/old" 31
run "$GL_PATH" --repo "$CLEAN" --denylist "$SANDBOX/old"
expect "31-day-old denylist: NOT RUN, exit 2" 2 "last saved 31 days ago (limit 30)"

age_file "$SANDBOX/old" 29
run "$GL_PATH" --repo "$CLEAN" --denylist "$SANDBOX/old"
expect "29-day-old denylist still runs" 0 "verdict: PASS"

age_file "$SANDBOX/old" 10
run "$GL_PATH" --repo "$CLEAN" --denylist "$SANDBOX/old" --max-age-days 7
expect "--max-age-days lowers the limit" 2 "limit 7"

printf 'acmecorp\n[secret]\nprivrepo\n' > "$SANDBOX/badsection"
run "$GL_PATH" --repo "$CLEAN" --denylist "$SANDBOX/badsection"
expect "unknown section: NOT RUN, never silently ignored" 2 "unknown section [secret]"

printf '[public]\nacmecorp\n' > "$SANDBOX/publiconly"
run "$GL_PATH" --repo "$CLEAN" --denylist "$SANDBOX/publiconly" --target internal
expect "--target internal with no [internal] term: NOT RUN" 2 "no term that applies to --target internal"

run "$GL_PATH" --repo "$CLEAN"
expect "default path is ~/.clade/publish-denylist (missing here)" 2 "$HOME/.clade/publish-denylist is missing"

mkdir -p "$HOME/.clade" && cp "$DENY" "$HOME/.clade/publish-denylist"
run "$GL_PATH" --repo "$CLEAN"
expect "default path is read when present" 0 "verdict: PASS"
rm -f "$HOME/.clade/publish-denylist"

OUT=$(CLADE_PUBLISH_DENYLIST="$DENY" PATH="$GL_PATH" "$PY_BIN" "$SCRIPT" --repo "$CLEAN" 2>&1); RC=$?
expect "CLADE_PUBLISH_DENYLIST names the denylist" 0 "verdict: PASS"

# ─── 3. Denylist over the files at HEAD ───────────────────────────────

section "denylist: files at HEAD"

R="$SANDBOX/hits"
new_repo "$R"
commit_file "$R" "notes/plan.md" "line one
Talk to AcmeCorp about it"
run "$GL_PATH" --repo "$R" --denylist "$DENY"
expect "a term in a tracked file: FAIL with path:line, case-insensitive" 1 "notes/plan.md:2  term \"acmecorp\""

R="$SANDBOX/words"
new_repo "$R"
commit_file "$R" "a.txt" "acmecorporation, notacmecorp and build-host-77 are other words"
run "$GL_PATH" --repo "$R" --denylist "$DENY"
expect "terms match whole words only" 0 "verdict: PASS"

R="$SANDBOX/untracked"
new_repo "$R"
printf 'acmecorp\n' > "$R/scratch.txt"
printf 'acmecorp\n' >> "$R/README.md"
run "$GL_PATH" --repo "$R" --denylist "$DENY"
expect "untracked files and uncommitted edits are not what is published" 0 "verdict: PASS"

R="$SANDBOX/scope"
new_repo "$R"
commit_file "$R" "page.md" "acmecorp only"
run "$GL_PATH" --repo "$R" --denylist "$DENY" --target internal
expect "--target internal ignores [public] terms" 0 "verdict: PASS"
commit_file "$R" "other.md" "see privrepo"
run "$GL_PATH" --repo "$R" --denylist "$DENY" --target internal
expect "--target internal still refuses [internal] terms" 1 "other.md:1  term \"privrepo\"" "!page.md"

R="$SANDBOX/bin"
new_repo "$R"
printf 'PDF\000\001meta author=acmecorp\000' > "$R/doc.pdf"
"$GIT_BIN" -C "$R" add doc.pdf && "$GIT_BIN" -C "$R" commit -qm "pdf"
run "$GL_PATH" --repo "$R" --denylist "$DENY"
expect "binary files are scanned too (no line number)" 1 "doc.pdf  term \"acmecorp\""

R="$SANDBOX/selfdeny"
new_repo "$R"
printf 'zzz-unused-term\n' > "$R/publish-denylist"
"$GIT_BIN" -C "$R" add publish-denylist && "$GIT_BIN" -C "$R" commit -qm "oops"
run "$GL_PATH" --repo "$R" --denylist "$R/publish-denylist"
expect "a denylist tracked in the repository is itself a finding" 1 "the denylist itself is tracked"

EMPTYR="$SANDBOX/nocommit"
rm -rf "$EMPTYR"; mkdir -p "$EMPTYR"; "$GIT_BIN" -C "$EMPTYR" init -q
run "$GL_PATH" --repo "$EMPTYR" --denylist "$DENY"
expect "a repository with no commit: NOT RUN, not PASS" 2 "no commit yet"

# ─── 4. History is published too (flip-public) ────────────────────────

section "flip-public: history and commit metadata"

R="$SANDBOX/history"
new_repo "$R"
commit_file "$R" "old.md" "about acmecorp"
"$GIT_BIN" -C "$R" rm -q old.md && "$GIT_BIN" -C "$R" commit -qm "remove it"
run "$GL_PATH" --repo "$R" --denylist "$DENY"
expect "default mode reads HEAD only" 0 "verdict: PASS"
run "$GL_PATH" --repo "$R" --denylist "$DENY" --flip-public
expect "flip-public finds a term that only history holds" 1 "every blob in history" "old.md:1  term \"acmecorp\""

R="$SANDBOX/msg"
new_repo "$R"
commit_file "$R" "x.md" "neutral" "deploy to build-host-7"
run "$GL_PATH" --repo "$R" --denylist "$DENY" --flip-public
expect "flip-public reads commit messages" 1 "message  term \"build-host-7\""

R="$SANDBOX/ident"
new_repo "$R"
printf 'y\n' > "$R/y.md"; "$GIT_BIN" -C "$R" add y.md
GIT_AUTHOR_EMAIL="me@acmecorp.example" "$GIT_BIN" -C "$R" commit -qm "neutral"
run "$GL_PATH" --repo "$R" --denylist "$DENY" --flip-public
expect "flip-public reads author identities" 1 "author  term \"acmecorp\""

run "$GL_PATH" --repo "$CLEAN" --denylist "$DENY" --flip-public --target internal
expect "--flip-public --target internal is a usage error (64)" 64

# ─── 5. Flip-public: the read-every-entry inventory ───────────────────

section "flip-public: inventory confirmation"

R="$SANDBOX/inv"
new_repo "$R"
commit_file "$R" "docs/guide.md" "guide"
commit_file "$R" "apps/web/docs/api.md" "api"
commit_file "$R" "src/main.py" "print(1)"
run "$GL_PATH" --repo "$R" --denylist "$DENY" --flip-public
expect "no --checklist: NOT RUN, every entry listed" 2 "not confirmed read" "dir       src/" \
  "file      README.md" "doc       docs/guide.md" "doc       apps/web/docs/api.md" "pass --checklist FILE"

CL="$SANDBOX/checklist.txt"
rm -f "$CL"
run "$GL_PATH" --repo "$R" --denylist "$DENY" --flip-public --checklist "$CL"
expect "first --checklist run writes it, all unticked" 2 "not confirmed read"
TESTS_RUN=$((TESTS_RUN + 1))
if [[ -f "$CL" ]] && grep -q "^\[ \]	doc	docs/guide.md	" "$CL" && grep -q "^\[ \]	dir	apps/	" "$CL"; then
  pass "the checklist names each entry with its content hash"
else
  fail "the checklist names each entry with its content hash" "$(cat "$CL" 2>/dev/null | head -12)"
fi

sed 's/^\[ \]/[x]/' "$CL" > "$CL.new" && mv "$CL.new" "$CL"
run "$GL_PATH" --repo "$R" --denylist "$DENY" --flip-public --checklist "$CL"
expect "every entry ticked: inventory PASS, exit 0" 0 "confirmed read at" "verdict: PASS"

commit_file "$R" "docs/guide.md" "guide, revised"
run "$GL_PATH" --repo "$R" --denylist "$DENY" --flip-public --checklist "$CL"
expect "a doc that changed comes back unticked" 2 "doc       docs/guide.md" "!doc       apps/web/docs/api.md"
TESTS_RUN=$((TESTS_RUN + 1))
if grep -q "^\[ \]	doc	docs/guide.md	" "$CL" && grep -q "^\[x\]	doc	apps/web/docs/api.md	" "$CL"; then
  pass "the rewrite keeps ticks only where the content is unchanged"
else
  fail "the rewrite keeps ticks only where the content is unchanged" "$(grep docs "$CL")"
fi

run "$GL_PATH" --repo "$R" --denylist "$DENY" --checklist "$CL"
expect "--checklist without --flip-public is a usage error" 64

# ─── 6. PR text ───────────────────────────────────────────────────────

section "PR body: cross-repository references and closing keywords"

PRR="$SANDBOX/prrepo"
new_repo "$PRR"
"$GIT_BIN" -C "$PRR" remote add origin "git@github.com:me/proj.git"
B="$SANDBOX/body.md"

pr() {  # pr BODY [ARGS...] — run PR-body mode from inside PRR
  printf '%s\n' "$1" > "$B"
  shift
  OUT=$(cd "$PRR" && PATH="$NO_GL_PATH" "$PY_BIN" "$SCRIPT" --pr-body "$B" --denylist "$DENY" "$@" 2>&1)
  RC=$?
}

pr "fix: a thing

Fixes #12. Also me/proj#3 and https://github.com/me/proj/pull/4."
expect "same-repository references (slug from origin) PASS, without gitleaks" 0 "this repository is me/proj" "verdict: PASS"

pr "See upstream/tool#5 for context."
expect "owner/repo#N to another repository: FAIL" 1 "line 1: upstream/tool#5 names another repository"

pr "Body line
Fixes: upstream/tool#6"
expect "closing keyword aimed at another repository: FAIL" 1 "line 2: closing keyword aimed at another repository — upstream/tool#6"

pr "resolves https://github.com/upstream/tool/issues/7"
expect "a github.com issue URL is a reference too" 1 "closing keyword aimed at another repository — https://github.com/upstream/tool/issues/7"

pr "Context: https://github.com/upstream/tool/pull/8"
expect "a github.com pull URL to another repository: FAIL" 1 "https://github.com/upstream/tool/pull/8 names another repository"

pr "See upstream/tool#5." --allow-ref upstream/tool
expect "--allow-ref exempts a repository the owner approved" 0 "verdict: PASS"

pr "Write it as \`upstream/tool#5\`.

\`\`\`
Fixes upstream/tool#9
\`\`\`"
expect "references inside code spans and fences are not linked: PASS" 0 "verdict: PASS"

pr "The \`acmecorp\` name in code is still published."
expect "the denylist does NOT skip code spans" 1 "term \"acmecorp\""

pr "Edited docs/plan.md#12 and src/app.py#40."
expect "a file path with an anchor is not a repository" 0 "verdict: PASS"

pr "See upstream/tool#5." --repo-slug upstream/tool
expect "--repo-slug overrides origin" 0 "this repository is upstream/tool"

printf 'See me/proj#3\n' > "$B"
OUT=$(cd "$SANDBOX" && PATH="$NO_GL_PATH" "$PY_BIN" "$SCRIPT" --pr-body "$B" --denylist "$DENY" 2>&1); RC=$?
expect "slug unknown (no repository, no --repo-slug): every reference counts" 1 "slug is unknown"

pr "Coordinated with build-host-7 today."
expect "the denylist runs over the PR text" 1 "term \"build-host-7\""

OUT=$(cd "$PRR" && PATH="$NO_GL_PATH" "$PY_BIN" "$SCRIPT" --pr-body "$B" --denylist "$SANDBOX/nope" 2>&1); RC=$?
expect "PR-body mode refuses without a denylist too" 2 "is missing"

# The state of most machines today: no denylist yet. A cross-repository
# reference must still read as a finding (exit 1, "rewrite the text"), never be
# folded into the NOT RUN exit that create-pr reports and publishes past.
printf 'See upstream/tool#5\n' > "$B"
OUT=$(cd "$PRR" && PATH="$NO_GL_PATH" "$PY_BIN" "$SCRIPT" --pr-body "$B" --denylist "$SANDBOX/nope" 2>&1); RC=$?
expect "a finding outranks NOT RUN: cross-repository reference without a denylist exits 1" 1 \
  "upstream/tool#5 names another repository" "is missing" "verdict: FAIL (exit 1)"

run "$NO_GL_PATH" --pr-body "$SANDBOX/missing-body.md" --denylist "$DENY"
expect "a missing PR body file is a usage error" 64

run "$NO_GL_PATH" --repo-slug a/b --denylist "$DENY"
expect "--repo-slug without --pr-body is a usage error" 64

# ─── 7. Files about to be published (hub pages) ───────────────────────

section "--file: pages about to be published"

PAGE_DIR="$SANDBOX/page"
mkdir -p "$PAGE_DIR/assets"
printf '<p>Status for the team</p>\n' > "$PAGE_DIR/index.html"
printf 'body { color: red }\n' > "$PAGE_DIR/assets/site.css"

run "$NO_GL_PATH" --file "$PAGE_DIR/index.html" --denylist "$DENY" --target internal
expect "--file without gitleaks: NOT RUN even when the denylist is clean" 2 "gitleaks is not installed"

: > "$FAKE_LOG"
run "$GL_PATH" --file "$PAGE_DIR/index.html" --denylist "$DENY" --target internal
expect "--file with gitleaks and a clean page: PASS" 0 "verdict: PASS"
TESTS_RUN=$((TESTS_RUN + 1))
if grep -qF -- "dir $PAGE_DIR/index.html" "$FAKE_LOG"; then
  pass "--file runs 'gitleaks dir' on each path"
else
  fail "--file runs 'gitleaks dir' on each path" "argv: $(cat "$FAKE_LOG")"
fi

printf 'built from privrepo\n' > "$PAGE_DIR/assets/site.css"
run "$GL_PATH" --file "$PAGE_DIR" --denylist "$DENY" --target internal
expect "--file on a directory scans every file in it" 1 "assets/site.css:1  term \"privrepo\""

run "$GL_PATH" --file "$SANDBOX/no-such-page.html" --denylist "$DENY"
expect "--file on a missing path is a usage error" 64

# ─── 8. Usage ─────────────────────────────────────────────────────────

section "usage errors are 64, never the NOT RUN code"

run "$GL_PATH" --bogus-flag
expect "an unknown flag exits 64" 64

run "$GL_PATH" --repo "$SANDBOX" --denylist "$DENY"
expect "--repo outside a git repository exits 64" 64 "is not inside a git repository"

# ─── 9. Wiring: the skills that publish call it ───────────────────────
# A check nothing calls is the deploy gap this repository keeps finding. The
# skills name the installed path; the Codex plugin bundles its own copy.

if [[ -z "$PC_MUTANT" ]]; then
  section "wiring: create-pr and internal-deploy call it"
  TESTS_RUN=$((TESTS_RUN + 1))
  if grep -qF 'python3 ~/.claude/scripts/publish-check.py --pr-body <file>' "$REPO_ROOT/configs/skills/create-pr/prompt.md"; then
    pass "create-pr checks the PR text with --pr-body"
  else
    fail "create-pr checks the PR text with --pr-body"
  fi
  TESTS_RUN=$((TESTS_RUN + 1))
  if grep -qF 'python3 ~/.claude/scripts/publish-check.py --file <page or its directory> --target internal' \
       "$REPO_ROOT/configs/skills/internal-deploy/prompt.md"; then
    pass "internal-deploy checks the page with --file --target internal"
  else
    fail "internal-deploy checks the page with --file --target internal"
  fi
  TESTS_RUN=$((TESTS_RUN + 1))
  if cmp -s "$REPO_ROOT/configs/scripts/publish-check.py" "$REPO_ROOT/plugins/clade/skills/create-pr/scripts/publish-check.py"; then
    pass "the Codex plugin's create-pr bundles a byte-identical copy"
  else
    fail "the Codex plugin's create-pr bundles a byte-identical copy" "run: python3 configs/scripts/regen-codex-plugin.py"
  fi
fi

# ─── 10. The real gitleaks, when there is one ─────────────────────────

if [[ -z "$PC_MUTANT" ]]; then
  section "real gitleaks against a secret only history holds"
  REAL_GL="${GITLEAKS_REAL:-}"
  if [[ -z "$REAL_GL" ]]; then
    REAL_GL="$(command -v gitleaks 2>/dev/null || true)"
  fi
  if [[ -n "$REAL_GL" && -x "$REAL_GL" ]]; then
    REAL_BIN="$SANDBOX/bin-real"
    mkdir -p "$REAL_BIN" && ln -sf "$REAL_GL" "$REAL_BIN/gitleaks"
    R="$SANDBOX/realleak"
    new_repo "$R"
    "$GIT_BIN" -C "$R" checkout -qb side
    # An AWS-shaped example key, assembled so this file holds no literal one.
    printf 'aws_key = "%s%s"\n' "AKIA" "IOSFODNN7EXAMPLQ" > "$R/cfg.txt"
    "$GIT_BIN" -C "$R" add cfg.txt && "$GIT_BIN" -C "$R" commit -qm "cfg"
    "$GIT_BIN" -C "$R" rm -q cfg.txt && "$GIT_BIN" -C "$R" commit -qm "remove"
    "$GIT_BIN" -C "$R" checkout -q main
    run "$REAL_BIN:$BASE_BIN" --repo "$R" --denylist "$DENY"
    expect "real gitleaks: a secret on another branch, removed at its tip, is FAIL" 1 "gitleaks found leaks" "REDACTED"
  else
    echo "  - skipped: no gitleaks here (set GITLEAKS_REAL=/path/to/gitleaks to run it)"
  fi
fi

# ─── 11. Mutations ────────────────────────────────────────────────────
# Each entry replaces one literal anchor in a copy of the script, runs this
# suite against the copy, and requires it to go red. The first entry is the
# negative control: a no-op edit must leave the suite green.

if [[ -z "$PC_MUTANT" ]]; then
section "Mutations: removing each guard turns this suite red"

MUT_DIR="$SANDBOX/mutants"
mkdir -p "$MUT_DIR"
MUT_NAMES=(); MUT_FILES=(); MUT_EXPECT=()
NMUT=0

# mutation EXPECT NAME ANCHOR REPLACEMENT — literal text, no regex.
mutation() {
  local expect="$1" name="$2" out
  out="$MUT_DIR/m$NMUT.py"
  if ! PC_A="$3" PC_R="$4" awk '
      { buf = buf (NR > 1 ? "\n" : "") $0 }
      END {
        a = ENVIRON["PC_A"]; r = ENVIRON["PC_R"]; s = buf; out = ""; n = 0
        while ((i = index(s, a)) > 0) { out = out substr(s, 1, i - 1) r; s = substr(s, i + length(a)); n++ }
        if (n != 1) exit 3
        printf "%s\n", out s
      }' "$SCRIPT" > "$out"; then
    TESTS_RUN=$((TESTS_RUN + 1))
    fail "mutation '$name': its anchor no longer matches the script exactly once"
    return 0
  fi
  MUT_NAMES[NMUT]="$name"; MUT_FILES[NMUT]="$out"; MUT_EXPECT[NMUT]="$expect"
  NMUT=$((NMUT + 1))
}

mutation green "no-op control (a comment reworded)" \
  '# findings printed per layer; the count is always complete' '# findings printed per layer;  the count is always complete'

# gitleaks
mutation red "a missing gitleaks is NOT RUN" \
  'report.add(name, NOT_RUN, "gitleaks is not installed' 'report.add(name, PASS, "gitleaks is not installed'
mutation red "a gitleaks error is NOT RUN" \
  'report.add(name, NOT_RUN, f"gitleaks exited' 'report.add(name, PASS, f"gitleaks exited'
mutation red "a leak exit is FAIL" \
  'report.add(name, FAIL, "gitleaks found leaks' 'report.add(name, PASS, "gitleaks found leaks'
mutation red "the full history (--log-opts=--all)" \
  '["git", "--log-opts=--all", str(repo)]' '["git", str(repo)]'
mutation red "redacted output" \
  '"--redact", ' ''
mutation red "--file runs gitleaks dir" \
  'layer_gitleaks(report, f"secrets: gitleaks over {p}", ["dir", str(p)])' 'pass'

# verdict
mutation red "NOT RUN is not a pass" \
  'if NOT_RUN in statuses or not self.layers:' 'if not self.layers:'
mutation red "a finding outranks NOT RUN" \
  '        if FAIL in statuses:
            return EXIT_FAIL
        if NOT_RUN in statuses or not self.layers:
            return EXIT_NOT_RUN' '        if NOT_RUN in statuses or not self.layers:
            return EXIT_NOT_RUN
        if FAIL in statuses:
            return EXIT_FAIL'
mutation red "usage errors exit 64, not 2" \
  'sys.exit(EXIT_USAGE)' 'sys.exit(2)'

# denylist loading
mutation red "a missing denylist refuses" \
  'if not path.is_file():' 'if False:'
mutation red "a stale denylist refuses" \
  'if age_days > max_age_days:' 'if False:'
mutation red "an empty denylist refuses" \
  '    if not terms:
        return None' '    if False:
        return None'
mutation red "an unknown section refuses" \
  'if current not in SECTIONS:' 'if False:'
mutation red "--target internal skips [public] terms" \
  'if target == "public":' 'if True:'
mutation red "CLADE_PUBLISH_DENYLIST is read" \
  'os.environ.get("CLADE_PUBLISH_DENYLIST")' 'None'

# denylist matching
mutation red "whole-word matching" \
  'r"(?<![" + WORD + r"])(?:"' 'r"(?:"'
mutation red "case-insensitive matching" \
  '        re.IGNORECASE,' '        0,'
mutation red "binary files are scanned" \
  'text = data.decode("utf-8", errors="replace")' 'text = "" if is_binary(data) else data.decode("utf-8", errors="replace")'
mutation red "the tracked-denylist finding" \
  'return f"{rel}  the denylist itself is tracked in this repository"' 'return None'
mutation red "a repository with no commit is NOT RUN" \
  'report.add(f"denylist: files at HEAD ({args.target})", NOT_RUN, "the repository has no commit yet")' 'pass'
mutation red "--file walks directories" \
  'files.extend(sorted(f for f in p.rglob("*") if f.is_file() and ".git" not in f.parts))' 'pass'

# flip-public
mutation red "history blobs are scanned" \
  'layer_denylist_blobs(report, "denylist: every blob in history (all refs)", repo, history_blobs(repo), rx)' 'pass'
mutation red "commit messages and identities are scanned" \
  '        layer_commit_metadata(report, repo, rx)' '        pass'
mutation red "the inventory runs" \
  '        layer_inventory(report, repo, args.checklist, head)' '        pass'
mutation red "docs/ files at any depth are listed" \
  'if otype == "blob" and "docs" in' 'if False and "docs" in'
mutation red "a tick is bound to the content hash" \
  'done = (kind, path, sha) in ticked' 'done = any(t[:2] == (kind, path) for t in ticked)'
mutation red "unconfirmed entries are NOT RUN" \
  'report.add(name, NOT_RUN, f"{len(pending)} of' 'report.add(name, PASS, f"{len(pending)} of'

# PR text
mutation red "code is stripped before the reference scan" \
  'scan = strip_code(body)' 'scan = body'
mutation red "closing keywords are named" \
  'if CLOSING_KEYWORD.search(before):' 'if False:'
mutation red "github.com URLs are references" \
  'for rx in (URL_REF, SHORT_REF):' 'for rx in (SHORT_REF,):'
mutation red "the own repository is exempt" \
  'if ref_slug == own or ref_slug in allowed:' 'if ref_slug in allowed:'
mutation red "--allow-ref exempts" \
  'if ref_slug == own or ref_slug in allowed:' 'if ref_slug == own:'
mutation red "the slug comes from origin" \
  'slug = origin_slug(repo_toplevel(args.repo))' 'slug = None'
mutation red "file paths with anchors are not repositories" \
  'if rx is SHORT_REF and FILE_LIKE_REPO.search(m.group(2)):' 'if False:'
mutation red "the denylist runs over PR text" \
  'findings = denylist_hits(str(body_path), body.encode("utf-8"), rx)' 'findings = []'

PC_JOBS=$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 2)
[[ "$PC_JOBS" =~ ^[0-9]+$ && "$PC_JOBS" -ge 1 ]] || PC_JOBS=2
[[ "$PC_JOBS" -gt 16 ]] && PC_JOBS=16
PC_SELF="$REPO_ROOT/tests/test-publish-check.sh"

# shellcheck disable=SC2329  # mutants_run calls it
run_mutant() {
  if command -v timeout >/dev/null 2>&1; then
    PC_MUTANT=1 PC_SCRIPT="${MUT_FILES[$1]}" timeout 300 bash "$PC_SELF" > "$MUT_DIR/m$1.log" 2>&1
  else
    PC_MUTANT=1 PC_SCRIPT="${MUT_FILES[$1]}" bash "$PC_SELF" > "$MUT_DIR/m$1.log" 2>&1
  fi
}

# shellcheck source=lib/mutant-dispatch.sh
. "$REPO_ROOT/tests/lib/mutant-dispatch.sh"
mutants_run "$NMUT" "$PC_JOBS"

PC_I=0
while [[ "$PC_I" -lt "$NMUT" ]]; do
  PC_RC="${MUT_RCS[$PC_I]}"
  PC_FIRST=$(grep -m1 '✗' "$MUT_DIR/m$PC_I.log" 2>/dev/null | sed 's/\x1b\[[0-9;]*m//g; s/^ *✗ *//')
  TESTS_RUN=$((TESTS_RUN + 1))
  if [[ "${MUT_EXPECT[$PC_I]}" == "green" ]]; then
    if [[ "$PC_RC" -eq 0 ]]; then
      pass "control: ${MUT_NAMES[$PC_I]} leaves the suite green"
    else
      fail "control: ${MUT_NAMES[$PC_I]} leaves the suite green" "rc=$PC_RC, first failure: $PC_FIRST"
    fi
  elif [[ "$PC_RC" -ne 0 ]]; then
    pass "without ${MUT_NAMES[$PC_I]}: red — ${PC_FIRST:-rc=$PC_RC}"
  else
    fail "without ${MUT_NAMES[$PC_I]}: the suite stayed GREEN" "this guard is claimed and not checked"
  fi
  PC_I=$((PC_I + 1))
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
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

exit "$TESTS_FAILED"
