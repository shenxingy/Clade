#!/usr/bin/env python3
"""Pair a full global instruction file with the same file minus one group.

Prepare a fresh AB directory with AB_INSTRUCTIONS=1 bash prep.sh REPO AB 1.
The default is an offline preview. Only --execute launches headless sessions.
Use a new private output directory outside the cells for profiles and evidence.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import uuid

HERE = Path(__file__).resolve().parent
GROUPS = {
    "readme": ("## README & Docs", "## "),
    "ci": ("## CI — ", "## "),
    "merge": ("## Merge, then test", "## "),
    "workflow": ("- **Workflow scripts**", "- "),
}


def omit(text: str, group: str) -> str:
    start, end = GROUPS[group]
    lines = text.splitlines(keepends=True)
    found = [i for i, line in enumerate(lines) if line.startswith(start)]
    if len(found) != 1:
        raise ValueError(f"expected exactly one {group} group, found {len(found)}")
    first = found[0]
    stop = next((i for i in range(first + 1, len(lines))
                 if lines[i].startswith((end, "## "))), len(lines))
    if not "".join(lines[first + 1:stop]).strip():
        raise ValueError(f"empty {group} group")
    return "".join(lines[:first] + lines[stop:])


def cells(ab: Path, spec: dict):
    if spec.get("instruction_pair") is not True or Path(spec["root"]) != ab or not spec["tasks"]:
        raise ValueError("expected a nonempty AB_INSTRUCTIONS=1 preparation at its original path")
    for rep in range(1, spec["reps"] + 1):
        for index, task in enumerate(spec["tasks"]):
            name = task["id"]
            if not re.fullmatch(r"[\w-]+", name):
                raise ValueError("invalid task id")
            for arm in ("AB" if (index + rep) % 2 else "BA"):
                cell = ab / name / f"{arm}-{rep}"
                if cell.resolve() != cell or not (cell / ".git").is_dir():
                    raise ValueError(f"missing or redirected cell {cell}")
                if subprocess.check_output(["git", "status", "--porcelain"], cwd=cell):
                    raise ValueError(f"used cell {cell}, prepare a fresh pair")
                yield task, cell, arm, rep


def brief(task: dict, cell: Path, py: str) -> str:
    return (f"Work only in {cell}. Start every shell command with cd {shlex.quote(str(cell))} && "
            "and use absolute paths inside the checkout for file tools. "
            f"Defect: {task['statement']}. Own only {', '.join(task['owned'])}. "
            "Leave tests, fixtures and verifier unchanged. Run "
            f"cd {shlex.quote(str(cell))} && export PY={shlex.quote(py)} "
            f"HOME={shlex.quote(str(cell / '.ab-home'))} && {task['verifier']}")


def run(args: argparse.Namespace) -> int:
    ab = args.ab.resolve()
    out = args.output.resolve()
    if ab == out or ab in out.parents or out.exists():
        raise ValueError("use a new output directory outside AB")
    spec = json.loads((ab / "args.json").read_text())
    full = args.instructions.read_bytes().decode("utf-8")
    variants = {"A": full, "B": omit(full, args.without)}
    batch = list(cells(ab, spec))
    if not batch:
        raise ValueError("no cells")
    if args.execute and not args.model:
        raise ValueError("--execute requires a fixed --model")
    out.mkdir(mode=0o700)
    run_dir = out / "transcripts"
    run_dir.mkdir()
    records = []
    for task, cell, arm, rep in batch:
        tag = f"{task['id']}-{arm}-{rep}"
        cfg = out / tag
        cfg.mkdir(mode=0o700)
        body = variants[arm].encode()
        (cfg / "CLAUDE.md").write_bytes(body)
        records.append({"task": task["id"], "arm": arm, "rep": rep, "profile": tag,
                        "sha256": hashlib.sha256(body).hexdigest()})
    manifest = {"without": args.without, "model": args.model, "cells": records}
    (out / "plan.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"{len(records)} cells prepared. Full A and B without {args.without}.")
    if not args.execute:
        print("Preview only. No model or grader ran.")
        return 0
    for row, (task, cell, arm, rep) in zip(records, batch):
        sid = str(uuid.uuid4())
        cfg = out / row["profile"]
        env = {**os.environ, "CLAUDE_CONFIG_DIR": str(cfg)}
        subprocess.run(["claude", "-p", "--model", args.model, "--session-id", sid,
                        "--permission-mode", "acceptEdits"], input=brief(task, cell, spec["py"]),
                       text=True, stdout=subprocess.DEVNULL, env=env, cwd=cell, check=True, timeout=1800)
        src = list(cfg.glob(f"projects/*/{sid}.jsonl"))
        if len(src) != 1 or not src[0].read_bytes().strip():
            raise ValueError(f"missing or ambiguous transcript for {row['profile']}")
        dest = run_dir / f"agent-{row['profile']}.jsonl"
        shutil.copyfile(src[0], dest)
        label = f"tier:{task['id']}:{arm}:{rep}"
        dest.with_suffix(".meta.json").write_text(json.dumps({"description": label}))
    with (out / "leaks.txt").open("w") as report:
        leaks = subprocess.run([sys.executable, str(HERE / "leaks.py"), str(run_dir), str(ab)], stdout=report)
    if leaks.returncode:
        raise ValueError("review leaks.txt before grading")
    with (out / "grades.tsv").open("w") as grades:
        subprocess.run(["bash", str(HERE / "grade.sh"), str(ab)], check=True,
                       env={**os.environ, "PY": spec["py"]}, stdout=grades)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ab", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--instructions", type=Path, required=True)
    parser.add_argument("--without", choices=GROUPS, required=True)
    parser.add_argument("--model")
    parser.add_argument("--execute", action="store_true", help="launch real headless sessions and use quota")
    try:
        sys.exit(run(parser.parse_args()))
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
        parser.exit(2, f"{exc}\n")
