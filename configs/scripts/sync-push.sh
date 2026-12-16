#!/usr/bin/env bash
# sync-push.sh — Push local changes to sync backend
#
# Called by:
#   - memory-sync.sh hook (after memory file write, async)
#   - sync-pull.sh at session start, as `sync-push.sh --pull`
#   - Manually after bulk changes
#
# --pull integrates the remote even when there is nothing to commit, and treats
# an unreachable remote as normal. It is a mode of this script, not a second
# implementation: sync-pull.sh used to run its own `git pull --rebase
# --autostash` with none of the guards below, and wedged the store twice.
#
# Uses a lockfile to prevent concurrent pushes from racing.

set -euo pipefail

PULL_MODE=false
[[ "${1:-}" == "--pull" ]] && PULL_MODE=true

CLAUDE_DIR="$HOME/.claude"
SYNC_CONFIG="$CLAUDE_DIR/.sync-config"
SYNC_PUSH_BACKOFF="${CLADE_SYNC_PUSH_BACKOFF_FILE:-$CLAUDE_DIR/.sync-push-backoff}"

# One line: <last-failure-or-probe epoch> <consecutive-failures> <reason-token>.
# This file is per-host and outside every directory sync-setup.sh links into the store.
sync_push_record_failure() {
  local reason="$1" previous=0 ts="" count="" old_reason="" extra=""
  if [[ -f "$SYNC_PUSH_BACKOFF" ]]; then
    IFS=' ' read -r ts count old_reason extra < "$SYNC_PUSH_BACKOFF" || true
    # 10#: a leading zero is decimal. Octal read 010 as 8, and 09 failed
    # mid-refusal, so the run skipped its `exit 1` and committed the markers.
    case "$count" in
      ''|*[!0-9]*) ;;
      *) previous=$((10#$count)) ;;
    esac
  fi
  printf '%s %s %s\n' "${CLADE_SYNC_PUSH_BACKOFF_NOW:-$(date +%s)}" \
    "$((previous + 1))" "$reason" > "$SYNC_PUSH_BACKOFF.tmp.$$"
  mv -f "$SYNC_PUSH_BACKOFF.tmp.$$" "$SYNC_PUSH_BACKOFF"
}

sync_push_clear_backoff() {
  rm -f "$SYNC_PUSH_BACKOFF"
}

# `git pull --rebase --autostash` EXITS 0 when the rebase succeeds and the stash
# does not re-apply. It leaves unmerged paths and an `autostash` entry behind, so
# every later run refuses: one host stopped syncing for 33 days that way (found
# 2026-11-07), another for 14 (2026-12-15). The tree is committed before the
# pull, so what can still be stashed is a file the privacy filter withheld or one
# written by another session in between. Re-apply it here, hunk by hunk, with
# this host's uncommitted lines winning a conflict (the rule `-X ours` follows
# below). The result stays uncommitted: a withheld file must not become a commit.
#
# $1 is refs/stash from before the pull. Only an entry this pull created is
# touched, and it is dropped last, so a failure here loses nothing. The body is a
# subshell so that its trap removes the copies, which may be private, on every exit.
sync_push_settle_autostash() (
  local before="$1" stash="" tmp="" path="" mine="" theirs="" settled=""
  [[ -n "$(git ls-files -u 2>/dev/null)" ]] || return 0
  stash=$(git rev-parse -q --verify refs/stash 2>/dev/null) || return 1
  [[ "$stash" != "$before" ]] || return 1
  [[ "$(git stash list -1 --format=%gs 2>/dev/null)" == autostash ]] || return 1
  tmp=$(mktemp -d "${TMPDIR:-/tmp}/sync-settle.XXXXXX") || return 1
  trap 'rm -rf "$tmp"' EXIT
  git diff --name-only --diff-filter=U -z > "$tmp/paths" || return 1
  while IFS= read -r -d '' path; do
    mine=$(git ls-tree "$stash" -- "$path" | cut -d' ' -f1)
    theirs=$(git ls-tree HEAD -- "$path" | cut -d' ' -f1)
    if [[ -z "$mine" ]]; then
      : # Deleted here, changed there: git left their version in the tree. Keep it.
    elif [[ "$mine" == 100* && "$theirs" == 100* ]] \
        && git show "$stash:$path" > "$tmp/mine" \
        && { git show "$stash^1:$path" > "$tmp/base" 2>/dev/null || : > "$tmp/base"; } \
        && git show "HEAD:$path" > "$tmp/theirs" \
        && git merge-file -q --ours "$tmp/mine" "$tmp/base" "$tmp/theirs" 2>/dev/null; then
      cat "$tmp/mine" > "$path" || return 1
    else
      # Binary, a symlink, or deleted there: no hunks to combine. Never write
      # through the path, which may be a symlink out of the store.
      git --literal-pathspecs checkout -q "$stash" -- "$path" || return 1
    fi
    settled="$settled $path"
  done < "$tmp/paths"
  # Only now, so a run killed above still reads as unmerged, not as clean files
  # that happen to hold markers.
  git reset -q || return 1
  [[ "$(git rev-parse -q --verify refs/stash 2>/dev/null)" == "$stash" ]] || return 1
  git stash drop -q 2>/dev/null || return 1
  echo "[$(date)] sync autostash on $(hostname) did not re-apply; this host's uncommitted lines kept in:$settled" \
    >> "$CLAUDE_DIR/.sync-conflicts.log"
)

[[ -f "$SYNC_CONFIG" ]] || exit 0
# shellcheck source=/dev/null
source "$SYNC_CONFIG"

[[ "${SYNC_BACKEND:-none}" == "none" ]] && exit 0
[[ -d "${SYNC_DIR:-}" ]] || exit 0

# ─── Lock: prevent concurrent pushes ─────────────────────────────────────────

# Lock location: a per-user scratch root, never a fixed /tmp path. On a shared
# host the first account to create /tmp/claude-sync-push.lock owns it; for every
# other account `exec 9>` then fails and, under `set -e`, KILLS this script —
# the memory-sync hook's push is silently dead. $CLAUDE_DIR is $HOME-private and
# is the fallback when no runtime root resolves.
_SP_RUNTIME_LIB="$(cd "$(dirname "$0")" 2>/dev/null && pwd)/../hooks/lib/runtime-dir.sh"
# errexit is off for the source: bash 3.2 (macOS /bin/bash) exits under set -e
# when a source fails, even inside || or if, so `. lib || true` cannot keep a
# missing, unreadable or broken library from killing this script there.
set +e
# shellcheck source=/dev/null
. "$_SP_RUNTIME_LIB" 2>/dev/null
set -e
if [[ -n "${CLADE_SYNC_PUSH_LOCK:-}" ]]; then
  LOCK_FILE="$CLADE_SYNC_PUSH_LOCK"
elif declare -f clade_runtime_dir >/dev/null 2>&1 && _SP_RT=$(clade_runtime_dir 2>/dev/null); then
  LOCK_FILE="$_SP_RT/sync-push.lock"
else
  LOCK_FILE="$CLAUDE_DIR/.sync-push.lock"
fi

# flock is absent on stock macOS and Git Bash. Sessions that start together all
# pull, so git's index lock is no backstop: the loser read it as a conflict, paused
# later pushes, and its `rebase --abort` could end a peer's rebase.
if command -v flock >/dev/null 2>&1; then
  # `|| exit 0`: an unopenable lock must degrade to "skip this push", never to
  # a `set -e` abort that leaves no log line anywhere.
  exec 9>"$LOCK_FILE" || exit 0
  flock -n 9 || exit 0  # another push is already running, skip
else
  # An O_EXCL create (noclobber) decides who holds it. The holder is gone when
  # its pid is, or after 10 minutes, for a pid that was reused or never written.
  _held="$LOCK_FILE.held"
  if ! ( set -C; printf '%s\n' "$$" > "$_held" ) 2>/dev/null; then
    _holder=$(cat "$_held" 2>/dev/null || true)
    if [[ -z "$(find "$_held" -mmin +10 2>/dev/null)" ]]; then
      case "$_holder" in ''|*[!0-9]*) exit 0 ;; esac
      ! kill -0 "$_holder" 2>/dev/null || exit 0
    fi
    # Of several runs that saw the same dead holder, one wins the rename. One that
    # renamed a newer lock instead puts it back.
    mv "$_held" "$_held.$$" 2>/dev/null || exit 0
    if [[ "$(cat "$_held.$$" 2>/dev/null || true)" != "$_holder" ]]; then
      ln "$_held.$$" "$_held" 2>/dev/null || true
      rm -f "$_held.$$"
      exit 0
    fi
    rm -f "$_held.$$"
    ( set -C; printf '%s\n' "$$" > "$_held" ) 2>/dev/null || exit 0
  fi
  trap 'rm -f "$_held"' EXIT
