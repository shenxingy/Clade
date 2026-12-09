#!/usr/bin/env bash
# commit-archeology.sh (hook) — Inject recurring commit-pattern lessons at SessionStart.
# exists-for: no incident recorded (added 2026-05-06 in c8dd7b6); need: surface recurring fix-commit patterns (wiring, deploy and compat gaps) at session start · retire-when: an ablation shows the injected lessons do not reduce the fix-commit patterns they report
#
# Reads cached patterns from ~/.claude/commit-lessons/<slug>.jsonl
# (refreshes in the background if stale; auto-creates on first run).
# Prints markdown to stdout — Claude Code injects it as additionalContext.
#
# Safe to run anywhere: silent no-op outside git repos or on small repos.

# Every git call goes through clade_git: never the repository's core.fsmonitor helper (lib/clade-git.sh).
# shellcheck source=SCRIPTDIR/lib/clade-git.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib/clade-git.sh" 2>/dev/null
declare -F clade_git >/dev/null || clade_git() { command git -c core.fsmonitor=false "$@"; }

cd "${CLAUDE_PROJECT_DIR:-$(pwd)}" 2>/dev/null || exit 0
clade_git rev-parse --is-inside-work-tree &>/dev/null || exit 0

ARCH="${HOME}/.claude/scripts/commit-archeology.sh"
[[ -x "$ARCH" ]] || exit 0

"$ARCH" --inject 2>/dev/null
