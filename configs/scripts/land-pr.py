#!/usr/bin/env python3
"""
land-pr.py — merge a PR on the gate of its own head, into whatever main is now.

The rule (configs/CLAUDE.md, "Merge, then test: no queue, no re-gate"): a PR is
gated once, on its head. It merges when that record is green for the exact head
and the head merges cleanly into the CURRENT default branch. Main moving after
the gate is never a reason to gate again; a post-merge runner (mainline-ci.py)
tests every new main tree and traces a red one to the merge that broke it.

Measured in a private repository on 2026-11-10: each PR ran about three full
suites (its head, then re-gates after main moved) at 17 minutes each on a
14-worker host: one on its head, the rest re-gates after main moved.

Usage
-----
    land-pr.py <pr> --record gate.json        check, then merge
    land-pr.py <pr> --record gate.json --dry-run
    land-pr.py <pr> --method squash           override the repository's method
    land-pr.py --self-test

The record is either the tiny format

    {"head": "<sha>", "exit": 0, "summary": "...", "ended": "<ISO-8601>"}

(optional "dirty": true marks a run that tested more than the head), or the
JSON `ci-local.py --json` prints, which carries `head`, `dirty` and `verdict`:

    python3 ci-local.py --json > gate.json     # on a clean checkout of the PR head

Without --record it reads <git common dir>/clade-gate/<head sha>.json, where
ci-local.py saves every run's record (gate_record.py).

Checks, in order, each with its own exit code:

    10  the PR is not open             15  the record names another head
    11  the PR is a draft              16  the record does not certify the head
    12  the base is not the default        (dirty tree, PARTIAL without
        branch (stacks land bottom-up       --allow-partial, FLAKY, no verdict)
        through merge-pr)              17  the head conflicts with current main
    13  no gate record                 18  a required check of the head has not
                                            passed, or the forge refuses the merge
    14  the record is red              19  the forge never reported mergedAt
    20  git or gh failed               21  the merge method is not allowed
    22  the merge result fails `.claude/merge-check.sh`

A step that passed only on a rerun is exit 16 by name, whatever the verdict beside
it: ci-local calls a run PARTIAL when it also has an unproven lane, and
--allow-partial accepts the lanes, not the flake.

A record from `ci-local.py --job` is not the gate. Its `left_out` names the jobs
a plain run would have run or reported unproven. Until 2026-11-28 no record
named them: a run of 1 of Clade's 10 jobs, 7.7 s, certified a head. Such a record is exit 16, unless
--allow-narrowed is passed and `mainline-ci.py status` finds main green within
its window, the one condition under which configs/CLAUDE.md allows a narrowed
presubmit.

Before merging it runs the repository's own `.claude/merge-check.sh`, when the
merge result carries one, in a throwaway worktree of that result (both parents,
the tree merge-tree wrote). It is for properties of the WHOLE tree that two
individually green PRs can break together: a line cap, a byte ceiling, a count
of generated files. Each PR's gate tests its own head, so it cannot see them; on
2026-11-26 three such pairs kept Clade's main red for 2 h 44 min. Keep it to
seconds: it is not a second gate. The script gets LAND_PR_REPO (the checkout
land-pr was run from), LAND_PR_BASE and LAND_PR_HEAD.

It also names, as a warning and before merging, each path the merge changes on
the default branch that no commit of the branch's own touches. A branch's own
commits are its first-parent chain since the default branch, less merge commits
and commits whose patch the default branch already carries; what a merge brought
in (a stacked parent's commits) is not its own. The shape it catches: a stacked
parent squash-merged into main while the child still holds the parent's
commits. On 2026-11-26 such a child carried an earlier version of its parent's
docs/kimi.md paragraph, git applied it once through the squash and once through
the child's history, and the merge kept the paragraph twice; every gate passed.
It changes no exit code: a branch that merged another unlanded branch on purpose
is named too, so it is a prompt to diff those paths, not a refusal.

A conflict resolution is new code: it makes a new head, and that head needs its
own gate. The merge runs `gh pr merge --match-head-commit <sha>`, so a push
after the checks cannot land ungated. Branch protection is never bypassed: a
"require branches to be up to date" setting makes the forge refuse, and that
refusal is exit 18, reported as such.

The forge does not refuse everybody. Whoever may bypass a rule (an owner, an
administrator, a named team) is let past a required check, and `gh pr merge`
stops them only while the merge state reads BLOCKED: at UNKNOWN, as just after a
push or a move of main, it sends the merge (read in gh 2.45's source, merge.go).
So land-pr asks for the required checks of the exact head itself, from rulesets
and classic branch protection, and refuses with 18 when one is missing, running
or red; and it waits up to --state-wait seconds for the state to be known. It
has no flag to pass a rule: that is a person's `gh pr merge --admin`, with the
reason written into the pull request.

Stdlib only.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

EXIT_NOT_OPEN = 10
EXIT_DRAFT = 11
EXIT_WRONG_BASE = 12
EXIT_NO_RECORD = 13
EXIT_RED = 14
EXIT_HEAD_MISMATCH = 15
EXIT_UNCERTIFIED = 16
EXIT_CONFLICT = 17
EXIT_MERGE_FAILED = 18
EXIT_NOT_CONFIRMED = 19
EXIT_TOOL = 20
EXIT_METHOD = 21
EXIT_MERGE_CHECK = 22

MERGE_CHECK = ".claude/merge-check.sh"

PR_FIELDS = "number,state,isDraft,baseRefName,headRefName,headRefOid,mergedAt,url"
REPO_FIELDS = "defaultBranchRef,mergeCommitAllowed,squashMergeAllowed,rebaseMergeAllowed"


class Refusal(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


# ─── Tools ───────────────────────────────────────────────────────────────────

def run(cmd: list[str], cwd: Path, timeout: float = 300,
        env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, timeout=timeout,
                              env=env, stdin=subprocess.DEVNULL)
    except FileNotFoundError as exc:
        raise Refusal(EXIT_TOOL, f"{cmd[0]} not found: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise Refusal(EXIT_TOOL, f"{' '.join(cmd[:3])} timed out after {timeout} s") from exc


def gh_json(repo: Path, *args: str) -> dict:
    out = run(["gh", *args], repo)
    if out.returncode != 0:
        raise Refusal(EXIT_TOOL, f"gh {' '.join(args[:2])} failed: {out.stderr.strip()[-400:]}")
    try:
        data = json.loads(out.stdout)
    except json.JSONDecodeError as exc:
        raise Refusal(EXIT_TOOL, f"gh {' '.join(args[:2])} printed no JSON") from exc
    if not isinstance(data, dict):
        raise Refusal(EXIT_TOOL, f"gh {' '.join(args[:2])} printed {type(data).__name__}, not an object")
    return data


def api(repo: Path, path: str) -> Any:
    """A GET on this repository's REST path. Rules this plan does not have are none; any other failure is not."""
    out = run(["gh", "api", f"repos/{{owner}}/{{repo}}/{path}"], repo)
    if out.returncode != 0:
        if path.startswith("rules/") and "HTTP 403" in out.stderr and "Upgrade to GitHub" in out.stderr:
            return []
        raise Refusal(EXIT_TOOL, f"gh api {path} failed: {out.stderr.strip()[-400:]}")
    try:
        return json.loads(out.stdout)
    except json.JSONDecodeError as exc:
        raise Refusal(EXIT_TOOL, f"gh api {path} printed no JSON") from exc


