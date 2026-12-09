#!/usr/bin/env bash
# guard-shared-checkout.sh — pre-tool-guardian.sh's shared-checkout rule.
# Sourced by that hook, which calls gsc_check LAST, after every other rule:
# a warning here exits the hook, so it must not run before a refusal could.
# exists-for: 18 recorded lessons across 8 repositories on the author's
# machines (2026-07 → 2026-10): a branch switched under a 12-minute test run
# changed the code under test mid-run; a `git checkout -b` in a checkout every
# session shared moved all of their branches; a parallel session's cleanup
# deleted another's results; a production service split when the checkout it
# ran from was moved. Each was written down as a prose lesson afterwards. · retire-when:
# Claude Code, Codex and Kimi each refuse a branch switch in a checkout another
# live session uses, or an ablation shows no such command reaches execution.
#
# The rule. When the command's directory (the hook's cwd, moved by any `cd` or
# `pushd` before it and by `git -C`) is inside a PRIMARY checkout — `.git` is a
# directory, so not a linked worktree or a submodule — and another live agent
# process (claude, codex or kimi; not this hook's own process nor any of its
# ancestors) has its /proc/<pid>/cwd inside that same checkout:
#   refuse  git checkout <branch> | -b | -B | --orphan | --detach | -
#           git switch, git stash (push, save, pop, apply, bare),
#           git reset --hard, git rebase (other than --abort, --quit and
#           the read-only --show-current-patch, --edit-todo and --help)
#   warn    git pull, npm ci (and its aliases)
# A path restore (`git checkout -- f`, `git checkout <rev> f`, `git checkout f`
# where f is neither a revision nor a remote's branch) is not a switch and is
# never refused, nor is a checkout of the branch HEAD is already on.
#
# Who counts as "inside": a process whose cwd is the checkout or a directory
# under it, unless a `.git` sits between the two — a worktree kept inside the
# repository (`.claude/worktrees/x`) is that session's own checkout.
#
# Not seen, on purpose or by limit: subagents of one Claude Code process share
# its PID (a Workflow's parallel agents are invisible here); processes of other
# users (their cwd is unreadable); a command inside `bash -c '…'`, `ssh` or a
# script file; git aliases (`git co`); a `cd` to a `$VAR` other than $HOME.
#
# Escape hatch: CLADE_ALLOW_SHARED_CHECKOUT=1 (or true/yes/on) in the
# environment Claude Code starts with. Read from the hook's environment only:
# an assignment written into the command does not count, so an agent cannot
# answer a refusal by prefixing the same command.
#
# Fails open when this file is missing, unlike the rm and push libs: those are
# blast doors, while this rule needs another live session to fire, and a
# refusal of every branch switch on a broken install would cost more than the
# rule saves. No /proc (macOS, BSD) → no-op: capability, not `uname`.
#
# Reads the hook's COMMAND, HOOK_CWD, GD_CMD and GD_WAIT_WARN; answers through
# its gd_deny and gd_warn, both of which exit. Test seams:
#   CLADE_GSC_PROC_ROOT  the /proc to read (a fake process tree in the tests)
#   CLADE_GSC_SELF_PID   the PID whose ancestry is "this session" (default $$)

# ─── Statement splitter ───────────────────────────────────────────────
# One output line per simple command, its words joined by \037. Quotes are
# removed (so `"a; git stash"` is one word, never a statement), comments are
# dropped, heredoc bodies are skipped (data, not commands), and `2>&1`, `&>f`
# stay one word. `$(`, `(`, `)`, backticks, `;`, `&`, `|` end a statement.
# A single-quoted literal, so the program carries no single quote ("\047").
# Every git call goes through clade_git: never the repository's core.fsmonitor helper (lib/clade-git.sh).
# shellcheck source=SCRIPTDIR/lib/clade-git.sh
source "$(dirname "${BASH_SOURCE[0]}")/clade-git.sh" 2>/dev/null
declare -F clade_git >/dev/null || clade_git() { command git -c core.fsmonitor=false "$@"; }