fi

# ─── Stage + commit ──────────────────────────────────────────────────────────

cd "$SYNC_DIR"

if [[ -n "$(git ls-files -u 2>/dev/null)" ]]; then
  echo "sync-push: unmerged paths present, refusing to commit; resolve them by hand." >&2
  sync_push_record_failure unmerged-paths
  exit 1
fi

# Heal before the marker scan so ignored recovery files stay out of that scan,
# and before any merge so project paths from two hosts union before a pull can
# conflict. A read or append failure leaves the old scan and merge behavior to
# decide the push; it must not abort this async job under set -e.
# Not `if source …`: bash 3.2 exits there too (see the runtime-dir source above).
_SYNC_STORE_HEAL="$(cd "$(dirname "$0")" 2>/dev/null && pwd)/sync-store-heal.sh"
set +e
# shellcheck source=/dev/null
source "$_SYNC_STORE_HEAL" 2>/dev/null
_sp_heal_rc=$?
set -e
if [[ "$_sp_heal_rc" -eq 0 ]]; then
  sync_store_heal_gitignore "$SYNC_DIR/.gitignore" || true
  printf '%s\n' 'projects-memory/*/.project-paths merge=union' \
    | sync_store_append_missing_lines "$SYNC_DIR/.gitattributes" || true
