#!/usr/bin/env python3
"""Check a reviewer's incident links locally. Never write or promote rules."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

# Match parse_rules in configs/hooks/lib/rule-utils.sh.
RULE = re.compile(r"- \[[0-9]{4}-[0-9]{2}-[0-9]{2}\] [a-zA-Z0-9_-]+ \([a-zA-Z0-9_-]+\): .+")
DIGEST = re.compile(r"[a-f0-9]{64}")
PR = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9-]*/[a-zA-Z0-9_.-]+#[1-9][0-9]*")


def distinct_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key")
    return result


def reject_constant(_):
    raise ValueError("invalid number")


def decode(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=distinct_keys,
                      parse_constant=reject_constant)


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def catalog(rules, history):
    candidates, incidents = [], []
    with rules.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            text = line.removesuffix("\n")
            if RULE.fullmatch(text):
                candidates.append({"line": number, "id": digest(text)})
    # Iterate physical lines. U+2028 in a prompt is data, not another event.
    with history.open("rb") as stream:
        for number, raw in enumerate(stream, 1):
            if not raw.strip():
                continue
            record = decode(raw)
            if not isinstance(record, dict) or not isinstance(record.get("type"), str):
                raise ValueError("invalid event")
            if record["type"] != "explicit":
                continue
            for key in ("timestamp", "prompt"):
                if not isinstance(record.get(key), str) or not record[key].strip():
                    raise ValueError("incomplete incident")
            canonical = json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False)
            incidents.append({"line": number, "id": digest(canonical)})
    return {"rules": candidates, "incidents": incidents}


def check(index, line, links):
    if not isinstance(links, list):
        raise ValueError("expected a list")
    for row in links:
        if (not isinstance(row, dict) or set(row) != {"rule", "incident", "pr"}
                or not all(isinstance(value, str) for value in row.values())
                or not DIGEST.fullmatch(row["rule"]) or not DIGEST.fullmatch(row["incident"])
                or not PR.fullmatch(row["pr"])):
            raise ValueError("invalid link")

    rules = {r["line"]: r["id"] for r in index["rules"]}
    if line not in rules:
        return {"status": "missing"}
    rule = rules[line]
    if list(rules.values()).count(rule) != 1:
        return {"status": "ambiguous"}
    sources = Counter(r["id"] for r in index["incidents"])
    reviewed = {}
    for row in links:
        if row["rule"] != rule:
            continue
        incident = row["incident"]
        pr = row["pr"].lower()
        if sources[incident] == 0:
            return {"status": "missing"}
        if sources[incident] > 1 or reviewed.setdefault(incident, pr) != pr:
            return {"status": "ambiguous"}
    count = len(set(reviewed.values()))
    return {"status": "linked" if count >= 2 else "insufficient",
            "incidents": len(reviewed), "prs": count}


def main():
    base = Path.home() / ".claude/corrections"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rules", type=Path, default=base / "rules.md")
    parser.add_argument("--history", type=Path, default=base / "history.jsonl")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--catalog", action="store_true", help="list line numbers and opaque IDs")
    mode.add_argument("--rule-line", type=int, help="check one rule at this 1-based line")
    parser.add_argument("--links", type=Path, help="private JSON list of reviewed links")
    args = parser.parse_args()
    if args.catalog == bool(args.links):
        parser.error("use --links only with --rule-line, which requires it")
    try:
        index = catalog(args.rules, args.history)
        if args.catalog:
            print(json.dumps(index))
            return 0
        report = check(index, args.rule_line, decode(args.links.read_bytes()))
    except (OSError, ValueError, RecursionError):
        # Decoder messages and paths can expose private corrections.
        print(json.dumps({"status": "invalid"}))
        return 2
    print(json.dumps(report))
    return 0 if report["status"] == "linked" else 1


if __name__ == "__main__":
    raise SystemExit(main())
