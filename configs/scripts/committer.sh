#!/usr/bin/env bash
# committer — Safe commit script for multi-agent parallel development
#
# Usage: committer "feat: message" file1 file2 ... [--no-push] [--push-default] [--push-ungated]
#
# Why: When running 3-4 parallel Claude Code sessions on the same repo,
# `git add .` stages ALL files and causes agents to interfere with each other.
# This script forces explicit file specification, preventing cross-agent contamination.
#
# Convention: conventional commit format required (feat/fix/refactor/test/chore/docs/perf)
# In progress: while a merge, cherry-pick, revert, rebase or am is stopped, the index
#   holds its result, so committer keeps it and adds the named files to it;
#   git refuses the commit while a path is still unmerged.
# Push: on by default, and ONLY to the remote branch with the same name as the
#   local branch (see "Push" at the bottom for the cases). A branch that
#   tracks a differently named branch — `git worktree add -b X <path>
#   origin/main` gives X the upstream origin/main — is committed and NOT
#   pushed. Nor is the remote's DEFAULT branch (main on origin, usually) unless
#   --push-default is passed or `git config clade.pushDefault true` is set: it
#   is committed, and one line says how to push it. Autonomous workers
#   (CLADE_WORKER_TASK_ID set — serial and parallel batch workers, loop and
#   orchestrator workers) never push; their runner merges or pushes, or leaves
#   the commit for the caller. Pass --no-push to skip pushing anywhere else.
#   A branch with an OPEN pull request is pushed only when HEAD has a green
#   ci-local record (gate_record.py push-check): that push starts the PR's
#   hosted CI, and the local run is the gate. --push-ungated or
#   CLADE_PUSH_UNGATED=1 pushes it anyway.
# Output: a closed stdout or stderr (`committer ... | head -1`) changes nothing
#   it does — SIGPIPE is ignored and every write tolerates a dead reader.
# Exit: 0 committed (pushed, or the push skipped or held with a message saying why);
#   3 committed, but the push itself failed; 1 a refusal before the commit, or
#   the FATAL attribution check on the new HEAD.

set -euo pipefail

# ─── A closed stdout must not split stage from commit ────────────────
# `committer ... | head -1` closes the pipe after one line. With SIGPIPE at its
# default the next write killed committer between `git add` and `git commit`,
# leaving the named files staged and nothing committed (2026-11-30). Ignore it
# for the whole run — children inherit the ignore — and route this script's own
# output through say/say_err, which drop a failed write instead of letting
# `set -e` turn it into an exit. Output a child prints straight to stdout is
# captured first and replayed through say, because git re-raises SIGPIPE on its
# own write error and python exits 120 when it cannot flush.
trap '' PIPE
say() { printf '%s\n' "$*" 2>/dev/null || true; }
say_err() { printf '%s\n' "$*" >&2 2>/dev/null || true; }

# Resolve shared checks.sh (staged-secret scan, shellcheck, commit-msg regex) —
# sibling copy first (repo checkouts / CI), then the deployed copy. Missing on
# a fresh machine → gates are skipped so committer still bootstraps.
SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CHECKS_SH=""
if [[ -f "$SELF_DIR/checks.sh" ]]; then
  CHECKS_SH="$SELF_DIR/checks.sh"
elif [[ -f "$HOME/.claude/scripts/checks.sh" ]]; then
  CHECKS_SH="$HOME/.claude/scripts/checks.sh"
fi

# VCS identity is an explicit human-owned trust anchor. It must never be
# inferred from the active Claude/Codex/provider account, whose login email may
# belong to a different person. Resolve the helper like checks.sh so source
# checkouts and installed copies enforce the same boundary.
GIT_IDENTITY_PY=""
if [[ -f "$SELF_DIR/git_identity.py" ]]; then
  GIT_IDENTITY_PY="$SELF_DIR/git_identity.py"
elif [[ -f "$HOME/.claude/scripts/git_identity.py" ]]; then
  GIT_IDENTITY_PY="$HOME/.claude/scripts/git_identity.py"
fi
# The gate-record store ci-local.py writes; the push asks it before it starts
# an open pull request's hosted CI. Missing → pushes as before (bootstrap).
GATE_RECORD_PY=""
if [[ -f "$SELF_DIR/gate_record.py" ]]; then
  GATE_RECORD_PY="$SELF_DIR/gate_record.py"
