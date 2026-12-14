#!/usr/bin/env python3
"""Measure the real correction detector on locally labelled user messages.

    python3 tests/evals/correction_eval.py /private/holdout.jsonl

Use one UTF-8 object per line, e.g. {"prompt":"Put back the old button.","correction":true}.
Label a message true if it rejects or redirects work just delivered, including
a concrete defect. Include approvals, questions, new tasks and other negatives.
Sample whole user turns before inspecting detector results. A history of fires
cannot measure misses. Keep these data private and separate from tuning examples.

Only aggregate counts and rates go to stdout. No inference or network calls.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HOOK = Path(__file__).resolve().parents[2] / "configs/hooks/correction-detector.sh"


def parse_row(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError("duplicate key")
    return row


def labels(path):
    seen = {}
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line, object_pairs_hook=parse_row)
            if not isinstance(row, dict) or set(row) != {"prompt", "correction"}:
                raise ValueError("expected prompt and correction")
            prompt = row["prompt"]
            if (not isinstance(prompt, str) or not prompt.strip() or "\x00" in prompt
                    or not isinstance(row["correction"], bool) or prompt in seen):
                raise ValueError("invalid or repeated label")
            prompt.encode("utf-8")  # Reject unpaired surrogates before invoking the hook.
            seen[prompt] = row["correction"]
    if not seen:
        raise ValueError("no labels")
    return seen


def detected(prompt):
    with tempfile.TemporaryDirectory(prefix="clade-replay-") as directory:
        home = Path(directory)
        env = {"HOME": directory, "TMPDIR": directory, "PATH": os.environ["PATH"],
               "CLAUDE_PROJECT_DIR": directory, "CP_SHADOW_DIR": str(home / "shadows"),
               "GIT_CEILING_DIRECTORIES": str(home.parent), "PYTHONDONTWRITEBYTECODE": "1"}
        run = subprocess.run(["bash", str(HOOK)], cwd=directory, env=env,
                             input=json.dumps({"prompt": prompt, "session_id": "replay"}).encode(),
                             capture_output=True, timeout=15, check=True)
        path = home / ".claude/corrections/history.jsonl"
        if not path.exists() and not run.stdout.strip():
            return False
        # A hook failure or incomplete append must not silently count as a miss.
        record = json.loads(path.read_bytes())
        result = json.loads(run.stdout)
        if (not isinstance(record, dict) or record.get("type") != "explicit"
                or not isinstance(result, dict) or not result.get("hookSpecificOutput")):
            raise ValueError("inconsistent detector output")
        return True


def score(sample):
    counts = dict(tp=0, fp=0, tn=0, fn=0)
    for prompt, expected in sample.items():
        actual = detected(prompt)
        counts[("t" if actual == expected else "f") + ("p" if actual else "n")] += 1
    tp = counts["tp"]
    positive = tp + counts["fp"]
    relevant = tp + counts["fn"]
    return {"counts": counts, "precision": tp / positive if positive else None,
            "recall": tp / relevant if relevant else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("labels", type=Path)
    try:
        sample = labels(parser.parse_args().labels)
    except (ValueError, OSError, RecursionError):
        print(json.dumps({"status": "invalid"}))
        return 2
    try:
        if not all(shutil.which(tool) for tool in ("bash", "jq", "grep", "sed", "python3")):
            raise OSError("missing tools")
        result = score(sample)
    except (ValueError, OSError, RecursionError, subprocess.SubprocessError):
        print(json.dumps({"status": "detector_error"}))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
