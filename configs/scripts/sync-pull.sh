#!/usr/bin/env bash
# sync-pull.sh — Pull latest from sync backend (run at session-start)
#
# - Commits what this host holds, then integrates the git remote (GitHub or
#   NFS-backed git), through sync-push.sh --pull
# - Adopts local project memories into the store and links store entries back
#   (sync-link-projects.sh: see its header)

set -euo pipefail

CLAUDE_DIR="$HOME/.claude"
SYNC_CONFIG="$CLAUDE_DIR/.sync-config"

[[ -f "$SYNC_CONFIG" ]] || exit 0
# shellcheck source=/dev/null
source "$SYNC_CONFIG"

[[ "${SYNC_BACKEND:-none}" == "none" ]] && exit 0
[[ -d "${SYNC_DIR:-}" ]] || exit 0

# ─── Pull ────────────────────────────────────────────────────────────────────

cd "$SYNC_DIR"

# Pull from remote if available (GitHub mode, or NFS with GitHub backup remote)
HAS_REMOTE=$(git remote 2>/dev/null | grep -c origin || true)
if [[ "$SYNC_BACKEND" == "github" ]] || [[ "$HAS_REMOTE" -gt 0 ]]; then
  # Never a bare `git pull --rebase --autostash` here. Over uncommitted files the
  # stash pop could conflict while git exited 0; over an unpushed commit the
  # rebase could stop half-way and be reported as "offline?". Both left unmerged
  # paths, and every later sync on that host refused (tests/test-sync-pull.sh).
  bash "$(dirname "$0")/sync-push.sh" --pull || {
    echo "sync-pull: the store was not brought up to date; using the local copy" >&2
  }
fi

# ─── Adopt and link project memories ─────────────────────────────────────────

"$(dirname "$0")/sync-link-projects.sh" 2>/dev/null || true

exit 0
