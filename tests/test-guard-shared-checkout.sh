#!/usr/bin/env bash
# test-guard-shared-checkout.sh — pre-tool-guardian.sh's shared-checkout rule
#   (configs/hooks/lib/guard-shared-checkout.sh)
#
# Every case pipes a hook-input payload through the real guardian, so what is
# asserted is what Claude Code receives, never what a helper returns. Nothing
# in a command is executed: the hook only reads it. The "other sessions" are a
# fake process tree (CLADE_GSC_PROC_ROOT) of comm/stat/cmdline files and cwd
# symlinks, so the suite runs the same on a host without /proc (macOS).
#
# The tree for "this session" is 1000 (the hook) → 999 (a shell whose comm
# holds ") (", as a comm may) → 998 (claude, cwd = the repository) → 1: the
# session's own claude sits in the checkout and must not count as another.
#
# The last suite removes each guard from a copy of the rule (or moves its call
# in the guardian) and requires this suite to go red; a no-op edit must leave
# it green.
#
# Usage: bash tests/test-guard-shared-checkout.sh
# Internal: GSC_MUTANT=1 stops at the first failure and skips the mutations;
#           GSC_TEST_HOOK points the suite at a copy of the guardian.

# Mutation anchors and commands are literal text: $ is never meant to expand.
# shellcheck disable=SC2016
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOOK="${GSC_TEST_HOOK:-$REPO_ROOT/configs/hooks/pre-tool-guardian.sh}"
GSC_MUTANT="${GSC_MUTANT:-}"

# The environment must not answer for the rule or for the guardian's cache
# warning: the escape hatch and every cache-TTL variable the guardian reads.
unset CLADE_ALLOW_SHARED_CHECKOUT FORCE_PROMPT_CACHING_5M CLAUDE_CODE_SUBAGENT_PROMPT_CACHE_TTL \
  ENABLE_PROMPT_CACHING_1H CLAUDE_CODE_USE_BEDROCK ENABLE_PROMPT_CACHING_1H_BEDROCK \
  BASH_DEFAULT_TIMEOUT_MS BASH_MAX_TIMEOUT_MS

