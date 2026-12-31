#!/usr/bin/env python3
"""
mainline-ci.py — the post-merge runner: test every new main tree, find the merge that broke it.

The other half of "Merge, then test: no queue, no re-gate" (configs/CLAUDE.md).
PRs merge on the gate of their own head (land-pr.py) without re-gating when main
moves, so main can carry a combination no presubmit ran. This runner closes
that: each tick tests the default branch's tree once, and a red tree is traced
to the first-parent merge that turned it red, so the fix goes forward.

Usage
-----
    mainline-ci.py tick   [--repo .] [--gate CMD] [--max-probes 6] [--blockers FILE]
                          [--github-status CONTEXT]
    mainline-ci.py status [--repo .] [--fresh-hours 36] [--json]
    mainline-ci.py --self-test

One tick:
  1. Takes <state>/lock; another run holding it exits 75 (EX_TEMPFAIL), which a
     timer reads as "next tick". <state> defaults to <git common dir>/clade-mainline.
  2. Fetches the default branch. Its tree equal to the newest record's: exit 0,
     nothing run. A red tree is tested once, not every tick.
  3. Runs the gate (default `python3 <this dir>/ci-local.py --json`) in the
     dedicated worktree <state>/worktree, reset to that commit and cleaned.
     Green is exit 0 and, when the output is ci-local JSON, a verdict other than
     fail or none (nothing ran is not green). ci-local's own exit 2 (nothing
     failed; partial, flaky or none) is classed by that verdict: partial is
     green here (the hosted run proves its lanes), flaky is flaky, none is red.
     A run whose JSON lists a step that failed and passed on its rerun is
     `flaky`, exit 3, under either verdict: ci-local calls a run with an
     unproven lane as well partial.
     A run stopped by a time limit, a step's or this gate's own --timeout, with
     no failed test shown by then is `unproven`, exit 5: it says nothing about the
     commit. It is not green, and it is not red either: no rerun, no bisect, no
     blocker, nobody named, and like every tree it is not tried again. A real
     failure beside it is red as ever. (ci-local --json prints at its end only, so
     of a run that --timeout stopped nothing is seen, a failure neither.)
  4. Red: runs it once more. Nothing failed then: `flaky`, exit 3, no bisect: a
     failure nobody explained, never a culprit. Out of time then: still red.
  5. Still red: bisects the first-parent commits after the newest green record
     (the merges, never a side branch's own commits), at most --max-probes gate
     runs (log2 n are needed). Then gates the pair it ended on again, back to
     back: a failure outside the tree (a download, a service, the host) can
     start or stop between runs that are minutes or hours apart, so a culprit
     is named only if the commit before it passes and it is red now, on a step
     that is red at the head when the head names any. Passes is green, or flaky
     on other steps than those. Writes
     red/<sha8>.json naming the culprit, or `unbisected` with the reason: no
     green record, a green record that is not an ancestor, a head that is the
     last green commit itself, the probe budget spent, a run of the search that
     a time limit stopped, a pair that did not reproduce, or one that fails
     otherwise than the head. Rewritten after every probe, so a killed run leaves its
     evidence. With --blockers, appends one line there. Exit 1.
Each tick appends its record to history.jsonl and replaces latest.json
atomically: {kind, head, tree, status, exit, summary, started, ended, seconds, log},
and, when there are any, `failed`, `flaky` and `timed_out`: the steps that failed, the ones ci-local passed only
on their rerun, and the ones only a time limit stopped.

With --github-status CONTEXT a tick also posts each tested head's outcome as a
GitHub commit status under that context, through the `gh` CLI, so a red main
shows on the forge and not only in these records: `pending` when the gate
starts, `success` for green, `failure` for red or flaky, then `failure` again
naming the culprit or why there is none once the bisect ends; a run that is not
proven, and a git failure mid-run, turn the `pending` into `error`. The
repository is the one --remote's URL names (`gh repo view <url>`), the remote the tick fetched. A head whose
tree was already tested gets no status; the commit that tree was tested at
carries it. A post that fails is printed and never changes the exit code.

`status` answers the question a narrowed presubmit asks: was main green
recently? It exits 0 when a green record is younger than --fresh-hours, falling
back through history past a red, flaky or unproven latest, and 1 otherwise. A red
main does not stop PRs from landing while that window holds; it stops narrowing
when the window closes.

Exit codes: 0 green or nothing to do, 1 red, 3 flaky, 4 git failed,
5 not proven (out of time), 75 locked.
A timer example: configs/templates/mainline-ci.{service,timer}.example.

POSIX only (fcntl). Stdlib only.
"""