fi
unset _SYNC_STORE_HEAL _sp_heal_rc

# NEVER stage a file carrying conflict markers. This is not hygiene — it is the
# bug that ate the correction log. `git pull --rebase --autostash` leaves marker
# text in the working tree when the AUTOSTASH POP conflicts (not the rebase), and
# `git rebase --abort` does not clean that up. The next run's `git add -A` then
# committed the markers, and the run after that conflicted on a file that already
# contained markers, so they nested and multiplied. Measured on this account
# 2026-09-17: 11 marker lines, two levels deep, sitting in a file injected into
# every session's context.
#
# -z, here and in the privacy filter: git quotes a name with a non-ASCII byte, and
# the quoted form names no file, so neither check ever saw it. A lone `=======` is
# a Markdown heading underline; a conflict always has one of the other two.
_marker_files=""
while IFS= read -r -d '' _f; do
  [ -f "$_f" ] || continue
  if grep -qE '^(<<<<<<< |>>>>>>> )' "$_f" 2>/dev/null; then
    _marker_files="$_marker_files $_f"
  fi
done < <(git ls-files -mo --exclude-standard -z 2>/dev/null)
if [ -n "$_marker_files" ]; then
  echo "[$(date)] sync-push REFUSED: conflict markers in$_marker_files" \
    >> "$CLAUDE_DIR/.sync-conflicts.log"
  echo "sync-push: conflict markers present, refusing to commit:$_marker_files" >&2
  echo "sync-push: resolve them by hand, then the next sync will proceed." >&2
  sync_push_record_failure conflict-markers
  exit 1
fi

