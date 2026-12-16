#!/usr/bin/env bash
# test-sync-pull.sh — the session-start pull can never leave the store unmerged.
#
# Two hosts share a bare repository. Every case runs the real sync-pull.sh and
# then reads the store and the remote, never the script's exit status alone: the
# two failures this pins exited 0 while the store stopped syncing for 33 and 14
# days. Everything is a throwaway fixture; nothing reaches the network.
#
# Internal: SP_SCRIPTS / SP_HOOKS name scratch copies and SP_ONLY picks sections
# (the mutation suite, and the proof that these cases fail on older code).

set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SELF="$REPO_ROOT/tests/test-sync-pull.sh"
SCRIPTS="${SP_SCRIPTS:-$REPO_ROOT/configs/scripts}"
HOOKS="${SP_HOOKS:-$REPO_ROOT/configs/hooks}"

# shellcheck source=lib/lock-fixtures.sh
source "$REPO_ROOT/tests/lib/lock-fixtures.sh"

TESTS_RUN=0; TESTS_PASSED=0; TESTS_FAILED=0
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[0;33m'; NC='\033[0m'
pass() { TESTS_RUN=$((TESTS_RUN + 1)); TESTS_PASSED=$((TESTS_PASSED + 1)); echo -e "  ${GREEN}✓${NC} $1"; }
fail() {
  TESTS_RUN=$((TESTS_RUN + 1)); TESTS_FAILED=$((TESTS_FAILED + 1))
  echo -e "  ${RED}✗${NC} $1"
  [[ -n "${2:-}" ]] && echo -e "    ${RED}→ $2${NC}"
  return 0
}
section() { echo ""; echo -e "${YELLOW}━━━ $1 ━━━${NC}"; }
assert_eq() { if [[ "$1" == "$2" ]]; then pass "$3"; else fail "$3" "expected '$2', got '$1'"; fi; }
assert_contains() { if grep -qF -- "$2" <<< "$1"; then pass "$3"; else fail "$3" "'$2' not in: $1"; fi; }
assert_lacks() { if grep -qF -- "$2" <<< "$1"; then fail "$3" "'$2' is in: $1"; else pass "$3"; fi; }

_tmp_base="${TMPDIR:-/tmp}"
TMP_ROOT="$(mktemp -d "${_tmp_base%/}/clade-sync-pull.XXXXXX")"
trap 'rm -rf "$TMP_ROOT"' EXIT
export GIT_CONFIG_NOSYSTEM=1 GIT_SSH_COMMAND=false
export GIT_AUTHOR_NAME=clade-test GIT_AUTHOR_EMAIL=test@clade.local
export GIT_COMMITTER_NAME=clade-test GIT_COMMITTER_EMAIL=test@clade.local
unset CLAUDE_CONFIG_DIR CLADE_PRIVATE_PROJECTS CLADE_PRIVATE_KEYWORDS CLADE_SYNC_PUSH_LOCK \
  CLADE_SYNC_PUSH_BACKOFF_FILE CLADE_SYNC_PUSH_BACKOFF_NOW

# ─── Fixture ─────────────────────────────────────────────────────────────────

# json A B: one value on the first line and one far enough below it that changes
# to the two are separate hunks.
json() { printf '{\n  "a": %s,\n  "pad1": 0,\n  "pad2": 0,\n  "pad3": 0,\n  "pad4": 0,\n  "b": %s\n}\n' "$1" "$2"; }

# new_case NAME: $R holds remote.git, this host's store ($ST) and home ($H), and
# the other host's clone ($OT). `put` writes into one of the clones.
new_case() {
  R="$TMP_ROOT/$1"; H="$R/home"; ST="$R/store"; OT="$R/other"
  mkdir -p "$H/.claude" "$R/bin"
  git init -q --bare "$R/remote.git"
  git -C "$R/remote.git" symbolic-ref HEAD refs/heads/master
  git init -q "$ST"; git -C "$ST" symbolic-ref HEAD refs/heads/master
  git -C "$ST" remote add origin "$R/remote.git"
  mkdir -p "$ST/corrections" "$ST/projects-memory"
  json 1 1 > "$ST/corrections/state.json"
  printf 'base\n' > "$ST/corrections/note.md"
  # What sync-push heals is already there, so a clean store stays clean.
  ( source "$REPO_ROOT/configs/scripts/sync-store-heal.sh"
    : > "$ST/.gitignore"; sync_store_heal_gitignore "$ST/.gitignore" )
  printf 'projects-memory/*/.project-paths merge=union\n' > "$ST/.gitattributes"
  [[ -z "${2:-}" ]] || "$2"
  git -C "$ST" add -A; git -C "$ST" commit -qm base; git -C "$ST" push -q -u origin master
  git clone -q "$R/remote.git" "$OT"
  printf 'SYNC_BACKEND=github\nSYNC_DIR=%s\n' "$ST" > "$H/.claude/.sync-config"
  # ~/.claude's layout: the lock lives where hooks/lib/runtime-dir.sh says.
  cp "$SCRIPTS"/sync-*.sh "$R/bin/"; mkdir -p "$R/hooks"; cp -R "$HOOKS/lib" "$R/hooks/lib"
  printf '#!/bin/sh\nexit 0\n' > "$R/bin/sync-link-projects.sh"
}
other_pushes() { git -C "$OT" add -A; git -C "$OT" commit -qm other; git -C "$OT" push -q; }
pull() {
  mkdir -p "$R/tmp"
  PULL_OUT=$(HOME="$H" CLADE_RUNTIME_DIR="$R/rt" TMPDIR="$R/tmp" bash "$R/bin/sync-pull.sh" 2>&1); PULL_RC=$?
}
push() { HOME="$H" CLADE_RUNTIME_DIR="$R/rt" bash "$R/bin/sync-push.sh" >/dev/null 2>&1; }
# A file another session writes after the commit and before the pull. The rebase
# runs this hook again for each commit it replays, so it fires once unless
# $2 is `always`, which is a write during the rebase as well.
after_commit() {
  mkdir -p "$ST/.git/hooks"
  printf '#!/bin/sh\n%s\n%s\n' "$([[ "${2:-}" == always ]] || echo 'rm -f "$0"')" "$1" > "$ST/.git/hooks/post-commit"
  chmod +x "$ST/.git/hooks/post-commit"
}
remote_file() { git -C "$R/remote.git" show "master:$1" 2>/dev/null; }
field() { sed -n "s/^  \"$1\": \([0-9]*\).*/\1/p"; }
conflict_log() { cat "$H/.claude/.sync-conflicts.log" 2>/dev/null; }

# The property every case shares: whatever happened, the next sync can run.
assert_not_wedged() {
  local state branch
  branch=$(git -C "$ST" symbolic-ref -q --short HEAD || echo detached)
  state="unmerged=$(git -C "$ST" ls-files -u | wc -l | tr -d ' ')"
  state="$state stashes=$(git -C "$ST" stash list | wc -l | tr -d ' ') branch=$branch"
  if [[ -d "$ST/.git/rebase-merge" || -d "$ST/.git/rebase-apply" || -f "$ST/.git/MERGE_HEAD" ]]; then
    state="$state mid-operation"
  fi
  assert_eq "$state" "unmerged=0 stashes=${1:-0} branch=master" "the store is not left wedged"
  assert_eq "$(grep -rlE '^(<<<<<<<|>>>>>>>) ' "$ST" --exclude-dir=.git | wc -l | tr -d ' ')" "0" \
    "no conflict marker is left in the store"
  push; assert_eq "$?" "0" "the next sync-push succeeds"
}

# ─── Cases ───────────────────────────────────────────────────────────────────

# The 2026-12-15 wedge: an uncommitted counter the other host also changed.
t_dirty() {
  section "dirty — uncommitted changes that conflict with the remote"
  new_case dirty
  json 2 1 > "$ST/corrections/state.json"
  json 7 9 > "$OT/corrections/state.json"; printf 'theirs\n' > "$OT/corrections/new.md"; other_pushes
  pull
  assert_eq "$PULL_RC" "0" "the session-start hook exits 0"
  assert_not_wedged
  assert_eq "$(remote_file corrections/state.json | field a)" "2" "this host's change reached the remote"
  assert_eq "$(remote_file corrections/state.json | field b)" "9" "the other host's separate change survived"
  assert_eq "$(cat "$ST/corrections/new.md" 2>/dev/null)" "theirs" "the other host's file arrived"
}

t_ahead() {
  section "ahead — an unpushed commit that conflicts with the remote"
  new_case ahead
  json 2 1 > "$ST/corrections/state.json"; git -C "$ST" commit -qam mine
  json 7 9 > "$OT/corrections/state.json"; other_pushes
  pull
  assert_eq "$PULL_RC" "0" "the session-start hook exits 0"
  assert_lacks "$PULL_OUT" "offline" "a conflict is not reported as being offline"
  assert_not_wedged
  assert_eq "$(remote_file corrections/state.json | field a),$(remote_file corrections/state.json | field b)" "2,9" \
    "the unpushed commit and the other host's separate change both reached the remote"
}

t_clean() {
  section "clean — nothing local: integrate, commit nothing, push nothing"
  new_case clean
  printf 'theirs\n' > "$OT/corrections/new.md"; other_pushes
  # A host that can read the remote but not push to it: any push fails.
  git -C "$ST" config remote.origin.pushurl "$R/nowhere.git"
  pull
  assert_eq "$(cat "$ST/corrections/new.md" 2>/dev/null)" "theirs" "the other host's file arrived"
  assert_eq "$(git -C "$ST" rev-parse HEAD)" "$(git -C "$R/remote.git" rev-parse master)" \
    "the store is exactly the remote's head"
  assert_eq "$(test -e "$H/.claude/.sync-push-backoff" && echo recorded || echo none)" "none" \
    "with nothing to send, no push was tried"
  printf '1 3 push-failed\n' > "$H/.claude/.sync-push-backoff"
  pull
  assert_eq "$(test -e "$H/.claude/.sync-push-backoff" && echo kept || echo cleared)" "cleared" \
    "a store level with its remote clears an old backoff"
  git -C "$ST" config --unset remote.origin.pushurl; assert_not_wedged
}

t_offline() {
  section "offline — an unreachable remote is not a failure, and loses nothing"
  new_case offline
  json 2 1 > "$ST/corrections/state.json"
  mv "$R/remote.git" "$R/away.git"
  pull
  assert_eq "$PULL_RC" "0" "the session-start hook exits 0"
  assert_contains "$PULL_OUT" "offline" "the message says the remote was not reached"
  assert_eq "$(test -e "$H/.claude/.sync-push-backoff" && echo recorded || echo none)" "none" \
    "being offline does not pause later pushes"
  assert_eq "$(git -C "$ST" status --porcelain)" "" "the local change is committed"
  mv "$R/away.git" "$R/remote.git"
  pull
  assert_eq "$(remote_file corrections/state.json | field a)" "2" "the next pull that reaches the remote pushes it"
  assert_not_wedged
}

# The privacy filter leaves a withheld file uncommitted for good, so it is
# stashed on every pull. This is the stash that cannot be designed away.
t_withheld() {
  section "withheld — a private file the remote also changed"
  new_case withheld
  printf 'zz-private\n' > "$H/.claude/private-keywords"
  json '2, "zz-private": 5' 1 > "$ST/corrections/state.json"
  json 7 9 > "$OT/corrections/state.json"; other_pushes
  pull
  assert_eq "$(git -C "$ST" status --porcelain)" " M corrections/state.json" "the file stays uncommitted and unstaged"
  assert_not_wedged
  assert_contains "$(cat "$ST/corrections/state.json")" "zz-private" "the private line is still on this host"
  assert_eq "$(field b < "$ST/corrections/state.json")" "9" "the other host's separate change arrived beside it"
  assert_eq "$(ls -A "$R/tmp")" "" "no copy of it is left in the temporary directory"
  assert_lacks "$(git -C "$R/remote.git" log -p --all)" "zz-private" "the private line is in no commit on the remote"
  assert_contains "$(conflict_log | grep 'did not re-apply')" "corrections/state.json" "the conflict log names the file"
}

t_race() {
  section "race — another session writes between the commit and the pull"
  new_case race
  printf 'mine\n' > "$ST/corrections/note.md"
  after_commit "$(printf "cat > '%s' <<'J'\n%s\nJ" "$ST/corrections/state.json" "$(json 5 1)")"
  json 7 9 > "$OT/corrections/state.json"; other_pushes
  pull
  assert_eq "$(field a < "$ST/corrections/state.json"),$(field b < "$ST/corrections/state.json")" "5,9" \
    "the late write and the other host's separate change are both on disk"
  assert_not_wedged
  assert_eq "$(remote_file corrections/state.json | field a)" "5" "the next push sends the late write"
}

# Written again while the rebase runs: git will not apply the stash over it at
# all. Nothing is unmerged, so syncing goes on; the earlier write stays in the
# stash, which sync-health.sh reports at every session start.
t_midrebase() {
  section "midrebase — a file written before the pull and again during the rebase"
  new_case midrebase
  printf 'mine\n' > "$ST/corrections/note.md"
  after_commit "$(printf "cat > '%s' <<'J'\n%s\nJ" "$ST/corrections/state.json" "$(json 5 1)")" always
  json 7 9 > "$OT/corrections/state.json"; other_pushes
  pull
  rm -f "$ST/.git/hooks/post-commit"
  assert_eq "$(git -C "$ST" show 'stash@{0}:corrections/state.json' 2>/dev/null | field a)" "5" "the earlier write is kept in the stash"
  mkdir -p "$H/.claude/hooks"; cp -R "$HOOKS/." "$H/.claude/hooks/"
  assert_contains "$(HOME="$H" CLADE_RUNTIME_DIR="$R/rt" bash "$H/.claude/hooks/sync-health.sh" </dev/null 2>&1)" \
    "leftover autostash" "sync-health reports it"
  assert_not_wedged 1
}

seed_special() {
  printf 'x\0base\n' > "$ST/corrections/blob.bin"
  ln -s /nowhere/base "$ST/corrections/link"
  printf 'one\ntwo\n' > "$ST/corrections/a file.md"
  printf 'one\ntwo\n' > "$ST/corrections/gone-there.md"
}
t_special() {
  section "special — binary, symlink, deleted here, deleted there"
  new_case special seed_special
  printf 'outside\n' > "$R/outside"
  printf 'mine\n' > "$ST/corrections/note.md"
  after_commit "cd '$ST/corrections' && printf 'x\\0mine\\n' > blob.bin && ln -sfn '$R/outside' link \\
    && rm 'a file.md' && printf 'one\\nmine\\n' > gone-there.md"
  printf 'x\0theirs\n' > "$OT/corrections/blob.bin"
  ln -sfn /nowhere/theirs "$OT/corrections/link"
  printf 'one\ntheirs\n' > "$OT/corrections/a file.md"
  rm "$OT/corrections/gone-there.md"; other_pushes
  pull
  assert_eq "$(tr '\0' '0' < "$ST/corrections/blob.bin")" "x0mine" "a binary file keeps this host's version whole"
  assert_eq "$(readlink "$ST/corrections/link")" "$R/outside" "a symlink keeps this host's target"
  assert_eq "$(cat "$R/outside")" "outside" "and nothing was written through it"
  assert_eq "$(cat "$ST/corrections/a file.md" 2>/dev/null)" "$(printf 'one\ntheirs')" \
    "a file deleted here and changed there comes back (its name has a space)"
  assert_eq "$(cat "$ST/corrections/gone-there.md" 2>/dev/null)" "$(printf 'one\nmine')" \
    "a file changed here and deleted there is kept"
  assert_not_wedged
}

t_stash() {
  section "stash — an entry this pull did not create is never touched"
  new_case stash
  printf 'kept by hand\n' > "$ST/corrections/note.md"; git -C "$ST" stash push -qm autostash
  BEFORE=$(git -C "$ST" rev-parse refs/stash)
  printf 'zz-private\n' > "$H/.claude/private-keywords"
  json '2, "zz-private": 5' 1 > "$ST/corrections/state.json"
  json 7 9 > "$OT/corrections/state.json"; other_pushes
  pull
  assert_eq "$(git -C "$ST" rev-parse -q --verify refs/stash)" "$BEFORE" "the older entry is still there, and alone"
  assert_not_wedged 1
}

# Left unmerged by hand or by an older script: refused, not guessed at. The
# files may have been edited since the stash was made.
t_already() {
  section "already — a store that is unmerged before the pull is refused, not guessed at"
  new_case already
  json 2 1 > "$ST/corrections/state.json"
  json 7 9 > "$OT/corrections/state.json"; other_pushes
  git -C "$ST" pull --rebase --autostash -q >/dev/null 2>&1
  BEFORE="$(git -C "$ST" ls-files -u; git -C "$ST" rev-parse refs/stash; cat "$ST/corrections/state.json")"
  pull
  assert_eq "$(git -C "$ST" ls-files -u; git -C "$ST" rev-parse refs/stash; cat "$ST/corrections/state.json")" "$BEFORE" \
    "its index, stash and files are untouched"
  assert_contains "$PULL_OUT" "unmerged paths" "the message names the state"
}

# Every session start pushes now, so the filter has to hold for any file name.
t_names() {
  section "names — the privacy and marker guards see names git quotes"
  new_case names
  printf 'zz-private\n' > "$H/.claude/private-keywords"
  printf 'a zz-private line\n' > "$ST/corrections/é 记忆.md"
  printf 'a zz-private line\n' > "$ST/corrections/*.md"
  printf '{"k":"zz-private"}\n{"k":"open"}\n' > "$ST/corrections/记录.jsonl"
  printf 'public\n' > "$ST/corrections/公开.md"
  pull
  assert_eq "$PULL_RC" "0" "the session-start hook exits 0"
  assert_lacks "$(git -C "$R/remote.git" log -p --all)" "zz-private" "no private line is in any commit on the remote"
  assert_eq "$(remote_file 'corrections/公开.md'),$(remote_file 'corrections/记录.jsonl')" 'public,{"k":"open"}' \
    "the public file and the log's public line are pushed"
  assert_eq "$(cat "$ST/corrections/é 记忆.md" "$ST/corrections/*.md" | grep -c zz-private)" "2" \
    "both withheld files are still on this host"
  printf '<<<<<<< a\n=======\n>>>>>>> b\n' > "$ST/corrections/冲突.md"
  pull
  assert_contains "$PULL_OUT" "conflict markers present" "a marker file with such a name is refused"
  assert_eq "$(remote_file 'corrections/冲突.md')" "" "and does not reach the remote"
}

# A refusal now stops the pull too, so it must not fire on ordinary Markdown.
t_heading() {
  section "heading — an underlined Markdown heading is not a conflict marker"
  new_case heading
  printf 'Title\n=======\ntext\n' > "$ST/corrections/doc.md"
  printf 'theirs\n' > "$OT/corrections/new.md"; other_pushes
  pull
  assert_eq "$(cat "$ST/corrections/new.md" 2>/dev/null),$(remote_file corrections/doc.md | head -1)" "theirs,Title" \
    "the store is integrated and the note is pushed"
}

# Stock macOS has no flock. Sessions restored together all pull at once.
t_noflock() {
  section "noflock — one run at a time without flock"
  new_case noflock
  path_without flock "$R/noflock"
  local out=() i stray
  assert_eq "$(PATH="$R/noflock" command -v flock || echo none)" "none" "the fixture really has no flock"
  nf_pull() { HOME="$H" CLADE_RUNTIME_DIR="$R/rt" PATH="$R/noflock" bash "$R/bin/sync-pull.sh" >/dev/null 2>&1; }
  for i in 1 2 3; do
    json "1$i" 1 > "$ST/corrections/state.json"; git -C "$ST" commit -qam "mine $i"
    printf 'dirty %s\n' "$i" > "$ST/corrections/note.md"
    git -C "$OT" pull -q --rebase; json 1 "2$i" > "$OT/corrections/state.json"
    printf 'theirs %s\n' "$i" > "$OT/corrections/new$i.md"; other_pushes
    nf_pull & nf_pull & nf_pull & wait
    nf_pull
  done
  assert_eq "$(test -e "$H/.claude/.sync-push-backoff" && cat "$H/.claude/.sync-push-backoff" || echo none)" "none" \
    "three sessions starting together record no failure"
  assert_eq "$(git -C "$ST" rev-parse HEAD)" "$(git -C "$R/remote.git" rev-parse master)" "and the store ends level with its remote"
  assert_eq "$(remote_file corrections/new3.md),$(remote_file corrections/note.md)" "theirs 3,dirty 3" "with both hosts' files"

  local held; held=$(find "$R/rt" -name '*.held' 2>/dev/null); assert_eq "$held" "" "the lock is released"
  held="$R/rt/sync-push.lock.held"
  try() { printf 'x%s\n' "$1" > "$ST/corrections/note.md"; nf_pull; remote_file corrections/note.md; }
  assert_eq "$(test -d "$R/rt" && echo yes)" "yes" "the lock path under test is the one the script uses"
  echo $$ > "$held"
  assert_eq "$(try 1)" "dirty 3" "a live holder is waited out: the run skips"
  touch -t 202001010000 "$held"
  assert_eq "$(try 2)" "x2" "a holder older than 10 minutes is replaced"
  ( exit 0 ) & stray=$!; wait "$stray"
  echo "$stray" > "$held"
  assert_eq "$(try 3)" "x3" "a holder that was killed is replaced"
  assert_eq "$(ls "$R/rt" | grep -c held)" "0" "and leaves no lock file behind"
}

t_setup() {
  section "setup — a re-run over a dirty clone does not wedge it"
  new_case setup
  mv "$ST" "$H/claude-dotfiles"; ST="$H/claude-dotfiles"
  git config --file "$H/.gitconfig" "url.$R/remote.git.insteadOf" "git@github.com:tester/claude-dotfiles.git"
  printf '#!/bin/sh\ncase "$1 $2" in "api user") echo tester ;; esac\nexit 0\n' > "$R/bin/gh"; chmod +x "$R/bin/gh"
  json 2 1 > "$ST/corrections/state.json"
  json 7 9 > "$OT/corrections/state.json"; other_pushes
  HOME="$H" PATH="$R/bin:$PATH" bash "$R/bin/sync-setup.sh" --github > "$R/setup.out" 2>&1
  assert_eq "$?" "0" "sync-setup finishes"
  assert_contains "$(cat "$R/setup.out")" "Updating existing clone" "it took the existing-clone path"
  assert_eq "$(git -C "$ST" ls-files -u | wc -l | tr -d ' ')" "0" "no unmerged path is left"
  assert_eq "$(git -C "$ST" stash list | wc -l | tr -d ' ')" "0" "no stash is left"
}

# The producer of most of these conflicts: one JSON object every host rewrote.
t_perhost() {
  section "perhost — what describes one host is written outside the store"
  local dir="$TMP_ROOT/perhost"; mkdir -p "$dir/home/.claude/scripts" "$dir/store/memory/topic" "$dir/store/corrections" "$dir/proj"
  ln -s "$dir/store/memory" "$dir/home/.claude/memory"; ln -s "$dir/store/corrections" "$dir/home/.claude/corrections"
  printf 'SYNC_BACKEND=github\nSYNC_DIR=%s\n' "$dir/store" > "$dir/home/.claude/.sync-config"
  printf '#!/bin/sh\nexit 0\n' > "$dir/home/.claude/scripts/sync-push.sh"; chmod +x "$dir/home/.claude/scripts/sync-push.sh"
  printf 'A memory note that is long enough to pass the specificity gate of the hook, with no hedging at all.\n' \
    > "$dir/store/memory/topic/note.md"
  json 1 1 > "$dir/store/corrections/stats.json"; cp "$dir/store/corrections/stats.json" "$dir/legacy"
  jq -n --arg f "$dir/home/.claude/memory/topic/note.md" '{tool_name:"Write",tool_input:{file_path:$f}}' \
    | HOME="$dir/home" bash "$HOOKS/memory-sync.sh" >/dev/null 2>&1
  assert_contains "$(cat "$dir/home/.claude/.sync-cooldown.json" 2>/dev/null)" "topic/note" "memory-sync records its cooldown beside the store"
  printf '{"prompt":"no, that is wrong, you broke the component again"}' \
    | HOME="$dir/home" CLAUDE_PROJECT_DIR="$dir/proj" CLADE_RUNTIME_DIR="$dir/rt" \
      bash "$HOOKS/correction-detector.sh" >/dev/null 2>&1
  assert_eq "$(jq -r '[.a, .b, ([.[]] | add)] | map(tostring) | join(",")' "$dir/home/.claude/correction-stats.json" 2>/dev/null)" "1,1,3" \
    "the counters carry over the old file's counts and add this correction"
  assert_eq "$(cmp -s "$dir/legacy" "$dir/store/corrections/stats.json" && echo same || echo changed)" "same" \
    "the tracked counter file is left byte-identical"
  assert_eq "$(cd "$dir/store" && find . -name '*cooldown*' | wc -l | tr -d ' ')" "0" "no cooldown file is created in the store"
}

ALL="dirty ahead clean offline withheld race midrebase special stash already names heading noflock setup perhost"
for _s in ${SP_ONLY:-$ALL}; do
  case " $ALL " in *" $_s "*) "t_$_s" ;; *) echo "unknown section: $_s (have: $ALL)" >&2; exit 2 ;; esac
done

# ─── Mutations ───────────────────────────────────────────────────────────────
# Remove one guard, run the sections that claim it, require red. A mutant counts
# only when the unmutated copy of the same files is green (the control).

if [[ -z "${SP_ONLY:-}" ]]; then
  section "mutations — removing a guard must turn its section red"
  NM=0
  mutation() {   # mutation red|green FILE NAME SECTIONS OLD NEW
    local want="$1" file="$2" name="$3" only="$4" dir="$TMP_ROOT/mut$NM" got rc
    NM=$((NM + 1)); mkdir -p "$dir"
    cp -R "$REPO_ROOT/configs/scripts" "$dir/scripts"; cp -R "$REPO_ROOT/configs/hooks" "$dir/hooks"
    OLD="$5" NEW="$6" python3 - "$dir/$file" <<'PY' || { fail "mutation '$name': its anchor no longer matches exactly once"; return 0; }
import os, sys
p = sys.argv[1]; s = open(p).read()
if s.count(os.environ["OLD"]) != 1: sys.exit(3)
open(p, "w").write(s.replace(os.environ["OLD"], os.environ["NEW"]))
PY
    SP_SCRIPTS="$dir/scripts" SP_HOOKS="$dir/hooks" SP_ONLY="$only" bash "$SELF" > "$dir/out" 2>&1; rc=$?
    case "$rc" in 0) got=green ;; 1) got=red ;; *) got="broken (exit $rc)" ;; esac
    assert_eq "$got" "$want" "mutation: $name"
  }
  mutation green scripts/sync-push.sh "control (a comment reworded)" "$ALL" \
    '# Retry push up to 3 times' '# Up to 3 push attempts'
  mutation red scripts/sync-pull.sh "pulling through sync-push.sh" "dirty ahead" \
    'bash "$(dirname "$0")/sync-push.sh" --pull ||' 'git pull --rebase --autostash --quiet 2>/dev/null ||'
  mutation red scripts/sync-push.sh "--pull going on with nothing to commit" clean \
    '[[ "$PULL_MODE" == true ]] || exit 0' 'exit 0'
  mutation red scripts/sync-push.sh "offline not being a failed push" offline \
    'if [[ "$PULL_MODE" == true ]] && ! git fetch --quiet 2>/dev/null; then' 'if false; then'
  mutation red scripts/sync-push.sh "--pull not pushing a store level with its remote" clean \
    "|| echo unknown)\" == 0 ]]; then" "|| echo unknown)\" == never ]]; then"
  mutation red scripts/sync-push.sh "settling a stash that did not re-apply" "withheld race" \
    'sync_push_settle_autostash "$_stash_before" || {' ': || {'
  mutation red scripts/sync-push.sh "unstaging what the stash re-applied" withheld \
    '  git reset -q || return 1' '  git add -A || return 1'
  mutation red scripts/sync-push.sh "keeping the other host's separate hunks" withheld \
    'elif [[ "$mine" == 100* && "$theirs" == 100* ]]' 'elif false && [[ "$mine" == 100* ]]'
  mutation red scripts/sync-push.sh "this host winning a conflicting hunk" withheld \
    'git merge-file -q --ours' 'git merge-file -q --theirs'
  mutation red scripts/sync-push.sh "not writing through a symlink" special \
    'elif [[ "$mine" == 100* && "$theirs" == 100* ]]' 'elif [[ -n "$mine" && -n "$theirs" ]]'
  mutation red scripts/sync-push.sh "the deleted-here rule" special \
    'if [[ -z "$mine" ]]; then' 'if false; then'
  mutation red scripts/sync-push.sh "removing the private copies" withheld \
    "trap 'rm -rf \"\$tmp\"' EXIT" ':'
  mutation red scripts/sync-push.sh "dropping the settled stash" withheld \
    'git stash drop -q 2>/dev/null || return 1' ':'
  mutation red scripts/sync-push.sh "logging what was settled" withheld \
    "this host's uncommitted lines kept in:\$settled" "this host's uncommitted lines kept"
  mutation red scripts/sync-push.sh "reading staged names unquoted" names \
    'git diff --cached --name-only -z 2>/dev/null)' "git diff --cached --name-only 2>/dev/null | tr '\\n' '\\0')"
  mutation red scripts/sync-push.sh "taking a staged name literally" names \
    'git --literal-pathspecs reset -q -- "$_f"' 'git reset -q -- "$_f"'
  mutation red scripts/sync-push.sh "reading modified names unquoted" names \
    'git ls-files -mo --exclude-standard -z 2>/dev/null)' "git ls-files -mo --exclude-standard 2>/dev/null | tr '\\n' '\\0')"
  mutation red scripts/sync-push.sh "a heading underline not being a marker" heading \
    "'^(<<<<<<< |>>>>>>> )'" "'^(<<<<<<< |=======\$|>>>>>>> )'"
  mutation red scripts/sync-push.sh "the lock without flock" noflock \
    "  if ! ( set -C; printf '%s\\n' \"\$\$\" > \"\$_held\" ) 2>/dev/null; then" '  if false; then'
  mutation red scripts/sync-push.sh "replacing a dead holder" noflock \
    '! kill -0 "$_holder" 2>/dev/null || exit 0' 'exit 0'
  mutation red scripts/sync-push.sh "replacing an old holder" noflock \
    '-mmin +10' '-mmin +99999999'
  mutation red scripts/sync-push.sh "releasing the lock" noflock \
    "trap 'rm -f \"\$_held\"' EXIT" ':'
  mutation red scripts/sync-setup.sh "setup not stashing over a dirty clone" setup \
    'pull --ff-only --quiet' 'pull --rebase --autostash --quiet'
  mutation red hooks/memory-sync.sh "the cooldown living beside the store" perhost \
    '$CLAUDE_DIR/.sync-cooldown.json' '$CLAUDE_DIR/memory/.sync-cooldown.json'
  mutation red hooks/correction-detector.sh "the counters living beside the store" perhost \
    'STATS_FILE="$HOME/.claude/correction-stats.json"' 'STATS_FILE="$CORRECTIONS_DIR/stats.json"'
  mutation red hooks/correction-detector.sh "carrying the old counts over" perhost \
    'cp "$LEGACY_STATS_FILE" "$STATS_FILE"' 'printf "%s\n" "$_STATS_SEED" > "$STATS_FILE"'
fi

echo ""
echo "Results: $TESTS_PASSED/$TESTS_RUN passed, $TESTS_FAILED failed"
[[ "$TESTS_RUN" -gt 0 && "$TESTS_FAILED" -eq 0 ]]