def git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return run(["git", *args], repo)


# ─── The gate record ─────────────────────────────────────────────────────────

@dataclass
class Record:
    head: str | None
    green: bool
    certified: bool
    why: str
    # The jobs a plain ci-local run would run that this --job run left out.
    left_out: tuple[str, ...] = ()


def flaky_steps(raw: object) -> list[str]:
    """The record's flaky steps by name. Another shape than ci-local's is named as it stands."""
    return [f"{s.get('job')} > {s.get('step')}" + (f" ({s['workflow']})" if s.get("workflow") else "")
            if isinstance(s, dict) else str(s) for s in (raw if isinstance(raw, list) else [raw] if raw else [])]


def read_record(data: dict, allow_partial: bool) -> Record:
    """What a record says about one head: is it green, and does it certify that head alone?"""
    head = data.get("head") if isinstance(data.get("head"), str) else None
    if data.get("dirty"):
        return Record(head, True, False, "the run started on a dirty tree, so it did not test the head alone")
    if "verdict" in data:  # ci-local.py --json
        v = data.get("verdict")
        raw = data.get("left_out")
        # Anything but a list still names something left out: fail closed.
        left = tuple(str(n) for n in raw) if isinstance(raw, list) else ((str(raw),) if raw else ())
        flaky = flaky_steps(data.get("flaky"))
        # PARTIAL outranks FLAKY in ci-local's verdict and still lists the flaky steps. --allow-partial
        # answers for lanes proven elsewhere; nothing proves a step that failed here once.
        if v == "flaky" or (flaky and v in ("pass", "partial")):
            return Record(head, True, False, f"ci-local verdict {v}: passed only on a rerun: "
                                             f"{', '.join(flaky) or '(no step named)'}. The first failure is real: "
                                             "fix it and gate again; --allow-partial does not cover it")
        if v == "pass":
            return Record(head, True, True, "ci-local verdict pass", left)
        if v == "partial" and allow_partial:
            lanes = ", ".join(f"{u.get('job')} > {u.get('step') or '(job)'}" for u in data.get("unproven") or [])
            return Record(head, True, True, f"ci-local verdict partial, accepted by --allow-partial: {lanes}", left)
        if v == "partial":
            return Record(head, True, False, "ci-local verdict partial: unproven lanes; prove them, or "
                                             "pass --allow-partial if they are proven elsewhere")
        return Record(head, False, True, f"ci-local verdict {v}")
    code = data.get("exit")
    if not isinstance(code, int) or isinstance(code, bool):
        return Record(head, False, False, "the record carries neither a verdict nor an integer exit")
    if code != 0:
        return Record(head, False, True, f"exit {code}: {str(data.get('summary', ''))[:200]}")
    return Record(head, True, True, f"exit 0: {str(data.get('summary', ''))[:200]}")


