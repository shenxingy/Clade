#!/usr/bin/env bash
# sync-push.sh — Push local changes to sync backend
#
# Called by:
#   - memory-sync.sh hook (after memory file write, async)
#   - Manually after bulk changes
#
# Uses a lockfile to prevent concurrent pushes from racing.

set -euo pipefail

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

# flock is absent on Git Bash / minimal envs; guard so `set -e` doesn't abort the
# push there. Concurrent pushes are rare and git's own index lock is the backstop.
if command -v flock >/dev/null 2>&1; then
  # `|| exit 0`: an unopenable lock must degrade to "skip this push", never to
  # a `set -e` abort that leaves no log line anywhere.
  exec 9>"$LOCK_FILE" || exit 0
  flock -n 9 || exit 0  # another push is already running, skip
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
_marker_files=""
while IFS= read -r _f; do
  [ -f "$_f" ] || continue
  if grep -qE '^(<<<<<<< |=======$|>>>>>>> )' "$_f" 2>/dev/null; then
    _marker_files="$_marker_files $_f"
  fi
done < <(git ls-files -mo --exclude-standard 2>/dev/null)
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
  while IFS= read -r _f; do
    git diff --cached -U0 -- "$_f" 2>/dev/null | grep '^+' | grep -v '^+++' \
      | grep -aF -f "$_priv_pats" >/dev/null || continue
    case "$_f" in
      *.jsonl)
        grep -v -F -f "$_priv_pats" "$_f" > "$_f.sync-private" || true
        mv "$_f.sync-private" "$_f"
        git add -- "$_f"
        echo "[$(date)] sync-push privacy: removed private lines from $_f" \
          >> "$CLAUDE_DIR/.sync-conflicts.log"
        ;;
      *)
        git reset -q -- "$_f"
        _withheld="$_withheld $_f"
        ;;
    esac
  done < <(git diff --cached --name-only 2>/dev/null)
  if [ -n "$_withheld" ]; then
    echo "[$(date)] sync-push privacy: withheld private content in$_withheld" \
      >> "$CLAUDE_DIR/.sync-conflicts.log"
    echo "sync-push: withheld (private content, not committed):$_withheld" >&2
  fi
fi
rm -f "$_priv_pats"

# An empty index stays offline unless a local commit is ahead of its upstream or
# a failed push needs a manual retry. The ahead check is local, never a network call.
if git diff --cached --quiet 2>/dev/null; then
  _ahead=$(git rev-list --count '@{u}..HEAD' 2>/dev/null || echo 0)
  if [[ "$_ahead" -eq 0 && ! -f "$SYNC_PUSH_BACKOFF" ]]; then
    exit 0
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
  # Pull --rebase first to integrate any remote changes
  git pull --rebase --autostash --quiet 2>/dev/null || {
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
