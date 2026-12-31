#!/usr/bin/env python3
"""fast_run_fakes.py — stand-ins for the agent CLIs, gh, land-pr.py and ci-local.py.

Only the dispatcher's self-test (fast_run_selftest.py) runs these, as
`python3 -S fast_run_fakes.py <role> ...`, in a scratch repository with a bare
remote. Each role reads what to do from the scenario's script file
($FAKE_SCRIPT, {"agent"|"ci"|"land": {task key: [behaviour per call]}}, a list
per runtime allowed for agents) and records what it saw under $FAKE_STATE, so a
scenario can assert on the prompt a worker received, how many workers ran at
once, or which head a gate checked.

  agent   a worker: reads its brief on stdin, finds its owned file in it, and
          commits, stalls, rate-limits or reports BLOCKED as scripted
  gh      pr list | create | view, and the REST body edit (api PATCH .../pulls/N), over a JSON
          file instead of a forge; `pr edit` fails as gh 2.45 does on GitHub today
  land    land-pr.py's contract: refuses a red, stale or uncertified record (its
          exit codes), merges with `git merge-tree` (17 on a conflict) and squashes
          onto the remote's main. `exit:N[:said]` exits N without merging;
          `merge-then-exit:N[:said]` merges and still exits N (a 502 after the merge)
  ci      ci-local.py --json: a record for the checkout's HEAD with the scripted verdict.
          `fail:Tests/pytest+Lint/ruff` names the failing steps (plain `fail` is Tests ›
          pytest), `hold:N;<verdict>` waits like an agent's hold first, the key is
          `base` when the dispatcher gates a base commit (CLADE_FAST_RUN_BASE),
          `kill` dies by SIGKILL as the OOM killer kills a gate (the job wrapper
          records 137), and `ci --plain` is a configured gate command instead: one
          line, exit 0 or 1

Stdlib only; no network.
"""

from __future__ import annotations

import fcntl
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path


def world() -> Path:
    """The scenario directory: every fake runs inside one of its worktrees, so walk up to its marker.

    No environment variable is needed, so a daemon started the way a user starts one (whose
    jobs get the caller's environment, not the scenario's) still finds its fakes.
    """
    here = Path.cwd().absolute()
    for candidate in (here, *here.parents):
        if (candidate / "fake-world.json").is_file():
            return candidate
    sys.stderr.write(f"fake: no fake-world.json above {here}\n")
    sys.exit(93)


def state_dir() -> Path:
    path = world() / "fake"
    path.mkdir(parents=True, exist_ok=True)
    return path


def script() -> dict:
    path = world() / "script.json"
    return json.loads(path.read_text()) if path.is_file() else {}