from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import json
import math
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path
from typing import IO, Any

sys.dont_write_bytecode = True  # none beside an installed script
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ci_local_runner as runner  # noqa: E402

EXIT_RED = 1
EXIT_FLAKY = 3
EXIT_GIT = 4
EXIT_UNPROVEN = 5
EXIT_LOCKED = 75
STEP_LISTS = ("failed", "flaky", "timed_out")  # the steps a record names, by what became of them
DEFAULT_GATE = f"{shlex.quote(sys.executable)} {shlex.quote(str(Path(__file__).resolve().with_name('ci-local.py')))} --json"


class GitError(Exception):
    pass


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def git(repo: Path, *args: str, check: bool = True) -> str:
    out = subprocess.run(["git", *args], cwd=str(repo), capture_output=True, text=True, timeout=600)
    if check and out.returncode != 0:
        raise GitError(f"git {' '.join(args[:3])}: {out.stderr.strip()[-400:]}")
    return out.stdout.strip() if out.returncode == 0 else ""


# ─── Records ─────────────────────────────────────────────────────────────────

def read_history(state: Path) -> list[dict[str, Any]]:
    path = state / "history.jsonl"
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def newest_green(history: list[dict[str, Any]]) -> dict[str, Any] | None:
    for row in reversed(history):
        if row.get("status") == "green":
            return row
    return None