def default_record_path(repo: Path, head: str) -> Path:
    out = git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if out.returncode != 0:
        raise Refusal(EXIT_TOOL, f"not a git repository: {repo}")
    return Path(out.stdout.strip()) / "clade-gate" / f"{head}.json"


# ─── The checks ──────────────────────────────────────────────────────────────

def fetch(repo: Path, remote: str, default: str, pr: dict) -> None:
    """The current default branch, and the PR head by sha, PR ref or branch name."""
    out = git(repo, "fetch", "-q", remote, f"+refs/heads/{default}:refs/remotes/{remote}/{default}")
    if out.returncode != 0:
        raise Refusal(EXIT_TOOL, f"git fetch {remote} {default} failed: {out.stderr.strip()[-400:]}")
    head = pr["headRefOid"]
    for ref in (head, f"refs/pull/{pr['number']}/head", f"refs/heads/{pr.get('headRefName') or ''}"):
        if git(repo, "cat-file", "-e", f"{head}^{{commit}}").returncode == 0:
            return
        git(repo, "fetch", "-q", remote, ref)
    if git(repo, "cat-file", "-e", f"{head}^{{commit}}").returncode != 0:
        raise Refusal(EXIT_TOOL, f"could not fetch the PR head {head} from {remote}")


def merges_cleanly(repo: Path, remote: str, default: str, head: str) -> str:
    """The tree the merge would produce; a conflict is a refusal."""
    out = git(repo, "merge-tree", "--write-tree", "--name-only", f"{remote}/{default}", head)
    if out.returncode == 1:
        # --name-only: the tree id, the conflicted paths, a blank line, then messages.
        files = []
        for line in out.stdout.splitlines()[1:]:
            if not line:
                break
            files.append(line)
        raise Refusal(EXIT_CONFLICT, f"{head[:12]} conflicts with {remote}/{default} ({', '.join(files[:8]) or 'see git merge-tree'}). "
                                     "Resolve it on the branch; the resolution is a new head and needs its own gate.")
    if out.returncode != 0:
        raise Refusal(EXIT_TOOL, f"git merge-tree failed (git >= 2.38 needed): {out.stderr.strip()[-300:]}")
    return out.stdout.split("\n", 1)[0].strip()