def bump(name: str) -> int:
    """Increment a per-name call counter; returns this call's number (1-based)."""
    counter = state_dir() / f"{name}.count"
    with open(f"{counter}.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        n = int(counter.read_text()) + 1 if counter.exists() else 1
        counter.write_text(str(n))
    return n


def running(delta: int) -> int:
    """Add `delta` to the count of fake agents alive now; record and return the new count."""
    counter = state_dir() / "running.count"
    with open(f"{counter}.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        n = (int(counter.read_text()) if counter.exists() else 0) + delta
        counter.write_text(str(n))
        peak = state_dir() / "running.peak"
        if n > (int(peak.read_text()) if peak.exists() else 0):
            peak.write_text(str(n))
    return n


def behaviour(role: str, key: str, runtime: str = "", default: str = "ok") -> str:
    spec = script().get(role, {})
    entry = spec.get(key, spec.get("*"))
    if isinstance(entry, dict):
        entry = entry.get(runtime, entry.get("*"))
    if not entry:
        return default
    n = bump(f"{role}-{key}-{runtime}")
    return entry[min(n, len(entry)) - 1]


def record(name: str, data: dict) -> None:
    with open(state_dir() / f"{name}.jsonl", "a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        stream.write(json.dumps(data) + "\n")


def git(*args: str, cwd: str | None = None, check: bool = True) -> str:
    out = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if check and out.returncode:
        # Recorded, so the self-test can tell interference (a lock the dispatcher took in the
        # tree, say) from the behaviour a scenario scripted.
        record("git-failures", {"args": list(args), "stderr": out.stderr[-400:], "cwd": os.getcwd()})
        sys.stderr.write(f"fake: git {' '.join(args)} failed: {out.stderr}")
        sys.exit(90)
    return out.stdout.strip()


# ─── agent ────────────────────────────────────────────────────────────

def owned_file(prompt: str) -> str:
    lines = prompt.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("- Files you own."):
            return lines[i + 1].strip()[2:]
    sys.stderr.write("fake agent: the brief names no owned file\n")
    sys.exit(91)


def commit(paths: list[str], message: str) -> None:
    git("add", "--", *paths)
    git("commit", "-q", "-m", message)


def hold(key: str, seconds: str) -> bool:
    """Wait up to `seconds` (30 when empty) for fake/release-<key>; True when it appeared."""
    release = state_dir() / f"release-{key}"
    deadline = time.time() + float(seconds or 30)
    while time.time() < deadline and not release.exists():
        time.sleep(0.02)
    return release.exists()


def agent(argv: list[str]) -> int:
    runtime = argv[argv.index("--runtime") + 1]
    key = os.environ["CLADE_FAST_RUN_TASK"]
    prompt = sys.stdin.read()
    call = bump(f"calls-{key}")
    (state_dir() / "prompts").mkdir(exist_ok=True)
    (state_dir() / "prompts" / f"{key}-{call}.md").write_text(prompt)
    started = time.time()
    act = behaviour("agent", key, runtime)
    name, _, arg = act.partition(":")
    target = owned_file(prompt)
    shadow = Path(os.environ["CLADE_WORKER_SHADOW_DIR"])   # stands for the checkpoint hook's repository
    (shadow / "objects").mkdir(parents=True, exist_ok=True)
    (shadow / "HEAD").write_text("ref: refs/heads/main\n")
    report = Path(os.environ["CLADE_FAST_RUN_REPORT"])
    info = {"key": key, "runtime": runtime, "call": call, "act": act, "start": started,
            "task_id": os.environ.get("CLADE_WORKER_TASK_ID"), "nested": "CLAUDECODE" in os.environ,
            "cwd": os.getcwd(), "no_prompt": os.environ.get("GIT_TERMINAL_PROMPT")}
    rc = 0
    if name == "slow":
        time.sleep(float(arg))
        name = "ok"
    if name == "hold":
        # Wait (up to N s) until the scenario releases this task's worker by creating
        # fake/release-<key>, then do the work: `hold:N` commits as `ok` does, and
        # `hold:N;<act>` does <act>. A worker that must still be running at some point of
        # the scenario holds until then, however slowly a loaded host gets there.
        seconds, _, then = arg.partition(";")
        info["released"] = hold(key, seconds)
        name, _, arg = (then or "ok").partition(":")
    if name == "rendezvous":
        # Wait (up to 10 s) until `arg` fake agents are alive at once, then do the work. A
        # dispatcher that runs workers one at a time makes each wait out the 10 s alone.
        want, met = int(arg), False
        running(+1)
        deadline = time.time() + 10
        while time.time() < deadline and not met:
            met = running(0) >= want
            time.sleep(0.02)
        info["met"] = met
        name = "ok"
    if name == "fix-if":
        if arg not in prompt:
            report.write_text(f"the brief did not carry {arg!r}\n")
            info["missing"] = arg
            name = "nocommit"
        else:
            name = "ok"
    if name in ("ok", "clean-ok", "outside", "bad"):
        if name == "clean-ok" and Path("junk.txt").exists():
            Path("junk.txt").unlink()
        Path(target).parent.mkdir(parents=True, exist_ok=True)
        with open(target, "a") as stream:
            stream.write("bad\n" if name == "bad" else "good\n")
        paths = [target]
        if name == "outside":
            Path("other.txt").write_text("not mine\n")
            paths.append("other.txt")
        commit(paths, f"feat: {key} call {call}")
        report.write_text(f"wrote {target} ({name})\nverified by hand\n")
    elif name == "drop-outside":
        git("rm", "-q", "other.txt")
        git("commit", "-q", "-m", f"fix: {key} keeps to its own files")
        report.write_text("removed other.txt\n")
    elif name == "dirty":
        with open(target, "a") as stream:
            stream.write("good\n")
        Path("junk.txt").write_text("left behind\n")
    elif name == "merge-main":
        git("fetch", "-q", "origin", "main")
        git("merge", "-q", "-s", "ours", "--no-edit", "origin/main")
        report.write_text("merged origin/main, keeping this branch's content\n")
    elif name == "stall":
        time.sleep(float(arg or 120))
    elif name == "rate-limit":
        sys.stderr.write('API Error: 429 {"type":"error","error":{"type":"rate_limit_error"}}\n')
        rc = 1
    elif name == "auth":
        sys.stderr.write("Invalid API key · Please run /login\n")
        rc = 1
    elif name == "blocked":
        report.write_text(f"BLOCKED: {arg}\nI stopped here.\n")
    elif name == "decline":
        # Judges the failure not its own (red on the base too, say): reports why, commits nothing.
        report.write_text(f"{arg}\nNo code changes in this attempt.\n")
    elif name == "crash":
        sys.stderr.write("Traceback (most recent call last):\nRuntimeError: the fake agent crashed\n")
        rc = 2
    elif name != "nocommit":
        sys.stderr.write(f"fake agent: unknown behaviour {act}\n")
        rc = 92
    info["end"] = time.time()
    if act.startswith("rendezvous"):
        running(-1)
    record("agent-calls", info)
    return rc


# ─── gh ───────────────────────────────────────────────────────────────

class Forge:
    def __enter__(self) -> dict:
        self.path = state_dir() / "gh.json"
        self.lock = open(f"{self.path}.lock", "a")
        fcntl.flock(self.lock, fcntl.LOCK_EX)
        self.data = json.loads(self.path.read_text()) if self.path.exists() else {"next": 1, "prs": {}}
        return self.data

    def __exit__(self, kind, *_rest) -> None:
        if kind is None:
            self.path.write_text(json.dumps(self.data, indent=1))
        self.lock.close()


class MergeLock:
    """One land at a time pushes to main, as a forge merges one pull request at a time.

    Without it two lands at once both squash onto the same main, the second push is
    refused (exit 20), and the dispatcher waits 30 s to retry. On a Mac (2026-11-28)
    that made slots_cap_the_width take 33 to 36 s instead of about 6, and a second lost
    race would pass the scenario's 45 s.
    """

    def __enter__(self) -> None:
        self.lock = open(state_dir() / "merge.lock", "a")
        fcntl.flock(self.lock, fcntl.LOCK_EX)

    def __exit__(self, *_exc: object) -> None:
        self.lock.close()


def remote_head(branch: str) -> str | None:
    out = subprocess.run(["git", "--git-dir", str(world() / "remote.git"), "rev-parse", "--verify", "-q",
                          f"refs/heads/{branch}"], capture_output=True, text=True)
    return out.stdout.strip() or None


def view(pr: dict) -> dict:
    if pr["state"] == "OPEN":
        pr["headRefOid"] = remote_head(pr["head"]) or pr["headRefOid"]
    return {"number": pr["number"], "url": pr["url"], "state": pr["state"], "mergedAt": pr["mergedAt"],
            "headRefOid": pr["headRefOid"], "isDraft": False}


def flag(argv: list[str], name: str) -> str:
    return argv[argv.index(name) + 1]


def gh(argv: list[str]) -> int:
    if argv[:2] == ["pr", "list"]:
        with Forge() as forge:
            rows = [view(p) for p in forge["prs"].values() if p["head"] == flag(argv, "--head")]
        print(json.dumps(rows))
        return 0
    if argv[:2] == ["pr", "create"]:
        head = flag(argv, "--head")
        if not remote_head(head):
            sys.stderr.write(f"pull request create failed: no branch {head} on the remote\n")
            return 1
        with Forge() as forge:
            if any(p["head"] == head and p["state"] == "OPEN" for p in forge["prs"].values()):
                sys.stderr.write(f"a pull request for branch {head} already exists\n")
                return 1
            n = forge["next"]
            forge["next"] = n + 1
            forge["prs"][str(n)] = {"number": n, "url": f"https://example.invalid/pull/{n}", "state": "OPEN",
                                    "mergedAt": None, "head": head, "base": flag(argv, "--base"),
                                    "title": flag(argv, "--title"),
                                    "body": Path(flag(argv, "--body-file")).read_text(),
                                    "headRefOid": remote_head(head), "edits": 0}
        record("gh-calls", {"op": "create", "head": head, "number": n})
        print(f"https://example.invalid/pull/{n}")
        return 0
    if argv[:2] == ["pr", "edit"]:
        # What gh 2.45 answers to every `pr edit` since GitHub retired Projects (classic), read back from
        # `gh pr view N --json projectCards`. The engine must change a body without it.
        sys.stderr.write("GraphQL: Projects (classic) is being deprecated in favor of the new Projects experience, "
                         "see: https://github.blog/changelog/2024-05-23-sunset-notice-projects-classic/. "
                         "(repository.pullRequest.projectCards)\n")
        return 1
    if argv[:1] == ["api"]:
        # Only the call fast_run_git.edit_pr_body makes:
        #   api --method PATCH repos/{owner}/{repo}/pulls/N -F body=@FILE --silent
        prefix = "repos/{owner}/{repo}/pulls/"
        if (len(argv) != 7 or argv[1:3] != ["--method", "PATCH"] or not argv[3].startswith(prefix)
                or not argv[3][len(prefix):].isdigit() or argv[4] != "-F" or not argv[5].startswith("body=@")
                or argv[6] != "--silent"):
            sys.stderr.write(f"fake gh: unsupported api call {argv}\n")
            return 2
        with Forge() as forge:
            pr = forge["prs"].get(argv[3][len(prefix):])
            if pr is None:
                sys.stderr.write("gh: Not Found (HTTP 404)\n")
                return 1
            pr["body"] = Path(argv[5][len("body=@"):]).read_text()
            pr["edits"] += 1
        return 0
    if argv[:2] == ["pr", "view"]:
        with Forge() as forge:
            pr = forge["prs"].get(argv[2])
            if pr is None:
                sys.stderr.write(f"no pull request {argv[2]}\n")
                return 1
            out = view(pr)
        print(json.dumps(out))
        return 0
    sys.stderr.write(f"fake gh: unsupported {argv}\n")
    return 2


# ─── land ─────────────────────────────────────────────────────────────

def scripted_exit(spec: str) -> int:
    """`N` or `N:what the forge said`, printed as land-pr's last line; returns N."""
    code, _, said = spec.partition(":")
    print(f"land: {said}" if said else f"land: scripted exit {code}")
    return int(code)


def land(argv: list[str]) -> int:
    number, record_path, repo = argv[0], flag(argv, "--record"), flag(argv, "--repo")
    key = os.environ.get("CLADE_FAST_RUN_TASK", "")
    act = behaviour("land", key, default="merge")
    record("land-calls", {"key": key, "pr": number, "act": act, "argv": argv})
    if act.startswith("exit:"):
        return scripted_exit(act[len("exit:"):])
    with Forge() as forge:
        pr = forge["prs"].get(number)
        if pr is None or pr["state"] != "OPEN":
            print(f"land: PR #{number} is not open")
            return 10
        head = view(pr)["headRefOid"]
    rec = json.loads(Path(record_path).read_text())
    if rec.get("head") != head:
        print(f"land: the record names {rec.get('head')}, the PR head is {head}")
        return 15
    if "verdict" in rec:
        if rec.get("dirty") or rec.get("flaky"):
            return 16
        if rec["verdict"] == "partial" and "--allow-partial" not in argv:
            return 16
        if rec["verdict"] not in ("pass", "partial"):
            return 14
    elif rec.get("exit") != 0:
        return 14
    # A forge merges one pull request into main at a time; two lands at once here would both
    # squash onto the same main and the second push would be refused.
    with MergeLock():
        git("fetch", "-q", "origin", "main", cwd=repo)
        merged = subprocess.run(["git", "merge-tree", "--write-tree", "refs/remotes/origin/main", head],
                                cwd=repo, capture_output=True, text=True)
        if merged.returncode == 1:
            print(f"land: PR #{number} conflicts with the current main:\n{merged.stdout[-400:]}")
            return 17
        if merged.returncode:
            print(f"land: git merge-tree failed: {merged.stderr}")
            return 20
        tree = merged.stdout.split()[0]
        squash = git("commit-tree", tree, "-p", "refs/remotes/origin/main", "-m", f"{pr['title']} (#{number})", cwd=repo)
        pushed = subprocess.run(["git", "push", "-q", "origin", f"{squash}:refs/heads/main"], cwd=repo,
                                capture_output=True, text=True)
        if pushed.returncode:
            print(f"land: push to main failed: {pushed.stderr}")
            return 20
        with Forge() as forge:
            forge["prs"][number].update({"state": "MERGED", "mergedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                         "headRefOid": head, "squash": squash})
        print(f"land: merged PR #{number} as {squash[:12]}")
        if act.startswith("merge-then-exit:"):
            # The forge merged, but the call failed anyway: `gh pr merge` answering 502 after the
            # forge had accepted the merge. Only a later read of the pull request shows it merged.
            return scripted_exit(act[len("merge-then-exit:"):])
        return 0


# ─── ci ───────────────────────────────────────────────────────────────

def ci(argv: list[str]) -> int:
    base = os.environ.get("CLADE_FAST_RUN_BASE", "")
    key = "base" if base else os.environ.get("CLADE_FAST_RUN_TASK", "")
    act = behaviour("ci", key, default="pass")
    head = git("rev-parse", "HEAD")
    dirty = bool(git("status", "--porcelain"))
    record("ci-calls", {"key": key, "act": act, "head": head, "dirty": dirty, "cwd": os.getcwd(),
                        "nested": "CLAUDECODE" in os.environ, "argv": argv, "base": base or None,
                        "task": os.environ.get("CLADE_FAST_RUN_TASK")})
    if act.startswith("hold:"):
        seconds, _, act = act[len("hold:"):].partition(";")
        hold(key, seconds)
    act, _, steps = act.partition(":")
    if act == "kill":
        sys.stdout.flush()
        os.kill(os.getpid(), signal.SIGKILL)
    if "--plain" in argv:
        print(f"fake gate command: {act} on {head[:12]}")
        return 0 if act == "pass" else 1
    if act == "garbage":
        print("this is not JSON")
        return 1
    also_flaky = act == "partial-flaky"   # an unproven lane outranks the flaky step, which is listed beside it
    act = "partial" if also_flaky else act
    out = {"verdict": act, "head": head, "dirty": dirty, "passed": 3, "partial": act == "partial",
           "failed": [], "flaky": [], "unproven": [], "skipped": [], "skipped_unsafe": [], "seconds": 1.0}
    if act == "fail":
        failed: list[dict[str, object]] = []
        out["failed"] = failed
        for named in (steps or "Tests/pytest").split("+"):
            job, _, step = named.partition("/")
            failed.append({"job": job, "workflow": "ci.yml", "step": step, "exit_code": 1,
                           "first_exit": 1, "reason": None, "command": f"{step} -q",
                           "output_tail": f"E   AssertionError: boom in {job} {step}\n1 failed"})
    if act == "flaky" or also_flaky:
        out["flaky"] = [{"job": "Tests", "workflow": "ci.yml", "step": "pytest", "first_exit": 1,
                         "first_output_tail": "E   TimeoutError: flaked once"}]
    if act == "partial":
        out["unproven"] = [{"job": "macOS", "workflow": "ci.yml", "step": "build", "reason": "needs macOS"}]
    print(json.dumps(out))
    return {"pass": 0, "fail": 1}.get(act, 2)


ROLES = {"agent": agent, "gh": gh, "land": land, "ci": ci}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ROLES:
        sys.stderr.write(f"usage: fast_run_fakes.py {{{'|'.join(ROLES)}}} ...\n")
        sys.exit(2)
    sys.exit(ROLES[sys.argv[1]](sys.argv[2:]))