def write_atomic(path: Path, data: dict[str, Any]) -> None:
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def append_record(state: Path, record: dict[str, Any]) -> None:
    with (state / "history.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    write_atomic(state / "latest.json", record)


def take_lock(state: Path) -> IO[str] | None:
    fh = (state / "lock").open("a+")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        fh.close()
        return None
    return fh


# ─── One gate run ────────────────────────────────────────────────────────────

def step_names(steps: Any) -> list[str]:
    """ci-local's step entries by name, with the workflow: two workflows can each have a job Unit with a step
    test. A gate of the repository's own may print another shape: named as it stands."""
    if not steps:
        return []
    return [f"{s.get('job')} > {s.get('step')}" + (f" ({s['workflow']})" if s.get("workflow") else "")
            if isinstance(s, dict) else str(s)
            for s in (steps if isinstance(steps, list) else [steps])]


def summarize(output: str) -> tuple[str, str | None, dict[str, list[str]]]:
    """(one-line summary, and when the output is ci-local's JSON its verdict and its steps by name:
    those that failed, those only a rerun passed, and those only a time limit stopped)."""
    try:
        data = json.loads(output)
    except json.JSONDecodeError:
        data = None
    if isinstance(data, dict) and isinstance(data.get("verdict"), str):
        verdict = data["verdict"]
        entries = data.get("failed")
        steps = entries if isinstance(entries, list) else []
        slow = [s for s in steps if isinstance(s, dict) and s.get("time_limit_only")]
        failed = step_names([s for s in steps if s not in slow] if slow else entries)
        flaky, timed_out = step_names(data.get("flaky")), step_names(slow)
        stopped = f"out of time, with no failed test shown: {', '.join(timed_out)}" if timed_out else ""
        if stopped and not failed:
            text = stopped
        elif flaky and not failed:
            # The names come first: a commit status shows 140 characters.
            text = f"{len(flaky)} step{'s' * (len(flaky) > 1)} passed only on a second try: {', '.join(flaky)}"
        else:
            text = f"ci-local verdict {verdict}" + (f": {', '.join(failed)}" if failed else "")
            text += f"; {stopped}" if stopped else ""
        return text[:300], verdict, {"failed": failed, "flaky": flaky, "timed_out": timed_out}
    lines = [ln.strip() for ln in output.splitlines() if ln.strip()]
    return (lines[-1] if lines else "(no output)")[:300], None, {}


def run_gate(repo: Path, state: Path, sha: str, gate: str, timeout: int, role: str) -> dict[str, Any]:
    """Check sha out in the dedicated worktree, clean it, and run the gate there."""
    wt = state / "worktree"
    git(repo, "worktree", "prune")
    if (wt / ".git").exists():
        git(wt, "checkout", "-q", "--detach", "--force", sha)
        git(wt, "clean", "-qffdx")
    else:
        git(repo, "worktree", "add", "-q", "--detach", "--force", str(wt), sha)
    logs = state / "logs"
    logs.mkdir(exist_ok=True)
    log = logs / f"{sha[:8]}-{role}.log"
    started = time.monotonic()
    env = {**os.environ, "MAINLINE_CI_SHA": sha, "MAINLINE_CI_ROLE": role}
    cut = False
    try:
        out = subprocess.run(["bash", "-c", gate], cwd=str(wt), env=env, capture_output=True,
                             text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        code, stdout, stderr = out.returncode, out.stdout, out.stderr
    except subprocess.TimeoutExpired as exc:
        code, cut = 124, True
        stdout, stderr = (part.decode(errors="replace") if isinstance(part, bytes) else (part or "")
                          for part in (exc.stdout, exc.stderr))
    summary, verdict, steps = summarize(stdout)
    out_of_time = bool(steps.get("timed_out")) and not steps["failed"]
    if cut:
        summary = f"timed out after {timeout} s"
        out_of_time = not runner.shows_failure(stdout + "\n" + stderr)
        stderr = f"{stderr}\n{summary}".strip()
    log.write_text(stdout + ("\n--- stderr ---\n" + stderr if stderr else ""), encoding="utf-8")
    # ci-local exits 2 when nothing failed but its verdict is partial, flaky or
    # none; the verdict says which, so exit 2 alone is not red. Read as red, a
    # flaky run was rerun and bisected, and a partial one on every tick.
    not_green_only = code == 2 and verdict in ("partial", "flaky")
    if (code != 0 and not not_green_only) or verdict in ("fail", "none"):
        # Out of time is no answer. Read as red, a suite that needs longer than its limit was red
        # at every commit, and an innocent merge was named each time.
        status = "unproven" if out_of_time else "red"
    elif verdict == "flaky" or steps.get("flaky"):
        status = "flaky"
    else:
        status = "green"
    return {"sha": sha, "exit": code, "status": status, "summary": summary,
            **{k: v for k, v in steps.items() if v},
            "seconds": round(time.monotonic() - started, 1), "log": str(log)}


# ─── The culprit ─────────────────────────────────────────────────────────────

def subject(repo: Path, sha: str) -> str:
    return git(repo, "log", "-1", "--format=%s", sha, check=False)


def passes(run: dict[str, Any], broken: set[str]) -> bool:
    """Whether the broken steps pass here. A flaky run says so only when both name their
    steps and none is the same: a break that comes and goes is flaky too, and passing over it blames a
    later, innocent merge."""
    return run["status"] == "green" or (
        run["status"] == "flaky" and bool(broken and run.get("flaky")) and broken.isdisjoint(run["flaky"]))


def not_proven(*runs: dict[str, Any]) -> str:
    """Why these runs of the search give no answer; "" when each ran to its end."""
    return "; ".join(f"{r['sha'][:12]} is not proven: {r['summary']}" for r in runs if r["status"] == "unproven")


def bisect(repo: Path, state: Path, red: dict[str, Any], last_green: dict[str, Any] | None,
           args: argparse.Namespace) -> dict[str, Any]:
    head = red["head"]
    out: dict[str, Any] = {"head": head, "tree": red["tree"], "classification": "running", "reason": "",
                           "last_green": last_green.get("head") if last_green else None,
                           "culprit": None, "probes": [], "started": now()}
    path = state / "red" / f"{head[:8]}.json"
    path.parent.mkdir(exist_ok=True)

    def finish(classification: str, reason: str) -> dict[str, Any]:
        out.update(classification=classification, reason=reason, ended=now())
        write_atomic(path, out)
        return out

    if last_green is None:
        return finish("unbisected", "no green record in history to bisect from")
    good = str(last_green.get("head"))
    if subprocess.run(["git", "merge-base", "--is-ancestor", good, head], cwd=str(repo)).returncode != 0:
        return finish("unbisected", f"the last green {good[:12]} is not an ancestor of {head[:12]} (history rewritten?)")
    commits = git(repo, "rev-list", "--first-parent", "--reverse", f"{good}..{head}").split()
    out["candidates"] = len(commits)
    out["needed_probes"] = math.ceil(math.log2(len(commits))) if commits else 0
    if not commits:
        # Only the last green commit itself has nothing after it: main was moved back to
        # it. The same tree passed there before, so no commit in it is to blame.
        return finish("unbisected", f"{head[:12]} is the last green commit itself: the same tree passed "
                                    "before, so something outside the tree changed, or the gate flakes")
    broken = set(red.get("failed", []))
    evidence = ("sha", "exit", "status", *STEP_LISTS, "seconds", "log")
    lo, hi = -1, len(commits) - 1  # commits[lo] (or the last green) passes, commits[hi] fails
    while hi - lo > 1 and len(out["probes"]) < args.max_probes:
        mid = (lo + hi) // 2
        probe = run_gate(repo, state, commits[mid], args.gate, args.timeout, "probe")
        out["probes"].append({k: probe[k] for k in evidence if k in probe})
        write_atomic(path, out)
        if not_proven(probe):
            return finish("unbisected", not_proven(probe))
        if passes(probe, broken):
            lo = mid
        else:
            hi = mid
    out["range"] = [commits[lo] if lo >= 0 else good, commits[hi]] if commits else [good, head]
    if commits and hi - lo == 1:
        # The pair's two verdicts can be hours apart, and the red one may be the head's,
        # from before the bisect. Blamed on a merge, an outage that started or ended in
        # between names an innocent one, so gate both again, back to back.
        before = run_gate(repo, state, out["range"][0], args.gate, args.timeout, "confirm")
        after = run_gate(repo, state, commits[hi], args.gate, args.timeout, "confirm")
        out["confirm"] = [{k: r[k] for k in evidence if k in r} for r in (before, after)]
        if not_proven(before, after):
            return finish("unbisected", not_proven(before, after))
        # Red is not enough: it has to be the head's failure, or a merge is blamed for another one.
        shown = broken.intersection(after.get("failed", []))
        if after["status"] == "red" and broken and not shown:
            return finish("unbisected", f"{after['sha'][:12]} fails otherwise than {head[:12]}: "
                                        f"{', '.join(after.get('failed', [])) or 'no step named'} there, "
                                        f"{', '.join(sorted(broken))} at the head")
        if not passes(before, shown) or after["status"] != "red":
            return finish("unbisected", f"the pair did not reproduce: {before['sha'][:12]} is {before['status']} "
                                        f"and {after['sha'][:12]} {after['status']} now; something outside the "
                                        "tree changed between the runs, or one of them flakes")
        out["culprit"] = {"sha": commits[hi], "subject": subject(repo, commits[hi])}
        return finish("culprit", f"first red first-parent commit after {good[:12]}; the pair reproduced")
    return finish("unbisected", f"probe budget of {args.max_probes} spent with {hi - lo} commits left "
                                f"between {out['range'][0][:12]} and {out['range'][1][:12]}")


def note_blocker(path: Path, red: dict[str, Any], culprit: dict[str, Any], record: Path) -> None:
    who = culprit.get("culprit") or {}
    what = (f"culprit {who['sha'][:12]} {who.get('subject', '')}" if who
            else f"unbisected: {culprit.get('reason')}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(f"\n## Blocker {now()}\nmain is red at {red['head'][:12]} ({red['summary']}); {what}. "
                 f"Fix forward. Record: {record}\n")


# ─── Commit statuses ─────────────────────────────────────────────────────────

STATUS_DESCRIPTION_MAX = 140  # GitHub refuses a longer commit-status description


def warn(message: str) -> None:
    print(f"mainline-ci: {message}", file=sys.stderr)


class Forge:
    """Posts outcomes as GitHub commit statuses under one context. Inert without --github-status."""

    def __init__(self, repo: Path, context: str | None, remote: str) -> None:
        self.repo, self.context, self.remote = repo, context, remote
        self.slug: str | None = None  # owner/name, resolved on the first post

    def _gh(self, *args: str) -> str | None:
        try:
            out = subprocess.run(["gh", *args], cwd=str(self.repo), capture_output=True, text=True,
                                 timeout=60, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired) as exc:
            warn(f"gh {' '.join(args[:2])} did not run, nothing posted: {exc}")
            return None
        if out.returncode != 0:
            warn(f"gh {' '.join(args[:2])} failed, nothing posted: {out.stderr.strip()[-300:]}")
            return None
        return out.stdout

    def post(self, sha: str, state: str, description: str) -> None:
        if not self.context:
            return
        if self.slug is None:
            # The remote the tick fetched, not the one gh would pick (an `upstream` first).
            url = git(self.repo, "remote", "get-url", self.remote, check=False)
            raw = self._gh("repo", "view", *([url] if url else []), "--json", "nameWithOwner")
            try:
                self.slug = str(json.loads(raw).get("nameWithOwner") or "") if raw else ""
            except ValueError:
                self.slug = ""
            if not self.slug:
                warn("--github-status: gh named no GitHub repository for this checkout; no status is posted")
        if len(description) > STATUS_DESCRIPTION_MAX:
            description = description[:STATUS_DESCRIPTION_MAX - 1] + "…"
        if self.slug:
            self._gh("api", "--method", "POST", f"repos/{self.slug}/statuses/{sha}", "-f", f"state={state}",
                     "-f", f"context={self.context}", "-f", f"description={description}")


# ─── Commands ────────────────────────────────────────────────────────────────

def state_dir(repo: Path, explicit: str | None) -> Path:
    if explicit:
        path = Path(explicit)
    else:
        path = Path(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")) / "clade-mainline"
    path.mkdir(parents=True, exist_ok=True)
    return path


def default_branch(repo: Path, remote: str) -> str:
    ref = git(repo, "symbolic-ref", "-q", "--short", f"refs/remotes/{remote}/HEAD", check=False)
    return ref.split("/", 1)[1] if "/" in ref else "main"


def cmd_tick(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    state = state_dir(repo, args.state_dir)
    lock = take_lock(state)
    if lock is None:
        print("mainline-ci: another run holds the lock; the next tick asks again")
        return EXIT_LOCKED
    forge = Forge(repo, args.github_status, args.remote)
    pending = ""
    try:
        branch = args.branch or default_branch(repo, args.remote)
        git(repo, "fetch", "-q", args.remote, f"+refs/heads/{branch}:refs/remotes/{args.remote}/{branch}")
        sha = git(repo, "rev-parse", f"{args.remote}/{branch}^{{commit}}")
        tree = git(repo, "rev-parse", f"{sha}^{{tree}}")
        history = read_history(state)
        newest = history[-1] if history else None
        if newest and newest.get("tree") == tree:
            print(f"mainline-ci: tree of {sha[:12]} already tested ({newest.get('status')} at "
                  f"{str(newest.get('head'))[:12]}); nothing to run"
                  + (". It has NO RESULT: a time limit stopped it" if newest.get("status") == "unproven" else ""))
            return 0
        started = now()
        forge.post(sha, "pending", f"testing {sha[:12]}")
        pending = sha
        result = run_gate(repo, state, sha, args.gate, args.timeout, "head")
        record: dict[str, Any] = {"kind": "mainline", "head": sha, "tree": tree, "branch": branch,
                                  "status": result["status"], "exit": result["exit"], "summary": result["summary"],
                                  "started": started, "ended": now(), "seconds": result["seconds"],
                                  "log": result["log"], **{k: result[k] for k in STEP_LISTS if k in result}}
        if result["status"] == "red" and not args.no_rerun:
            rerun = run_gate(repo, state, sha, args.gate, args.timeout, "rerun")
            record["rerun"] = {k: rerun[k] for k in ("exit", "status", "summary", "log", "flaky", "timed_out") if k in rerun}
            if rerun["status"] not in ("red", "unproven"):  # out of time takes nothing back
                record["status"] = "flaky"
        record["ended"] = now()
        append_record(state, record)
        said = {"unproven": "not proven"}.get(record["status"], record["status"])
        print(f"mainline-ci: {sha[:12]} {said}: {record['summary']}")
        pending = ""
        if record["status"] == "green":
            forge.post(sha, "success", f"green: {record['summary']}")
            return 0
        if record["status"] == "unproven":
            print("mainline-ci: this tree has no result: not green, nobody named, and not tried again until main moves")
            forge.post(sha, "error", f"not proven: {record['summary']}")
            return EXIT_UNPROVEN
        if record["status"] == "flaky":
            how = f"flaky (red, then {record['rerun']['status']} on the rerun)" if "rerun" in record else "flaky"
            print(f"mainline-ci: {how}: not green; no bisect")
            forge.post(sha, "failure", f"{how}: {record['summary']}")
            return EXIT_FLAKY
        forge.post(sha, "failure", f"red, bisecting: {record['summary']}")
        culprit = bisect(repo, state, record, newest_green(history), args)
        red_path = state / "red" / f"{sha[:8]}.json"
        found = culprit.get("culprit")
        print(f"mainline-ci: {culprit['classification']}: "
              + (f"{found['sha'][:12]} {found['subject']}" if found else culprit["reason"])
              + f" ({len(culprit['probes'])} probe(s)); {red_path}")
        if args.blockers:
            note_blocker(Path(args.blockers), record, culprit, red_path)
        forge.post(sha, "failure", (f"red, culprit {found['sha'][:12]} {found['subject']}" if found
                                    else f"red, unbisected ({culprit['reason']})") + f": {record['summary']}")
        return EXIT_RED
    except GitError as exc:
        print(f"mainline-ci: {exc}", file=sys.stderr)
        if pending:
            forge.post(pending, "error", f"git failed: {exc}")
        return EXIT_GIT
    finally:
        lock.close()


def age_hours(stamp: str | None) -> float | None:
    try:
        when = dt.datetime.strptime(str(stamp), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
    except ValueError:
        return None
    return (dt.datetime.now(dt.timezone.utc) - when).total_seconds() / 3600


def cmd_status(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    history = read_history(state_dir(repo, args.state_dir))
    latest = history[-1] if history else None
    green = newest_green(history)
    age = age_hours(green.get("ended")) if green else None
    fresh = age is not None and age <= args.fresh_hours
    report = {
        "fresh": fresh, "fresh_hours": args.fresh_hours,
        "latest": {k: latest.get(k) for k in ("head", "status", "ended")} if latest else None,
        "green": {k: green.get(k) for k in ("head", "ended")} if green else None,
        "green_age_hours": round(age, 2) if age is not None else None,
        "fell_back": bool(latest and green and latest is not green),
    }
    if args.json:
        print(json.dumps(report))
    elif not history:
        print("mainline-ci: no record; main has never been tested here")
    elif green is None:
        print(f"mainline-ci: STALE: no green record (latest {latest and latest.get('status')})")
    else:
        lead = "FRESH" if fresh else "STALE"
        note = (f"; latest is {latest.get('status')} at {str(latest.get('head'))[:12]}, so this is the newest green"
                if report["fell_back"] and latest else "")
        age_text = f"{age:.1f} h" if age is not None else "an unreadable time"
        print(f"mainline-ci: {lead}: main green at {str(green.get('head'))[:12]} {age_text} ago "
              f"(window {args.fresh_hours:g} h){note}")
    return 0 if fresh else 1


def self_test() -> int:
    import merge_then_test_cases as cases

    return cases.run_all(cases.MAINLINE_CASES, Path(__file__).resolve())


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["--self-test"]:
        return self_test()
    ap = argparse.ArgumentParser(description="Post-merge runner: test each new main tree, bisect a red one.",
                                 epilog="Exit: 0 green/nothing to do, 1 red, 3 flaky, 4 git failed, "
                                        "5 not proven, 75 locked.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("tick", "status"):
        p = sub.add_parser(name)
        p.add_argument("--repo", default=".", help="a checkout of the repository (default: cwd)")
        p.add_argument("--state-dir", help="records and worktree (default <git common dir>/clade-mainline)")
    tick = sub.choices["tick"]
    tick.add_argument("--remote", default="origin")
    tick.add_argument("--branch", help="default: <remote>/HEAD, else main")
    tick.add_argument("--gate", default=os.environ.get("MAINLINE_CI_GATE", DEFAULT_GATE),
                      help="shell command run in the worktree (default: ci-local.py --json; env MAINLINE_CI_GATE)")
    tick.add_argument("--timeout", type=int, default=3 * 3600, help="seconds per gate run (default 10800)")
    tick.add_argument("--max-probes", type=int, default=6,
                      help="gate runs the bisect may spend, besides the two that confirm the pair it ends on "
                           "(default 6: 64 merges)")
    tick.add_argument("--no-rerun", action="store_true", help="a red run is red at once; no flaky check")
    tick.add_argument("--blockers", help="append one line per red tree to this file (e.g. .claude/blockers.md)")
    tick.add_argument("--github-status", metavar="CONTEXT",
                      help="post each tested head's outcome as a GitHub commit status under CONTEXT (needs gh)")
    status = sub.choices["status"]
    status.add_argument("--fresh-hours", type=float, default=36.0, help="green within this window (default 36)")
    status.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    return cmd_tick(args) if args.cmd == "tick" else cmd_status(args)


if __name__ == "__main__":
    sys.exit(main())