def foreign_paths(repo: Path, base_ref: str, head: str, tree: str) -> tuple[list[str], str | None]:
    """Paths the merge changes on base_ref that no commit of the branch's own touches.

    The branch's own commits: its first-parent chain not on base_ref, less merges and
    commits whose patch base_ref already carries (a squash of the same change). The
    second value names what could not be measured, else None."""
    def lines(*args: str) -> list[str] | None:
        out = git(repo, *args)
        return [ln for ln in out.stdout.splitlines() if ln.strip()] if out.returncode == 0 else None

    # --not marks everything base_ref reaches, through every parent: only the walk is first-parent.
    first_parent = lines("rev-list", "--first-parent", "--no-merges", head, "--not", base_ref)
    marked = lines("rev-list", "--cherry-mark", "--right-only", "--no-merges", f"{base_ref}...{head}")
    landed = lines("diff", "--name-only", "--no-renames", base_ref, tree)
    if first_parent is None or marked is None or landed is None:
        return [], "could not list the branch's own commits or the paths the merge changes"
    on_base = {ln[1:] for ln in marked if ln.startswith("=")}
    own = [sha for sha in first_parent if sha not in on_base]
    touched: set[str] = set()
    if own:
        names = lines("log", "--no-walk=unsorted", "--format=", "--name-only", "--no-renames", *own)
        if names is None:
            return [], "could not list the paths the branch's own commits touch"
        touched.update(names)
    return sorted(set(landed) - touched), None


def foreign_warning(repo: Path, base_ref: str, head: str, tree: str) -> str | None:
    """The warning to print before merging, or None when every landed path is the branch's own."""
    paths, unmeasured = foreign_paths(repo, base_ref, head, tree)
    if unmeasured:
        return f"not measured whether the merge changes paths no commit of the branch touches: {unmeasured}"
    if not paths:
        return None
    named = ", ".join(paths[:10]) + (f" and {len(paths) - 10} more" if len(paths) > 10 else "")
    return (f"the merge of {head[:12]} changes {len(paths)} path(s) on {base_ref} that no commit of the "
            f"branch's own touches: {named}. A stacked parent squash-merged into {base_ref} can leave its "
            f"commits on this branch, and the merge then applies its change twice (a duplicated block). "
            f"Diff these paths against {base_ref} before trusting the merge.")


def main_is_fresh(repo: Path) -> tuple[bool, str]:
    """Was main green within mainline-ci.py's window? The condition a narrowed gate needs."""
    script = Path(__file__).resolve().with_name("mainline-ci.py")
    out = run([sys.executable, str(script), "status", "--repo", str(repo)], repo, timeout=60)
    said = (out.stdout.strip() or out.stderr.strip())[-300:] or f"exit {out.returncode}"
    return out.returncode == 0, said


