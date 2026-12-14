#!/usr/bin/env python3
"""Inspect Clade's TODO.md. Only --archive YYYY-MM-DD writes anything.

Archive whole, column-zero checked items with their indented continuations.
Leave mixed trees together, including checked parents of open descendants.
The live queue is a section of TODO.md, in file order. It grants no lease.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import tempfile
from pathlib import Path

QUEUE = "## Execution queue"
ITEM = re.compile(r"^- \[([ xX])\][ \t]+")
OPEN = re.compile(r"^[ \t]*[-*+] \[ \]", re.M)
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


def split(text: str) -> tuple[str, str, dict]:
    lines = text.splitlines(keepends=True)
    live: list[str] = []
    history: list[str] = []
    queue: list[dict] = []
    headings: list[str] = []
    previous: list[str] = []
    found_queue = False
    opened = held = moved = 0
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        fence = FENCE.match(line)
        if fence:
            mark = fence[1]
            live.append(line)
            while i < len(lines):
                live.append(lines[i])
                i += 1
                if re.fullmatch(r" {0,3}" + mark[0] + "{" + str(len(mark)) + r",}\s*", lines[i-1]):
                    break
            continue
        if re.match(r"^#{1,6} ", line):
            level = len(line.split(" ", 1)[0])
            headings = [h for h in headings if len(h.split(" ", 1)[0]) < level]
            headings.append(line.strip())
            if line.strip() == QUEUE:
                if found_queue:
                    raise ValueError("duplicate Execution queue")
                found_queue = True
        match = ITEM.match(line)
        if not match:
            live.append(line)
            continue
        start = i
        while i < len(lines) and (lines[i][:1].isspace() or not lines[i].strip()):
            i += 1
        block = "".join(lines[start-1:i])
        if match[1] == " ":
            opened += 1
            if QUEUE in headings:
                queue.append({"line": start, "text": block.rstrip()})
        elif OPEN.search(block):
            held += 1
        else:
            moved += 1
            if previous != headings:
                history.extend(h + "\n\n" for h in headings if not h.startswith("# "))
                previous = headings
            history.append(block.rstrip("\n") + "\n\n")
            continue
        live.append(block)
    return "".join(live), "".join(history), {
        "open_top_level": opened, "mixed_trees": held, "archivable": moved,
        "queue": queue if found_queue else None,
    }


def archive(path: Path, original: bytes, live: str, history: str, date: str) -> None:
    if not history:
        return
    dest = path.parent / "docs" / "archive" / f"TODO-{date}.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink() or path.parent.resolve() not in dest.resolve().parents:
        raise ValueError("expected a local TODO.md and archive directory")
    # Write history first. An interrupted run may leave a duplicate, never lost work.
    history = re.sub(r"\]\((?![a-zA-Z][\w+.-]*:|/|#)", "](../../", history)
    history = history.replace("](#", "](../../TODO.md#")
    link = f"[Closed entries through {date}](docs/archive/{dest.name})"
    live = live.replace("# TODO — Clade\n", f"# TODO — Clade\n\n{link}\n", 1)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        scratch = Path(tmp.name)
    try:
        scratch.write_bytes(live.encode())
        scratch.chmod(path.stat().st_mode)
        with dest.open("x", encoding="utf-8") as out:
            out.write(f"# Completed work archived {date}\n\nBack to [TODO](../../TODO.md)\n\n")
            out.write(history.rstrip("\n") + "\n")
        if path.read_bytes() != original:
            raise ValueError(f"TODO.md changed. Inspect {dest} before retrying")
        os.replace(scratch, path)
    finally:
        scratch.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--archive", type=datetime.date.fromisoformat, metavar="YYYY-MM-DD")
    args = parser.parse_args()
    path = Path("TODO.md")
    try:
        original = path.read_bytes()
        text = original.decode()
        if not text.startswith("# TODO — Clade\n"):
            raise ValueError("expected Clade's TODO.md at the repository root")
        live, history, report = split(text)
        if args.archive:
            archive(path, original, live, history, args.archive.isoformat())
            moved = report["archivable"]
            _, _, report = split(path.read_text(encoding="utf-8"))
            report["archived"] = moved
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print("  ".join(f"{k}={v}" for k, v in report.items() if k != "queue"))
        for item in report["queue"] or []:
            print(f"TODO.md:{item['line']} {item['text'].splitlines()[0]}")


if __name__ == "__main__":
    main()
