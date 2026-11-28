#!/usr/bin/env python3
"""Assert that exactly one root document carries open work.

`TODO.md`, `VISION.md`, `IMPLEMENTATION_PLAN.md` and `PROGRESS.md` describe
overlapping state, and until 2026-08-29 nothing said which one wins. The
measured answer was already unambiguous — only `TODO.md` held unchecked items
(4 open / 217 done; the other three had zero checkboxes between them) — but it
was a habit rather than a rule, and habits drift silently:

  * `VISION.md`'s milestone table stopped at Phase 13 while `TODO.md` tracked a
    fully-checked Phase 14, so the two disagreed about what shipped.
  * `BRAINSTORM.md` carried two `CONDITIONAL WATCH` items that were verbatim
    duplicates of entries in `TODO.md`, which is how one copy gets resolved and
    the other silently does not.

Each file now opens with a one-line role header. A header is prose, and prose
is what already failed here, so this makes the arrangement checkable:

  1. only `TODO.md` may carry an unchecked ``- [ ]``
  2. every roadmap document must state its role
  3. `TODO.md` must keep the sentence naming it the single source of open work

`docs/NOW.md` (2026-11-28) is held to rules 1 and 2. It names the work in
flight, as pointers, and an open item there would be a second list of open work
beside `TODO.md`.

`BRAINSTORM.md` is deliberately out of scope: it is an inbox, and an inbox with
raw ideas in it is working as intended. Its own header already says an idea is
cleared once it lands in `TODO.md` — the rule this check enforces one level up.

Checkboxes inside fenced code blocks are ignored: a fenced ``- [ ]`` is an
example of the syntax, not a claim about this repository.

stdlib only, no imports from `orchestrator/` — CI's `syntax-check` job installs
no dependencies, and a gate that cannot run in the job that runs it is not a
gate. Exit 0 when the arrangement holds, 1 otherwise.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

#: The one file whose unchecked boxes mean "not done yet".
AUTHORITY = "TODO.md"

#: Documents that describe project state. Value = the marker each must
#: carry, proving it declares its own role rather than leaving it to be guessed.
ROADMAP_DOCS = {
    "TODO.md": "single source of open work",
    "VISION.md": "**Role:",
    "IMPLEMENTATION_PLAN.md": "**Role:",
    "PROGRESS.md": "**Role:",
    # What is in flight, injected by the session hooks. Pointers only: an open
    # item here would be a second list of open work beside TODO.md.
    "docs/NOW.md": "**Role:",
}

OPEN_BOX = re.compile(r"^\s*[-*]\s+\[ \]")
FENCE = re.compile(r"^\s*(```|~~~)")

#: A role header belongs at the top; scanning the whole file would let a
#: matching phrase buried in a history entry pass for a declaration.
HEADER_LINES = 15


#: Live loop goals belong in the gitignored ``.claude/``; finished ones belong
#: in ``docs/goals/`` or ``docs/archive/`` with their outcome recorded. A goal
#: file tracked at the repository root is neither, and its open items are
#: invisible to the TODO.md authority rule above — which is exactly how
#: ``goal-cc-codex-adaptation.md`` sat at the root carrying ten unchecked boxes,
#: eight of them already delivered, while this gate reported a clean tree.
#:
#: Checkbox STATE is deliberately NOT checked here. ``loop-runner.sh`` reads
#: ``- [ ]`` out of a goal file as its work queue, so an unchecked box in a live
#: goal is the file working correctly. The invariant is LOCATION.
GOAL_GLOB = "goal-*.md"


def _stray_goal_files() -> list[str]:
    """Goal files TRACKED at the repository root, where neither rule reaches.

    Tracked, not merely present. ``tests/test-loop.sh`` writes a throwaway
    ``goal-runtime.md`` as a fixture, and a developer mid-loop may have one
    sitting in the working tree — neither leaks anything, because neither is in
    the repository. Globbing the directory failed on exactly that fixture the
    first time this check ran.

    ``git ls-files`` is a subprocess, not a dependency, so this stays runnable
    in the syntax-check job. Without git the check yields nothing rather than
    guessing: a false pass is recoverable, a false failure on someone's scratch
    file teaches people to ignore the gate.
    """

    try:
        out = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "ls-files", "-z", "--", GOAL_GLOB],
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return sorted(name for name in out.split("\0") if name)


def _open_boxes(text: str) -> list[tuple[int, str]]:
    """Unchecked items outside fenced code blocks, as (line number, line)."""
    found: list[tuple[int, str]] = []
    fence: str | None = None
    for number, line in enumerate(text.splitlines(), start=1):
        marker = FENCE.match(line)
        if marker:
            token = marker.group(1)
            if fence is None:
                fence = token
            elif token == fence:
                fence = None
            continue
        if fence is None and OPEN_BOX.match(line):
            found.append((number, line.strip()))
    return found


def main() -> int:
    problems: list[str] = []

    for name, marker in ROADMAP_DOCS.items():
        path = REPO_ROOT / name
        if not path.exists():
            problems.append(f"{name}: missing — a roadmap document was deleted or renamed")
            continue
        text = path.read_text(encoding="utf-8")

        head = "\n".join(text.splitlines()[:HEADER_LINES])
        if marker not in head:
            problems.append(
                f"{name}: no role header in its first {HEADER_LINES} lines "
                f"(expected to contain {marker!r})"
            )

        if name == AUTHORITY:
            continue
        for number, line in _open_boxes(text):
            problems.append(
                f"{name}:{number}: open item outside {AUTHORITY} — {line[:70]}\n"
                f"    Move it to {AUTHORITY}, or close it here as a dated outcome."
            )

    for name in _stray_goal_files():
        problems.append(
            f"{name}: tracked goal file at the repository root.\n"
            f"    A live loop goal belongs in .claude/ (gitignored); a finished\n"
            f"    one belongs in docs/goals/ or docs/archive/ with its outcome\n"
            f"    recorded. Root goal files leak open work past {AUTHORITY}."
        )

    if problems:
        print(f"Roadmap authority check FAILED ({len(problems)} problem(s)):\n", file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        print(
            f"\n{AUTHORITY} is the single source of open work. An unchecked '- [ ]'"
            f"\nanywhere else means two files disagree about what is left to do.",
            file=sys.stderr,
        )
        return 1

    open_count = len(_open_boxes((REPO_ROOT / AUTHORITY).read_text(encoding="utf-8")))
    others = ", ".join(n for n in ROADMAP_DOCS if n != AUTHORITY)
    print(
        f"Roadmap authority OK: {AUTHORITY} carries {open_count} open item(s); "
        f"{others} carry none and each states its role."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