elif [[ -f "$HOME/.claude/scripts/gate_record.py" ]]; then
  GATE_RECORD_PY="$HOME/.claude/scripts/gate_record.py"
fi
PYTHON_BIN=""
if command -v python3 &>/dev/null; then
  PYTHON_BIN="python3"
elif command -v python &>/dev/null; then
  PYTHON_BIN="python"
fi

# Accept the opt-out before the subject as well as after it. Flags that
# grant push permission still require their documented position.
DO_PUSH=true
while [[ "${1:-}" == --no-push ]]; do
  DO_PUSH=false
  shift
done

MSG="${1:-}"
if [[ -z "$MSG" ]]; then
  echo "Usage: committer <message> <file> [file2...] [--no-push]" >&2
  echo "" >&2
  echo "  Message format: conventional commits" >&2
  echo "  Examples:" >&2
  echo "    committer \"feat(auth): add JWT refresh\" src/auth.ts" >&2
  echo "    committer \"fix: resolve null pointer\" lib/user.ts lib/session.ts" >&2
  echo "    committer \"chore: update deps\" package.json pnpm-lock.yaml" >&2
  echo "" >&2
  echo "  Prefixes: feat fix refactor test chore docs perf style ci build" >&2
  echo "  Flags:    --no-push       skip the push (also accepted before the message)" >&2
  echo "            --push-default  allow a push to the remote's default branch" >&2
  echo "            --push-ungated  push to a branch with an open PR although HEAD" >&2
  echo "                            has no green ci-local record (CLADE_PUSH_UNGATED=1)" >&2
  echo "  Push:     only to the remote branch named like the local one; a branch" >&2
  echo "            tracking another name (e.g. origin/main) is not pushed, nor" >&2
  echo "            is the remote's default branch (unless --push-default or" >&2
  echo "            git config clade.pushDefault true), nor a worker commit" >&2
  echo "            (CLADE_WORKER_TASK_ID set)" >&2
  exit 1
fi
shift

# Parse --no-push / --push-default / --push-ungated from the remaining args (anywhere after MSG)
PUSH_DEFAULT=false
PUSH_UNGATED=false
[[ "${CLADE_PUSH_UNGATED:-}" != 1 ]] || PUSH_UNGATED=true
FILTERED_ARGS=()
for arg in "$@"; do
  if [[ "$arg" == "--no-push" ]]; then
    DO_PUSH=false
  elif [[ "$arg" == "--push-default" ]]; then
    PUSH_DEFAULT=true
  elif [[ "$arg" == "--push-ungated" ]]; then
    PUSH_UNGATED=true
  else
    FILTERED_ARGS+=("$arg")
  fi
done
set -- "${FILTERED_ARGS[@]}"

