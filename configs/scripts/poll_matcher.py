"""Polling shapes used by the December 2026 baseline. No I/O or session state.

The target is ephemeral. Do not log it: the fallback can contain command text.
"""
from __future__ import annotations

import re

POLL = re.compile(
    r"^(sleep\b|until\b|while\b.*sleep|watch\b)|\bsleep \d|gh (pr|run) (checks|view|status|watch)"
    r"|tail -[nf]? ?\d*.*\.(log|output|out)\b|\bcat .*\.output\b"
)
SLEEP_PREFIX = re.compile(r"\bsleep\s+\d+\s*(&&|;)\s*")


def strip_cd(command: str) -> str:
    return re.sub(r"^(cd [^&;]+(&&|;)\s*)+", "", command.strip())


def match_poll(command: str) -> tuple[str, str] | None:
    """Return the baseline category and target, or None for an ordinary call."""
    if not POLL.search(command):
        return None
    c = strip_cd(command)
    target = None
    if re.match(r"(until|while)\b", c):
        kind = "until/while loop"
    elif re.search(r"\bgh\s+(pr\s+checks|run\s+(watch|view|list)|pr\s+(view|status))\b", c):
        kind = "gh status"
        target = re.search(r"\bgh\s+(?:pr|run)\s+\w+\s+(\d+)", c)
    elif re.search(r"\.output\b", c):
        kind = "background .output"
        target = re.search(r"(\S+\.output)\b", c)
    elif re.search(r"\btail\b.*\.(log|out)\b", c):
        kind = "tail log"
        target = re.search(r"(\S+\.(?:log|out))\b", c)
    elif re.search(r"\bsleep\s+\d", c) or re.match(r"sleep\b", c):
        kind = "sleep + other"
    elif re.match(r"watch\b", c):
        kind = "watch"
    else:
        kind = "other"
    return kind, target[1] if target else re.sub(r"\s+", " ", SLEEP_PREFIX.sub("", c))[:240]


if __name__ == "__main__":
    from metrics_fixtures import check_sessions
    raise SystemExit(check_sessions())