# Ignoring an already tracked file does not untrack it. Never rewrite the
# store's index or history automatically; leave an actionable notice instead.
# Keep this after refusal handling so daily notices cannot break a REFUSED streak.
if git ls-files --error-unmatch -- corrections/history.jsonl >/dev/null 2>&1; then
  _sync_today="${CLADE_SYNC_PUSH_TODAY:-$(date +%Y-%m-%d)}"
  _sync_tracked_notice="[$_sync_today] sync-push privacy: corrections/history.jsonl is already tracked; untrack it with: git -C \"$SYNC_DIR\" rm --cached corrections/history.jsonl"
  if ! grep -qxF "$_sync_tracked_notice" "$CLAUDE_DIR/.sync-conflicts.log" 2>/dev/null; then
    printf '%s\n' "$_sync_tracked_notice" >> "$CLAUDE_DIR/.sync-conflicts.log"
  fi
  unset _sync_today _sync_tracked_notice
fi

git add -A 2>/dev/null || {
  echo "sync-push: could not stage the store; check its index lock and permissions." >&2
  sync_push_record_failure stage-failed
  exit 1
}

# ─── Privacy: what is private never leaves this machine ──────────────────────
# The store is a git repository with its own remote, and `git add -A` stages
# whatever any hook or session wrote into it. On one machine that pushed 87
# previews of a personal conversation to GitHub before anything noticed. This is
# the exit check, so it holds whichever writer slipped:
#   ~/.claude/private-projects  absolute project paths, one per line
#                               (session-context.sh registers conversation-mode
#                               projects here automatically)
#   ~/.claude/private-keywords  literal strings that must never be pushed
# Both live outside the sync dir, so they never sync themselves. An added line
# that contains any of them is removed from an append-only log (*.jsonl), and
# any other file carrying one is withheld from the commit — left in the working
# tree, untouched, and named in the log.
PRIVATE_PROJECTS_FILE="${CLADE_PRIVATE_PROJECTS:-$CLAUDE_DIR/private-projects}"
PRIVATE_KEYWORDS_FILE="${CLADE_PRIVATE_KEYWORDS:-$CLAUDE_DIR/private-keywords}"
_priv_pats=$(mktemp "${TMPDIR:-/tmp}/sync-private.XXXXXX")
cat "$PRIVATE_PROJECTS_FILE" "$PRIVATE_KEYWORDS_FILE" 2>/dev/null \
  | grep -v -E '^[[:space:]]*(#|$)' > "$_priv_pats" || true
if [ -s "$_priv_pats" ]; then
  _withheld=""
  while IFS= read -r -d '' _f; do
    git --literal-pathspecs diff --cached -U0 -- "$_f" 2>/dev/null | grep '^+' | grep -v '^+++' \
      | grep -aF -f "$_priv_pats" >/dev/null || continue
    case "$_f" in
      *.jsonl)
        grep -v -F -f "$_priv_pats" "$_f" > "$_f.sync-private" || true
        mv "$_f.sync-private" "$_f"
        git --literal-pathspecs add -- "$_f"
        echo "[$(date)] sync-push privacy: removed private lines from $_f" \
          >> "$CLAUDE_DIR/.sync-conflicts.log"
        ;;
      *)
        git --literal-pathspecs reset -q -- "$_f"
        _withheld="$_withheld $_f"
        ;;
    esac
  done < <(git diff --cached --name-only -z 2>/dev/null)
  if [ -n "$_withheld" ]; then
    echo "[$(date)] sync-push privacy: withheld private content in$_withheld" \
      >> "$CLAUDE_DIR/.sync-conflicts.log"
    echo "sync-push: withheld (private content, not committed):$_withheld" >&2
  fi
fi
rm -f "$_priv_pats"

# An empty index stays offline unless a local commit is ahead of its upstream or
# a failed push needs a manual retry. The ahead check is local, never a network call.
# --pull always goes on: integrating the remote is what it is for.
if git diff --cached --quiet 2>/dev/null; then
  _ahead=$(git rev-list --count '@{u}..HEAD' 2>/dev/null || echo 0)
  if [[ "$_ahead" -eq 0 && ! -f "$SYNC_PUSH_BACKOFF" ]]; then
    [[ "$PULL_MODE" == true ]] || exit 0
  fi
else
  git commit -m "sync: $(hostname) $(date +%H:%M)" --quiet 2>/dev/null || {
    echo "sync-push: could not commit the staged store changes." >&2
    sync_push_record_failure commit-failed
    exit 1
  }
