#!/usr/bin/env bash
# test-ci-local-parallel.sh — ci-local.py runs a workflow's jobs at once, each
# in its own copy of the checkout, and the copy holds what the checkout holds.
#
# A hosted run starts every job at once on a machine of its own. ci-local.py
# ran them one after another in the developer's checkout, so a gate took the
# SUM of its jobs: 45 min for this repository on 2026-11-28. These cases pin
# the parallel run:
#   - the jobs overlap: each waits for a file the other writes, so one at a
#     time cannot pass, and the suite shows that it cannot;
#   - a job's copy has HEAD, the branch, remotes, tracking refs, the
#     upstream, a tag, staged and unstaged edits, a deletion, untracked files
#     and links, and no ignored file;
#   - a job's writes reach neither the checkout nor the job beside it, and
#     under --clean-home each job has its own HOME and every job its own venv;
#   - a job whose setup-python names a minor version gets a venv made by that
#     pythonX.Y, and one this host lacks is named in the record (other_python);
#   - a copy of a partial clone carries its promisor settings, in both forms,
#     and fetches into its own store an object the checkout never fetched;
#   - each job's lines print together, the record names the choice and the
#     wall clock, and the copies are removed, on SIGTERM too, after which no
#     step starts;
#   - a checkout a copy cannot hold (not git, a subdirectory, submodules, Git
#     LFS), one job, or --jobs 1 runs in place, one job at a time.
#
# Its own file, not a section of tests/test-ci-local.sh: that suite sits at the
# 1500-line cap, and its mutation suite reruns all of it once per mutant, so
# these seconds would be paid again by every one of those runs. The last
# section removes each guard from a copy of ci-local.py and ci_local_runner.py
# and requires this file to go red.
#
# Usage:
#   bash tests/test-ci-local-parallel.sh        # Run all tests
#   bash tests/test-ci-local-parallel.sh -v     # Verbose mode
# Internal (the mutation section sets these for each mutant run):
#   CI_LOCAL_RUNNER=PATH   test this copy of ci-local.py (ci_local_runner.py
#                          beside it) instead of the repo's
#   CI_LOCAL_MUTANT=1      stop at the first failure; skip the mutation section

set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# macOS ships no timeout(1); with_timeout falls back to perl there.
# shellcheck source=lib/with-timeout.sh
. "$REPO_ROOT/tests/lib/with-timeout.sh"
# shellcheck source=lib/ci-local-platform.sh
. "$REPO_ROOT/tests/lib/ci-local-platform.sh" || exit 1
RUNNER="${CI_LOCAL_RUNNER:-$REPO_ROOT/configs/scripts/ci-local.py}"
CI_LOCAL_MUTANT="${CI_LOCAL_MUTANT:-}"
VERBOSE="${1:-}"

