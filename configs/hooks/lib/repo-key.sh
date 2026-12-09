#!/usr/bin/env bash
# repo-key.sh — which repository a directory belongs to, for the correction logs.
#
# history.jsonl and cross-project-rules.jsonl filed every record under the raw
# directory it came from, so one repository was many "projects": its main
# checkout, a subdirectory, each linked worktree, a scratch clone of it. Every
# reader that compared `project` for equality then split one repository's
# history into pieces — `repeat` in revert-detector.sh could not see a revert
# made from another worktree, and auto-audit.sh's "2+ distinct projects" test
# counted three worktrees of one repository as three projects. The detectors now
# also write `repo` (and revert-detector.sh `worktree`); readers key on those.
#
# The records already on disk carry only `project`, and the file is the user's:
# it is never rewritten. A reader maps an old record's `project` through
# cp_repo_map at read time instead (migration on read). A directory that no
# longer exists — a deleted worktree — cannot be resolved and keeps its raw path,
# which is exactly what the reader saw before.
#
# Sourced by revert-detector.sh, correction-detector.sh and auto-audit.sh.

# Every git call goes through clade_git: never the repository's core.fsmonitor helper (lib/clade-git.sh).
# shellcheck source=SCRIPTDIR/clade-git.sh
source "$(dirname "${BASH_SOURCE[0]}")/clade-git.sh" 2>/dev/null
declare -F clade_git >/dev/null || clade_git() { command git -c core.fsmonitor=false "$@"; }

# cp_repo_info <dir> — print "<repo>\t<worktree>" for a directory.
#   repo     — the MAIN worktree's toplevel, physical (pwd -P): the git common
#              dir with its trailing /.git stripped. For a common dir not named
#              .git (a submodule's .git/modules/<name>, GIT_DIR elsewhere) it is
#              the worktree's own toplevel; for a bare repository, the common dir.
#   worktree — this checkout's toplevel, spelled the way <dir> spells it, so a
#              file path recorded under <dir> (the edit shadow stores what the
#              tool was given) shares its prefix. Physical when <dir> cannot be
#              joined to git's prefix (a symlink inside the checkout).
# Not a repository, not an existing absolute directory, or no git: both are
# <dir> itself, which is what `project` always was.
cp_repo_info() {
  local dir="$1" out common prefix top abs repo wt
  [[ "$dir" == "/" ]] || dir="${dir%/}"
  if [[ "$dir" == /* && -d "$dir" ]] && command -v git >/dev/null 2>&1; then
    # GIT_* is unset because a hook can inherit GIT_DIR (run from inside a git
    # hook), and git would then answer for that repository instead of <dir>.
    # One git call on the common path. It fails as a whole in a bare
    # repository (no work tree) after printing part of its answer, so that
    # output is discarded and the second call answers alone.
    out=$(cd "$dir" 2>/dev/null \
          && unset GIT_DIR GIT_WORK_TREE GIT_COMMON_DIR GIT_INDEX_FILE \
          && clade_git rev-parse --git-common-dir --show-toplevel --show-prefix 2>/dev/null) \
      || out=$(cd "$dir" 2>/dev/null \
          && unset GIT_DIR GIT_WORK_TREE GIT_COMMON_DIR GIT_INDEX_FILE \
          && clade_git rev-parse --git-common-dir 2>/dev/null) \
      || out=""
    common=$(sed -n 1p <<< "$out")
    top=$(sed -n 2p <<< "$out")
    prefix=$(sed -n 3p <<< "$out")
    if [[ -n "$common" ]]; then
      abs=$(cd "$dir" 2>/dev/null && cd "$common" 2>/dev/null && pwd -P)
      if [[ -n "$abs" ]]; then
        if [[ "$(basename "$abs")" == ".git" ]]; then
          repo=$(dirname "$abs")
        elif [[ -n "$top" ]]; then
          repo=$(cd "$top" 2>/dev/null && pwd -P)
        else
          repo="$abs"
        fi
        if [[ -z "$top" ]]; then
          wt="$repo"
        elif [[ -z "$prefix" ]]; then
          wt="$dir"
        elif [[ "$dir/" == */"$prefix" ]]; then
          wt="$dir/"
          wt="${wt%/"$prefix"}"
          wt="${wt:-/}"
        else
          wt="$top"
        fi
      fi
    fi
  fi
  printf '%s\t%s\n' "${repo:-$dir}" "${wt:-$dir}"
}

# cp_repo_key <dir> — just the repo half of cp_repo_info.
cp_repo_key() {
  local info tab=$'\t'
  info=$(cp_repo_info "$1")
  printf '%s\n' "${info%%"$tab"*}"
}

# cp_repo_map [limit] — read project paths on stdin (one per line, deduplicated
# by the caller), print a JSON object {"<path>": {"repo": …, "worktree": …}}.
# At most <limit> paths are resolved (default 40), each one git call (two in
# a bare repository): readers
# pass only the paths of records written before `repo` existed, so the cost
# falls to zero as old records leave the window. A path past the limit is
# simply absent, and the reader falls back to the raw path for it.
cp_repo_map() {
  local limit="${1:-40}" n=0 p lines="" tab=$'\t'
  command -v jq >/dev/null 2>&1 || { printf '{}'; return 0; }
  while IFS= read -r p; do
    [[ -n "$p" ]] || continue
    [[ "$n" -lt "$limit" ]] || break
    n=$((n + 1))
    lines="${lines}${p}${tab}$(cp_repo_info "$p")
"
  done
  printf '%s' "$lines" | jq -Rn '
    [ inputs | split("\t") | select(length == 3)
      | {key: .[0], value: {repo: .[1], worktree: .[2]}} ] | from_entries' 2>/dev/null \
    || printf '{}'
}

# The jq side, shared so the readers cannot drift. Prepend to a filter that is
# given `--argjson map "$(… | cp_repo_map)"`.
#   cp_key($m)    — {repo, worktree} of a record: its own fields when written
#                   with them, else its `project` mapped through $m, else the
#                   raw `project` for both (what the reader used before).
#   cp_rel($wt)   — a path made relative to a worktree root, so the same file
#                   in two checkouts of one repository compares equal; a path
#                   outside the root is left as it is.
# shellcheck disable=SC2034
CP_REPO_JQ_DEFS='
def cp_key($m):
  (.project // "") as $p
  | if (.repo // "") != "" then {repo: .repo, worktree: (.worktree // $p)}
    else ($m[$p] // {repo: $p, worktree: $p}) end;
def cp_rel($wt):
  if ($wt != "" and $wt != "/" and startswith($wt + "/")) then .[($wt | length) + 1:] else . end;
'
