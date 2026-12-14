"""Join Workflow launches to runs without opening paths from untrusted transcripts."""
from __future__ import annotations

import json
import re
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any

from transcripts import result_text

RUN_ID = re.compile(r"\bwf_[\w-]+")
UNKNOWN = "unknown"


def shape(script: object) -> str:
    """Use the frozen study's lexical call counts, including calls in comments."""
    if not isinstance(script, str) or not script.strip():
        return UNKNOWN
    pipeline = re.search(r"\bpipeline\s*\(", script)
    parallel = len(re.findall(r"\bparallel\s*\(", script))
    if pipeline:
        return "both" if parallel else "pipeline only"
    if parallel:
        return "parallel only, 1 call" if parallel == 1 else "parallel only, 2+ calls"
    return "neither (serial/for-await)"


def script_shape(payload: dict, allowed: set[Path]) -> str:
    if payload.get("script"):
        return shape(payload["script"])
    # A transcript is data. Open only local session scripts or explicitly supplied JS files.
    raw = payload.get("scriptPath")
    if not allowed or not isinstance(raw, str) or not raw.endswith(".js"):
        return UNKNOWN
    path = Path(raw)
    if not path.is_absolute() or path not in allowed:
        return UNKNOWN
    try:
        if not path.is_symlink() and path.is_file() and path.stat().st_size <= 2_000_000:
            return shape(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        pass
    return UNKNOWN


def launches(path: Path, allowed: set[Path] | None = None) -> dict[str, str]:
    scripts = path.with_suffix("") / "workflows" / "scripts"
    local = set(scripts.glob("*.js")) if scripts.is_dir() and not scripts.is_symlink() else set()
    trusted = local.union(allowed or set())
    pending: dict[str, str] = {}
    found: dict[str, str] = {}
    try:
        with path.open(encoding="utf-8", errors="replace", newline="\n") as lines:
            for line in lines:
                # Most lines are irrelevant, including very large tool results.
                if '"Workflow"' not in line and "wf_" not in line:
                    continue
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(record, dict) or record.get("isSidechain"):
                    continue
                message = record.get("message")
                blocks = message.get("content") if isinstance(message, dict) else None
                if not isinstance(blocks, list):
                    continue
                for block in blocks:
                    if not isinstance(block, dict):
                        continue
                    if block.get("type") == "tool_use" and block.get("name") == "Workflow":
                        uid, payload = block.get("id"), block.get("input")
                        if isinstance(uid, str) and uid and isinstance(payload, dict):
                            pending[uid] = script_shape(payload, trusted)
                    elif block.get("type") == "tool_result":
                        key = block.get("tool_use_id")
                        if isinstance(key, str) and key in pending:
                            result = record.get("toolUseResult")
                            run_id = result.get("runId") if isinstance(result, dict) else None
                            ids = [run_id] if isinstance(run_id, str) else RUN_ID.findall(result_text(block.get("content")))
                            for run in ids:
                                if pending[key] != UNKNOWN or run not in found:
                                    found[run] = pending[key]
    except OSError:
        return {}
    return found


def breakdown(rows: list[dict]) -> dict[str, dict]:
    groups: dict[str, list] = defaultdict(list)
    for row in rows:
        groups[row.get("shape") or UNKNOWN].append(row)
    out = {}
    for label, group in groups.items():
        total = sum(r["makespan_s"] for r in group)
        alone = sum(r["outlived_frac"] * r["makespan_s"] for r in group)
        out[label] = {"runs": len(group), "outlived_share": alone / total if total else None,
                      "flagged": sum(r["outlived_frac"] >= 0.15 for r in group)}
    return out


def worst(rows: list[dict]) -> list[dict[str, Any]]:
    # Rank by seconds lost, not by the fraction of a potentially tiny run.
    candidates = [r for r in rows if r.get("top_outlived") and r["outlived_frac"] > 0]
    ranked = sorted(candidates, key=lambda r: r["makespan_s"] * r["outlived_frac"], reverse=True)
    return [{"run_id": r["run_id"], "shape": r.get("shape", UNKNOWN),
             "outlived_s": r["outlived_frac"] * r["makespan_s"], "unit": r["top_outlived"]["name"],
             "alone_s": r["top_outlived"]["alone_s"]} for r in ranked[:10]]


def print_shapes(rows: list[dict]) -> None:
    for label, count in breakdown(rows).items():
        frac = count["outlived_share"]
        percent = f"{frac:.1%}" if frac is not None else "unmeasured"
        print(f"{label}: {count['runs']} runs, {percent} outlived, {count['flagged']} at or above 15%")
    for row in worst(rows):
        print(f"{row['run_id']} ({row['shape']}): {row['outlived_s']:.0f}s outlived, "
              f"{row['unit']} alone {row['alone_s']:.0f}s")


def self_test_shapes() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "session.jsonl"
        js = Path(tmp) / "launch.js"
        js.write_text("pipeline([])")
        args = {"scriptPath": str(js)}
        if script_shape(args, set()) != UNKNOWN or script_shape(args, {js}) != "pipeline only":
            return 1
        blocks = [{"type": "tool_use", "name": "Workflow", "id": "a", "input": {"script": "parallel([])"}},
                  {"type": "tool_use", "name": "Workflow", "id": "b", "input": {"script": "pipeline([])"}},
                  {"type": "tool_result", "tool_use_id": "a", "content": [{"type": "text", "text": "wf_one"}]},
                  {"type": "tool_result", "tool_use_id": "b", "content": "wf_two"}]
        path.write_text("bad\n" + "".join(json.dumps({"message": {"content": [b]}}) + "\n" for b in blocks))
        if launches(path) != {"wf_one": "parallel only, 1 call", "wf_two": "pipeline only"}:
            return 1
    if [shape(s) for s in ("x", "parallel( )\nparallel ( )", "parallel() pipeline()", None)] != [
            "neither (serial/for-await)", "parallel only, 2+ calls", "both", "unknown"]:
        return 1
    rows = [dict(run_id=str(i), shape="both", makespan_s=i, outlived_frac=.15,
                 top_outlived={"name": "tail", "alone_s": 1}) for i in range(1, 12)]
    rows.append(dict(run_id="zero", shape="both", makespan_s=66, outlived_frac=0))
    if breakdown(rows)["both"] != {"runs": 12, "flagged": 11, "outlived_share": .075}:
        return 1
    top = worst(rows)
    return int(len(top) != 10 or top[0]["run_id"] != "11" or top[0]["unit"] != "tail")


if __name__ == "__main__":
    sys.exit(self_test_shapes())