TESTS_RUN=0; TESTS_PASSED=0; TESTS_FAILED=0
GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[0;33m'; NC='\033[0m'
section() { printf "\n${YELLOW}━━━ %s ━━━${NC}\n" "$1"; }
pass() { TESTS_PASSED=$((TESTS_PASSED + 1)); printf "  ${GREEN}✓${NC} %s\n" "$1"; }
fail() {
  TESTS_FAILED=$((TESTS_FAILED + 1)); printf "  ${RED}✗${NC} %s\n" "$1"
  [[ -n "${2:-}" ]] && printf "      %s\n" "$2"
  # A mutant run only has to show that SOMETHING noticed.
  [[ -n "$GSC_MUTANT" ]] && exit 1
  return 0
}

# Physical paths: /proc cwd links and git's toplevel are both resolved, and a
# temp dir under /var on macOS is /private/var underneath.
SANDBOX=$(mktemp -d)
trap 'rm -rf "$SANDBOX"' EXIT
SANDBOX=$(cd -P "$SANDBOX" && pwd)
export HOME="$SANDBOX"          # `cd ~/repo` resolves here; no global git config
export GIT_CONFIG_NOSYSTEM=1

# ─── Fixtures ────────────────────────────────────────────────────────
REPO="$SANDBOX/repo"; WT="$SANDBOX/wt"; NESTED="$REPO/.claude/worktrees/nested"
OTHER="$SANDBOX/other"; PLAIN="$SANDBOX/plain"
fixture() {
  git init -q --bare "$SANDBOX/origin.git"
  git -c init.defaultBranch=main init -q "$REPO"
  git -C "$REPO" config user.email t@example.invalid
  git -C "$REPO" config user.name t
  git -C "$REPO" config commit.gpgsign false
  mkdir -p "$REPO/src"
  echo a > "$REPO/file.txt"; echo s > "$REPO/src/s.txt"; echo '{}' > "$REPO/package.json"
  git -C "$REPO" add -A && git -C "$REPO" commit -qm init
  git -C "$REPO" branch feature
  git -C "$REPO" remote add origin "$SANDBOX/origin.git"
  git -C "$REPO" push -q origin main main:remote-only
  git -C "$REPO" fetch -q origin
  git -C "$REPO" worktree add -q "$WT" -b wt-branch
  git -C "$REPO" worktree add -q "$NESTED" -b nested-branch
  git -c init.defaultBranch=main init -q "$OTHER"
  mkdir -p "$PLAIN"
}
fixture >/dev/null 2>&1 || { echo "fixture setup failed"; exit 1; }

# mkproc <root> <pid> <ppid> <comm> <cwd|""> [argv...] — one fake process.
mkproc() {
  local root=$1 pid=$2 ppid=$3 comm=$4 cwd=$5
  shift 5
  mkdir -p "$root/$pid"
  printf '%s\n' "$comm" > "$root/$pid/comm"
  printf '%s (%s) S %s 1 1 0 -1 4194560\n' "$pid" "$comm" "$ppid" > "$root/$pid/stat"
  if (( $# )); then printf '%s\0' "$@" > "$root/$pid/cmdline"; else printf '%s\0' "$comm" > "$root/$pid/cmdline"; fi
  [[ -n "$cwd" ]] && ln -s "$cwd" "$root/$pid/cwd"
  return 0
}
# proc_root <name> — a tree holding this session's chain; prints its path.
proc_root() {
  local r="$SANDBOX/proc-$1"
  mkdir -p "$r"
  mkproc "$r" 1000 999 bash   "$REPO" bash pre-tool-guardian.sh
  mkproc "$r" 999  998 'z sh) (x' "$REPO"
  mkproc "$r" 998  1   claude "$REPO" claude --dangerously-skip-permissions
  printf '%s' "$r"
}
P_ALONE=$(proc_root alone)
P_SHARED=$(proc_root shared);    mkproc "$P_SHARED" 2000 1 claude "$REPO" claude
P_SUBDIR=$(proc_root subdir);    mkproc "$P_SUBDIR" 2001 1 claude "$REPO/src" claude
P_NESTED=$(proc_root nested);    mkproc "$P_NESTED" 2002 1 claude "$NESTED/src" claude
mkdir -p "$NESTED/src"
P_INWT=$(proc_root inwt);        mkproc "$P_INWT" 2003 1 claude "$WT" claude
P_OTHER=$(proc_root other);      mkproc "$P_OTHER" 2004 1 claude "$OTHER" claude
P_NODE=$(proc_root node);        mkproc "$P_NODE" 2005 1 node "$REPO" node /usr/local/bin/claude
P_NODEAPP=$(proc_root nodeapp);  mkproc "$P_NODEAPP" 2006 1 node "$REPO" node server.js
P_CODEX=$(proc_root codex);      mkproc "$P_CODEX" 2007 1 codex "$REPO" codex
P_KIMI=$(proc_root kimi);        mkproc "$P_KIMI" 2008 1 kimi "$REPO" /usr/bin/python3 /usr/local/bin/kimi
P_ZOMBIE=$(proc_root zombie);    mkproc "$P_ZOMBIE" 2009 1 codex ""
P_EDITOR=$(proc_root editor);    mkproc "$P_EDITOR" 2010 1 vim "$REPO" vim
P_NOPROC="$SANDBOX/no-such-proc"

# ─── Running the guardian ────────────────────────────────────────────
# payload <command> <cwd> [agent] — the hook input; [agent] makes it a
# subagent call with a 600 s timeout, so the cache-wait warning can fire too.
payload() {
  if [[ -n "${3:-}" ]]; then
    jq -nc --arg c "$1" --arg d "$2" '{tool_name:"Bash",tool_input:{command:$c,timeout:600000},cwd:$d,agent_id:"a1"}'
  else
    jq -nc --arg c "$1" --arg d "$2" '{tool_name:"Bash",tool_input:{command:$c,timeout:5000},cwd:$d}'
  fi
}
# verdict_of <output> <rc> — BLOCK, WARN, ALLOW, or what went wrong.
verdict_of() {
  local blank='^[[:space:]]*$'
  [[ "$2" == 0 ]] || { echo "CRASH"; return; }
  [[ "$1" =~ $blank ]] && { echo "ALLOW"; return; }
  jq -r '(.hookSpecificOutput // {}) as $h
    | if $h.permissionDecision == "deny" and (($h.permissionDecisionReason // "") != "") then "BLOCK"
      elif ($h | has("permissionDecision")) then "DECIDES"
      elif (($h.additionalContext // "") != "") then "WARN"
      else "UNKNOWN" end' <<< "$1" 2>/dev/null || echo "UNPARSED"
}
# check <label> <proc root> <cwd> <command> <want> [needle] [hook] [agent] [VAR=value...]
check() {
  local label=$1 root=$2 cwd=$3 cmd=$4 want=$5 needle=${6:-} hook=${7:-$HOOK} agent=${8:-}
  local out rc got text
  shift 8 2>/dev/null || shift $#
  TESTS_RUN=$((TESTS_RUN + 1))
  out=$(payload "$cmd" "$cwd" "$agent" \
    | env CLADE_GSC_PROC_ROOT="$root" CLADE_GSC_SELF_PID=1000 "$@" bash "$hook" 2>/dev/null); rc=$?
  got=$(verdict_of "$out" "$rc")
  text=$(jq -r '.hookSpecificOutput | (.permissionDecisionReason // .additionalContext // "")' <<< "$out" 2>/dev/null)
  if [[ "$got" == "$want" && "$text" == *"$needle"* ]]; then
    pass "$label"
  else
    fail "$label (got $got, want $want${needle:+, text with \"$needle\"})" "cmd: $cmd | text: ${text:0:240}"
  fi
}

# ─── Suite 1: refused in a shared primary checkout ──────────────────
section "Refused: a branch switch, stash, hard reset or rebase while another session works here"
check "git checkout <branch>"                 "$P_SHARED" "$REPO" 'git checkout feature' BLOCK "Shared checkout:"
check "the reason names the other session"    "$P_SHARED" "$REPO" 'git checkout feature' BLOCK "PID 2000 (claude, in $REPO)"
check "the reason points at a worktree"       "$P_SHARED" "$REPO" 'git checkout feature' BLOCK "worktree add <new-path> -b <branch> origin/main"
check "git checkout -b <new>"                 "$P_SHARED" "$REPO" 'git checkout -b newbranch' BLOCK
check "git checkout -B <name>"                "$P_SHARED" "$REPO" 'git checkout -B newbranch' BLOCK
check "git checkout - (the previous branch)"  "$P_SHARED" "$REPO" 'git checkout -' BLOCK
check "git checkout --detach"                 "$P_SHARED" "$REPO" 'git checkout --detach' BLOCK
check "a name only a remote has (--guess)"    "$P_SHARED" "$REPO" 'git checkout remote-only' BLOCK
check "git switch <branch>"                   "$P_SHARED" "$REPO" 'git switch feature' BLOCK
check "git switch -c <new>"                   "$P_SHARED" "$REPO" 'git switch -c x' BLOCK
check "git stash (bare)"                      "$P_SHARED" "$REPO" 'git stash' BLOCK
check "git stash -u (options only = push)"    "$P_SHARED" "$REPO" 'git stash -u' BLOCK
check "git stash push -m <msg>"               "$P_SHARED" "$REPO" 'git stash push -m wip' BLOCK
check "git stash pop"                         "$P_SHARED" "$REPO" 'git stash pop' BLOCK
check "git stash apply"                       "$P_SHARED" "$REPO" 'git stash apply' BLOCK
check "git reset --hard"                      "$P_SHARED" "$REPO" 'git reset --hard HEAD~1' BLOCK
check "git rebase <upstream>"                 "$P_SHARED" "$REPO" 'git rebase feature' BLOCK
check "git rebase --continue"                 "$P_SHARED" "$REPO" 'git rebase --continue' BLOCK
check "from a subdirectory of the checkout"   "$P_SHARED" "$REPO/src" 'git checkout feature' BLOCK
check "another session in a subdirectory"     "$P_SUBDIR" "$REPO" 'git checkout feature' BLOCK "in $REPO/src"

section "Refused: wherever the command says it runs"
check "after a leading cd"                    "$P_SHARED" "$PLAIN" "cd $REPO && git checkout feature" BLOCK
check "after a chain of relative cds"         "$P_SHARED" "$PLAIN" "cd $SANDBOX; cd repo/src; git stash" BLOCK
check "cd ~/… (HOME expanded)"                "$P_SHARED" "$PLAIN" 'cd ~/repo && git switch feature' BLOCK
check "git -C <dir>"                          "$P_SHARED" "$PLAIN" "git -C $REPO switch feature" BLOCK
check "behind another statement"              "$P_SHARED" "$REPO" 'git status && git checkout feature' BLOCK
check "behind a warned one (pull)"            "$P_SHARED" "$REPO" 'git pull && git checkout feature' BLOCK
check "an assignment prefix"                  "$P_SHARED" "$REPO" 'FOO=1 git checkout feature' BLOCK
check "a redirection after it"                "$P_SHARED" "$REPO" 'git checkout feature 2>/dev/null' BLOCK
check "git -c k=v before the subcommand"      "$P_SHARED" "$REPO" 'git -c core.quotepath=off checkout feature' BLOCK
check "inside an if"                          "$P_SHARED" "$REPO" 'if git checkout feature; then echo ok; fi' BLOCK
check "the escape hatch written into the command does not count" \
                                              "$P_SHARED" "$REPO" 'CLADE_ALLOW_SHARED_CHECKOUT=1 git checkout feature' BLOCK

section "Refused: whichever agent is the other session"
check "an npm-installed claude (node …/claude)" "$P_NODE"  "$REPO" 'git checkout feature' BLOCK "(claude, in"
check "codex"                                 "$P_CODEX" "$REPO" 'git checkout feature' BLOCK "(codex, in"
check "kimi (python …/kimi)"                  "$P_KIMI"  "$REPO" 'git checkout feature' BLOCK "(kimi, in"

# ─── Suite 2: warned ────────────────────────────────────────────────
section "Warned, and run: git pull and npm ci"
check "git pull"                              "$P_SHARED" "$REPO" 'git pull' WARN "\`git pull\` runs in $REPO"
check "git pull --rebase origin main"         "$P_SHARED" "$REPO" 'git pull --rebase origin main' WARN
check "npm ci"                                "$P_SHARED" "$REPO" 'npm ci' WARN "\`npm ci\`"
check "npm --prefix <dir> ci"                 "$P_SHARED" "$PLAIN" "npm --prefix $REPO ci" WARN
check "the cache-wait warning rides along"    "$P_SHARED" "$REPO" 'git pull; sleep 400' WARN "prompt cache" "" agent
check "and the shared-checkout one is kept"   "$P_SHARED" "$REPO" 'git pull; sleep 400' WARN "\`git pull\` runs in" "" agent

# ─── Suite 3: allowed ───────────────────────────────────────────────
section "Allowed: path restores and read-only forms, even in a shared checkout"
check "git checkout -- <file>"                "$P_SHARED" "$REPO" 'git checkout -- file.txt' ALLOW
check "git checkout <file> (no revision of that name)" "$P_SHARED" "$REPO" 'git checkout file.txt' ALLOW
check "git checkout <rev> -- <file>"          "$P_SHARED" "$REPO" 'git checkout feature -- file.txt' ALLOW
check "git checkout -p <rev>"                 "$P_SHARED" "$REPO" 'git checkout -p feature' ALLOW
check "git checkout --patch <rev>"            "$P_SHARED" "$REPO" 'git checkout --patch feature' ALLOW
check "git checkout <the branch it is on>"    "$P_SHARED" "$REPO" 'git checkout main' ALLOW
check "git status"                            "$P_SHARED" "$REPO" 'git status' ALLOW
check "git stash list"                        "$P_SHARED" "$REPO" 'git stash list' ALLOW
check "git rebase --abort"                    "$P_SHARED" "$REPO" 'git rebase --abort' ALLOW
check "git reset HEAD <file> (index only)"    "$P_SHARED" "$REPO" 'git reset HEAD file.txt' ALLOW
check "git switch --help"                     "$P_SHARED" "$REPO" 'git switch --help' ALLOW
check "git worktree add (the way out)"        "$P_SHARED" "$REPO" "git worktree add $SANDBOX/new -b x origin/main" ALLOW
check "npm install"                           "$P_SHARED" "$REPO" 'npm install' ALLOW

section "Allowed: the words are not a command"
check "inside a quoted string"                "$P_SHARED" "$REPO" 'echo "a; git stash; b"' ALLOW
check "inside a commit message"               "$P_SHARED" "$REPO" 'git commit -m "git checkout feature"' ALLOW
check "after a comment"                       "$P_SHARED" "$REPO" 'echo hi # ; git stash' ALLOW
check "in a heredoc body"                     "$P_SHARED" "$REPO" "$(printf 'cat <<EOF > notes.txt\ngit reset --hard\nEOF')" ALLOW

section "Allowed: not a checkout another live session shares"
check "only this session's own chain is there" "$P_ALONE"  "$REPO" 'git checkout feature' ALLOW
check "the other session is in its own nested worktree" "$P_NESTED" "$REPO" 'git checkout feature' ALLOW
check "the other session is in a linked worktree" "$P_INWT" "$REPO" 'git checkout feature' ALLOW
check "a linked worktree is never primary"    "$P_INWT"   "$WT" 'git checkout feature' ALLOW
check "the other session is in another repository" "$P_OTHER" "$REPO" 'git checkout feature' ALLOW
check "a node process that is not an agent"   "$P_NODEAPP" "$REPO" 'git checkout feature' ALLOW
check "an editor in the checkout"             "$P_EDITOR" "$REPO" 'git checkout feature' ALLOW
check "an agent whose cwd cannot be read (a zombie)" "$P_ZOMBIE" "$REPO" 'git checkout feature' ALLOW
check "not a git directory"                   "$P_SHARED" "$PLAIN" 'git stash' ALLOW
check "a cd it cannot resolve is not guessed" "$P_SHARED" "$PLAIN" 'cd "$WORK" && git checkout feature' ALLOW
check "no /proc (macOS): a no-op"             "$P_NOPROC" "$REPO" 'git checkout feature' ALLOW
check "CLADE_ALLOW_SHARED_CHECKOUT=1"         "$P_SHARED" "$REPO" 'git checkout feature' ALLOW "" "" "" CLADE_ALLOW_SHARED_CHECKOUT=1
check "CLADE_ALLOW_SHARED_CHECKOUT=true"      "$P_SHARED" "$REPO" 'git checkout feature' ALLOW "" "" "" CLADE_ALLOW_SHARED_CHECKOUT=true

# ─── Suite 4: wiring in the guardian ────────────────────────────────
# hook_tree [skip] — a copy of the guardian beside every lib but [skip].
hook_tree() {
  local d f
  d=$(mktemp -d "$SANDBOX/tree.XXXXXX")
  mkdir -p "$d/lib"; cp "$HOOK" "$d/pre-tool-guardian.sh"
  for f in "$(dirname "$HOOK")/lib/"*.sh; do
    [[ "$(basename "$f")" == "${1:-}" ]] || cp "$f" "$d/lib/"
  done
  printf '%s' "$d/pre-tool-guardian.sh"
}
section "Wiring: the rule runs last, and a guardian without it still works"
check "a refusal by an earlier rule still wins" "$P_SHARED" "$REPO" 'git pull; rm -rf ~' BLOCK "Catastrophic rm -rf blocked"
NOLIB=$(hook_tree guard-shared-checkout.sh)
check "without the lib: the switch runs (fails open)" "$P_SHARED" "$REPO" 'git checkout feature' ALLOW "" "$NOLIB"
check "without the lib: other rules still refuse"     "$P_SHARED" "$REPO" 'rm -rf ~' BLOCK "Catastrophic" "$NOLIB"

# ─── Suite 5: mutations ─────────────────────────────────────────────
if [[ -z "$GSC_MUTANT" ]]; then
section "Mutations: removing each guard turns this suite red"
MUT_DIR="$SANDBOX/mutants"; mkdir -p "$MUT_DIR"
MUT_NAMES=(); MUT_HOOKS=(); MUT_EXPECT=(); NMUT=0
LIB_REL=lib/guard-shared-checkout.sh

# mutation <green|red> <hook|lib> <name> <anchor> <replacement> — literal text,
# the anchor must occur exactly once, or the mutation itself fails.
mutation() {
  local expect=$1 target=$2 name=$3 tree file
  tree=$(dirname "$(hook_tree)")
  file="$tree/pre-tool-guardian.sh"; [[ "$target" == lib ]] && file="$tree/$LIB_REL"
  if ! GSC_A="$4" GSC_R="$5" awk '
      { buf = buf (NR > 1 ? "\n" : "") $0 }
      END {
        a = ENVIRON["GSC_A"]; r = ENVIRON["GSC_R"]; s = buf; out = ""; n = 0
        while ((i = index(s, a)) > 0) { out = out substr(s, 1, i - 1) r; s = substr(s, i + length(a)); n++ }
        if (n != 1) exit 3
        printf "%s\n", out s
      }' "$file" > "$file.mut"; then
    TESTS_RUN=$((TESTS_RUN + 1))
    fail "mutation '$name': its anchor no longer matches the $target exactly once"
    return 0
  fi
  mv "$file.mut" "$file"
  MUT_NAMES[NMUT]=$name; MUT_HOOKS[NMUT]="$tree/pre-tool-guardian.sh"; MUT_EXPECT[NMUT]=$expect
  NMUT=$((NMUT + 1))
}
CALL='source "$GD_LIB/guard-shared-checkout.sh" 2>/dev/null && declare -F gsc_check >/dev/null && gsc_check'

mutation green lib "no-op control (a comment reworded)" \
  '# Who counts as "inside":' '# Who counts as  "inside":'
# Wiring
mutation red hook "the call in the guardian" "$CALL" ':'
mutation red hook "the call's place after every refusal" \
  $'\ngd_wait_check\n' $'\ngd_wait_check\n'"$CALL"$'\n'
mutation red lib "the escape hatch" \
  'case "${CLADE_ALLOW_SHARED_CHECKOUT:-}" in 1|[Tt][Rr][Uu][Ee]|[Yy][Ee][Ss]|[Oo][Nn]) return 0 ;; esac' ':'
# Who is another session
mutation red lib "the exclusion of this session's own chain" \
  '[[ "$GSC_ANC" == *" $pid "* ]] && continue' ':'
mutation red lib "reading ppid after the LAST \") \"" \
  'rest=${stat##*) }' 'rest=${stat#*) }'
mutation red lib "the primary-checkout test (.git a directory)" \
  '[[ -n "$top" && -d "$top/.git" ]] || return 1' '[[ -n "$top" && -e "$top/.git" ]] || return 1'
mutation red lib "the nested-worktree exclusion" \
  '(( nested )) && continue' ':'
mutation red lib "the agent-name filter" \
  '[[ -n "$name" ]] || continue' 'name=${name:-$comm}'
mutation red lib "the interpreter's script name (node …/claude)" \
  'if gsc_agent_name "${a1##*/}"; then name=${a1##*/}' 'if false; then :'
# What is a switch
mutation red lib "the path-restore exemption (--)" '--) dd=1 ;;' '--) sw=1 ;;'
mutation red lib "the revision check" \
  'if ! clade_git -C "$GSC_DIR" rev-parse -q --verify "$GSC_REF^{commit}" >/dev/null 2>&1; then' 'if false; then'
mutation red lib "the remote-branch guess" \
  '[[ -n "$(clade_git -C "$GSC_DIR" for-each-ref --count=1 --format=x "refs/remotes/*/$GSC_REF" 2>/dev/null)" ]] || continue' 'continue'
mutation red lib "the already-on-that-branch exemption" \
  '[[ "$GSC_REF" == "$(clade_git -C "$GSC_DIR" symbolic-ref -q --short HEAD 2>/dev/null)" ]] && continue' ':'
mutation red lib "checkout -b/-B/--orphan" '-b|-B|--orphan) sw=1; i=$((i + 1)) ;;' '-b|-B|--orphan) i=$((i + 1)) ;;'
mutation red lib "checkout -" '-) sw=1 ;;' '-) : ;;'
mutation red lib "checkout --detach" '--orphan=*|--detach) sw=1 ;;' '--orphan=*) sw=1 ;;'
mutation red lib "checkout --patch and its kin" \
  '--patch|--ours|--theirs|--pathspec-from-file|--pathspec-from-file=*|--conflict=*) pathish=1 ;;' '--nothing) pathish=1 ;;'
mutation red lib "checkout -p in a short-option cluster" '[[ "$w" == *p* ]] && pathish=1 ;;' ': ;;'
mutation red lib "git switch" 'i=$((i + 1)); GSC_KIND=deny' 'i=$((i + 1))'
mutation red lib "git switch --help" 'case "${a[i]}" in -h|--help) return 0 ;; esac' ':'
mutation red lib "a bare git stash" \
  'if (( i >= n )); then GSC_LABEL="git stash"; GSC_KIND=deny; return 0; fi' 'if (( i >= n )); then return 0; fi'
mutation red lib "git stash pop/apply" 'push|save|pop|apply)' 'push|save)'
mutation red lib "git reset --hard" '[[ "${a[i]}" == --hard ]]' '[[ "${a[i]}" == --hardX ]]'
mutation red lib "git rebase" $'          GSC_KIND=deny; return 0 ;;\n        pull)' $'          return 0 ;;\n        pull)'
mutation red lib "git rebase --abort" '--abort|--quit|' '--abortX|--quit|'
mutation red lib "the git pull warning" 'pull) GSC_KIND=warn; return 0 ;;' 'pull) return 0 ;;'
mutation red lib "the npm ci warning" 'ci|clean-install|ic|install-clean|isntall-clean)' 'clean-install|ic|install-clean|isntall-clean)'
mutation red lib "a refusal after a warning" 'warn=$GSC_LABEL; wtop=$GSC_TOP; wwho=$GSC_WHO ;;' 'gd_warn "early" ;;'
mutation red lib "the cache-wait warning carried along" '.${GD_WAIT_WARN:+ $GD_WAIT_WARN}"' '."'
# Where the command runs
mutation red lib "cd tracking" 'cd) GSC_CUR=$GSC_DIR ;;' 'cd) : ;;'
mutation red lib "~ expansion" '"~/"*) t="$HOME/${t#"~/"}" ;;' '"~/"*) : ;;'
mutation red lib "git -C" \
  '-C) gsc_resolve "$GSC_DIR" "${a[i + 1]:-}"; GSC_DIR=$GSC_R; i=$((i + 2)) ;;' '-C) i=$((i + 2)) ;;'
mutation red lib "npm --prefix" \
  '--prefix) gsc_resolve "$GSC_DIR" "${a[i + 1]:-}"; GSC_DIR=$GSC_R; i=$((i + 2)) ;;' '--prefix) i=$((i + 2)) ;;'
# Reading the command
mutation red lib "quote handling" \
  'if (c == "\047" || c == "\"") { inw = 1; q = c; i++; continue }' 'if (0) { }'
mutation red lib "comment skipping" 'if (c == "#" && !inw) {' 'if (0) {'
mutation red lib "heredoc skipping" 'for (h = 1; h <= hn; h++) {' 'for (h = 1; h <= 0; h++) {'
mutation red lib "assignment prefixes" \
  'if [[ "$w" =~ ^[A-Za-z_][A-Za-z0-9_]*= ]]; then i=$((i + 1)); continue; fi' ':'
mutation red lib "keyword prefixes (if, then, …)" \
  "command|builtin|time|nohup|exec|'!'|'{'|'}'|if|then|else|elif|do|while|until)" 'command|builtin)'
mutation red lib "redirection stripping" \
  '[[ "$w" =~ $GSC_REDIR_OP_RE ]] && skip=1
      continue' 'a[${#a[@]}]=$w; continue'

GSC_JOBS=$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 2)
[[ "$GSC_JOBS" =~ ^[0-9]+$ && "$GSC_JOBS" -ge 1 ]] || GSC_JOBS=2
[[ "$GSC_JOBS" -gt 16 ]] && GSC_JOBS=16
GSC_SELF="$REPO_ROOT/tests/test-guard-shared-checkout.sh"
run_mutant() {
  GSC_MUTANT=1 GSC_TEST_HOOK="${MUT_HOOKS[$1]}" bash "$GSC_SELF" > "$MUT_DIR/m$1.log" 2>&1
}
# shellcheck source=lib/mutant-dispatch.sh
. "$REPO_ROOT/tests/lib/mutant-dispatch.sh"
mutants_run "$NMUT" "$GSC_JOBS"

i=0
while [[ "$i" -lt "$NMUT" ]]; do
  rc=${MUT_RCS[$i]}
  first=$(grep -m1 '✗' "$MUT_DIR/m$i.log" 2>/dev/null | sed 's/\x1b\[[0-9;]*m//g; s/^ *✗ *//')
  TESTS_RUN=$((TESTS_RUN + 1))
  if [[ "${MUT_EXPECT[$i]}" == green ]]; then
    if [[ "$rc" -eq 0 ]]; then pass "control: ${MUT_NAMES[$i]} leaves the suite green"
    else fail "control: ${MUT_NAMES[$i]} leaves the suite green" "rc=$rc, first failure: $first"; fi
  elif [[ "$rc" -ne 0 ]]; then
    pass "without ${MUT_NAMES[$i]}: red — ${first:-rc=$rc}"
  else
    fail "without ${MUT_NAMES[$i]}: the suite stayed GREEN" "this guard is claimed and not checked"
  fi
  i=$((i + 1))
done
fi

# ─── Summary ─────────────────────────────────────────────────────────
printf "\n%d run, %d passed, %d failed\n" "$TESTS_RUN" "$TESTS_PASSED" "$TESTS_FAILED"
[[ "$TESTS_FAILED" -eq 0 ]] || exit 1
exit 0
