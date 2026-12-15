#!/usr/bin/env python3
"""
gate_record.py — the local gate's record for one commit, and the checks that read it.

Why: the local run is the gate and the hosted run is the receipt
(configs/CLAUDE.md, "CI — run it on hardware you already own"), so a pull
request's hosted CI should only ever see a head the local gate has passed. On
2026-12-08 seven pull_request runs failed because agents opened pull requests,
and pushed new commits to open ones, BEFORE ci-local.py had run on that head.
Each red hosted run is an email to the owner.

Where: <git common dir>/clade-gate/<head sha>.json, the path land-pr.py already
reads when it is given no --record. ci-local.py saves its record there after
every run (save()), so gating a head needs no extra step, and every worktree of
the repository sees the same file.

What certifies a head is land-pr.py's reading of the record (read_record):
verdict pass (or exit 0), a clean tree, and no job left out by --job. This file
loads that function from land-pr.py beside it rather than keeping a second copy.

Commands
--------
    gate_record.py path  [--repo R] [--head SHA]
        Print the record path for HEAD (or SHA).
    gate_record.py check [--repo R] [--head SHA] [--allow-partial]
        Exit 0 when the record certifies the head; 1 otherwise, saying why and
        how to gate it. create-pr runs it before it pushes or opens a PR.
    gate_record.py push-check --branch B [--remote R] [--repo R]
        committer.sh's question before it pushes: exit 0 push, 4 hold. It holds
        only when the checkout has .github/workflows, HEAD has no certifying
        record, AND GitHub (through gh) has an open pull request whose head is
        B, because that push starts the PR's hosted CI on an ungated head. A
        branch with no open PR, a remote that is not on GitHub, or a gh that
        cannot answer is pushed (the last with a note).

Escape hatches, named in every refusal: committer --push-ungated or
CLADE_PUSH_UNGATED=1; create-pr --ungated. Use them when the hosted run is the
gate on purpose (a platform no local machine has), never to skip a red gate.

Stdlib only.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

EXIT_HOLD = 4
SHA_RE = re.compile(r"^[0-9a-f]{40}([0-9a-f]{24})?$")
# github.com:owner/repo(.git) or github.com/owner/repo(.git), in ssh, https or scp form.
GITHUB_RE = re.compile(r"github\.com[:/]+([^/\s]+)/([^/\s]+?)(?:\.git)?/?$")
# Records older than this are removed when a new one is saved: one file per gated
# commit would otherwise grow without bound. A PR left a month needs a fresh gate.
KEEP_DAYS = 30
ESCAPE_PUSH = "rerun committer with --push-ungated, or set CLADE_PUSH_UNGATED=1"
_CI_LOCAL = Path(__file__).resolve().with_name("ci-local.py")
GATE_CMD = f"python3 {_CI_LOCAL if _CI_LOCAL.is_file() else '~/.claude/scripts/ci-local.py'} --json"


# ─── Where the record lives ──────────────────────────────────────────────────

def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                          timeout=60, stdin=subprocess.DEVNULL)


def head_of(repo: Path) -> str | None:
    out = _git(repo, "rev-parse", "--verify", "HEAD")
    return out.stdout.strip() if out.returncode == 0 else None


def resolve_head(repo: Path, value: str) -> str | None:
    """Expand a unique commit prefix. A branch with a hex name cannot redirect the lookup."""
    value = value.lower()
    if SHA_RE.fullmatch(value):
        return value
    if not re.fullmatch(r"[0-9a-f]{4,63}", value):
        return None
    matches = _git(repo, "rev-parse", "--disambiguate=" + value)
    head = matches.stdout.strip()
    if matches.returncode or not SHA_RE.fullmatch(head):
        return None
    kind = _git(repo, "cat-file", "-t", head)
    return head if kind.returncode == 0 and kind.stdout.strip() == "commit" else None


def record_dir(repo: Path) -> Path | None:
    out = _git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(out.stdout.strip()) / "clade-gate" if out.returncode == 0 and out.stdout.strip() else None


def record_path(repo: Path, head: str) -> Path | None:
    base = record_dir(repo)
    return base / f"{head}.json" if base else None


# ─── Saving (ci-local.py) ────────────────────────────────────────────────────

def save(repo: Path, record: dict) -> str:
    """Write ci-local's record for its head; return one line saying what happened. Never raises."""
    head = record.get("head")
    if not isinstance(head, str) or not SHA_RE.match(head):
        return "no gate record saved: the run has no commit to name"
    try:
        path = record_path(repo, head)
        if path is None:
            return "no gate record saved: not a git repository"
        # A run that did not test the head alone (a dirty tree) or skipped jobs
        # (--job) never replaces a record that may certify the head.
        if (record.get("dirty") or record.get("left_out")) and path.exists():
            why = "a dirty tree" if record.get("dirty") else "--job left jobs out"
            return f"gate record kept at {path}: this run ({why}) does not replace it"
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-", suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=2)
            fh.write("\n")
        os.replace(tmp, path)
        _prune(path.parent, keep=path)
        return f"gate record saved: {path}"
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        return f"no gate record saved: {exc}"


def _prune(directory: Path, keep: Path) -> None:
    cutoff = time.time() - KEEP_DAYS * 86400
    for old in directory.glob("*.json"):
        try:
            if old != keep and old.stat().st_mtime < cutoff:
                old.unlink()
        except OSError:
            pass


# ─── Reading (create-pr, committer) ──────────────────────────────────────────

def _land_pr():
    """land-pr.py beside this file, loaded as a module, for its read_record."""
    path = Path(__file__).resolve().with_name("land-pr.py")
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("clade_land_pr", path)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("clade_land_pr", module)
    spec.loader.exec_module(module)
    return module