def merge_check(repo: Path, base_ref: str, head: str, tree: str, timeout: float) -> str:
    """Run the merge result's own `.claude/merge-check.sh` in a throwaway worktree of that result."""
    if git(repo, "cat-file", "-e", f"{tree}:{MERGE_CHECK}").returncode != 0:
        return f"no {MERGE_CHECK} in the merge result"
    base = git(repo, "rev-parse", "--verify", f"{base_ref}^{{commit}}").stdout.strip()
    ident = {**os.environ, "GIT_AUTHOR_NAME": "land-pr", "GIT_AUTHOR_EMAIL": "land-pr@localhost",
             "GIT_COMMITTER_NAME": "land-pr", "GIT_COMMITTER_EMAIL": "land-pr@localhost"}
    made = run(["git", "commit-tree", tree, "-p", base, "-p", head, "-m", "land-pr merge check"], repo, env=ident)
    if made.returncode != 0 or not base:
        raise Refusal(EXIT_TOOL, f"could not make the merge-result commit: {made.stderr.strip()[-300:]}")
    with tempfile.TemporaryDirectory(prefix="land-pr-check-") as tmp:
        tree_dir = Path(tmp) / "merged"
        add = git(repo, "worktree", "add", "--quiet", "--detach", str(tree_dir), made.stdout.strip())
        if add.returncode != 0:
            raise Refusal(EXIT_TOOL, f"git worktree add failed: {add.stderr.strip()[-300:]}")
        try:
            env = {**os.environ, "LAND_PR_REPO": str(repo), "LAND_PR_BASE": base, "LAND_PR_HEAD": head}
            # Its own session, so a timeout ends everything it started, not only bash.
            proc = subprocess.Popen(["bash", MERGE_CHECK], cwd=str(tree_dir), stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, env=env,
                                    start_new_session=True)
            try:
                output, _ = proc.communicate(timeout=timeout)
            except subprocess.TimeoutExpired as exc:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.communicate()
                raise Refusal(EXIT_MERGE_CHECK, f"{MERGE_CHECK} on the merge result timed out after {timeout:g} s") from exc
        finally:
            git(repo, "worktree", "remove", "--force", str(tree_dir))
            git(repo, "worktree", "prune")
    if proc.returncode != 0:
        tail = "\n".join(output.strip().splitlines()[-20:])
        raise Refusal(EXIT_MERGE_CHECK, f"{MERGE_CHECK} failed (exit {proc.returncode}) on the merge of {head[:12]} into "
                                        f"{base[:12]}: each side is green alone, together they are not. Fix forward on "
                                        f"the branch; the fix is a new head and needs its own gate.\n{tail}")
    return f"{MERGE_CHECK} passed on the merge result"


# ─── What the forge requires ─────────────────────────────────────────────────

def required_checks(repo: Path, branch: str) -> list[tuple[str, int | None]]:
    """(name, app id or None) of every check a merge into `branch` requires: rulesets, then classic protection."""
    name = quote(branch, safe="")
    found: dict[tuple[str, int | None], None] = {}
    for rule in api(repo, f"rules/branches/{name}?per_page=100"):
        if rule.get("type") == "required_status_checks":
            for c in rule["parameters"]["required_status_checks"]:
                found[(c["context"], c.get("integration_id"))] = None
    classic = (api(repo, f"branches/{name}").get("protection") or {}).get("required_status_checks") or {}
    checks = classic.get("checks") or [{"context": c} for c in classic.get("contexts") or []]
    for c in checks:
        app = c.get("app_id")
        found[(c["context"], app if app and app > 0 else None)] = None      # -1 is "any app"
    return list(found)


def check_state(repo: Path, head: str, name: str, app: int | None) -> str:
    """'passed', or how this check stands on this commit: its newest run, and a commit status of the same name too."""
    runs = [r for r in api(repo, f"commits/{head}/check-runs?check_name={quote(name, safe='')}&per_page=100")["check_runs"]
            if app is None or (r.get("app") or {}).get("id") == app]
    if runs:
        last = max(runs, key=lambda r: r["id"])
        if last.get("status") != "completed":
            return "still running"
        if last.get("conclusion") not in ("success", "neutral", "skipped"):
            return str(last.get("conclusion"))
    # A commit status does not say which app wrote it; if that matters, the forge's own refusal still stands.
    for status in api(repo, f"commits/{head}/status?per_page=100")["statuses"]:
        if status["context"] == name:
            return "passed" if status["state"] == "success" else str(status["state"])
    return "passed" if runs else "no run on this commit"


def forge_allows(repo: Path, number: int, branch: str, head: str, state_wait: float) -> str:
    """Refuse what the forge refuses to a person who may not bypass its rules, whoever runs this."""
    required = required_checks(repo, branch)
    states = [(name, check_state(repo, head, name, app)) for name, app in required]
    waiting = [f"{name}: {state}" for name, state in states if state != "passed"]
    if waiting:
        raise Refusal(EXIT_MERGE_FAILED, f"required check(s) of {head[:12]} have not passed ({'; '.join(waiting)}). A check "
                                         "that never ran starts with a push, or by closing and reopening the pull request")
    deadline = time.monotonic() + state_wait
    while (state := gh_json(repo, "pr", "view", str(number), "--json", "mergeStateStatus").get("mergeStateStatus")) == "UNKNOWN":
        if time.monotonic() >= deadline:
            break
        time.sleep(2)
    if state not in ("CLEAN", "UNSTABLE", "HAS_HOOKS"):      # UNSTABLE: a check that is not required is red or running
        raise Refusal(EXIT_MERGE_FAILED, f"the forge calls PR #{number} {state}; it merges only CLEAN, UNSTABLE or HAS_HOOKS "
                                         f"(BLOCKED or BEHIND: a review, an open conversation or an update {branch} asks for; "
                                         "UNKNOWN: try again in a minute)")
    return f"required checks passed ({', '.join(name for name, _ in states)})" if states else "no required checks"