GSC_AWK='
function fw() { if (inw) { gsub(/\n/, " ", w); out = out (nw ? "\037" : "") w; nw++; w = ""; inw = 0 } }
function fs() { fw(); if (nw) print out; out = ""; nw = 0 }
{ t = (NR == 1) ? $0 : t "\n" $0 }
END {
  n = length(t); i = 1; q = ""; hn = 0
  while (i <= n) {
    c = substr(t, i, 1)
    if (q == "\047") { if (c == "\047") q = ""; else w = w c; i++; continue }
    if (q == "\"") {
      if (c == "\\" && i < n) {
        nc = substr(t, i + 1, 1)
        if (nc == "\\" || nc == "\"" || nc == "$" || nc == "`") { w = w nc; i += 2; continue }
      }
      if (c == "\"") q = ""; else w = w c
      i++; continue
    }
    if (c == "\\") { if (substr(t, i + 1, 1) != "\n") { inw = 1; w = w substr(t, i + 1, 1) } i += 2; continue }
    if (c == "\047" || c == "\"") { inw = 1; q = c; i++; continue }
    if (c == " " || c == "\t") { fw(); i++; continue }
    if (c == "#" && !inw) { while (i <= n && substr(t, i, 1) != "\n") i++; continue }
    if (c == "\n") {
      fs(); i++
      for (h = 1; h <= hn; h++) {
        while (i <= n) {
          e = index(substr(t, i), "\n")
          line = (e > 0) ? substr(t, i, e - 1) : substr(t, i)
          i = (e > 0) ? i + e : n + 1
          if (hs[h]) sub(/^\t+/, "", line)
          if (line == hd[h]) break
        }
      }
      hn = 0; continue
    }
    if (c == "<" && substr(t, i, 3) == "<<<") { fw(); i += 3; continue }
    if (c == "<" && substr(t, i + 1, 1) == "<") {
      fw(); j = i + 2; strip = 0
      if (substr(t, j, 1) == "-") { strip = 1; j++ }
      while (substr(t, j, 1) == " " || substr(t, j, 1) == "\t") j++
      qc = substr(t, j, 1); if (qc == "\047" || qc == "\"") j++; else qc = ""
      word = ""
      while (j <= n && substr(t, j, 1) ~ /[A-Za-z0-9_.-]/) { word = word substr(t, j, 1); j++ }
      if (qc != "" && substr(t, j, 1) == qc) j++
      if (word != "") { hn++; hd[hn] = word; hs[hn] = strip }
      i = j; continue
    }
    if (c == "&" && (substr(t, i + 1, 1) == ">" || (inw && w ~ /[<>]$/))) { inw = 1; w = w c; i++; continue }
    if (c == "$" && substr(t, i + 1, 1) == "(") { fs(); i += 2; continue }
    if (c == ";" || c == "&" || c == "|" || c == "(" || c == ")" || c == "`") { fs(); i++; continue }
    inw = 1; w = w c; i++
  }
  fs()
}'

# ─── Words → what the statement does ─────────────────────────────────
GSC_REDIR_RE='^([0-9]*[<>]|&>)'
GSC_REDIR_OP_RE='^([0-9]*([<>]+|>&|<&|>\|)|&>>?)$'