if [[ $# -eq 0 ]]; then
  echo "Error: must specify files explicitly." >&2
  echo "  'git add .' is not allowed — it interferes with parallel agent sessions." >&2
  exit 1
fi

# Reject glob wildcards and directory shortcuts
for f in "$@"; do
  if [[ "$f" == "." || "$f" == ".." || "$f" == "*" ]]; then
    echo "Error: '$f' is not allowed. Specify exact file paths." >&2
    echo "  Parallel agents use git add . to interfere — this prevents that." >&2
    exit 1
  fi
done

# Validate conventional commit format (shared regex lives in checks.sh;
# inline fallback keeps committer standalone on machines without checks.sh)
if [[ -n "$CHECKS_SH" ]]; then
  bash "$CHECKS_SH" commit-msg "$MSG" || exit 1
elif ! grep -qE <<<"${MSG%%$'\n'*}" '^(feat|fix|refactor|test|chore|docs|perf|style|ci|build)(\(.+\))?: .+'; then
  echo "Error: Commit message must follow conventional commit format." >&2
  echo "  Pattern: <type>(<scope>): <description>" >&2
  echo "  Types:   feat fix refactor test chore docs perf style ci build" >&2
  echo "  Got:     $MSG" >&2
  exit 1
fi

# Fail before touching the index when the identity is absent, configured for a
# different human, or contaminated by GIT_AUTHOR_*/GIT_COMMITTER_* variables.
if [[ -z "$GIT_IDENTITY_PY" || -z "$PYTHON_BIN" ]]; then
  echo "Error: Clade Git identity guard is unavailable; refusing to commit." >&2
  exit 1
fi
if ! IDENTITY_OK="$("$PYTHON_BIN" "$GIT_IDENTITY_PY" check --repo .)"; then
  exit 1
fi
say "$IDENTITY_OK"
IDENTITY_TSV=$("$PYTHON_BIN" "$GIT_IDENTITY_PY" show --format tsv)
IFS=$'\t' read -r PINNED_GIT_NAME PINNED_GIT_EMAIL <<< "$IDENTITY_TSV"
export GIT_AUTHOR_NAME="$PINNED_GIT_NAME"
export GIT_AUTHOR_EMAIL="$PINNED_GIT_EMAIL"
export GIT_COMMITTER_NAME="$PINNED_GIT_NAME"
export GIT_COMMITTER_EMAIL="$PINNED_GIT_EMAIL"

# A merge, cherry-pick, revert, rebase or am in progress has staged its own result,
# and the index is the only place it lives. Resetting it committed the named
# files alone, and git still made a merge commit with both parents: on
# 2026-11-30 a merge of main committed this way kept the branch's side of every
# file, so the branch would have reverted the pull request it merged in. Keep
# that index, add the named files to it, and let git refuse the commit while a
# path is still unmerged.
IN_PROGRESS=""
for ref in MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD REBASE_HEAD; do
  if git rev-parse -q --verify "$ref" >/dev/null 2>&1; then
    IN_PROGRESS="$ref is set"
    break
  fi
done
# `git am` sets none of those refs; its stopped state is a file in rebase-apply/.
if [[ -z "$IN_PROGRESS" && -f "$(git rev-parse --git-path rebase-apply/applying 2>/dev/null)" ]]; then
  IN_PROGRESS="git am is stopped"
fi

# Reset staging area — clear any previously staged files from other agents
if [[ -z "$IN_PROGRESS" ]]; then
  git restore --staged :/ 2>/dev/null || true
fi

# Stage only the explicitly specified files
git add -- "$@"

# Pre-commit gate (fail-closed): staged-secret scan + shellcheck on staged .sh.
# Escape hatches: CLADE_ALLOW_SECRETS=1 / CLADE_SKIP_SHELLCHECK=1 (see checks.sh)
if [[ -n "$CHECKS_SH" ]] && ! bash "$CHECKS_SH" staged "$MSG"; then
  if [[ -z "$IN_PROGRESS" ]]; then
    git restore --staged :/ 2>/dev/null || true
  fi
  say_err "Aborted: pre-commit checks failed — nothing committed."
  exit 1
fi

# Show exactly what will be committed
if [[ -n "$IN_PROGRESS" ]]; then
  say "$IN_PROGRESS: committing the index the operation staged, with the named files added."
fi
say "Staged changes:"
say "$(git --no-pager diff --cached --stat)"
say ""

# Commit — autonomous workers (orchestrator, loop-runner, run-tasks.sh and
# run-tasks-parallel.sh export CLADE_WORKER_TASK_ID) get traceability trailers
# so learning loops can segment agent vs human commits; interactive sessions
# stay trailer-free.
# Agent-Signature records model provenance (Round-4 gap, Yegge pattern):
# worker_fallback_model can silently swap a worker onto a different model
# mid-run, so X-Clade-Task alone can't tell you which model wrote a given
# commit — CLADE_WORKER_MODEL (set by worker.py's _build_cmd_and_env) does.
# All trailers share one -m so git parses them as a single trailer block.
COMMIT_ARGS=(-m "$MSG")
if [[ -n "${CLADE_WORKER_TASK_ID:-}" ]]; then
  COMMIT_ARGS+=(-m "X-Clade-Task: ${CLADE_WORKER_TASK_ID}
Agent-Signature: ${CLADE_WORKER_MODEL:-unknown-model}")
fi
# Replayed before a failure exits too: git explains a refused commit ("nothing
# to commit", an unmerged path) on stdout.
COMMIT_RC=0
COMMIT_OUT="$(git --no-pager commit "${COMMIT_ARGS[@]}")" || COMMIT_RC=$?
say "$COMMIT_OUT"
[[ "$COMMIT_RC" -eq 0 ]] || exit "$COMMIT_RC"
if ! VERIFY_OUT="$("$PYTHON_BIN" "$GIT_IDENTITY_PY" verify-head --repo .)"; then
  say_err "FATAL: commit was created with unexpected attribution; stop delivery and inspect HEAD."
  exit 1
fi
say "$VERIFY_OUT"
say "Committed: $MSG"

# ─── Push ─────────────────────────────────────────────────────────────
# Publish only to the remote branch with the SAME name as the local branch.
# This used to be a bare `git push`, and its destination was whatever the
# branch tracked. `git worktree add -b fix/x <path> origin/main` — the usual
# way to start work — makes origin/main the upstream of fix/x, so:
#   push.default=simple (git's default) refused it, and committer then exited
#     non-zero after a successful commit, which a caller reads as "not
#     committed";
#   push.default=upstream pushed the feature commit straight onto main;
#   push.default=matching pushed every same-named branch, not only this one.
# An explicit `<remote> HEAD:refs/heads/<branch>` refspec takes push.default
# out of it. Never forced: a rejected push stays rejected.
#   autonomous worker      → skip with a message, exit 0 (see below)
#   detached HEAD          → skip with a message, exit 0
#   upstream, other name   → skip, print how to push it explicitly, exit 0
#   the remote's default   → skip, print how to push it, exit 0 — unless
#     branch                 --push-default or `git config clade.pushDefault
#                            true` (decided 2026-12-08, see below)
#   open PR, ungated HEAD  → hold, print how to gate and how to push anyway,
#                            exit 0 — unless --push-ungated (see below)
#   upstream, same name    → push to it
#   no upstream            → push -u to <remote>/<branch>, where <remote> is
#                            the branch's configured push remote, else origin;
#                            neither → skip with a message, exit 0
# A push that git itself rejects exits 3, distinct from the 1 of a pre-commit refusal.
#
# Autonomous workers (CLADE_WORKER_TASK_ID set) never push. Their runner owns
# delivery: run-tasks-parallel.sh merges each batch/task-* branch into the
# main checkout locally and deletes it, run-tasks.sh leaves its commits on the
# caller's current branch for the caller to review and push, and
# orchestrator/worker.py runs its tests and oracle gate BEFORE its own auto_push
# and undoes the commit on failure. A worker branch has no upstream, so the `-u`
# path below would otherwise publish every unreviewed task branch and leave it
# on the remote; a serial worker's would go straight to the current upstream.
#
# The remote's default branch is never pushed by surprise. The same-name rule
# alone let a session sitting on main publish straight to origin/main — past
# branch protection when the pusher's credentials may bypass it, onto a public
# repository before the change was built, and into a host that deploys every
# push to main. "Ask before git push to shared/protected branches" is the
# standing rule; this makes committer obey it instead of leaving it to memory.
# Default branch = refs/remotes/<remote>/HEAD (written by `git clone`, refreshed
# by `git remote set-head <remote> --auto`). Without that ref a branch named
# main or master counts as the default: no network call, and an unknown answer
# falls on the side of not pushing.
remote_default_branch() {
  local remote="$1" head
  head=$(git symbolic-ref --quiet "refs/remotes/$remote/HEAD" 2>/dev/null || true)
  if [[ "$head" == "refs/remotes/$remote/"* ]]; then
    printf '%s\n' "${head#"refs/remotes/$remote/"}"
  fi
}
push_default_allowed() {
  [[ "$PUSH_DEFAULT" == true ]] && return 0
  [[ "$(git config --bool --get clade.pushDefault 2>/dev/null || true)" == true ]]
}

# An open pull request's hosted CI runs on every push to its branch. On
# 2026-12-08 seven such runs failed because agents pushed (and opened PRs)
# before the local gate ran, and each red run is an email to the owner. So a
# branch with an open PR gets only a head whose ci-local record is green;
# gate_record.py push-check answers (exit 4 = hold) and prints why, how to
# gate, and the escape hatch. A branch with no PR, a remote not on GitHub, or a
# gh that cannot answer is pushed as before.
push_gate_allows() {  # REMOTE BRANCH
  local out rc=0
  [[ "$PUSH_UNGATED" != true ]] || return 0
  [[ -n "$GATE_RECORD_PY" ]] || return 0
  out="$("$PYTHON_BIN" "$GATE_RECORD_PY" push-check --repo . --remote "$1" --branch "$2" 2>&1)" || rc=$?
  [[ -z "$out" ]] || say_err "$out"
  [[ "$rc" -ne 4 ]]
}

push_same_name_branch() {
  local ref branch merge upstream_branch remote shown default_branch
  if [[ -n "${CLADE_WORKER_TASK_ID:-}" ]]; then
    say_err "Not pushed: autonomous worker commit (CLADE_WORKER_TASK_ID is set); the runner that launched it integrates or pushes it, or leaves it on this branch for its caller. The commit is kept."
    return 0
  fi
  # The full ref, not `--short`: when a tag or another ref shares the branch's
  # name, `--short` answers `heads/<name>`, and every lookup below would miss
  # the real branch's config and push to refs/heads/heads/<name>.
  if ! ref=$(git symbolic-ref --quiet HEAD 2>/dev/null); then
    say_err "Not pushed: detached HEAD, so there is no branch to push. The commit is kept."
    return 0
  fi
  if [[ "$ref" != refs/heads/* ]]; then
    say_err "Not pushed: HEAD points at '$ref', which is not a local branch. The commit is kept."
    return 0
  fi
  branch="${ref#refs/heads/}"

  # The remote `git push` itself would pick: branch.<b>.pushRemote overrides
  # remote.pushDefault, which overrides branch.<b>.remote. "." means "this
  # repository" (a branch tracking a LOCAL branch) and is never a push target.
  remote=$(git config --get "branch.$branch.pushRemote" 2>/dev/null || true)
  [[ -n "$remote" ]] || remote=$(git config --get remote.pushDefault 2>/dev/null || true)
  [[ -n "$remote" ]] || remote=$(git config --get "branch.$branch.remote" 2>/dev/null || true)
  [[ "$remote" != "." ]] || remote=""
  if [[ -z "$remote" ]] && git remote get-url origin >/dev/null 2>&1; then
    remote="origin"
  fi

  # Upstream = branch.<b>.merge. Any value names the branch it tracks; treat
  # one that is set without branch.<b>.remote as an upstream too — skipping a
  # push is the safe reading of a half-written tracking config.
  merge=$(git config --get "branch.$branch.merge" 2>/dev/null || true)
  upstream_branch="${merge#refs/heads/}"
  if [[ -n "$merge" && "$upstream_branch" != "$branch" ]]; then
    shown="$(git config --get "branch.$branch.remote" 2>/dev/null || true)"
    if [[ -z "$shown" || "$shown" == "." ]]; then
      shown="the local branch '$upstream_branch'"
    else
      shown="'$shown/$upstream_branch'"
    fi
    say_err "Not pushed: '$branch' tracks $shown, not a branch named '$branch'. The commit is kept."
    say_err "  To publish it under its own name: git push -u ${remote:-<remote>} HEAD:refs/heads/$branch"
    return 0
  fi

  if [[ -z "$remote" ]]; then
    say_err "Not pushed: '$branch' has no push remote configured and the repository has no 'origin' remote. The commit is kept."
    return 0
  fi
  default_branch=$(remote_default_branch "$remote")
  if { [[ -n "$default_branch" && "$branch" == "$default_branch" ]] ||
       [[ -z "$default_branch" && ( "$branch" == main || "$branch" == master ) ]]; } &&
     ! push_default_allowed; then
    say_err "Not pushed: '$branch' is the default branch of '$remote', which committer pushes only when asked. The commit is kept."
    say_err "  To push it: git push $remote HEAD:refs/heads/$branch (or rerun with --push-default; git config clade.pushDefault true allows it in this repository)"
    return 0
  fi
  push_gate_allows "$remote" "$branch" || return 0
  # Captured, both streams, and replayed on stderr: git reports the pushed ref
  # on stderr and the new upstream on stdout, and a write to a dead reader made
  # it exit non-zero AFTER the push had landed — before `-u` recorded the
  # upstream. Captured, git always has a live reader.
  local push_out push_rc=0
  if [[ -n "$merge" ]]; then
    push_out="$(git push "$remote" "HEAD:refs/heads/$branch" 2>&1)" || push_rc=$?
  else
    push_out="$(git push -u "$remote" "HEAD:refs/heads/$branch" 2>&1)" || push_rc=$?
  fi
  [[ -z "$push_out" ]] || say_err "$push_out"
  [[ "$push_rc" -eq 0 ]] || return 3
  return 0
}

if [[ "$DO_PUSH" == true ]]; then
  PUSH_RC=0
  push_same_name_branch || PUSH_RC=$?
  if [[ "$PUSH_RC" -ne 0 ]]; then
    say_err "Push FAILED (the commit above is kept locally; nothing was forced)."
    exit "$PUSH_RC"
  fi
fi