def choose_method(requested: str, repo_info: dict) -> str:
    allowed = [m for m, key in (("merge", "mergeCommitAllowed"), ("squash", "squashMergeAllowed"),
                                ("rebase", "rebaseMergeAllowed")) if repo_info.get(key)]
    if requested != "auto":
        if requested not in allowed:
            raise Refusal(EXIT_METHOD, f"--method {requested} is not allowed here; allowed: {', '.join(allowed) or 'none'}")
        return requested
    # Rebase replays commits, so its tree is not guaranteed to be the one
    # merge-tree checked; it is used only when asked for or the only method.
    for method in ("merge", "squash"):
        if method in allowed:
            return method
    if allowed:
        return allowed[0]
    raise Refusal(EXIT_METHOD, "the repository allows no merge method")


def land(args: argparse.Namespace) -> str:
    repo = Path(args.repo).resolve()
    pr = gh_json(repo, "pr", "view", str(args.pr), "--json", PR_FIELDS)
    if str(pr.get("state")).upper() != "OPEN":
        raise Refusal(EXIT_NOT_OPEN, f"PR #{pr.get('number')} is {pr.get('state')}, not open")
    if pr.get("isDraft"):
        raise Refusal(EXIT_DRAFT, f"PR #{pr.get('number')} is a draft")
    repo_info = gh_json(repo, "repo", "view", "--json", REPO_FIELDS)
    default = (repo_info.get("defaultBranchRef") or {}).get("name")
    if not default:
        raise Refusal(EXIT_TOOL, "gh repo view named no default branch")
    if pr.get("baseRefName") != default:
        raise Refusal(EXIT_WRONG_BASE, f"PR #{pr['number']} targets {pr.get('baseRefName')}, not {default}; "
                                       "a stacked PR lands bottom-up through merge-pr")
    head = pr.get("headRefOid") or ""

    path = Path(args.record) if args.record else default_record_path(repo, head)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise Refusal(EXIT_NO_RECORD, f"no gate record at {path}. Gate the head once: on a clean checkout of "
                                      f"{head[:12]}, run `python3 ci-local.py --json > {path}`") from exc
    except (OSError, json.JSONDecodeError) as exc:
        raise Refusal(EXIT_NO_RECORD, f"unreadable gate record {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise Refusal(EXIT_NO_RECORD, f"gate record {path} is not a JSON object")
    record = read_record(data, args.allow_partial)
    if record.head != head:
        raise Refusal(EXIT_HEAD_MISMATCH, f"the record is for {record.head or 'no head'}, the PR head is {head}. "
                                          "Gate the head the PR has now.")
    if not record.green:
        raise Refusal(EXIT_RED, f"the gate of {head[:12]} is red ({record.why})")
    if not record.certified:
        raise Refusal(EXIT_UNCERTIFIED, f"the record does not certify {head[:12]}: {record.why}")
    if record.left_out:
        left = len(record.left_out)
        names = ", ".join(record.left_out[:5]) + (f" and {left - 5} more" if left > 5 else "")
        if not args.allow_narrowed:
            raise Refusal(EXIT_UNCERTIFIED, f"the record ran only the jobs `ci-local.py --job` named, and left out "
                                            f"{left} job(s) a plain run covers ({names}). Gate {head[:12]} with "
                                            "every job, or pass --allow-narrowed while main is fresh green")
        fresh, said = main_is_fresh(repo)
        if not fresh:
            raise Refusal(EXIT_UNCERTIFIED, f"--allow-narrowed needs main green within its window, and "
                                            f"mainline-ci.py status says: {said}")
        record.why += f", narrowed ({left} job(s) left out; {said})"

    fetch(repo, args.remote, default, pr)
    tree = merges_cleanly(repo, args.remote, default, head)
    foreign = foreign_warning(repo, f"{args.remote}/{default}", head, tree)
    if foreign:
        print(f"land-pr: warning: {foreign}", file=sys.stderr)
    checked = merge_check(repo, f"{args.remote}/{default}", head, tree, args.merge_check_timeout)
    method = choose_method(args.method, repo_info)
    allowed = forge_allows(repo, pr["number"], default, head, args.state_wait)
    plan = (f"PR #{pr['number']} head {head[:12]}: gate green ({record.why}); merges cleanly into "
            f"{args.remote}/{default}; {checked}; {allowed}" + ("; see the warning above" if foreign else ""))
    if args.dry_run:
        return f"would merge ({method}): {plan}"

    out = run(["gh", "pr", "merge", str(pr["number"]), f"--{method}", "--match-head-commit", head], repo)
    if out.returncode != 0:
        raise Refusal(EXIT_MERGE_FAILED, f"gh pr merge refused: {(out.stderr or out.stdout).strip()[-500:]}. If branch "
                                         "protection requires up-to-date branches, that setting is the re-gate this "
                                         "rule removes (configs/CLAUDE.md).")
    deadline = time.monotonic() + args.confirm_wait
    while True:
        after = gh_json(repo, "pr", "view", str(pr["number"]), "--json", "mergedAt,state")
        merged_at = after.get("mergedAt")
        if merged_at or time.monotonic() >= deadline:
            break
        time.sleep(2)
    if not merged_at:
        raise Refusal(EXIT_NOT_CONFIRMED, f"gh pr merge returned 0 but PR #{pr['number']} reports state "
                                          f"{after.get('state')} with no mergedAt (queued or auto-merge?)")
    return f"merged ({method}) at {merged_at}: {plan}"


# ─── CLI ─────────────────────────────────────────────────────────────────────

def self_test() -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import merge_then_test_cases as cases

    return cases.run_all(cases.LAND_CASES, Path(__file__).resolve())


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["--self-test"]:
        return self_test()
    ap = argparse.ArgumentParser(description="Merge a PR on the gate of its own head, into the current main.",
                                 epilog="Exit codes 10-22 name each refusal; see the module docstring.")
    ap.add_argument("pr", help="PR number or URL")
    ap.add_argument("--record", help="gate record JSON (default <git common dir>/clade-gate/<head>.json)")
    ap.add_argument("--repo", default=".", help="local checkout of the repository (default: cwd)")
    ap.add_argument("--remote", default="origin")
    ap.add_argument("--method", choices=("auto", "merge", "squash", "rebase"), default="auto",
                    help="auto: merge commits when allowed, else squash, else the only allowed method")
    ap.add_argument("--allow-partial", action="store_true",
                    help="accept a ci-local PARTIAL verdict; its unproven lanes must be proven elsewhere "
                         "(a step that passed only on a rerun is still refused)")
    ap.add_argument("--allow-narrowed", action="store_true",
                    help="accept a ci-local --job record that left jobs out, while mainline-ci.py status "
                         "finds main green within its window")
    ap.add_argument("--dry-run", action="store_true", help="run every check, merge nothing")
    ap.add_argument("--merge-check-timeout", type=float, default=600.0,
                    help=f"seconds {MERGE_CHECK} may take on the merge result (default 600)")
    ap.add_argument("--state-wait", type=float, default=45.0,
                    help="seconds to wait while the forge's merge state is UNKNOWN (default 45)")
    ap.add_argument("--confirm-wait", type=float, default=20.0,
                    help="seconds to wait for the forge to report mergedAt (default 20)")
    args = ap.parse_args(argv)
    try:
        print(f"land-pr: {land(args)}")
        return 0
    except Refusal as exc:
        print(f"land-pr: refused ({exc.code}): {exc}", file=sys.stderr)
        return exc.code


if __name__ == "__main__":
    sys.exit(main())