# gsc_resolve <base> <target> — sets GSC_R to the directory a `cd` or `-C`
# lands in, or to "" when it cannot be known without running the shell.
gsc_resolve() {
  local t=$2
  case "$t" in
    "~") t=$HOME ;;
    "~/"*) t="$HOME/${t#"~/"}" ;;
    '$HOME'|'${HOME}') t=$HOME ;;
    '$HOME/'*) t="$HOME/${t#'$HOME/'}" ;;
    '${HOME}/'*) t="$HOME/${t#'${HOME}/'}" ;;
  esac
  case "$t" in ''|*'$'*|*'`'*|*'*'*|*'?'*|'~'*) GSC_R=""; return 0 ;; esac
  if [[ "$t" != /* ]]; then
    [[ -n "$1" ]] || { GSC_R=""; return 0; }
    t="$1/$t"
  fi
  GSC_R=$t
}

gsc_agent_name() {
  case "$1" in claude|codex|kimi|kimi-cli|kimi-code) return 0 ;; esac
  return 1
}

# gsc_classify <word>... — reads one simple command. Sets GSC_KIND to
#   cd    a directory change (GSC_DIR: where to, "" when unknown)
#   deny  a command this rule refuses in a shared primary checkout
#   ref   `git checkout X` with one operand: a switch only when X is a revision
#   warn  a command it warns about
#   ""    anything else
# plus GSC_LABEL (what to call it), GSC_REF and GSC_DIR (where it acts).
gsc_classify() {
  local -a a=()
  local w skip=0 i=0 n sub dd sw pathish ops
  GSC_KIND=""; GSC_LABEL=""; GSC_REF=""; GSC_DIR=$GSC_CUR
  for w in "$@"; do
    if (( skip )); then skip=0; continue; fi
    if [[ "$w" =~ $GSC_REDIR_RE ]]; then
      [[ "$w" =~ $GSC_REDIR_OP_RE ]] && skip=1
      continue
    fi
    a[${#a[@]}]=$w
  done
  n=${#a[@]}
  while (( i < n )); do
    w=${a[i]}
    if [[ "$w" =~ ^[A-Za-z_][A-Za-z0-9_]*= ]]; then i=$((i + 1)); continue; fi
    case "$w" in
      command|builtin|time|nohup|exec|'!'|'{'|'}'|if|then|else|elif|do|while|until) i=$((i + 1)); continue ;;
      env) i=$((i + 1))
           while (( i < n )) && [[ "${a[i]}" == -* || "${a[i]}" == *=* ]]; do i=$((i + 1)); done
           continue ;;
    esac
    break
  done
  (( i < n )) || return 0
  w=${a[i]##*/}; i=$((i + 1))
  case "$w" in
    cd|pushd)
      while (( i < n )) && [[ "${a[i]}" == -[PLe@] || "${a[i]}" == -- ]]; do i=$((i + 1)); done
      GSC_KIND=cd
      if (( i < n )); then
        [[ "${a[i]}" == "-" ]] && { GSC_DIR=""; return 0; }
        gsc_resolve "$GSC_CUR" "${a[i]}"; GSC_DIR=$GSC_R
      else
        GSC_DIR=$HOME
      fi
      return 0 ;;
    git)
      while (( i < n )); do
        case "${a[i]}" in
          -C) gsc_resolve "$GSC_DIR" "${a[i + 1]:-}"; GSC_DIR=$GSC_R; i=$((i + 2)) ;;
          --work-tree) gsc_resolve "$GSC_DIR" "${a[i + 1]:-}"; GSC_DIR=$GSC_R; i=$((i + 2)) ;;
          --work-tree=*) gsc_resolve "$GSC_DIR" "${a[i]#--work-tree=}"; GSC_DIR=$GSC_R; i=$((i + 1)) ;;
          -c|--git-dir|--namespace|--exec-path|--config-env) i=$((i + 2)) ;;
          -*) i=$((i + 1)) ;;
          *) break ;;
        esac
      done
      (( i < n )) || return 0
      sub=${a[i]}; i=$((i + 1))
      GSC_LABEL="git $sub"
      case "$sub" in
        checkout)
          dd=0; sw=0; pathish=0; ops=()
          while (( i < n )); do
            w=${a[i]}; i=$((i + 1))
            if (( dd )); then pathish=1; continue; fi
            case "$w" in
              --) dd=1 ;;
              -) sw=1 ;;
              -b|-B|--orphan) sw=1; i=$((i + 1)) ;;
              --orphan=*|--detach) sw=1 ;;
              --patch|--ours|--theirs|--pathspec-from-file|--pathspec-from-file=*|--conflict=*) pathish=1 ;;
              --*) : ;;
              -*) [[ "$w" == *[bB]* ]] && sw=1
                  [[ "$w" == *p* ]] && pathish=1 ;;
              *) ops[${#ops[@]}]=$w ;;
            esac
          done
          if (( sw )); then GSC_KIND=deny; return 0; fi
          (( pathish )) && return 0
          if (( ${#ops[@]} == 1 )); then GSC_KIND=ref; GSC_REF=${ops[0]}; fi
          return 0 ;;
        switch)
          while (( i < n )); do
            case "${a[i]}" in -h|--help) return 0 ;; esac
            i=$((i + 1)); GSC_KIND=deny
          done
          return 0 ;;
        stash)
          while (( i < n )); do
            case "${a[i]}" in
              -m|--message) i=$((i + 2)) ;;
              -*) i=$((i + 1)) ;;
              *) break ;;
            esac
          done
          if (( i >= n )); then GSC_LABEL="git stash"; GSC_KIND=deny; return 0; fi
          case "${a[i]}" in push|save|pop|apply) GSC_LABEL="git stash ${a[i]}"; GSC_KIND=deny ;; esac
          return 0 ;;
        reset)
          while (( i < n )); do
            [[ "${a[i]}" == --hard ]] && { GSC_LABEL="git reset --hard"; GSC_KIND=deny; return 0; }
            i=$((i + 1))
          done
          return 0 ;;
        rebase)
          while (( i < n )); do
            case "${a[i]}" in --abort|--quit|--show-current-patch|--edit-todo|-h|--help) return 0 ;; esac
            i=$((i + 1))
          done
          GSC_KIND=deny; return 0 ;;
        pull) GSC_KIND=warn; return 0 ;;
      esac
      return 0 ;;
    npm)
      while (( i < n )); do
        case "${a[i]}" in
          --prefix) gsc_resolve "$GSC_DIR" "${a[i + 1]:-}"; GSC_DIR=$GSC_R; i=$((i + 2)) ;;
          --prefix=*) gsc_resolve "$GSC_DIR" "${a[i]#--prefix=}"; GSC_DIR=$GSC_R; i=$((i + 1)) ;;
          -*) i=$((i + 1)) ;;
          *) break ;;
        esac
      done
      (( i < n )) || return 0
      case "${a[i]}" in ci|clean-install|ic|install-clean|isntall-clean) GSC_LABEL="npm ${a[i]}"; GSC_KIND=warn ;; esac
      return 0 ;;
  esac
  return 0
}

