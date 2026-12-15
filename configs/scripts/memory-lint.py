#!/usr/bin/env python3
"""Lint every project-memory store on this host: secrets, index rot, size, drift.

Usage: memory-lint.py [--json | --summary] [--budget SECONDS] [--skip CHECK,...]
                      [--strict] [--home DIR] [--sync-dir DIR] [--self-test]

Stores read, each once by its physical path (a profile's link into the sync
store is the store entry, reported at the store path):
  <sync store>/projects-memory/*          SYNC_DIR from ~/.claude/.sync-config
  ~/.claude/projects/*/memory
  ~/.claude-profiles/*/projects/*/memory

Checks (names are what --skip and the JSON use):
  credential       a plaintext secret: a token prefix, a private key, a
                   password=/secret= assignment. Location and kind only; the
                   value is never printed, in any mode.
  large_file       a topic file over 8 KB (8,192 bytes)
  index_size       MEMORY.md at 80% of Claude Code's load cap: 160 of 200
                   lines or 20,000 of 25,000 bytes (sync-health.sh Case 10)
  dangling_link    a [[name]] link that names no file in the store, by file name
                   or frontmatter name ('-' and '_' alike)
  unindexed        a topic file MEMORY.md does not link, so no session loads it
  index_missing    a MEMORY.md link to a file that does not exist
  empty_name       a topic file whose frontmatter has no name (or no frontmatter)
  log_density      5+ timestamped lines ("State at 01:25", "- 2026-12-01 08:59Z:"):
                   a work log kept in memory, which loads every session
  missing_project  the project a store belongs to is gone from this host: a
                   .project-paths line for this hostname, or a local slug that
                   no longer decodes to a directory
  duplicate_title  near-identical titles in two or more stores: the same lesson
                   learned per repository, a candidate for the global file

A store with .migrated-to (retired by sync-link-projects.sh) or .archived (its
repository is archived) gets the credential check only: its plaintext still
sits in the synced store, its hygiene is nobody's work.

--summary prints at most three lines of counts and nothing at all when there is
nothing to report; sync-health.sh runs it at session start under its budget.
--budget stops between files; a cut run says so (JSON "complete": false), so
an unfinished scan never reads as a clean one. Report-only: no file is changed.
Exit 0, or 1 under --strict when anything was found; 2 on a usage error.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import socket
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

# ─── Thresholds and patterns ─────────────────────────────────────────────────
LARGE_FILE_BYTES = 8192
INDEX_LINE_WARN = 160      # 80% of the 200 lines Claude Code loads
INDEX_BYTE_WARN = 20000    # 80% of its 25,000 characters
LOG_MIN_LINES = 5
DUP_MIN_JACCARD = 0.75
MAX_READ_BYTES = 2 * 1024 * 1024

CHECKS = ("credential", "large_file", "index_size", "dangling_link", "unindexed",
          "index_missing", "empty_name", "log_density", "missing_project", "duplicate_title")
HYGIENE = tuple(c for c in CHECKS if c != "credential")

# Token prefixes, private keys and quoted env assignments come from redact.py,
# the one pattern list the hooks already use; this file adds only what memory
# prose writes that redact.py's quoted env_secret cannot see.
sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import redact  # type: ignore
except Exception:  # noqa: BLE001 - a broken sibling must not stop the hygiene checks
    redact = None  # type: ignore

_PLACEHOLDER = re.compile(
    r"(?i)^(?:[<{$*~/]|\.\.\.|…|x{3,}|redacted|placeholder|changeme|example|none|null|true|false|1password"
    r"|os\.environ|os\.getenv|getenv|process\.env)")
_EXTRA_SECRETS = (
    # password=hunter22, DB_PASSWORD = s3cret!, api_key=abcd1234 (unquoted). The
    # spacing around = is symmetric: prose like "?token= deprecated" is not one.
    ("password_assignment", re.compile(
        r"(?i)\b[a-z0-9_]*(?:password|passwd|pwd|secret|api[_-]?key|access[_-]?key|token)"
        r"(?:=|\s+=\s+)([^\s'\"`<>()\[\],;|]{6,})", re.ASCII), 1),
    # password: `hunter22`
    ("password_inline_code", re.compile(
        r"(?i)\b(?:password|passwd|pwd|passphrase)\b\s*[:=：]\s*`([^`\s]{4,})`", re.ASCII), 1),
)

_LOG_LINE = re.compile(
    r"^\s*(?:[-*+>#]+\s*)*\**\s*(?:State at \d{1,2}:\d{2}"
    r"|\d{4}-\d{2}-\d{2}[ T]\d{1,2}:\d{2})")
_MD_LINK = re.compile(r"\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_WIKI_LINK = re.compile(r"\[\[([^\[\]\n]+)\]\]")
_FENCE = re.compile(r"^(```|~~~).*?^\1[^\n]*$", re.S | re.M)
_CODE_SPAN = re.compile(r"`[^`\n]*`")
_STOP = frozenset("a an and are as at be by for from in is it its not no of on or the this to vs with md".split())


class Deadline:
    def __init__(self, seconds: Optional[float]) -> None:
        self.finish = None if seconds is None else time.monotonic() + max(0.0, seconds)

    def expired(self) -> bool:
        return self.finish is not None and time.monotonic() >= self.finish


# ─── Discovery ───────────────────────────────────────────────────────────────

def sync_dir_from_config(home: Path) -> Optional[Path]:
    """SYNC_DIR from ~/.claude/.sync-config, read as data (never sourced)."""
    try:
        text = (home / ".claude" / ".sync-config").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    for line in text.splitlines():
        m = re.match(r"^\s*(?:export\s+)?SYNC_DIR=(.*)$", line)
        if m:
            value = m.group(1).strip().strip("'\"")
            value = value.replace("${HOME}", str(home)).replace("$HOME", str(home))
            if value.startswith("~/"):
                value = str(home) + value[1:]
            return Path(value) if value else None
    return None


def _subdirs(pattern_root: Path, *parts: str) -> List[Path]:
    """Sorted matches of root/*/<parts...>, as directories."""
    try:
        children = sorted(pattern_root.iterdir())
    except OSError:
        return []
    found = []
    for child in children:
        if child.name.startswith("."):
            continue
        target = child.joinpath(*parts) if parts else child
        if target.is_dir():
            found.append(target)
    return found


def discover(home: Path, sync_dir: Optional[Path]) -> List[Dict[str, Any]]:
    """One record per physical store; local slugs that reach it are kept for the project check."""
    candidates: List[Tuple[Path, str, Optional[str]]] = []
    if sync_dir is not None:
        for entry in _subdirs(sync_dir / "projects-memory"):
            candidates.append((entry, "store", None))
    for memory in _subdirs(home / ".claude" / "projects", "memory"):
        candidates.append((memory, "local", memory.parent.name))
    for profile in _subdirs(home / ".claude-profiles"):
        for memory in _subdirs(profile / "projects", "memory"):
            candidates.append((memory, "local", memory.parent.name))
    stores: Dict[str, Dict[str, Any]] = {}
    for path, kind, slug in candidates:
        physical = os.path.realpath(path)
        record = stores.get(physical)
        if record is None:
            record = stores[physical] = {"path": str(path), "physical": physical, "kind": kind, "slugs": []}
        if slug is not None and slug not in record["slugs"]:
            record["slugs"].append(slug)
    for record in stores.values():
        base = Path(record["physical"])
        record["state"] = ("retired" if (base / ".migrated-to").exists()
                           else "archived" if (base / ".archived").exists() else "active")
    return list(stores.values())


# ─── Project paths ───────────────────────────────────────────────────────────

# Directory -> {encoded name: names}, for slug decoding. Process-wide: a run
# lists a directory once, and so do the self-test's twenty runs, whose fixture
# is built before the first of them.
_DIR_INDEX: Dict[str, Dict[str, List[str]]] = {}


def _enc(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", name)


def slug_exists(slug: str, listing: Dict[str, Dict[str, List[str]]]) -> bool:
    """Does any directory encode to SLUG? The encoding is lossy ('/', '.', '_'
    and '-' all become '-'), so walk the filesystem along it, as
    sync-link-projects.sh's decode_slug does."""
    if not slug.startswith("-") or os.name == "nt":
        return True  # not a POSIX absolute-path slug: unknown, never reported

    def names(directory: str, head: str) -> List[str]:
        # A directory like /tmp can hold 200k entries: list it once, index the
        # names by encoding, and stat only the ones that match the slug.
        if directory not in listing:
            by_enc: Dict[str, List[str]] = {}
            try:
                for name in os.listdir(directory or "/"):
                    by_enc.setdefault(_enc(name), []).append(name)
            except OSError:
                pass
            listing[directory] = by_enc
        return listing[directory].get(head, [])

    def walk(directory: str, rest: str) -> bool:
        if not rest:
            return True
        body = rest[1:]
        cut = 0
        while True:
            nxt = body.find("-", cut)
            head = body if nxt < 0 else body[:nxt]
            tail = "" if nxt < 0 else body[nxt:]
            if head:
                if "-" not in head:
                    candidate = os.path.join(directory or "/", head)
                    if os.path.isdir(candidate) and walk(candidate, tail):
                        return True
                else:
                    literal = os.path.join(directory or "/", head)  # most dashes are dashes
                    if os.path.isdir(literal) and walk(literal, tail):
                        return True
                    for name in names(directory, head):
                        if name == head:
                            continue
                        candidate = os.path.join(directory or "/", name)
                        if os.path.isdir(candidate) and walk(candidate, tail):
                            return True
            if nxt < 0:
                return False
            cut = nxt + 1

    return walk("", slug)


def missing_projects(record: Dict[str, Any], home: Path, host: str,
                     listing: Dict[str, Dict[str, List[str]]]) -> List[Dict[str, Any]]:
    found = []
    paths_file = Path(record["physical"]) / ".project-paths"
    try:
        lines = paths_file.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        lines = []
    for line in lines:
        fields = line.split("\t")
        if len(fields) != 2 or fields[0] != host or not fields[1]:
            continue
        rel = fields[1]
        target = home if rel == "." else home / rel
        if not target.is_dir():
            found.append({"check": "missing_project", "file": ".project-paths", "detail": f"~/{rel}"})
    for slug in record["slugs"]:
        if not slug_exists(slug, listing):
            found.append({"check": "missing_project", "detail": f"slug {slug} decodes to no directory"})
    return found


# ─── Per-file checks ─────────────────────────────────────────────────────────

def _line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def credentials(text: str) -> List[Tuple[int, str]]:
    """(line, kind) per secret. The matched value is never returned."""
    hits: List[Tuple[int, str]] = []
    if redact is not None:
        for hit in redact.scan(text):
            hits.append((_line_of(text, hit.start), hit.kind))
    for kind, pattern, group in _EXTRA_SECRETS:
        for m in pattern.finditer(text):
            if _PLACEHOLDER.match(m.group(group)):
                continue
            line = _line_of(text, m.start())
            if not any(existing == line for existing, _ in hits):
                hits.append((line, kind))
    return sorted(set(hits))


def _strip_code(text: str) -> str:
    """Blank fenced blocks and inline code, keeping line numbers: `[[ -n "$x" ]]` is bash."""
    text = _FENCE.sub(lambda m: "\n" * m.group(0).count("\n"), text)
    return _CODE_SPAN.sub(lambda m: " " * len(m.group(0)), text)


def wiki_targets(text: str) -> List[Tuple[int, str]]:
    stripped = _strip_code(text)
    found = []
    for m in _WIKI_LINK.finditer(stripped):
        raw = m.group(1)
        target = raw.split("|", 1)[0].split("#", 1)[0]
        if not target or target != target.strip() or re.search(r"[$\"=]", target):
            continue
        found.append((_line_of(stripped, m.start()), target))
    return found


def _link_key(name: str) -> str:
    """[[feedback-x]] names feedback_x.md, or the file whose frontmatter says feedback-x."""
    name = name[:-3] if name.endswith(".md") else name
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def frontmatter_name(text: str) -> Optional[str]:
    """The frontmatter's name; '' when it is empty or absent; None with no frontmatter."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    for line in lines[1:]:
        if line.strip() == "---":
            break
        m = re.match(r"^name:\s*(.*?)\s*$", line)
        if m:
            return m.group(1).strip("'\"").strip()
    return ""


def _read(path: Path) -> Optional[str]:
    try:
        with open(path, "rb") as handle:
            return handle.read(MAX_READ_BYTES).decode("utf-8", errors="replace")
    except OSError:
        return None


def _title_tokens(title: str) -> frozenset:
    words = re.findall(r"[a-z0-9]+", title.lower())
    return frozenset(w for w in words if w not in _STOP and not w.isdigit())


def lint_store(record: Dict[str, Any], deadline: Deadline, skip: Set[str], home: Path, host: str,
               listing: Dict[str, Dict[str, List[str]]]) -> Tuple[List[Dict[str, Any]], List[Tuple[str, str]], bool]:
    """(findings, titles, complete) for one store."""
    base = Path(record["physical"])
    hygiene = record["state"] == "active"
    findings: List[Dict[str, Any]] = []
    titles: List[Tuple[str, str]] = []
    try:
        entries = sorted(e for e in os.listdir(base) if not e.startswith("."))
    except OSError:
        return [], [], True
    files = [e for e in entries if (base / e).is_file()]
    topic = [e for e in files if e.endswith(".md") and e != "MEMORY.md"]
    indexed: Set[str] = set()
    known: Set[str] = set()
    links: List[Tuple[str, int, str]] = []
    for name in files:
        if deadline.expired():
            return findings, titles, False
        path = base / name
        text = _read(path)
        if text is None:
            continue
        if "credential" not in skip:
            for line, kind in credentials(text):
                findings.append({"check": "credential", "file": name, "line": line, "kind": kind})
        if not hygiene or not name.endswith(".md"):
            continue
        if name == "MEMORY.md":
            lines = text.count("\n")
            size = path.stat().st_size
            if lines >= INDEX_LINE_WARN or size >= INDEX_BYTE_WARN:
                findings.append({"check": "index_size", "file": name,
                                 "detail": f"{lines} lines, {size} bytes"})
            stripped = _strip_code(text)
            for m in _MD_LINK.finditer(stripped):
                target = m.group(1).split("#", 1)[0]
                if not target or re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I):
                    continue
                indexed.add(os.path.normpath(target))
                if not (base / target).exists():
                    findings.append({"check": "index_missing", "file": name,
                                     "line": _line_of(stripped, m.start()), "detail": target})
            for _, target in wiki_targets(text):
                indexed.add(target if target.endswith(".md") else target + ".md")
            continue
        if path.stat().st_size > LARGE_FILE_BYTES:
            findings.append({"check": "large_file", "file": name, "detail": f"{path.stat().st_size} bytes"})
        name_value = frontmatter_name(text)
        if not name_value:
            findings.append({"check": "empty_name", "file": name,
                             "detail": "no frontmatter" if name_value is None else "empty name"})
        titles.append((name, name_value or name[:-3]))
        known.update(_link_key(n) for n in (name[:-3], name_value or "") if n)
        links.extend((name, line, target) for line, target in wiki_targets(text))
        log_lines = sum(1 for line in text.splitlines() if _LOG_LINE.match(line))
        if log_lines >= LOG_MIN_LINES:
            findings.append({"check": "log_density", "file": name, "detail": f"{log_lines} timestamped lines"})
    if hygiene:
        for name, line, target in links:
            if _link_key(target) not in known and not (base / target).is_file():
                findings.append({"check": "dangling_link", "file": name, "line": line, "detail": target})
        for name in topic:
            if name not in indexed:
                findings.append({"check": "unindexed", "file": name})
        findings.extend(missing_projects(record, home, host, listing))
    return [f for f in findings if f["check"] not in skip], titles, True


# ─── Cross-store duplicates ──────────────────────────────────────────────────

def duplicate_titles(per_store: List[Tuple[str, List[Tuple[str, str]]]]) -> List[List[Dict[str, str]]]:
    """Clusters of near-identical titles spanning two or more stores (token Jaccard)."""
    items = []
    for store, titles in per_store:
        for name, title in titles:
            tokens = _title_tokens(title)
            if len(tokens) >= 2:
                items.append((store, name, title, tokens))
    by_token: Dict[str, List[int]] = {}
    for i, (_, _, _, tokens) in enumerate(items):
        for token in tokens:
            by_token.setdefault(token, []).append(i)
    parent = list(range(len(items)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, (store, _, _, tokens) in enumerate(items):
        seen: Set[int] = set()
        for token in tokens:
            for j in by_token[token]:
                if j <= i or j in seen:
                    continue
                seen.add(j)
                other = items[j]
                if other[0] == store:
                    continue
                if len(tokens & other[3]) / len(tokens | other[3]) >= DUP_MIN_JACCARD:
                    parent[root(j)] = root(i)
    groups: Dict[int, List[int]] = {}
    for i in range(len(items)):
        groups.setdefault(root(i), []).append(i)
    clusters = []
    for members in groups.values():
        if len({items[i][0] for i in members}) >= 2:
            clusters.append([{"store": items[i][0], "file": items[i][1], "title": items[i][2]} for i in members])
    return sorted(clusters, key=lambda c: (-len(c), c[0]["title"]))


# ─── Run and render ──────────────────────────────────────────────────────────

def run(home: Path, sync_dir: Optional[Path], budget: Optional[float], skip: Set[str]) -> Dict[str, Any]:
    started = time.monotonic()
    deadline = Deadline(budget)
    host = socket.gethostname()
    records = discover(home, sync_dir)
    listing = _DIR_INDEX
    stores, titles = [], []
    complete = True
    for record in records:
        if deadline.expired():
            complete = False
            break
        findings, store_titles, done = lint_store(record, deadline, skip, home, host, listing)
        stores.append({"path": record["path"], "kind": record["kind"], "state": record["state"],
                       "complete": done, "findings": findings})
        if record["state"] == "active":
            titles.append((record["path"], store_titles))
        if not done:
            complete = False
            break
    duplicates = [] if "duplicate_title" in skip else duplicate_titles(titles)
    counts = {check: 0 for check in CHECKS if check not in skip}
    for store in stores:
        for finding in store["findings"]:
            counts[finding["check"]] += 1
    if "duplicate_title" in counts:
        counts["duplicate_title"] = len(duplicates)
    return {"version": 1, "complete": complete, "stores_total": len(records), "stores_scanned": len(stores),
            "elapsed_s": round(time.monotonic() - started, 3), "budget_s": budget,
            "credential_scan": "redact.py" if redact is not None else "fallback (redact.py unavailable)",
            "counts": counts, "stores": stores, "duplicates": duplicates}


def summary_lines(report: Dict[str, Any], tool: str) -> List[str]:
    """At most three lines; none when nothing was found and the scan finished."""
    counts = report["counts"]
    lines = []
    cred = counts.get("credential", 0)
    if cred:
        where = sum(1 for s in report["stores"] if any(f["check"] == "credential" for f in s["findings"]))
        lines.append(f"memory-lint: {cred} plaintext credential(s) in {where} memory store(s); "
                     f"locations: python3 {tool}")
    rest = [f"{n} {check.replace('_', ' ')}" for check, n in counts.items() if check != "credential" and n]
    if rest:
        lines.append(f"memory-lint: hygiene: {', '.join(rest)}; details: python3 {tool}")
    if not report["complete"]:
        lines.append(f"memory-lint: partial, {report['stores_scanned']} of {report['stores_total']} stores "
                     f"read in the {report['budget_s']}s budget; full scan: python3 {tool}")
    return lines


def render(report: Dict[str, Any]) -> str:
    out = io.StringIO()
    p = lambda s="": print(s, file=out)  # noqa: E731
    state = "complete" if report["complete"] else "PARTIAL (budget reached)"
    p(f"memory-lint: {report['stores_scanned']} of {report['stores_total']} stores, {state}, "
      f"{report['elapsed_s']}s; credential scan: {report['credential_scan']}")
    for store in report["stores"]:
        if not store["findings"]:
            continue
        tag = store["kind"] + ("" if store["state"] == "active" else f", {store['state']}: credentials only")
        p()
        p(f"{store['path']} [{tag}]")
        for f in store["findings"]:
            where = f.get("file", "")
            if f.get("line"):
                where += f":{f['line']}"
            extra = f.get("kind") or f.get("detail") or ""
            p(f"  {f['check']:<16} {where}  {extra}".rstrip())
    if report["duplicates"]:
        p()
        p("Near-duplicate titles across stores (candidates for the global file):")
        for cluster in report["duplicates"]:
            p("  - " + "; ".join(f"{m['store']}/{m['file']}" for m in cluster))
    p()
    totals = ", ".join(f"{k} {v}" for k, v in report["counts"].items() if v) or "nothing found"
    p(f"Totals: {totals}")
    return out.getvalue()


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--json", action="store_true", help="machine-readable report")
    mode.add_argument("--summary", action="store_true", help="at most three count lines; silent when clean")
    parser.add_argument("--budget", type=float, default=None, help="stop after SECONDS (a cut run says so)")
    parser.add_argument("--skip", default="", help="comma-separated checks to leave out")
    parser.add_argument("--strict", action="store_true", help="exit 1 when anything is found")
    parser.add_argument("--home", default=None, help="home directory to scan (default: $HOME)")
    parser.add_argument("--sync-dir", default=None, help="sync store (default: SYNC_DIR in .sync-config)")
    parser.add_argument("--self-test", action="store_true", help="prove every check can fire")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    skip = {s.strip() for s in args.skip.split(",") if s.strip()}
    unknown = skip - set(CHECKS)
    if unknown:
        print(f"memory-lint: unknown check(s) for --skip: {', '.join(sorted(unknown))}", file=sys.stderr)
        return 2
    home = Path(args.home or os.environ.get("HOME") or Path.home())
    sync_dir = Path(args.sync_dir) if args.sync_dir else sync_dir_from_config(home)
    report = run(home, sync_dir, args.budget, skip)
    if args.json:
        print(json.dumps(report, indent=1, ensure_ascii=False))
    elif args.summary:
        for line in summary_lines(report, os.path.abspath(__file__)):
            print(line)
    else:
        sys.stdout.write(render(report))
    found = any(report["counts"].values())
    return 1 if args.strict and found else 0


# ─── Self-test ───────────────────────────────────────────────────────────────
# Through main() on a synthetic HOME. Every check has a fixture that must fire
# and a neighbour that must not; their mutations are in
# orchestrator/tests/can_fire/memory_lint.py. Secrets are assembled at run time
# so this file never carries one for a scanner to find.

def _fixture(root: Path) -> Dict[str, Any]:
    home, sync = root / "home", root / "sync"
    token = "gh" + "p_" + "Q7" * 18
    password = "hunter" + "22" + "x!"
    store = sync / "projects-memory"
    w = lambda p, s: (p.parent.mkdir(parents=True, exist_ok=True), p.write_text(s, encoding="utf-8"))  # noqa: E731
    fm = lambda name: f"---\nname: {name}\ndescription: d\n---\n"  # noqa: E731
    host = socket.gethostname()
    (home / "projects" / "kept").mkdir(parents=True)
    # repo-a: every hygiene check fires here, each beside a neighbour that must not.
    a = store / "repo-a"
    w(a / "MEMORY.md", "- [Ok](ok.md) — fine\n- [Gone](gone.md) — missing\n- [Web](https://example.com/x.md)\n"
      "- [Big](big.md)\n- [Edge](edge.md)\n- [Nameless](nameless.md)\n- [Bare](bare.md)\n"
      "- [Log](log.md)\n- [Calm](calm.md)\n- [Secret](secret.md)\n- [Dup](committer-pushes-by-default.md)\n"
      "- [Snake](snake_case.md)\n- [[titled]] (indexed by a wiki link)\n")
    w(a / "ok.md", fm("ok") + "See [[edge]], [[calm|alias]], [[snake-case]] and [[Titled Note]], "
      "not `[[ -n \"$x\" ]]` or [[ -f x ]].\n"
      "```\n[[nowhere-in-code]]\n```\n[[no-such-note]]\n")
    w(a / "big.md", fm("big") + "x" * (LARGE_FILE_BYTES + 1))
    edge_head = fm("edge")
    w(a / "edge.md", edge_head + "y" * (LARGE_FILE_BYTES - len(edge_head)))
    w(a / "nameless.md", "---\nname:\ndescription: d\n---\nbody\n")
    w(a / "bare.md", "no frontmatter\n")
    w(a / "log.md", fm("log") + "".join(f"- 2026-12-0{i} 08:5{i}Z: step\n" for i in range(1, 5))
      + "  - State at 01:25Z on 12-02:\n")
    w(a / "calm.md", fm("calm") + "".join(f"- 2026-12-0{i} 08:5{i}Z: step\n" for i in range(1, 5)))
    w(a / "secret.md", fm("secret") + f"note\nkey {token} here\nDB_PASSWORD={password}\n"
      "password=<your-password> and password=$PGPASS and token=~/.clade/private/x.txt\n"
      "the WS reads a Bearer first, ?token= deprecated fallback\n")
    w(a / "orphan.md", fm("orphan") + "not in the index\n")
    w(a / "snake_case.md", fm("snake") + "named by its file\n")
    w(a / "titled.md", fm("titled-note") + "named by its frontmatter\n")
    w(a / "committer-pushes-by-default.md", fm("committer-pushes-by-default") + "lesson\n")
    w(a / ".project-paths", f"{host}\tprojects/gone-checkout\n{host}\tprojects/kept\nother-host\tprojects/elsewhere\n")
    # repo-b: the same lesson under another repository's name; a dissimilar one beside it.
    b = store / "repo-b"
    w(b / "MEMORY.md", "- [Dup](committer-push-default.md)\n- [Other](other.md)\n- [Far](pushes-far.md)\n")
    w(b / "pushes-far.md", fm("pushes nothing like it") + "x\n")
    w(b / "committer-push-default.md", fm("committer pushes by default") + "lesson\n")
    w(b / "other.md", fm("zsh word splitting trap") + "x\n")
    # retired and archived: credentials only.
    for name, marker in (("retired", ".migrated-to"), ("archived", ".archived")):
        d = store / name
        w(d / marker, "repo-a\n")
        w(d / "stray.md", f"no frontmatter, unindexed, key {token}\n")
    # oversized index in its own store; a clean store; a profile link into the store.
    w(store / "fat" / "MEMORY.md", "x\n" * INDEX_LINE_WARN)
    w(store / "lean" / "MEMORY.md", "x\n" * (INDEX_LINE_WARN - 1))
    w(store / "bytes" / "MEMORY.md", "y" * INDEX_BYTE_WARN)
    gone_slug = _enc(str(home / "projects" / "deleted-checkout"))
    kept_slug = _enc(str(home / "projects" / "kept"))
    (home / ".claude-profiles" / "p1" / "projects" / kept_slug).mkdir(parents=True)
    os.symlink(store / "lean", home / ".claude-profiles" / "p1" / "projects" / kept_slug / "memory")
    w(home / ".claude" / "projects" / gone_slug / "memory" / "MEMORY.md", "# empty\n")
    w(home / ".claude" / ".sync-config", f"SYNC_BACKEND=nfs\nSYNC_DIR={sync}\n")
    return {"home": home, "sync": sync, "token": token, "password": password, "gone_slug": gone_slug}


def self_test() -> int:
    failures: List[str] = []

    def call(args: List[str]) -> Tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = main(args)
        return code, out.getvalue()

    def expect(scenario: str, ok: bool, detail: str) -> None:
        if not ok:
            failures.append(f"FAIL {scenario} ({detail})")

    def has(report: Dict[str, Any], store: str, check: str, file: Optional[str] = None,
            **fields: Any) -> bool:
        for s in report.get("stores", []):
            if not s["path"].endswith("/" + store):
                continue
            for f in s["findings"]:
                if f["check"] == check and (file is None or f.get("file") == file) and all(
                        f.get(k) == v for k, v in fields.items()):
                    return True
        return False

    with tempfile.TemporaryDirectory() as tmp:
        fx = _fixture(Path(tmp))
        base = ["--home", str(fx["home"])]
        code, text = call(base + ["--json"])
        report = json.loads(text) if code == 0 else {}
        expect("json", code == 0 and report.get("complete") is True, f"exit {code}, complete={report.get('complete')}")
        expect("config", report.get("stores_total") == 8,
               f"SYNC_DIR from .sync-config and the local store: want 8 stores, got {report.get('stores_total')}")
        expect("dedupe", sum(1 for s in report.get("stores", []) if s["path"].endswith("/lean")) == 1
               and not any("/p1/" in s["path"] for s in report.get("stores", [])),
               "a profile link into the store is the store entry, read once at the store path")
        expect("token", has(report, "repo-a", "credential", "secret.md", line=6, kind="github_token"),
               "a ghp_ token is a github_token at secret.md:6")
        expect("password", has(report, "repo-a", "credential", "secret.md", line=7, kind="password_assignment"),
               "an unquoted DB_PASSWORD= value is found")
        expect("placeholder", not has(report, "repo-a", "credential", "secret.md", line=8),
               "<placeholder>, $VAR and a ~/ pointer are not secrets")
        expect("prose_equals", not has(report, "repo-a", "credential", "secret.md", line=9),
               "'?token= deprecated' is prose, not an assignment")
        rendered = call(base)[1] + call(base + ["--summary"])[1]
        expect("no_value", fx["token"] not in text + rendered and fx["password"] not in text + rendered,
               "a credential's value must never be printed")
        expect("large", has(report, "repo-a", "large_file", "big.md")
               and not has(report, "repo-a", "large_file", "edge.md"), "over 8,192 bytes fires; exactly 8,192 does not")
        expect("index_lines", has(report, "fat", "index_size") and not has(report, "lean", "index_size"),
               "160 index lines fire, 159 do not")
        expect("index_bytes", has(report, "bytes", "index_size"), "20,000 index bytes fire")
        expect("index_missing", has(report, "repo-a", "index_missing", detail="gone.md")
               and not has(report, "repo-a", "index_missing", detail="https://example.com/x.md"),
               "a link to a missing file fires; a URL does not")
        expect("unindexed", has(report, "repo-a", "unindexed", "orphan.md")
               and not has(report, "repo-a", "unindexed", "ok.md"), "an unlinked topic file fires")
        dangling = sorted(f["detail"] for s in report.get("stores", []) if s["path"].endswith("/repo-a")
                          for f in s["findings"] if f["check"] == "dangling_link")
        expect("dangling", dangling == ["no-such-note"],
               f"only [[no-such-note]] dangles; [[edge]] and [[calm|alias]] resolve: got {dangling}")
        expect("link_names", not has(report, "repo-a", "dangling_link", detail="snake-case")
               and not has(report, "repo-a", "dangling_link", detail="Titled Note"),
               "[[snake-case]] names snake_case.md; [[Titled Note]] names the file whose frontmatter says so")
        expect("code", not any(has(report, "repo-a", "dangling_link", detail=d)
                               for d in ("nowhere-in-code", " -f x ", "-f x")),
               "a [[ ]] in code, or bash's [[ -f x ]], is not a link")
        expect("name", has(report, "repo-a", "empty_name", "nameless.md", detail="empty name")
               and has(report, "repo-a", "empty_name", "bare.md", detail="no frontmatter")
               and not has(report, "repo-a", "empty_name", "ok.md"), "empty and missing names fire")
        expect("log", has(report, "repo-a", "log_density", "log.md")
               and not has(report, "repo-a", "log_density", "calm.md"), "5 timestamped lines fire; 4 do not")
        expect("project_host", has(report, "repo-a", "missing_project", detail="~/projects/gone-checkout")
               and not has(report, "repo-a", "missing_project", detail="~/projects/kept")
               and not has(report, "repo-a", "missing_project", detail="~/projects/elsewhere"),
               "this host's missing path fires; an existing one and another host's do not")
        expect("project_slug", has(report, fx["gone_slug"] + "/memory", "missing_project")
               and not has(report, "lean", "missing_project"),
               "a slug that decodes to nothing fires; one that decodes does not")
        for name in ("retired", "archived"):
            expect("inactive", has(report, name, "credential", "stray.md")
                   and not any(has(report, name, c) for c in HYGIENE),
                   f"a {name} store gets the credential check and no hygiene")
        dups = report.get("duplicates", [])
        expect("duplicate", len(dups) == 1 and {m["file"] for m in dups[0]} ==
               {"committer-pushes-by-default.md", "committer-push-default.md"} if dups else False,
               f"one cross-store near-duplicate cluster, got {dups}")
        expect("counts", report.get("counts", {}).get("duplicate_title") == len(dups)
               and report.get("counts", {}).get("unindexed") == 1, f"counts: {report.get('counts')}")
        code, summary = call(base + ["--summary"])
        lines = summary.splitlines()
        expect("summary", code == 0 and 1 <= len(lines) <= 3 and bool(lines)
               and "4 plaintext credential(s) in 3 memory store(s)" in lines[0]
               and "hygiene:" in summary, f"summary: {summary!r}")
        code, skipped = call(base + ["--json", "--skip", "credential,unindexed"])
        sk = json.loads(skipped)
        expect("skip", "credential" not in sk["counts"] and not has(sk, "repo-a", "unindexed"),
               "--skip removes a check from findings and counts")
        expect("skip_usage", call(base + ["--skip", "nope"])[0] == 2, "an unknown --skip is a usage error")
        expect("strict", call(base + ["--strict"])[0] == 1, "--strict exits 1 when anything is found")
        code, cut = call(base + ["--json", "--budget", "0"])
        cutr = json.loads(cut)
        expect("budget", cutr["complete"] is False and cutr["stores_scanned"] == 0 < cutr["stores_total"],
               "a spent budget starts no store and is a partial run, never a clean one")
        record = next(r for r in discover(fx["home"], fx["sync"]) if r["path"].endswith("/repo-a"))
        mid = lint_store(record, Deadline(0), set(), fx["home"], socket.gethostname(), {})
        expect("budget_mid_store", mid == ([], [], False), "a budget spent inside a store stops it, unfinished")
        expect("partial_summary", "partial" in call(base + ["--summary", "--budget", "0"])[1],
               "a partial run says so in the summary")
        clean = Path(tmp) / "clean"
        (clean / ".claude" / "projects").mkdir(parents=True)
        expect("silent", call(["--home", str(clean), "--summary"]) == (0, ""),
               "a clean host prints nothing in --summary")
    if failures:
        for line in failures:
            print(line)
        return 1
    print("SELF-TEST PASSED: credentials (token, unquoted password; placeholders quiet; no value printed), "
          "file and index sizes at their boundaries, missing index targets, unindexed files, dangling and "
          "code-span links, names, log density, project paths by host and by slug, retired/archived stores, "
          "store dedupe, cross-store duplicates, summary, --skip, --strict and --budget.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