def certify(repo: Path, head: str, allow_partial: bool = False) -> tuple[bool, str]:
    """Does the saved record certify `head`? (yes or no, and why)."""
    path = record_path(repo, head)
    if path is None:
        return False, f"{repo} is not a git repository"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return False, f"no gate record for {head[:12]} (looked for {path})"
    except (OSError, ValueError) as exc:
        return False, f"unreadable gate record {path}: {exc}"
    if not isinstance(data, dict):
        return False, f"gate record {path} is not a JSON object"
    land_pr = _land_pr()
    if land_pr is None:
        return False, "land-pr.py is not beside gate_record.py, so no record can be read"
    rec = land_pr.read_record(data, allow_partial)
    if rec.head != head:
        return False, f"the record at {path} names {rec.head or 'no head'}, not {head[:12]}"
    if not rec.green:
        return False, f"the gate of {head[:12]} is red ({rec.why})"
    if not rec.certified:
        return False, f"the record does not certify {head[:12]}: {rec.why}"
    if rec.left_out:
        return False, (f"the record for {head[:12]} ran only some jobs (--job left out "
                       f"{', '.join(rec.left_out[:5])}); gate it with every job")
    return True, f"{head[:12]} is gated: {rec.why} ({path})"


def open_pr(repo: Path, remote: str, branch: str) -> tuple[str, str]:
    """('open', '#N url') | ('none', why) | ('unknown', why). gh only for a GitHub remote."""
    url = _git(repo, "remote", "get-url", remote)
    match = GITHUB_RE.search(url.stdout.strip()) if url.returncode == 0 else None
    if not match:
        return "none", f"'{remote}' is not a GitHub remote"
    gh = shutil.which("gh")
    if not gh:
        return "unknown", "gh is not installed"
    slug = f"{match.group(1)}/{match.group(2)}"
    try:
        out = subprocess.run([gh, "pr", "list", "--repo", slug, "--head", branch, "--state", "open",
                              "--json", "number,url", "--limit", "5"], cwd=str(repo), capture_output=True,
                             text=True, timeout=20, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return "unknown", f"gh pr list failed: {exc}"
    if out.returncode != 0:
        return "unknown", f"gh pr list failed: {(out.stderr or out.stdout).strip()[-200:]}"
    try:
        rows = json.loads(out.stdout or "[]")
    except ValueError:
        return "unknown", "gh pr list printed no JSON"
    rows = [r for r in rows if isinstance(r, dict) and isinstance(r.get("number"), int)] \
        if isinstance(rows, list) else []
    if not rows:
        return "none", f"no open pull request has head '{branch}' on {slug}"
    first = min(rows, key=lambda r: r["number"])
    return "open", f"#{first['number']} {first.get('url') or ''}".rstrip()


def has_workflows(repo: Path) -> bool:
    """Does the checkout define GitHub Actions workflows, the CI an open PR would start?"""
    top = _git(repo, "rev-parse", "--show-toplevel")
    wf = Path(top.stdout.strip()) / ".github" / "workflows" if top.returncode == 0 else None
    return bool(wf and wf.is_dir() and any(p.suffix in (".yml", ".yaml") for p in wf.iterdir()))


def push_check(repo: Path, remote: str, branch: str) -> tuple[int, str]:
    head = head_of(repo)
    if head is None or not has_workflows(repo):
        return 0, ""
    ok, why = certify(repo, head)
    if ok:
        return 0, ""
    state, detail = open_pr(repo, remote, branch)
    if state == "none":
        return 0, ""
    if state == "unknown":
        return 0, (f"Pushing without knowing whether '{branch}' has an open pull request ({detail}). If it has "
                   f"one, its hosted CI now runs on {head[:12]}, which is not gated: {why}.")
    path = record_path(repo, head)
    return EXIT_HOLD, (
        f"Not pushed: '{branch}' has open pull request {detail}, and {why}. This push would start that "
        f"PR's hosted CI on an ungated head. The commit is kept.\n"
        f"  Gate it: {GATE_CMD}   (saves the record to {path})\n"
        f"  then push: git push {remote} HEAD:refs/heads/{branch}\n"
        f"  Or push it ungated on purpose: {ESCAPE_PUSH}")


# ─── CLI ─────────────────────────────────────────────────────────────────────

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="The local gate's record for one commit.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("path", "check", "push-check"):
        p = sub.add_parser(name)
        p.add_argument("--repo", type=Path, default=Path.cwd())
        if name == "push-check":
            p.add_argument("--branch", required=True)
            p.add_argument("--remote", default="origin")
        else:
            p.add_argument("--head", help="full commit SHA or unique prefix (default HEAD)")
        if name == "check":
            p.add_argument("--allow-partial", action="store_true",
                           help="accept a PARTIAL verdict whose lanes are proven elsewhere")
    args = ap.parse_args(argv)
    repo = args.repo.resolve()
    if args.cmd == "push-check":
        code, message = push_check(repo, args.remote, args.branch)
        if message:
            print(message, file=sys.stderr)
        return code
    head = head_of(repo) if args.head is None else resolve_head(repo, args.head)
    if not head:
        print(f"gate_record: no unique commit for {args.head!r} at {repo}", file=sys.stderr)
        return 1
    if args.cmd == "path":
        path = record_path(repo, head)
        print(path if path else "")
        return 0 if path else 1
    ok, why = certify(repo, head, args.allow_partial)
    if ok:
        print(f"gate_record: {why}")
        return 0
    print(f"gate_record: not gated: {why}.\n"
          f"  Gate it on a clean checkout of {head[:12]}: {GATE_CMD}\n"
          "  Opening or updating the PR anyway starts its hosted CI on an ungated head: do that only when the "
          "owner asked for the hosted run to be the gate (create-pr --ungated).", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