TESTS_RUN=0; TESTS_PASSED=0; TESTS_FAILED=0
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[0;33m'; NC='\033[0m'

pass() { TESTS_RUN=$((TESTS_RUN+1)); TESTS_PASSED=$((TESTS_PASSED+1)); echo -e "  ${GREEN}✓${NC} $1"; }
fail() {
  TESTS_RUN=$((TESTS_RUN+1)); TESTS_FAILED=$((TESTS_FAILED+1))
  echo -e "  ${RED}✗${NC} $1"; [[ -n "${2:-}" ]] && echo -e "    ${RED}→ $2${NC}"
  # A mutant run only has to show that SOMETHING noticed.
  [[ -n "$CI_LOCAL_MUTANT" ]] && exit 1
  return 0
}
section() { echo ""; echo -e "${YELLOW}━━━ $1 ━━━${NC}"; }
assert_eq() {
  if [[ "$1" == "$2" ]]; then pass "$3"; else fail "$3" "expected '$2', got '$1'"; fi
}

for tool in python3 git; do
  command -v "$tool" >/dev/null 2>&1 || { echo "SKIP: $tool not found — nothing in this suite ran"; exit 0; }
done

SANDBOX="$(mktemp -d "${TMPDIR:-/tmp}/clade-ci-par-XXXXXX")"
trap 'chmod -R u+rwx "$SANDBOX" 2>/dev/null; rm -rf "$SANDBOX"' EXIT
# The runner makes its copies under TMPDIR: keep them in the sandbox, so one it
# failed to remove shows up here, and none is left in /tmp.
export TMPDIR="$SANDBOX/tmp"; mkdir -p "$TMPDIR"
# A venv the runner keeps for a checkout between runs lives under the cache.
export XDG_CACHE_HOME="$SANDBOX/cache"
export PAR_MARKS="$SANDBOX/marks"; mkdir -p "$PAR_MARKS"
marks_reset() { rm -f "$PAR_MARKS"/* "$PAR_MARKS"/.[!.]* 2>/dev/null; return 0; }
leftovers() { find "$TMPDIR" -maxdepth 1 -name 'ci-local-ws-*' | wc -l | tr -d ' '; }
gitc() { git -c user.name=t -c user.email=t@example.invalid -c commit.gpgsign=false "$@"; }
# Prints "ok", or each problem the python body appended to `problems`.
check_json() {
  python3 -c "
import json, sys
d = json.loads(sys.argv[1]) if sys.argv[1].strip() else {}
problems = []
$2
print('; '.join(problems) or 'ok')" "$1" 2>&1
}

# ─── The pair: two jobs that cannot pass one at a time ───────────────
# First says it is waiting, then waits for Second's signal; Second waits for
# First to be waiting before it signals. So the line First prints when its
# wait starts is necessarily followed, in time, by Second's signal: with each
# job's lines held until it ends they stay together, printed live they would
# be split. Then First writes into its checkout and HOME, Second checks it
# sees neither, and both take a second, so the wall clock is under the sum.
PAIR="$SANDBOX/pair"; mkdir -p "$PAIR/.github/workflows"
ci_test_workflow > "$PAIR/.github/workflows/ci.yml" <<'YAML'
name: CI
on: [push]
jobs:
  first:
    name: First
    runs-on: TEST_HOST
    steps:
      - name: Wait for the second job
        run: touch "$PAR_MARKS/first-waiting"; for i in $(seq 1 50); do [ -e "$PAR_MARKS/second" ] && exit 0; sleep 0.1; done; exit 1
      - name: Write into its checkout and HOME
        run: echo one > from-first.txt && touch "$HOME/first-home" && touch "$PAR_MARKS/wrote"
      - name: Take a second
        run: sleep 1
  second:
    name: Second
    runs-on: TEST_HOST
    steps:
      - name: Wait for the first job
        run: for i in $(seq 1 50); do [ -e "$PAR_MARKS/first-waiting" ] && exit 0; sleep 0.1; done; exit 1
      - name: Signal
        run: touch "$PAR_MARKS/second"
      - name: See what the checkout holds
        run: bash "$PAR_CHECK"
      - name: Never see the other job's writes
        run: for i in $(seq 1 50); do [ -e "$PAR_MARKS/wrote" ] && break; sleep 0.1; done; test -e "$PAR_MARKS/wrote" && test ! -e from-first.txt && test ! -e "$HOME/first-home"
      - name: Take a second
        run: sleep 1
YAML
# What Second's copy must hold. Each miss names itself in the step's output.
cat > "$SANDBOX/check-tree.sh" <<'SH'
miss=0
check() { if ! eval "$2" >/dev/null 2>&1; then echo "the copy lacks $1"; miss=1; fi; }
check "HEAD"                   'test "$(git rev-parse HEAD)" = "$PAR_HEAD"'
check "the branch name"        'test "$(git symbolic-ref --short HEAD)" = work'
check "the origin URL"         'test "$(git remote get-url origin)" = https://example.invalid/pair.git'
check "a tracking ref"         'test "$(git rev-parse origin/work)" = "$PAR_HEAD"'
check "the upstream"           'test "$(git rev-parse --abbrev-ref "@{u}")" = origin/work'
check "a tag"                  'test "$(git tag)" = v1'
check "an unstaged edit"       'test "$(cat tracked.txt)" = changed'
check "a staged new file"      'test "$(cat staged.txt)" = staged'
check "a deletion"             'test ! -e deleted.txt'
check "an untracked file"      'test "$(cat untracked.txt)" = u'
check "an untracked link"      'test -L link.txt && test "$(readlink link.txt)" = tracked.txt'
check "no ignored file"        'test ! -e ignored.txt'
check "a place of its own"     'test "$(pwd -P)" != "$(cd "$PAR_SRC" && pwd -P)"'
check "GITHUB_WORKSPACE"       'test "$(cd "$GITHUB_WORKSPACE" && pwd -P)" = "$(pwd -P)"'
exit "$miss"
SH
export PAR_CHECK="$SANDBOX/check-tree.sh"
printf 'base\n' > "$PAIR/tracked.txt"; printf 'gone\n' > "$PAIR/deleted.txt"
printf 'ignored.txt\n' > "$PAIR/.gitignore"
git -C "$PAIR" init -q && git -C "$PAIR" checkout -q -b work && git -C "$PAIR" add -A \
  && gitc -C "$PAIR" commit -q -m base && git -C "$PAIR" tag v1 \
  && git -C "$PAIR" remote add origin https://example.invalid/pair.git \
  && git -C "$PAIR" update-ref refs/remotes/origin/work HEAD \
  && git -C "$PAIR" config branch.work.remote origin \
  && git -C "$PAIR" config branch.work.merge refs/heads/work
printf 'changed\n' > "$PAIR/tracked.txt"
printf 'staged\n' > "$PAIR/staged.txt"; git -C "$PAIR" add staged.txt
rm "$PAIR/deleted.txt"
printf 'u\n' > "$PAIR/untracked.txt"; ln -s tracked.txt "$PAIR/link.txt"
printf 'i\n' > "$PAIR/ignored.txt"
PAR_HEAD="$(git -C "$PAIR" rev-parse HEAD)"; export PAR_HEAD PAR_SRC="$PAIR"
BEFORE="$(git -C "$PAIR" status --porcelain)"

section "two jobs run at once, each in its own copy of the checkout"
marks_reset
OUT="$(python3 "$RUNNER" --repo "$PAIR" --jobs 2 --clean-home --no-rerun 2>&1)"; RC=$?
assert_eq "$RC" "0" "the pair passes: each job ran while the other did, in a copy holding the checkout"
[[ "$RC" -ne 0 ]] && echo "$OUT" | grep -E "lacks|FAILED|step:" | head -12
if grep -q -x -F -- '  First' <<< "$OUT" \
  && grep -A1 -x -F -- '  First' <<< "$OUT" | tail -1 | grep -q '^    · Wait for the second job … ok'; then
  pass "a job's lines print together: its wait and the wait's end are one line"
else
  fail "a job's lines print together: its wait and the wait's end are one line" \
    "after '  First': $(grep -A1 -x -F -- '  First' <<< "$OUT" | tail -1)"
fi
if grep -q -F "2/2 job(s) passed in" <<< "$OUT" && grep -q -F ", 2 at once" <<< "$OUT"; then
  pass "the summary says how many ran at once"
else
  fail "the summary says how many ran at once" "$(grep 'job(s) passed' <<< "$OUT")"
fi
assert_eq "$(git -C "$PAIR" status --porcelain)" "$BEFORE" "the checkout itself is as it was"
if [[ ! -e "$PAIR/from-first.txt" && -e "$PAIR/ignored.txt" ]]; then
  pass "a job's write did not reach the checkout"
else
  fail "a job's write did not reach the checkout" "from-first.txt is there, or ignored.txt is gone"
fi
assert_eq "$(leftovers)" "0" "the copies are removed when the run ends"

section "the record names the choice, each job's time and the wall clock"
marks_reset
JSON="$(python3 "$RUNNER" --repo "$PAIR" --jobs 2 --clean-home --no-rerun --json 2>/dev/null)"
CHECK="$(check_json "$JSON" "
if d.get('verdict') != 'pass': problems.append('verdict=%r' % d.get('verdict'))
if d.get('head') != '$PAR_HEAD' or d.get('dirty') is not True: problems.append('head/dirty=%r/%r' % (d.get('head'), d.get('dirty')))
if (d.get('jobs_at_once'), d.get('workspace'), d.get('workspace_why')) != (2, 'clone', ''):
    problems.append('choice=%r' % [d.get('jobs_at_once'), d.get('workspace'), d.get('workspace_why')])
jobs = d.get('job_seconds') or []
if [j.get('job') for j in jobs] != ['First', 'Second']: problems.append('job_seconds=%r' % jobs)
total = sum(j.get('seconds', 0) for j in jobs)
if not total or d.get('seconds', total) >= 0.8 * total: problems.append('seconds=%r of a %r sum' % (d.get('seconds'), total))
")"
assert_eq "$CHECK" "ok" "jobs_at_once 2, workspace clone, job_seconds for both, seconds the wall clock"

section "one at a time, the pair cannot pass: the test needs the overlap"
marks_reset
JSON="$(python3 "$RUNNER" --repo "$PAIR" --jobs 1 --clean-home --no-rerun --json 2>/dev/null)"
CHECK="$(check_json "$JSON" "
if d.get('verdict') != 'fail': problems.append('verdict=%r' % d.get('verdict'))
f = (d.get('failed') or [{}])[0]
if (f.get('job'), f.get('step')) != ('First', 'Wait for the second job'): problems.append('failed=%r' % [f.get('job'), f.get('step')])
if (d.get('jobs_at_once'), d.get('workspace'), d.get('workspace_why')) != (1, 'in place', 'one job at a time'):
    problems.append('choice=%r' % [d.get('jobs_at_once'), d.get('workspace'), d.get('workspace_why')])
")"
assert_eq "$CHECK" "ok" "--jobs 1: First waits alone and fails, in place, and the record says why"
assert_eq "$(git -C "$PAIR" status --porcelain)" "$BEFORE" "the in-place run left the checkout as it was"

# ─── Each copied job its own venv ────────────────────────────────────
section "each copied job gets its own python env, removed with its copy"
VENVS="$SANDBOX/venvs"; mkdir -p "$VENVS/.github/workflows"
ci_test_workflow > "$VENVS/.github/workflows/ci.yml" <<'YAML'
name: CI
on: [push]
jobs:
  one:
    name: One
    runs-on: TEST_HOST
    steps:
      - uses: actions/setup-python@v5
      - name: Name its python
        run: python -c "import sys; print(sys.prefix)" > "$PAR_MARKS/one-prefix"
  two:
    name: Two
    runs-on: TEST_HOST
    steps:
      - uses: actions/setup-python@v5
      - name: Name its python
        run: python -c "import sys; print(sys.prefix)" > "$PAR_MARKS/two-prefix"
YAML
git -C "$VENVS" init -q && git -C "$VENVS" add -A && gitc -C "$VENVS" commit -q -m base
marks_reset
python3 "$RUNNER" --repo "$VENVS" --jobs 2 --no-rerun >/dev/null 2>&1; RC=$?
P1="$(cat "$PAR_MARKS/one-prefix" 2>/dev/null)"; P2="$(cat "$PAR_MARKS/two-prefix" 2>/dev/null)"
assert_eq "$RC" "0" "both setup-python jobs pass at once"
if [[ -n "$P1" && -n "$P2" && "$P1" != "$P2" && ! -e "$P1" && ! -e "$P2" ]]; then
  pass "each had a python of its own, and both are gone"
else
  fail "each had a python of its own, and both are gone" "prefixes '$P1' and '$P2'"
fi
assert_eq "$(find "$XDG_CACHE_HOME" -name venv -type d 2>/dev/null | wc -l | tr -d ' ')" "0" \
  "no copied job's venv landed in the cache kept for a checkout"

# ─── The Python setup-python names ───────────────────────────────────
section "a job gets the python its setup-python names, and the record names one it could not"
# python3.97 on PATH stands in for a second installed Python: it notes each
# call, then is this one. Nothing provides python3.98.
PYBIN="$SANDBOX/pybin"; mkdir -p "$PYBIN"
printf '#!/bin/sh\necho called >> "%s/calls"\nexec "%s" "$@"\n' "$PYBIN" "$(command -v python3)" > "$PYBIN/python3.97"
chmod +x "$PYBIN/python3.97"
PYV="$SANDBOX/pyver"; mkdir -p "$PYV/.github/workflows"
ci_test_workflow > "$PYV/.github/workflows/ci.yml" <<'YAML'
name: CI
on: [push]
jobs:
  named:
    name: Named
    runs-on: TEST_HOST
    steps:
      - uses: actions/setup-python@v5
        with:
          python-version: "3.97"
      - name: Name its python
        run: python -c "import sys; print(sys.prefix)" > "$PAR_MARKS/named-prefix"
  absent:
    name: Absent
    runs-on: TEST_HOST
    steps:
      - uses: actions/setup-python@v5
        with:
          python-version: '3.98'
      - name: Name its python
        run: python -c "import sys; print(sys.prefix)" > "$PAR_MARKS/absent-prefix"
YAML
git -C "$PYV" init -q && git -C "$PYV" add -A && gitc -C "$PYV" commit -q -m base
marks_reset
OUT="$(PATH="$PYBIN:$PATH" python3 "$RUNNER" --repo "$PYV" --jobs 2 --no-rerun --json 2>/dev/null)"; RC=$?
assert_eq "$RC" "0" "both jobs pass: a Python this host lacks is a note in the record, not a failure"
NAMED="$(cat "$PAR_MARKS/named-prefix" 2>/dev/null)"; ABSENT="$(cat "$PAR_MARKS/absent-prefix" 2>/dev/null)"
if [[ "$NAMED" == */venv-3.97 && -s "$PYBIN/calls" ]]; then
  pass "python-version 3.97 ran in a venv made by python3.97"
else
  fail "python-version 3.97 ran in a venv made by python3.97" "prefix '$NAMED', python3.97 called: $([[ -s "$PYBIN/calls" ]] && echo yes || echo no)"
fi
if [[ "$ABSENT" == */venv ]]; then
  pass "python-version 3.98, which nothing provides, ran in the default venv"
else
  fail "python-version 3.98, which nothing provides, ran in the default venv" "prefix '$ABSENT'"
fi
CHECK="$(check_json "$OUT" "
other = d.get('other_python')
if [(o.get('job'), '3.98' in o.get('why', '')) for o in other or []] != [('Absent', True)]:
    problems.append('other_python=%r' % other)
if d.get('verdict') != 'pass':
    problems.append('verdict=%r' % d.get('verdict'))
")"
assert_eq "$CHECK" "ok" "other_python names the job that ran on another Python, and the verdict stays pass"

# ─── A partial clone ─────────────────────────────────────────────────
section "a copy of a partial clone fetches what it lacks, as the checkout does"
# A blobless clone holds the blobs of the commit it checked out and fetches any
# other from its promisor remote when something reads it. A copy shares only
# the objects the checkout holds: without the checkout's promisor settings it
# called the rest missing, and a job that read history failed in a copy and
# passed in the checkout. The filter is checked first: the first fetch of a
# missing object writes blob:none into the copy's config itself.
PC_UP="$SANDBOX/pc-up.git"; PC_SEED="$SANDBOX/pc-seed"; PC="$SANDBOX/partial"
git init -q --bare "$PC_UP" && git -C "$PC_UP" config uploadpack.allowFilter true
mkdir -p "$PC_SEED/.github/workflows"
printf '%s\n' 'name: CI' 'on: [push]' 'jobs:' \
  '  history:' '    name: History' '    runs-on: TEST_HOST' '    steps:' \
  '      - name: See the filter' '        run: test "$(git config remote.origin.partialclonefilter)" = "$PC_FILTER"' \
  '      - name: Read the file as the commit before held it' '        run: test "$(git cat-file -p HEAD~1:f.txt)" = old' \
  '  other:' '    name: Other' '    runs-on: TEST_HOST' '    steps:' '      - name: Pass' '        run: "true"' \
  | ci_test_workflow > "$PC_SEED/.github/workflows/ci.yml"
printf 'old\n' > "$PC_SEED/f.txt"
git -C "$PC_SEED" init -q && git -C "$PC_SEED" checkout -q -b main && git -C "$PC_SEED" add -A \
  && gitc -C "$PC_SEED" commit -q -m old && printf 'new\n' > "$PC_SEED/f.txt" \
  && gitc -C "$PC_SEED" commit -q -am new && git -C "$PC_SEED" push -q "$PC_UP" main \
  && git -C "$PC_UP" symbolic-ref HEAD refs/heads/main && git clone -q --filter=blob:none "file://$PC_UP" "$PC" 2>/dev/null
# Counts without fetching: --missing=print never asks the remote.
pc_missing() { git -C "$PC" rev-list --objects --missing=print HEAD 2>/dev/null | grep -c '^?'; }
assert_eq "$(pc_missing)" "1" "the fixture: the clone lacks the older blob (a full clone would test nothing)"
pc_run() {  # FILTER MESSAGE — FILTER is what the copy's remote.origin.partialclonefilter must be
  local json; json="$(PC_FILTER="$1" python3 "$RUNNER" --repo "$PC" --jobs 2 --clean-home --no-rerun --json 2>/dev/null)"
  assert_eq "$(check_json "$json" "
if d.get('verdict') != 'pass':
    problems.append('verdict=%r %r' % (d.get('verdict'), [(f.get('step'), (f.get('output_tail') or '')[-100:]) for f in d.get('failed') or []]))
if d.get('workspace') != 'clone': problems.append('workspace=%r' % d.get('workspace'))
")" "ok" "$2"
  assert_eq "$(pc_missing)" "1" "the copy fetched into its own store: the checkout still lacks the blob"
}
pc_run blob:none "a copy keeps the clone's filter and reads a file its checkout lacks"
# Git before 2.24 named the promisor in extensions.partialclone. A filter key alone
# also makes its remote a promisor, so the older form has neither remote.* key.
git -C "$PC" config --unset remote.origin.promisor && git -C "$PC" config --unset remote.origin.partialclonefilter \
  && git -C "$PC" config extensions.partialclone origin
assert_eq "$(pc_missing)" "1" "the fixture: the older form still lacks the blob"
pc_run "" "the same, where the clone names its promisor the older way, in extensions.partialclone"
assert_eq "$(leftovers)" "0" "no copy of the partial clone was left behind"

# ─── In place, one at a time ─────────────────────────────────────────
section "a checkout a copy cannot hold, or one job to run, runs in place"
# A two-job workflow that passes anywhere.
duo() {
  mkdir -p "$1/.github/workflows"
  printf '%s\n' 'name: CI' 'on: [push]' 'jobs:' \
    '  one:' '    name: One' '    runs-on: TEST_HOST' '    steps:' '      - name: Pass' '        run: "true"' \
    '  two:' '    name: Two' '    runs-on: TEST_HOST' '    steps:' '      - name: Pass' '        run: "true"' \
    | ci_test_workflow > "$1/.github/workflows/ci.yml"
}
duo_git() { duo "$1"; git -C "$1" init -q && git -C "$1" add -A && gitc -C "$1" commit -q -m base; }
in_place() {  # REPO EXPECTED-WHY-SUBSTRING MESSAGE [runner args]
  local repo="$1" why="$2" msg="$3"; shift 3
  local json; json="$(python3 "$RUNNER" --repo "$repo" --jobs 2 --json "$@" 2>/dev/null)"
  assert_eq "$(check_json "$json" "
if d.get('verdict') != 'pass': problems.append('verdict=%r' % d.get('verdict'))
if (d.get('jobs_at_once'), d.get('workspace')) != (1, 'in place'): problems.append('choice=%r' % [d.get('jobs_at_once'), d.get('workspace')])
if '$why' not in (d.get('workspace_why') or ''): problems.append('why=%r' % d.get('workspace_why'))
")" "ok" "$msg"
}
duo "$SANDBOX/plain"
in_place "$SANDBOX/plain" "not a git checkout" "not git: in place, and the record says so"
duo_git "$SANDBOX/subs"; : > "$SANDBOX/subs/.gitmodules"
git -C "$SANDBOX/subs" add .gitmodules && gitc -C "$SANDBOX/subs" commit -q -m subs
in_place "$SANDBOX/subs" "submodules" "submodules: in place, since a copy would not carry them"
duo_git "$SANDBOX/lfs"; printf '*.bin filter=lfs diff=lfs merge=lfs -text\n' > "$SANDBOX/lfs/.gitattributes"
in_place "$SANDBOX/lfs" "Git LFS" "Git LFS: in place, since a copy would not carry the objects"
mkdir -p "$SANDBOX/outer"; duo "$SANDBOX/outer/sub"
git -C "$SANDBOX/outer" init -q && git -C "$SANDBOX/outer" add -A && gitc -C "$SANDBOX/outer" commit -q -m base
in_place "$SANDBOX/outer/sub" "not the top level" "a subdirectory of a checkout: in place"
duo_git "$SANDBOX/single"
in_place "$SANDBOX/single" "one job to run" "one job named with --job: in place" --job One
assert_eq "$(leftovers)" "0" "no run in place left a copy behind"

# ─── The default ─────────────────────────────────────────────────────
section "without --jobs: every job at once, up to half the CPUs"
CPUS="$(python3 -c 'import os; print(os.cpu_count() or 2)')"
DEFAULT_WANT=$(( CPUS / 2 < 2 ? (CPUS / 2 < 1 ? 1 : CPUS / 2) : 2 ))
JSON="$(python3 "$RUNNER" --repo "$SANDBOX/single" --json 2>/dev/null)"
assert_eq "$(check_json "$JSON" "
if d.get('jobs_at_once') != $DEFAULT_WANT: problems.append('jobs_at_once=%r' % d.get('jobs_at_once'))
")" "ok" "two jobs on $CPUS CPUs run $DEFAULT_WANT at once"
assert_eq "$(cd "$(dirname "$RUNNER")" && python3 -c '
import sys; sys.dont_write_bytecode = True
import ci_local_runner as r
print([r.default_jobs(5, 8), r.default_jobs(2, 64), r.default_jobs(3, 1), r.default_jobs(3, None), r.default_jobs(0, 8)])')" \
  "[4, 2, 1, 1, 1]" "default_jobs: half the CPUs, never more than the jobs, never under 1"

# ─── SIGTERM ─────────────────────────────────────────────────────────
section "SIGTERM: no step starts after it, none reruns, and the copies are removed"
SLOW="$SANDBOX/slow"; mkdir -p "$SLOW/.github/workflows"
ci_test_workflow > "$SLOW/.github/workflows/ci.yml" <<'YAML'
name: CI
on: [push]
jobs:
  a:
    name: A
    runs-on: TEST_HOST
    steps:
      - name: Start, then take a while
        run: touch "$PAR_MARKS/a-started"; sleep 2
      - name: Must not start after SIGTERM
        run: touch "$PAR_MARKS/a-after"
  b:
    name: B
    runs-on: TEST_HOST
    steps:
      - name: Fail once the run is stopped
        run: echo x >> "$PAR_MARKS/b-attempts"; touch "$PAR_MARKS/b-started"; for i in $(seq 1 100); do [ -e "$PAR_MARKS/termed" ] && exit 1; sleep 0.1; done; exit 1
YAML
git -C "$SLOW" init -q && git -C "$SLOW" add -A && gitc -C "$SLOW" commit -q -m base
marks_reset
# No --no-rerun: the rerun is what this run must not do.
python3 "$RUNNER" --repo "$SLOW" --jobs 2 > "$SANDBOX/term.out" 2>&1 &
PID=$!
for i in $(seq 1 100); do [[ -e "$PAR_MARKS/a-started" && -e "$PAR_MARKS/b-started" ]] && break; sleep 0.1; done
# B's step fails only after the signal, so the rerun it would get is the one
# an interrupt must forbid: a rerun of a step that failed because the run was
# stopped could only be waited out.
kill -TERM "$PID" 2>/dev/null; sleep 0.5; touch "$PAR_MARKS/termed"; wait "$PID"; RC=$?
if [[ "$RC" -ne 0 && ! -e "$PAR_MARKS/a-after" ]]; then
  pass "the run stops non-zero, and A's next step never started"
else
  fail "the run stops non-zero, and A's next step never started" "rc=$RC, a-after $( [[ -e "$PAR_MARKS/a-after" ]] && echo exists || echo absent)"
fi
assert_eq "$(wc -l < "$PAR_MARKS/b-attempts" 2>/dev/null | tr -d ' ')" "1" \
  "B's step, failed after the signal, is not rerun"
assert_eq "$(leftovers)" "0" "the copies are removed after a SIGTERM too"

# ─── Mutations ───────────────────────────────────────────────────────
# Each guard above is removed from a copy of ci-local.py and ci_local_runner.py,
# and this file must then go red; a no-op control must stay green. An anchor
# that no longer matches either file exactly once is a failure, not a skip.
if [[ -z "$CI_LOCAL_MUTANT" ]]; then
section "every guard here can go red"
MUT_DIR="$SANDBOX/mutants"; mkdir -p "$MUT_DIR"
NMUT=0; MUT_NAMES=(); MUT_EXPECT=()
mutation() {  # EXPECT NAME ANCHOR REPLACEMENT — literal text, no regex
  local out="$MUT_DIR/m$NMUT"
  mkdir -p "$out"
  cp "$RUNNER" "$out/ci-local.py"; cp "$(dirname "$RUNNER")/ci_local_runner.py" "$out/ci_local_runner.py"
  if ! CL_A="$3" CL_R="$4" python3 - "$out/ci-local.py" "$out/ci_local_runner.py" <<'PY'
import os, sys
a, r = os.environ["CL_A"], os.environ["CL_R"]
texts = {p: open(p, encoding="utf-8").read() for p in sys.argv[1:]}
if sum(t.count(a) for t in texts.values()) != 1:
    sys.exit(3)
for path, text in texts.items():
    if a in text:
        open(path, "w", encoding="utf-8").write(text.replace(a, r))
PY
  then
    fail "mutation '$2': its anchor no longer matches ci-local.py and ci_local_runner.py exactly once"
    return 0
  fi
  MUT_NAMES[NMUT]="$2"; MUT_EXPECT[NMUT]="$1"; NMUT=$((NMUT + 1))
}
mutation green "no-op control (a comment reworded)" '# ─── Jobs at once' '# ─── Jobs  at once'
mutation red "jobs at once" \
  'pool = ThreadPoolExecutor(max_workers=spaces.at_once)' 'pool = ThreadPoolExecutor(max_workers=1)'
mutation red "each job in its own copy" \
  'return self.root / f"job-{i}" / self.repo.name if self.root else self.repo' 'return self.repo'
mutation red "the tracked changes carried into a copy" \
  '        _git(["apply", "--binary", "--whitespace=nowarn"], dest, diff)' '        pass'
mutation red "the untracked files carried into a copy" \
  '                shutil.copy2(src, dst, follow_symlinks=False)' '                pass'
mutation red "an untracked link copied as a link" \
  'shutil.copy2(src, dst, follow_symlinks=False)' 'shutil.copy2(src, dst)'
mutation red "the remotes kept" \
  '        _git(["remote", "add", name, _git(["remote", "get-url", name], repo).decode().strip()], dest)' '        pass'
mutation red "the tracking refs kept" \
  '    _git(["fetch", "--quiet", "--no-tags", str(repo), "+refs/remotes/*:refs/remotes/*"], dest)' ''
mutation red "the branch name kept" \
  '*(["-B", branch] if branch else ["--detach"])' '"--detach"'
mutation red "the upstream kept" \
  '            _git(["config", f"branch.{branch}.{key}", value], dest)' '            pass'
mutation red "each copied job its own HOME" \
  'home = self.root / f"job-{i}" / "home"' 'home = self.root / "home"'
mutation red "each copied job its own venv" \
  'return self.root / f"job-{i}" / "venv" if self.root else venv_for(self.repo)' 'return venv_for(self.repo)'
mutation red "the Python setup-python names, looked up on PATH" 'found = shutil.which(name)' 'found = None'
mutation red "python-version read from a step's with:" \
  'step.with_[with_match.group(1)] = _scalar(with_match.group(2))' 'pass'
mutation red "a venv of its own for each Python" \
  '        venv = venv.with_name(f"{venv.name}-{suffix}")' '        pass'
mutation red "the venv made by that Python" \
  '[python, "-m", "venv", str(venv)],' '[sys.executable, "-m", "venv", str(venv)],'
mutation red "the note for a Python this host lacks" \
  'return sys.executable, "", f"setup-python asks for' 'return sys.executable, "", "" and f"setup-python asks for'
mutation red "other_python in the record" 'for r in ran if r.python_note],' 'for r in ran if False],'
mutation red "the copies removed" \
  '        if self.root:
            remove_tree(self.root)' '        if False:
            remove_tree(self.root)'
mutation red "a job's lines held until it ends" \
  'return fn(i, item, lambda text="", end="\n": held.append(text + end))' 'return fn(i, item, say_now)'
mutation red "no step after an interrupt" \
  '        if stop is not None and stop.is_set():
            result.steps.append(' '        if False:
            result.steps.append('
mutation red "no rerun after an interrupt" \
  'rerun = False  # the interrupt failed it' 'pass  # the interrupt failed it'
mutation red "SIGTERM handled" \
  'previous = signal.signal(signal.SIGTERM, interrupt)' 'previous = signal.getsignal(signal.SIGTERM)'
mutation red "the wall clock in the record" \
  '"seconds": round(wall, 1),' '"seconds": round(sum(r.seconds for r in ran), 1),'
mutation red "jobs_at_once in the record" '"jobs_at_once": spaces.at_once,' '"jobs_at_once": 2,'
mutation red "a partial clone's promisor settings carried into a copy" \
  '        _git(["config", key, value], dest)' '        pass'
mutation red "the promisor named the older way carried too" \
  'r"^(extensions\.partialclone|remote\..*\.(promisor|partialclonefilter))$"' 'r"^(remote\..*\.(promisor|partialclonefilter))$"'
mutation red "the partial clone's filter carried too" \
  '(promisor|partialclonefilter))$"' '(promisor))$"'
mutation red "submodules run in place" 'if (repo / ".gitmodules").exists():' 'if False:'
mutation red "Git LFS runs in place" \
  'if attrs.is_file() and "filter=lfs"' 'if False and attrs.is_file() and "filter=lfs"'
mutation red "a subdirectory runs in place" \
  'if Path(top.stdout.strip()).resolve() != repo.resolve():' 'if False:'
mutation red "half the CPUs by default" \
  'return max(1, min(runnable, (cpus or 2) // 2))' 'return max(1, min(runnable, cpus or 2))'
if [[ "$DEFAULT_WANT" -ge 2 ]]; then
  mutation red "the default reaching main" \
    'args.jobs or runner.default_jobs(len(runnable), os.cpu_count()))' 'args.jobs or 1)'
else
  echo "  (not run: 'the default reaching main' needs 4 CPUs to tell 1 from the default; this host has $CPUS)"
fi

# A shared host and a 4-core hosted runner both run this: at most 4 at once.
CL_JOBS=$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 2)
[[ "$CL_JOBS" =~ ^[0-9]+$ && "$CL_JOBS" -ge 1 ]] || CL_JOBS=2
[[ "$CL_JOBS" -gt 4 ]] && CL_JOBS=4
# Only a run that printed a ✗ counts as red: one that hung or crashed is not.
run_mutant() {
  CI_LOCAL_RUNNER="$MUT_DIR/m$1/ci-local.py" CI_LOCAL_MUTANT=1 with_timeout 300 \
    bash "$REPO_ROOT/tests/test-ci-local-parallel.sh" > "$MUT_DIR/m$1.log" 2>&1
}
# shellcheck source=lib/mutant-dispatch.sh
. "$REPO_ROOT/tests/lib/mutant-dispatch.sh"
mutants_run "$NMUT" "$CL_JOBS"
CL_I=0
while [[ "$CL_I" -lt "$NMUT" ]]; do
  CL_RC="${MUT_RCS[$CL_I]}"
  # The escape byte via printf: BSD sed reads `\x1b` as a literal x1b.
  CL_FIRST=$(grep -m1 '✗' "$MUT_DIR/m$CL_I.log" 2>/dev/null \
    | sed "s/$(printf '\033')\[[0-9;]*m//g; s/^ *✗ *//")
  CL_NAME="${MUT_NAMES[$CL_I]}"
  if [[ "${MUT_EXPECT[$CL_I]}" == green ]]; then
    if [[ "$CL_RC" -eq 0 ]]; then pass "control: $CL_NAME leaves the suite green"
    else fail "control: $CL_NAME leaves the suite green" "rc=$CL_RC, first failure: $CL_FIRST"; fi
  elif [[ "$CL_RC" -eq 124 || -z "$CL_FIRST" ]] && [[ "$CL_RC" -ne 0 ]]; then
    fail "without $CL_NAME: inconclusive" "rc=$CL_RC with no failed assertion (timed out or crashed)"
  elif [[ "$CL_RC" -ne 0 ]]; then
    pass "without $CL_NAME: red — $CL_FIRST"
  else
    fail "without $CL_NAME: the suite stayed GREEN" "this guard is claimed and not checked"
  fi
  CL_I=$((CL_I + 1))
done
fi

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
if [[ $TESTS_FAILED -eq 0 ]]; then
  echo -e "  ${GREEN}ALL PASSED${NC} ($TESTS_PASSED/$TESTS_RUN)"
else
  echo -e "  ${RED}$TESTS_FAILED FAILED${NC} / $TESTS_PASSED passed / $TESTS_RUN total"
fi
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
exit "$TESTS_FAILED"
