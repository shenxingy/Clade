#!/usr/bin/env python3
"""Inject concise, read-only repository context into native Codex sessions."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def _git(cwd: Path, *args: str) -> str:
    # -c core.fsmonitor=false: `git status` would otherwise run the program the
    # opened repository's .git/config names there (configs/hooks/lib/clade-git.sh).
    result = subprocess.run(
        ["git", "-c", "core.fsmonitor=false", *args],
        cwd=cwd, capture_output=True, text=True, timeout=5, check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else ""


# The same pointer file, budget and order as configs/hooks/session-context.sh:
# docs/NOW.md first, then NOW.md at the repository root.
NOW_FILES = ("docs/NOW.md", "NOW.md")
NOW_BUDGET_BYTES = 2000


def _current_work(root: Path) -> str:
    for rel in NOW_FILES:
        path = root / rel
        if path.is_file():
            data = path.read_bytes()
            text = data[:NOW_BUDGET_BYTES].decode("utf-8", errors="replace")
            if len(data) > NOW_BUDGET_BYTES:
                text += f"\n… [truncated: {NOW_BUDGET_BYTES} of {len(data)} bytes shown]"
            return (
                f"Current work ({rel}): what is in flight now. Everything else is "
                "reference, roadmap or history. Update its line when a workstream "
                f"starts, lands or stops.\n{text.rstrip()}"
            )
    return ""


def _stale_checkout(cwd: Path) -> str:
    """Name a checkout that is behind its upstream, as of the last fetch.

    Read-only: this hook never fetches or pulls. A checkout far behind hands the
    session old instructions and docs as if they were current.
    """
    upstream = _git(cwd, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if not upstream:
        return ""
    behind = _git(cwd, "rev-list", "--count", "HEAD..@{u}")
    if not behind.isdigit() or int(behind) == 0:
        return ""
    head_date = _git(cwd, "log", "-1", "--format=%cs", "HEAD")
    return (
        f"STALE CHECKOUT: HEAD ({head_date}) is {behind} commit(s) behind {upstream} "
        "as of the last fetch. AGENTS.md, docs and code read here are that old: tell "
        "the user before relying on them."
    )


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except (json.JSONDecodeError, OSError):
        return 0
    cwd = Path(event.get("cwd") or ".").resolve()
    if _git(cwd, "rev-parse", "--is-inside-work-tree") != "true":
        return 0

    parts: list[str] = [
        "Clade native Codex context:",
        (
            "Adaptive delegation: decide before broad reads. Keep architecture, ambiguous, "
            "security-sensitive, migration, broad-refactor, or unverifiable work in the lead. "
            "Use clade_cheap_explorer for bounded read-only discovery and clade_cheap_worker "
            "for one low-risk change with explicit file ownership plus a deterministic verifier, "
            "when those profiles are installed. Never overlap writers, never recurse, allow one "
            "cheap retry, and have the lead review all evidence. Cross-vendor calls are explicit-only."
        ),
        (
            "Delivery completion: for any task that changes files or external state, inspect the "
            "real final state before responding. Never report DONE with task-owned uncommitted "
            "changes; use or continue $clade:delivery to checkpoint or preserve them. If the request or "
            "trusted repository policy requires publication, deployment, or live verification, "
            "do not silently downgrade to local-only work. Missing authority, credentials, "
            "destination, or external state is BLOCKED or NEEDS_CONTEXT, not a DONE caveat."
        ),
    ]
    stale = _stale_checkout(cwd)
    if stale:
        parts.append(stale)
    current = _current_work(Path(_git(cwd, "rev-parse", "--show-toplevel") or cwd))
    if current:
        parts.append(current)
    branch = _git(cwd, "branch", "--show-current")
    if branch:
        parts.append(f"Branch: {branch}")
    recent = _git(cwd, "log", "-5", "--oneline")
    if recent:
        parts.append(f"Recent commits:\n{recent}")
    status = _git(cwd, "status", "--short")
    if status:
        parts.append(f"Uncommitted changes:\n" + "\n".join(status.splitlines()[:20]))
    if (cwd / ".clade").is_dir():
        handoffs = sorted((cwd / ".clade").glob("handoff-*.md"), reverse=True)
        if handoffs:
            parts.append(f"Latest handoff: {handoffs[0].relative_to(cwd)}")
    guidance = []
    if (cwd / "AGENTS.md").is_file():
        guidance.append("AGENTS.md")
    if (cwd / "CLAUDE.md").is_file():
        guidance.append("CLAUDE.md (legacy fallback)")
    if guidance:
        parts.append("Repository guidance available: " + ", ".join(guidance))

    output = {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": "\n\n".join(parts),
        }
    }
    json.dump(output, sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