# ─── Who else is in the checkout ──────────────────────────────────────
# gsc_ancestors — GSC_ANC: " pid pid … " for this hook and every ancestor,
# from the ppid field of /proc/<pid>/stat (read after the LAST ") ", since a
# comm may itself hold spaces and parentheses).
gsc_ancestors() {
  local pid=$GSC_SELF stat rest n=0
  GSC_ANC=" "
  while [[ "$pid" =~ ^[0-9]+$ ]] && (( pid > 1 && n < 128 )); do
    GSC_ANC="$GSC_ANC$pid "
    stat=""
    { read -r stat < "$GSC_ROOT/$pid/stat"; } 2>/dev/null || break
    rest=${stat##*) }
    rest=${rest#* }
    pid=${rest%% *}
    n=$((n + 1))
  done
}

# gsc_scan <toplevel> — GSC_N other live agent processes in that checkout, and
# GSC_WHO naming them. One grep reads every comm: on a host with ~1,200
# processes that took 29 ms, against 87 ms for a builtin read of each. Only a
# candidate's cmdline is read, and only an agent's cwd costs a readlink.
gsc_scan() {
  local top=$1 hit d pid comm a0 a1 name cwd p nested
  GSC_N=0; GSC_WHO=""
  while IFS= read -r hit; do
    d=${hit%%/comm:*}; comm=${hit#*/comm:}; pid=${d##*/}
    [[ "$pid" =~ ^[0-9]+$ ]] || continue
    [[ "$GSC_ANC" == *" $pid "* ]] && continue
    name=""
    if gsc_agent_name "$comm"; then
      name=$comm
    else
      # An npm-installed CLI runs as `node …/bin/claude`: comm is the
      # interpreter, the agent's name is the script it was started as.
      a0=""; a1=""
      { IFS= read -r -d '' a0; IFS= read -r -d '' a1; } 2>/dev/null < "$d/cmdline"
      if gsc_agent_name "${a1##*/}"; then name=${a1##*/}
      elif gsc_agent_name "${a0##*/}"; then name=${a0##*/}
      fi
    fi
    [[ -n "$name" ]] || continue
    cwd=$(readlink "$d/cwd" 2>/dev/null) || continue
    [[ "$cwd" == "$top" || "$cwd" == "$top/"* ]] || continue
    p=$cwd; nested=0
    while [[ "$p" == "$top/"* ]]; do
      if [[ -e "$p/.git" ]]; then nested=1; break; fi
      p=${p%/*}
    done
    (( nested )) && continue
    GSC_N=$((GSC_N + 1))
    (( GSC_N <= 5 )) && GSC_WHO="$GSC_WHO${GSC_WHO:+, }PID $pid ($name, in $cwd)"
  done < <(grep -HxE 'claude|codex|kimi|kimi-cli|kimi-code|node|nodejs|bun|deno|python[0-9.]*' "$GSC_ROOT"/[0-9]*/comm 2>/dev/null)
  (( GSC_N > 5 )) && GSC_WHO="$GSC_WHO, and $((GSC_N - 5)) more"
  return 0
}

# gsc_shared <dir> — true when <dir> is inside a primary checkout that another
# live agent process works in; sets GSC_TOP. One scan per checkout per call.
gsc_shared() {
  local top
  [[ -n "$1" && -d "$1" ]] || return 1
  top=$(clade_git -C "$1" rev-parse --show-toplevel 2>/dev/null) || return 1
  [[ -n "$top" && -d "$top/.git" ]] || return 1
  GSC_TOP=$top
  if [[ "$GSC_SCANNED" != "$top" ]]; then
    [[ -n "$GSC_ANC" ]] || gsc_ancestors
    gsc_scan "$top"
    GSC_SCANNED=$top
  fi
  (( GSC_N > 0 ))
}

# ─── Entry point ──────────────────────────────────────────────────────
gsc_check() {
  local parsed line warn="" wtop="" wwho=""
  local -a W
  case "${CLADE_ALLOW_SHARED_CHECKOUT:-}" in 1|[Tt][Rr][Uu][Ee]|[Yy][Ee][Ss]|[Oo][Nn]) return 0 ;; esac
  # Cheapest first: string matches, before any fork.
  case "$COMMAND" in *git*|*npm*) ;; *) return 0 ;; esac
  case "$COMMAND" in *checkout*|*switch*|*stash*|*reset*|*rebase*|*pull*|*ci*|*ic*|*clean*) ;; *) return 0 ;; esac
  GSC_ROOT=${CLADE_GSC_PROC_ROOT:-/proc}
  GSC_SELF=${CLADE_GSC_SELF_PID:-$$}
  [[ -r "$GSC_ROOT/$GSC_SELF/stat" ]] || return 0
  GSC_CUR=${HOOK_CWD:-$PWD}; GSC_ANC=""; GSC_SCANNED=""
  parsed=$(printf '%s' "$COMMAND" | LC_ALL=C awk 'BEGIN { RS = "\001" } '"$GSC_AWK" 2>/dev/null) || return 0
  while IFS= read -r line; do
    [[ -n "$line" ]] || continue
    W=()
    IFS=$'\037' read -r -a W <<< "$line"
    gsc_classify "${W[@]}"
    case "$GSC_KIND" in
      cd) GSC_CUR=$GSC_DIR ;;
      ref|deny)
        gsc_shared "$GSC_DIR" || continue
        if [[ "$GSC_KIND" == ref ]]; then
          # A revision is a switch. So is a name only a remote has: git's
          # default --guess creates the branch from it and switches.
          if ! clade_git -C "$GSC_DIR" rev-parse -q --verify "$GSC_REF^{commit}" >/dev/null 2>&1; then
            [[ -n "$(clade_git -C "$GSC_DIR" for-each-ref --count=1 --format=x "refs/remotes/*/$GSC_REF" 2>/dev/null)" ]] || continue
          fi
          # The branch it is already on: a no-op, nothing moves.
          [[ "$GSC_REF" == "$(clade_git -C "$GSC_DIR" symbolic-ref -q --short HEAD 2>/dev/null)" ]] && continue
          GSC_LABEL="git checkout $GSC_REF"
        fi
        gd_deny "Shared checkout: other live agent sessions are working in this primary checkout, so this command would move the branch or files under them. \`$GSC_LABEL\` in $GSC_TOP, where $GSC_N other session(s) work: $GSC_WHO. Do it in your own worktree instead: git -C $GSC_TOP fetch origin && git -C $GSC_TOP worktree add <new-path> -b <branch> origin/main, then cd <new-path> (the /worktree skill does the same). Do not work around this refusal; if the owner confirms those sessions are idle, they can start Claude Code with CLADE_ALLOW_SHARED_CHECKOUT=1. Command: $GD_CMD" ;;
      warn)
        [[ -z "$warn" ]] || continue
        gsc_shared "$GSC_DIR" || continue
        warn=$GSC_LABEL; wtop=$GSC_TOP; wwho=$GSC_WHO ;;
    esac
  done <<< "$parsed"
  [[ -n "$warn" ]] || return 0
  gd_warn "Shared checkout: other live agent sessions are working in this primary checkout, so this command changes files under them. \`$warn\` runs in $wtop, where other sessions work: $wwho. (git pull moves their branch; npm ci deletes node_modules first.) It runs; next time, do this in your own worktree: git -C $wtop worktree add <new-path> -b <branch> origin/main.${GD_WAIT_WARN:+ $GD_WAIT_WARN}"
}
