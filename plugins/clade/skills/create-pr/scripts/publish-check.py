#!/usr/bin/env python3
"""publish-check — read what is about to leave before it leaves.

Run it before anything becomes public or leaves its audience: a repository
flipped to public, a pull request body, a page published to an internal hub.
A leak is the one class of defect that fixing forward cannot undo: a fix at the
tip leaves the pushed history readable, a republished page leaves its earlier
versions, and a cross-repository reference posts on the other repository's
issue the moment the text is saved.

Every layer reports PASS, FAIL or NOT RUN, and NOT RUN is never a pass. A layer
that could not run (no scanner installed, no denylist, a stale denylist) makes
the whole run exit 2, so "nothing was checked" and "nothing was found" never
look alike.

Modes (one per run):

  (default)            the repository at --repo: secrets over the FULL history
                       (`gitleaks git --log-opts=--all`) and the denylist over
                       every file at HEAD.
  --pr-body FILE       a pull request title + body: the denylist, plus every
                       reference to ANOTHER repository's issue or pull request
                       (`owner/repo#N`, or a github.com issues/pull URL) and every
                       closing keyword aimed at one (`Fixes owner/repo#N`).
                       GitHub turns those into a cross-reference on that issue —
                       a trace in someone else's repository that nobody approved.
  --file PATH ...      files or directories about to be published (a hub page):
                       `gitleaks dir` on each, plus the denylist. On a clean
                       internal scan, report advisory HTML lint findings on
                       stderr. These do not change the release verdict.
  --flip-public        everything the default mode runs, the denylist over every
                       blob and commit message reachable from any ref (history
                       becomes public too), and an inventory of every top-level
                       entry and every file under a docs/ directory, which the
                       operator confirms reading one by one through --checklist.
                       A string pattern cannot recognise an internal planning
                       document; only a reader can.

The denylist is PRIVATE and never in a repository: by default
~/.clade/publish-denylist (or $CLADE_PUBLISH_DENYLIST). One term per line —
org names, people, hostnames, private repository names, email addresses,
home paths — matched case-insensitively as a whole word. `#` starts a comment.
Terms sit under a section header:

  [public]     must not appear in anything public (the default section)
  [internal]   must not appear anywhere, not even on an internal page
               (for example personal accounts in company material)

--target public checks both sections; --target internal checks [internal]
only. The run refuses (exit 2) when the file is missing, has no term for the
target, has an unknown section, or was last saved more than --max-age-days
(default 30) ago: a stale denylist reads exactly like a working one. Review it
and save it to renew it.

Exit codes: 0 every layer PASS · 1 a finding · 2 a layer NOT RUN (and no
finding) · 64 usage error.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import NoReturn

# ─── Constants ────────────────────────────────────────────────────────

EXIT_PASS, EXIT_FAIL, EXIT_NOT_RUN, EXIT_USAGE = 0, 1, 2, 64
PASS, FAIL, NOT_RUN = "PASS", "FAIL", "NOT RUN"

DEFAULT_DENYLIST = "~/.clade/publish-denylist"
DEFAULT_MAX_AGE_DAYS = 30
SECTIONS = ("public", "internal")

# Passed to gitleaks as --exit-code, so a leak (10) is told apart from a
# gitleaks error, which exits 1 (measured on gitleaks 8.30.1: a missing path
# exits 1, a leak exits with --exit-code).
GITLEAKS_LEAK_EXIT = 10
GITLEAKS_FLAGS = ["--redact", "--no-banner", "--no-color", "-v", "--exit-code", str(GITLEAKS_LEAK_EXIT)]

PRINT_CAP = 200  # findings printed per layer; the count is always complete

WORD = r"A-Za-z0-9_"
CLOSING_KEYWORD = re.compile(r"(?i)\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s*:?\s*$")
SHORT_REF = re.compile(
    r"(?<![" + WORD + r"./@-])([A-Za-z0-9][A-Za-z0-9-]*)/([A-Za-z0-9._-]+)#(\d+)(?![" + WORD + r"])"
)
URL_REF = re.compile(
    r"https?://(?:www\.)?github\.com/([A-Za-z0-9][A-Za-z0-9-]*)/([A-Za-z0-9._-]+)/"
    r"(?:issues|pull|discussions)/(\d+)"
)
# `docs/plan.md#12` is a path with an anchor, not a repository: GitHub links
# `owner/repo#N` only when that repository exists, and none is named like a file.
FILE_LIKE_REPO = re.compile(r"(?i)\.(?:md|markdown|txt|rst|py|sh|js|ts|tsx|jsx|json|ya?ml|toml|html?|css|go|rs|rb|java|c|h|cpp)$")
ORIGIN_SLUG = re.compile(r"github\.com[:/]+([^/\s]+)/([^/\s]+?)(?:\.git)?/*$")


class UsageError(Exception):
    pass


class Report:
    def __init__(self) -> None:
        self.layers: list[tuple[str, str, str]] = []

    def add(self, name: str, status: str, detail: str) -> None:
        self.layers.append((name, status, detail))

    def exit_code(self) -> int:
        statuses = {s for _, s, _ in self.layers}
        if FAIL in statuses:
            return EXIT_FAIL
        if NOT_RUN in statuses or not self.layers:
            return EXIT_NOT_RUN
        return EXIT_PASS

    def print_summary(self) -> None:
        code = self.exit_code()
        verdict = {EXIT_PASS: PASS, EXIT_FAIL: FAIL, EXIT_NOT_RUN: NOT_RUN}[code]
        print("")
        print("publish-check summary")
        width = max((len(n) for n, _, _ in self.layers), default=0)
        for name, status, detail in self.layers:
            print(f"  {name.ljust(width)}  {status} — {detail}")
        print(f"verdict: {verdict} (exit {code})")
        if code == EXIT_NOT_RUN:
            print("NOT RUN is not a pass: install or fix what is named above, then run again.")


def emit_findings(title: str, findings: list[str]) -> None:
    if not findings:
        return
    print(f"── {title}: {len(findings)} finding(s)")
    for line in findings[:PRINT_CAP]:
        print(f"  {line}")
    if len(findings) > PRINT_CAP:
        print(f"  … {len(findings) - PRINT_CAP} more not printed")


# ─── Git helpers ──────────────────────────────────────────────────────

def git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(["git", "-C", str(repo), *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if check and proc.returncode != 0:
        raise UsageError(f"git {' '.join(args)} failed in {repo}: {proc.stderr.decode(errors='replace').strip()}")
    return proc


def repo_toplevel(repo: Path) -> Path:
    proc = git(repo, "rev-parse", "--show-toplevel", check=False)
    if proc.returncode != 0:
        raise UsageError(f"{repo} is not inside a git repository")
    return Path(proc.stdout.decode().strip())


def head_sha(repo: Path) -> str | None:
    proc = git(repo, "rev-parse", "--verify", "-q", "HEAD^{commit}", check=False)
    return proc.stdout.decode().strip() if proc.returncode == 0 else None


def head_tree(repo: Path) -> list[tuple[str, str, str, int, str]]:
    """Every entry at HEAD, recursively: (mode, type, sha, size, path)."""
    out = git(repo, "ls-tree", "-r", "-l", "-z", "--full-tree", "HEAD").stdout
    entries = []
    for rec in out.split(b"\0"):
        if not rec:
            continue
        meta, _, path = rec.partition(b"\t")
        mode, otype, sha, size = meta.split()
        entries.append((mode.decode(), otype.decode(), sha.decode(),
                        int(size) if size != b"-" else 0, path.decode(errors="replace")))
    return entries


def history_blobs(repo: Path) -> list[tuple[str, str]]:
    """Every blob reachable from any ref, once: (sha, a path it had)."""
    objs = git(repo, "rev-list", "--objects", "--all").stdout
    check = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "--batch-check=%(objectname) %(objecttype) %(rest)"],
        input=objs, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    if check.returncode != 0:
        raise UsageError(f"git cat-file --batch-check failed: {check.stderr.decode(errors='replace').strip()}")
    blobs = []
    for line in check.stdout.decode(errors="replace").splitlines():
        parts = line.split(" ", 2)
        if len(parts) >= 2 and parts[1] == "blob":
            blobs.append((parts[0], parts[2] if len(parts) == 3 else "?"))
    return blobs


def read_blobs(repo: Path, shas: list[str]):
    """Yield (sha, bytes) for each sha through one `git cat-file --batch`."""
    if not shas:
        return
    proc = subprocess.Popen(["git", "-C", str(repo), "cat-file", "--batch"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    assert proc.stdin and proc.stdout
    try:
        for sha in shas:
            proc.stdin.write(sha.encode() + b"\n")
            proc.stdin.flush()
            header = proc.stdout.readline().split()
            if len(header) < 3 or header[1] == b"missing":
                raise UsageError(f"git cat-file could not read {sha}")
            size = int(header[2])
            data = proc.stdout.read(size)
            proc.stdout.read(1)  # the newline after each object
            yield sha, data
    finally:
        proc.stdin.close()
        proc.wait()


# ─── Denylist ─────────────────────────────────────────────────────────

def load_denylist(path: Path, target: str, max_age_days: float, now: float):
    """Return (terms, None) or (None, reason it cannot run)."""
    if not path.is_file():
        return None, (f"denylist {path} is missing — create it (one org, person, host or "
                      "private repository name per line); it is private and never committed")
    age_days = (now - path.stat().st_mtime) / 86400.0
    if age_days > max_age_days:
        return None, (f"denylist {path} was last saved {int(age_days)} days ago (limit {max_age_days:g}) — "
                      "a stale denylist reads exactly like a working one: review it, then save it")
    sections: dict[str, list[str]] = {s: [] for s in SECTIONS}
    current = "public"
    for lineno, raw in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        header = re.fullmatch(r"\[([^\]]*)\]", line)
        if header:
            current = header.group(1).strip().lower()
            if current not in SECTIONS:
                return None, (f"denylist {path}:{lineno}: unknown section [{header.group(1)}] — "
                              f"use [public] or [internal]; its terms would otherwise be ignored")
            continue
        sections[current].append(line)
    terms = list(sections["internal"])
    if target == "public":
        terms += sections["public"]
    if not terms:
        return None, f"denylist {path} has no term that applies to --target {target}"
    return terms, None


def denylist_regex(terms: list[str]) -> re.Pattern:
    alts = sorted({t.lower() for t in terms}, key=len, reverse=True)
    return re.compile(
        r"(?<![" + WORD + r"])(?:" + "|".join(re.escape(t) for t in alts) + r")(?![" + WORD + r"])",
        re.IGNORECASE,
    )


def scan_text(text: str, rx: re.Pattern) -> list[tuple[int, str]]:
    """Return (line number, matched term) for every hit."""
    hits = []
    line, pos = 1, 0
    for m in rx.finditer(text):
        line += text.count("\n", pos, m.start())
        pos = m.start()
        hits.append((line, m.group(0).lower()))
    return hits


def is_binary(data: bytes) -> bool:
    return b"\0" in data[:8000]


def denylist_hits(label: str, data: bytes, rx: re.Pattern) -> list[str]:
    # Binary files are scanned too: a name in a PDF's metadata leaks like any
    # other. Only the line number is meaningless there.
    text = data.decode("utf-8", errors="replace")
    binary = is_binary(data)
    return [f"{label}{'' if binary else f':{line}'}  term \"{term}\"" for line, term in scan_text(text, rx)]


def denylist_tracked(repo: Path, denylist: Path) -> str | None:
    """The denylist itself must never be published with the repository."""
    try:
        rel = denylist.resolve().relative_to(repo.resolve())
    except ValueError:
        return None
    proc = git(repo, "ls-files", "--error-unmatch", "--", str(rel), check=False)
    if proc.returncode == 0:
        return f"{rel}  the denylist itself is tracked in this repository"
    return None


# ─── Layers ───────────────────────────────────────────────────────────

def layer_gitleaks(report: Report, name: str, argv: list[str]) -> None:
    exe = shutil.which("gitleaks")
    if not exe:
        report.add(name, NOT_RUN, "gitleaks is not installed (https://github.com/gitleaks/gitleaks); "
                                  "secrets were not checked")
        return
    proc = subprocess.run([exe, *argv, *GITLEAKS_FLAGS], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = proc.stdout.decode(errors="replace").strip()
    if proc.returncode == 0:
        report.add(name, PASS, "no leaks found")
    elif proc.returncode == GITLEAKS_LEAK_EXIT:
        print(f"── {name}: gitleaks found leaks (secrets redacted)")
        print(out)
        report.add(name, FAIL, "gitleaks found leaks — a fix at the tip does not remove them from pushed history")
    else:
        tail = " | ".join(out.splitlines()[-3:])
        report.add(name, NOT_RUN, f"gitleaks exited {proc.returncode} (an error, not a result): {tail}")


def layer_denylist_blobs(report, name, repo, entries, rx, extra_findings=()):
    findings = list(extra_findings)
    labels = {sha: path for sha, path in entries}
    for sha, data in read_blobs(repo, list(labels)):
        findings.extend(denylist_hits(labels[sha], data, rx))
    emit_findings(name, findings)
    if findings:
        report.add(name, FAIL, f"{len(findings)} hit(s) in {len(labels)} file(s) scanned")
    else:
        report.add(name, PASS, f"{len(labels)} file(s) scanned")


def layer_commit_metadata(report: Report, repo: Path, rx: re.Pattern) -> None:
    name = "denylist: commit messages and identities, all refs"
    out = git(repo, "log", "--all", "--format=%H%x1f%an <%ae>%x1f%cn <%ce>%x1f%B%x1e").stdout
    findings, count = [], 0
    for rec in out.decode(errors="replace").split("\x1e"):
        fields = rec.strip("\n").split("\x1f")
        if len(fields) < 4:
            continue
        count += 1
        sha = fields[0][:12]
        for label, text in (("author", fields[1]), ("committer", fields[2]), ("message", fields[3])):
            for _, term in scan_text(text, rx):
                findings.append(f"commit {sha} {label}  term \"{term}\"")
    emit_findings(name, findings)
    report.add(name, FAIL if findings else PASS, f"{len(findings)} hit(s) in {count} commit(s)")


def layer_pr_refs(report: Report, body: str, slug: str | None, allowed: set[str]) -> None:
    name = "cross-repository references in the PR text"
    own = slug.lower() if slug else None
    scan = strip_code(body)
    hits: list[tuple[int, str]] = []
    seen_spans: list[tuple[int, int]] = []
    for rx in (URL_REF, SHORT_REF):
        for m in rx.finditer(scan):
            if any(a <= m.start() < b for a, b in seen_spans):
                continue
            seen_spans.append((m.start(), m.end()))
            ref_slug = f"{m.group(1)}/{m.group(2)}".lower()
            if ref_slug == own or ref_slug in allowed:
                continue
            if rx is SHORT_REF and FILE_LIKE_REPO.search(m.group(2)):
                continue
            line = scan.count("\n", 0, m.start()) + 1
            before = scan[max(0, m.start() - 24):m.start()]
            if CLOSING_KEYWORD.search(before):
                hits.append((m.start(), f"line {line}: closing keyword aimed at another repository — "
                                              f"{m.group(0)} (merging would close that issue)"))
            else:
                hits.append((m.start(), f"line {line}: {m.group(0)} names another repository — GitHub "
                                              "posts a cross-reference on it; write it as plain words"))
    findings = [msg for _, msg in sorted(hits)]
    emit_findings(name, findings)
    who = f"this repository is {slug}" if slug else "this repository's slug is unknown, so every reference counts"
    report.add(name, FAIL if findings else PASS, f"{len(findings)} reference(s); {who}")


def strip_code(md: str) -> str:
    """Blank out fenced blocks and inline code spans, keeping line numbers.

    GitHub links no reference inside code, so a backticked `owner/repo#N` is
    the recommended way to mention one. The denylist scan does NOT use this:
    a private name inside a code span is published all the same.
    """
    out, fence = [], None
    for line in md.splitlines(True):
        stripped = line.lstrip()
        marker = re.match(r"(`{3,}|~{3,})", stripped)
        if fence:
            if marker and marker.group(1)[0] == fence[0] and len(marker.group(1)) >= len(fence):
                fence = None
            out.append("\n" if line.endswith("\n") else "")
            continue
        if marker:
            fence = marker.group(1)
            out.append("\n" if line.endswith("\n") else "")
            continue
        out.append(re.sub(r"(`+)(.+?)\1", lambda mm: " " * len(mm.group(0)), line))
    return "".join(out)


# ─── Flip-public inventory ────────────────────────────────────────────

def human_size(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{n} B"


def inventory(repo: Path) -> list[tuple[str, str, str, str]]:
    """(kind, path, size, sha12) for every top-level entry and every docs/ file."""
    top = git(repo, "ls-tree", "-z", "--full-tree", "HEAD").stdout
    tree = head_tree(repo)
    entries = []
    for rec in top.split(b"\0"):
        if not rec:
            continue
        meta, _, raw_path = rec.partition(b"\t")
        _, otype, sha = meta.decode().split()
        path = raw_path.decode(errors="replace")
        if otype == "tree":
            inside = [e for e in tree if e[4].startswith(path + "/") and e[1] == "blob"]
            size = f"{len(inside)} files, {human_size(sum(e[3] for e in inside))}"
            entries.append(("dir", path + "/", size, sha[:12]))
        elif otype == "commit":
            entries.append(("submodule", path, "-", sha[:12]))
        else:
            blob_size = next((e[3] for e in tree if e[4] == path), 0)
            entries.append(("file", path, human_size(blob_size), sha[:12]))
    for _, otype, sha, nbytes, path in tree:
        if otype == "blob" and "docs" in [p.lower() for p in path.split("/")[:-1]]:
            entries.append(("doc", path, human_size(nbytes), sha[:12]))
    return entries


CHECKLIST_HEADER = """\
# publish-check --flip-public checklist
# repository HEAD: {head}
# Read each entry in full: every file of a dir, every doc. Then change its
# "[ ]" to "[x]". This file is rewritten on every run: an entry whose content
# changed since you ticked it comes back unticked, so read it again.
# Ticking without reading defeats the one check no pattern can do.
"""


def layer_inventory(report: Report, repo: Path, checklist: Path | None, head: str) -> None:
    name = "flip-public: every top-level entry and docs/ file read"
    entries = inventory(repo)
    ticked: set[tuple[str, str, str]] = set()
    if checklist and checklist.is_file():
        for line in checklist.read_text(encoding="utf-8", errors="replace").splitlines():
            parts = line.split("\t")
            if len(parts) == 5 and parts[0].lower() == "[x]":
                ticked.add((parts[1], parts[2], parts[4]))
    rows = []
    pending = []
    for kind, path, size, sha in entries:
        done = (kind, path, sha) in ticked
        rows.append(f"[{'x' if done else ' '}]\t{kind}\t{path}\t{size}\t{sha}")
        if not done:
            pending.append(f"{kind:9} {path}  ({size})")
    if checklist:
        checklist.write_text(CHECKLIST_HEADER.format(head=head) + "\n".join(rows) + "\n", encoding="utf-8")
    emit_findings("flip-public: not yet confirmed read", pending)
    if pending:
        where = (f"tick each in {checklist} after reading it" if checklist
                 else "pass --checklist FILE to record each one you have read")
        report.add(name, NOT_RUN, f"{len(pending)} of {len(entries)} entries not confirmed read — {where}")
    else:
        report.add(name, PASS, f"all {len(entries)} entries confirmed read at {head[:12]}")


# ─── Modes ────────────────────────────────────────────────────────────

def origin_slug(repo: Path) -> str | None:
    proc = git(repo, "remote", "get-url", "origin", check=False)
    m = ORIGIN_SLUG.search(proc.stdout.decode().strip()) if proc.returncode == 0 else None
    return f"{m.group(1)}/{m.group(2)}" if m else None


def load_rx(report: Report, name: str, args, now: float):
    terms, reason = load_denylist(args.denylist, args.target, args.max_age_days, now)
    if terms is None:
        report.add(name, NOT_RUN, reason)
        return None
    return denylist_regex(terms)


def run_repo(report: Report, args, now: float, flip: bool) -> None:
    repo = repo_toplevel(args.repo)
    layer_gitleaks(report, "secrets: gitleaks over the full history (all refs)",
                   ["git", "--log-opts=--all", str(repo)])
    head = head_sha(repo)
    tracked = denylist_tracked(repo, args.denylist)
    rx = load_rx(report, f"denylist: files at HEAD ({args.target})", args, now)
    if rx is not None:
        if head is None:
            report.add(f"denylist: files at HEAD ({args.target})", NOT_RUN, "the repository has no commit yet")
        else:
            blobs = [(sha, path) for _, otype, sha, _, path in head_tree(repo) if otype == "blob"]
            layer_denylist_blobs(report, f"denylist: files at HEAD ({args.target})", repo, blobs, rx,
                                 [tracked] if tracked else [])
    elif tracked:
        emit_findings("denylist", [tracked])
        report.add("denylist: the denylist file itself", FAIL, tracked)
    if not flip:
        return
    if rx is not None and head is not None:
        layer_denylist_blobs(report, "denylist: every blob in history (all refs)", repo, history_blobs(repo), rx)
        layer_commit_metadata(report, repo, rx)
    elif rx is not None:
        report.add("denylist: history (all refs)", NOT_RUN, "the repository has no commit yet")
    if head is None:
        report.add("flip-public: every top-level entry and docs/ file read", NOT_RUN,
                   "the repository has no commit yet")
    else:
        layer_inventory(report, repo, args.checklist, head)


def run_pr_body(report: Report, args, now: float) -> None:
    body_path = args.pr_body
    if not body_path.is_file():
        raise UsageError(f"--pr-body {body_path}: no such file")
    body = body_path.read_text(encoding="utf-8", errors="replace")
    name = f"denylist: PR text ({args.target})"
    rx = load_rx(report, name, args, now)
    if rx is not None:
        findings = denylist_hits(str(body_path), body.encode("utf-8"), rx)
        emit_findings(name, findings)
        report.add(name, FAIL if findings else PASS, f"{len(findings)} hit(s)")
    slug = args.repo_slug
    if not slug:
        try:
            slug = origin_slug(repo_toplevel(args.repo))
        except UsageError:
            slug = None
    layer_pr_refs(report, body, slug, {a.lower() for a in args.allow_ref})


def warn_internal_pages(files: list[Path]) -> None:
    """Show rule IDs only. Linter output can contain arbitrary page text."""
    pages = list(dict.fromkeys(p.absolute() for p in files if p.suffix.lower() in (".htm", ".html")))
    if not pages:
        return
    here = Path(__file__).resolve().parent
    # The Codex package ships the two tools with different skills.
    if here.name == "scripts" and here.parent.name == "create-pr" and here.parent.parent.name == "skills":
        here = here.parent.parent / "artifact" / "scripts"
    linter = here / "artifact-lint.py"
    if len(pages) > 32:
        print(f"WARN artifact-lint: checking 32 of {len(pages)} pages. Lint the rest separately.", file=sys.stderr)
        pages = pages[:32]
    try:
        proc = subprocess.run([sys.executable, "-I", str(linter), "--json", "--", *map(str, pages)],
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              timeout=10)
        if proc.returncode not in (0, 1):
            raise ValueError
        rows = json.loads(proc.stdout)
        if not isinstance(rows, list) or len(rows) != len(pages):
            raise ValueError
        for page, row in zip(pages, rows):
            if row["path"] != str(page) or not isinstance(row["findings"], list):
                raise ValueError
            ids = [item["id"] for item in row["findings"] if item["level"] in ("FAIL", "WARN")]
            if not all(isinstance(code, str) and re.fullmatch(r"[a-z0-9_-]+", code) for code in ids):
                raise ValueError
            if ids:
                print(f"WARN artifact-lint {str(page)!r}: {', '.join(dict.fromkeys(ids))}", file=sys.stderr)
    except (OSError, subprocess.TimeoutExpired, TypeError, ValueError, KeyError):
        print("WARN artifact-lint: page checks incomplete. Run artifact-lint.py separately.", file=sys.stderr)


def run_files(report: Report, args, now: float) -> None:
    files: list[Path] = []
    for p in args.file:
        if p.is_dir():
            files.extend(sorted(f for f in p.rglob("*") if f.is_file() and ".git" not in f.parts))
        elif p.is_file():
            files.append(p)
        else:
            raise UsageError(f"--file {p}: no such file or directory")
    for p in args.file:
        layer_gitleaks(report, f"secrets: gitleaks over {p}", ["dir", str(p)])
    name = f"denylist: published files ({args.target})"
    rx = load_rx(report, name, args, now)
    if rx is None:
        return
    findings = []
    for f in files:
        findings.extend(denylist_hits(str(f), f.read_bytes(), rx))
    emit_findings(name, findings)
    report.add(name, FAIL if findings else PASS, f"{len(findings)} hit(s) in {len(files)} file(s)")
    if args.target == "internal" and report.exit_code() == EXIT_PASS:
        warn_internal_pages(files)


# ─── CLI ──────────────────────────────────────────────────────────────

class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:  # argparse exits 2, which here means NOT RUN
        self.print_usage(sys.stderr)
        print(f"publish-check: {message}", file=sys.stderr)
        sys.exit(EXIT_USAGE)


def parse_args(argv: list[str]):
    ap = Parser(prog="publish-check.py", description=__doc__.split("\n\n")[0],
                formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--pr-body", type=Path, metavar="FILE", help="check a PR title + body file")
    mode.add_argument("--file", type=Path, nargs="+", metavar="PATH", help="check files about to be published")
    mode.add_argument("--flip-public", action="store_true", help="check a repository before it becomes public")
    ap.add_argument("--repo", type=Path, default=Path("."), help="repository (default: current directory)")
    ap.add_argument("--target", choices=("public", "internal"), default="public",
                    help="audience: public checks [public]+[internal] terms, internal only [internal]")
    ap.add_argument("--denylist", type=Path,
                    default=Path(os.path.expanduser(os.environ.get("CLADE_PUBLISH_DENYLIST") or DEFAULT_DENYLIST)))
    ap.add_argument("--max-age-days", type=float, default=DEFAULT_MAX_AGE_DAYS)
    ap.add_argument("--repo-slug", metavar="OWNER/REPO", help="this PR's repository (default: from origin)")
    ap.add_argument("--allow-ref", action="append", default=[], metavar="OWNER/REPO",
                    help="a repository the owner approved referencing (repeatable)")
    ap.add_argument("--checklist", type=Path, metavar="FILE", help="--flip-public: the read-confirmation file")
    args = ap.parse_args(argv)
    if args.flip_public and args.target != "public":
        ap.error("--flip-public checks a public audience; drop --target internal")
    if args.checklist and not args.flip_public:
        ap.error("--checklist goes with --flip-public")
    if (args.repo_slug or args.allow_ref) and not args.pr_body:
        ap.error("--repo-slug and --allow-ref go with --pr-body")
    args.denylist = Path(os.path.expanduser(str(args.denylist)))
    return args


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    report = Report()
    now = time.time()
    try:
        if args.pr_body:
            run_pr_body(report, args, now)
        elif args.file:
            run_files(report, args, now)
        else:
            run_repo(report, args, now, flip=args.flip_public)
    except UsageError as exc:
        print(f"publish-check: {exc}", file=sys.stderr)
        return EXIT_USAGE
    report.print_summary()
    return report.exit_code()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