fi

# ─── Push to GitHub remote (both github and nfs-with-remote modes) ───────────

HAS_REMOTE=$(git remote 2>/dev/null | grep -c origin || true)
if [[ "$SYNC_BACKEND" == "github" ]] || [[ "$HAS_REMOTE" -gt 0 ]]; then
  # A session that starts offline is not a failed push: what was committed above
  # is ahead of the remote, and the next run that reaches it pushes.
  if [[ "$PULL_MODE" == true ]] && ! git fetch --quiet 2>/dev/null; then
    echo "sync-pull: could not reach the remote (offline?), using the local copy" >&2
    exit 0
  fi

  # Pull --rebase first to integrate any remote changes
  _stash_before=$(git rev-parse -q --verify refs/stash 2>/dev/null || true)
  git pull --rebase --autostash --quiet >/dev/null 2>&1 || {
    # Conflict. `-X ours` used to run here unconditionally, and on an APPEND-ONLY
    # log that is the wrong semantics: "ours wins" discards whatever the other
    # machine appended. Traced on this account 2026-09-17 — 191 rule
    # disappearances from corrections/rules.md, every one inside a `sync:` or
    # `Merge` commit and NOT ONE inside an audit/promote commit, which is what a
    # deliberate retirement would look like. 178 rules survived only in history.
    #
    # `.gitattributes` now marks those files `merge=union`, so git concatenates
    # both sides and they never reach this path. What does reach it is a genuine
    # conflict in a non-append file, and there `ours` is still the safest default
    # for an unattended sync — but it is RECORDED per file, never silent.
    git rebase --abort 2>/dev/null || true
    REMOTE_BRANCH=$(git rev-parse --abbrev-ref --symbolic-full-name @{u} 2>/dev/null || echo "origin/master")
    _conflicted=$(git diff --name-only "$REMOTE_BRANCH"...HEAD 2>/dev/null | tr '\n' ' ')
    git merge --no-edit -X ours "$REMOTE_BRANCH" 2>/dev/null || {
      # `-X ours` settles conflicting hunks only; a modify/delete stops the merge
      # with MERGE_HEAD and a conflicted index. Left in progress, every later run
      # refused on unmerged paths until someone aborted it by hand. Abort it, and
      # record an abort that fails under its own reason: the store stays wedged.
      _merge_reason=unresolved-conflict
      if git rev-parse -q --verify MERGE_HEAD >/dev/null 2>&1; then
        git merge --abort 2>/dev/null || {
          echo "sync-push: could not abort the failed merge; run git merge --abort in $SYNC_DIR." >&2
          _merge_reason=merge-abort-failed
        }
      fi
      echo "sync-push: unresolved conflict after pull; resolve it by hand." >&2
      sync_push_record_failure "$_merge_reason"
      exit 1
    }
    echo "[$(date)] sync conflict on $(hostname) — merged -X ours; their side dropped for:$_conflicted" \
      >> "$CLAUDE_DIR/.sync-conflicts.log"
  }

  sync_push_settle_autostash "$_stash_before" || {
    echo "sync-push: local changes did not re-apply after the pull; they are in git stash (git stash show -p)." >&2
    sync_push_record_failure unmerged-paths
    exit 1
  }

  # Nothing of ours to send. Without an upstream the count is unknown: push.
  if [[ "$PULL_MODE" == true \
        && "$(git rev-list --count '@{u}..HEAD' 2>/dev/null || echo unknown)" == 0 ]]; then
    sync_push_clear_backoff
    exit 0
  fi

  # Retry push up to 3 times
  _push_ok=false
  for attempt in 1 2 3; do
    if git push --quiet 2>/dev/null; then
      _push_ok=true
      break
    fi
    if [[ $attempt -lt 3 ]]; then sleep 2; fi
  done
  if [[ "$_push_ok" == false ]]; then
    echo "sync-push: push failed after 3 attempts (will retry next session)" >&2
    sync_push_record_failure push-failed
    exit 1
  fi
fi

sync_push_clear_backoff
exit 0
