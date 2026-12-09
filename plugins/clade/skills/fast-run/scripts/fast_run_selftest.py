#!/usr/bin/env python3
"""fast_run_selftest.py — the fast-run dispatcher's self-test.

fast-run.py and every fast_run_*.py module run this when given the self-test
flag, so a mutation in any one of them is judged by the whole suite
(orchestrator/tests/can_fire/fast_run.py holds those mutations).

Each scenario builds a scratch repository with a bare remote and runs a real
dispatcher over it: real git, worktrees, ledger guards, jobs and liveness, with
fast_run_fakes.py standing in for the agent CLIs, gh, land-pr.py and
ci-local.py. Scenarios run at once; the first failure stops the others (they
report SKIP), so a broken guard turns red in seconds. Nothing touches the
network, the owner's git config, ~/.clade, or systemd (the daemon scenario runs
it with CLADE_FAST_RUN_SCOPES=0), and no scenario waits on this host's memory or
load: every dispatcher measures a fixed host instead (the daemon `unblock`
starts gets one through CLADE_FAST_RUN_FIXED_HOST), and the admission gates are
checked against fixed hosts of their own. Nor does a check time this host: it
reads the dispatcher's own record. The waits left on this host's clock allow far
more than a busy host needs: a limit on a whole run only catches a hang and
stretches on a loaded host (hang_guard), a TERM has 3 s to stop a job that the
KILL would stop at 10, and two workers have 10 s to meet.

    python3 fast-run.py <the self-test flag> [--only NAME,NAME] [--keep]

Stdlib only.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Iterator, Sequence

HERE = Path(__file__).absolute().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import fast_run_agents as agents  # noqa: E402
import fast_run_engine as engines  # noqa: E402
import fast_run_git as gitops  # noqa: E402
import fast_run_ledger as ledgers  # noqa: E402
import fast_run_plan as plans  # noqa: E402
import fast_run_procs as procs  # noqa: E402

FAKES = HERE / "fast_run_fakes.py"
GIB = 1024 ** 3
ABORT = threading.Event()
HOST = {"mem_available": 64 * GIB, "cgroup_room": None, "load_per_cpu": 0.1}
# What the daemon `unblock` starts measures instead of this host (CLADE_FAST_RUN_FIXED_HOST).
# It measured this host until 2026-11-30, and the host twice held its verify past the
# scenario's 45 s: a load of 3.4 to 4.1 per CPU (2026-11-28, a 32-core host), then a cgroup
# cap of 4 GiB (`systemd-run -p MemoryMax=4G`, 2026-11-30), under which a verify job,
# estimated at 4 GiB, never fits. No host this runs on has 4096 GiB available, so a status
# that shows it proves the daemon measured this dict.
DAEMON_HOST = dict(HOST, mem_available=4096 * GIB)
SCENARIOS: list[Callable[[Path], None]] = []
CLI: Any = None


class Failure(AssertionError):
    pass


class Aborted(Exception):
    pass


def scenario(fn: Callable[[Path], None]) -> Callable[[Path], None]:
    SCENARIOS.append(fn)
    return fn


def check(condition: Any, message: str) -> None:
    if not condition:
        raise Failure(message)


def hang_guard(seconds: float) -> float:
    """A limit that only catches a hang: `seconds`, stretched up to 3 times on a loaded host.

    Every scenario runs at once, beside whatever else the host runs, and no check may time the
    host instead of the dispatcher. Measured 2026-12-01 on a 32-core host: with eight
    self-tests at once, the slowest scenario took 30 s at 3.3 to 4.6 per CPU, and about 50 s
    at 4.4 to 5.7, past 45 s; fixed limits of 15 s had already failed correct runs. The
    stretch starts at 2 per CPU, and a hang still fails within 135 s, inside the 180 s that
    test_self_tests_can_fire.py gives a whole self-test.
    """
    try:
        per_cpu = os.getloadavg()[0] / (os.cpu_count() or 1)
    except (AttributeError, OSError):   # no load average on this platform, or none readable
        per_cpu = 0.0
    return seconds * min(3.0, max(1.0, per_cpu / 2))


def refused(call: Callable[[], Any], *needles: str, kind: type[BaseException] = Exception) -> str:
    """Run `call`, require it to raise `kind` whose text holds every needle; return the text."""
    try:
        call()
    except kind as exc:
        text = str(exc)
        missing = [n for n in needles if n not in text]
        check(not missing, f"refused, but without {missing}: {text}")
        return text
    raise Failure(f"expected a refusal naming {needles}; it was accepted")


def sh(argv: Sequence[str | Path], cwd: Path | None = None, check_rc: bool = True) -> subprocess.CompletedProcess:
    out = subprocess.run([str(a) for a in argv], cwd=cwd, capture_output=True, text=True, timeout=120)
    if check_rc and out.returncode:
        raise Failure(f"{' '.join(map(str, argv))} failed: {out.stderr.strip()[-400:]}")
    return out


def load_cli() -> Any:
    spec = importlib.util.spec_from_file_location("fast_run_cli", HERE / "fast-run.py")
    if spec is None or spec.loader is None:
        raise Failure(f"cannot import {HERE / 'fast-run.py'}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def configure_env(root: Path) -> None:
    """Isolate git and the owner's private config; mark the parent as a Claude Code session."""
    gitconfig = root / "gitconfig"
    gitconfig.write_text("[user]\n\tname = fast-run self-test\n\temail = self-test@example.invalid\n"
                         "[init]\n\tdefaultBranch = main\n[commit]\n\tgpgsign = false\n"
                         "[advice]\n\tdetachedHead = false\n")
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY"):
        os.environ.pop(name, None)
    os.environ.update({"GIT_CONFIG_GLOBAL": str(gitconfig), "GIT_CONFIG_NOSYSTEM": "1",
                       "CLADE_FAST_RUN_CONFIG": str(root / "no-private-config.json"),
                       "CLADE_FAST_RUN_SCOPES": "0",
                       "CLADE_FAST_RUN_FIXED_HOST": json.dumps(DAEMON_HOST),
                       # A worker must never inherit this: a nested `claude -p` refuses to start.
                       "CLAUDECODE": "1",
                       # What this self-test sees when a dispatcher gates a base commit of this very
                       # repository: no job may pass it on, or every fake ci answers as the base.
                       "CLADE_FAST_RUN_BASE": "an outer run's base commit",
                       # And what it inherits inside a fast-run worker, whose brief runs this self-test.
                       # Every job sets its own; a mutant that skips that once wrote "wrote b.txt (ok)"
                       # into the real worker's report (2026-12-01). Now it can only reach this scratch dir.
                       "CLADE_FAST_RUN_REPORT": str(root / "outer-worker-report.md"),
                       "CLADE_FAST_RUN_RUN": "an outer run", "CLADE_FAST_RUN_TASK": "an outer task",
                       "CLADE_WORKER_TASK_ID": "an outer worker"})


# ─── A scenario's world ───────────────────────────────────────────────

class World:
    def __init__(self, root: Path, name: str):
        self.name = name
        self.dir = root / name
        self.dir.mkdir()
        (self.dir / "fake-world.json").write_text("{}")
        (self.dir / "script.json").write_text("{}")
        self.remote = self.dir / "remote.git"
        self.repo = self.dir / "repo"
        sh(["git", "init", "-q", "--bare", "-b", "main", self.remote])
        sh(["git", "init", "-q", "-b", "main", self.repo])
        (self.repo / "README.md").write_text(f"# {name}\n")
        (self.repo / "shared.txt").write_text("base\n")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "chore: start")
        self.git("remote", "add", "origin", str(self.remote))
        self.git("push", "-q", "-u", "origin", "main")
        self.git("remote", "set-head", "origin", "main")
        self.common = self.repo / ".git"

    def git(self, *args: str) -> str:
        return sh(["git", *args], cwd=self.repo).stdout.strip()

    def git_remote(self, *args: str) -> subprocess.CompletedProcess:
        return sh(["git", "--git-dir", self.remote, *args], check_rc=False)

    def commit_push(self, files: dict[str, str], message: str) -> None:
        self.git("fetch", "-q", "origin")
        self.git("merge", "-q", "--ff-only", "origin/main")
        for name, text in files.items():
            (self.repo / name).write_text(text)
        self.git("add", *files)
        self.git("commit", "-q", "-m", message)
        self.git("push", "-q", "origin", "main")

    def script(self, data: dict[str, Any]) -> None:
        (self.dir / "script.json").write_text(json.dumps(data))

    def env(self) -> dict[str, str]:
        return dict(os.environ)

    def settings(self, **over: Any) -> dict[str, Any]:
        fake = [sys.executable, "-S", str(FAKES)]
        base: dict[str, Any] = {"poll_seconds": 0.05, "stall_seconds": 30, "backoff_seconds": 0.01, "backoff_cap_seconds": 0.05,
                "rate_limit_cooldown_seconds": 60, "memory_floor_gib": 0, "max_attempts": 4,
                "worktree_root": str(self.dir / "wt"), "slots": {"claude": 2, "codex": 2, "kimi": 1},
                "commands": {r: [*fake, "agent", "--runtime", r] for r in plans.RUNTIMES}}
        base["commands"].update({"gh": [*fake, "gh"], "land": [*fake, "land"], "ci_local": [*fake, "ci"]})
        base.update(over)
        return base

    def plan(self, tasks: list[dict[str, Any]], plan_id: str | None = None, **settings: Any) -> Path:
        full = []
        for t in tasks:
            owns = t.get("owns", [f"{t['key']}.txt"])
            entry = {"key": t["key"], "title": t.get("title", f"feat({t['key']}): build {t['key']}"),
                     "description": t.get("description", f"Write {owns[0]}."),
                     "acceptance": t.get("acceptance", f"{owns[0]} has a line reading good"),
                     "depends_on": t.get("depends_on", []), "owns": owns,
                     "verify": t.get("verify", f"grep -qx good {owns[0]}")}
            entry.update({k: t[k] for k in ("runtime", "kind", "effort", "timeout_minutes", "priority") if k in t})
            full.append(entry)
        plan = {"plan_id": plan_id or f"st-{self.name}", "goal": f"self-test {self.name}", "tasks": full,
                "settings": self.settings(**settings)}
        path = self.dir / f"{plan['plan_id']}.json"
        path.write_text(json.dumps(plan, indent=1))
        return path

    def start(self, plan_path: Path, ledger: str = "local") -> Path:
        run_dir, _ = CLI.prepare_run(plan_path, self.repo, ledger_kind=ledger, env=self.env())
        return run_dir

    def engine(self, run_dir: Path, on_tick: Callable[[engines.Engine], None] | None = None,
               probe: Callable[[], dict[str, Any]] | None = None) -> engines.Engine:
        def tick(engine: engines.Engine) -> None:
            if ABORT.is_set():
                raise engines.StopRun()
            if on_tick:
                on_tick(engine)
        return engines.Engine(run_dir, env=self.env(), scopes=False, on_tick=tick,
                              probe=probe or (lambda: dict(HOST)))

    def run(self, run_dir: Path, *, on_tick=None,
            probe: Callable[[], dict[str, Any]] | None = None) -> engines.Engine:
        engine = self.engine(run_dir, on_tick, probe)
        seconds = hang_guard(45)
        rc = engine.run(deadline=time.time() + seconds)
        if ABORT.is_set():
            raise Aborted()
        check(rc == 0, f"the run did not finish within {seconds:.0f} s; phases {phases(engine)}; "
                       f"waiting for {waits(engine.state)}; "
                       f"last events {[e['event'] for e in events(run_dir)[-8:]]}")
        failures = self.jsonl("git-failures")
        check(not failures, f"a fake agent's own git command failed under the dispatcher: {failures[:2]}")
        return engine

    def remote_file(self, path: str) -> str | None:
        out = self.git_remote("show", f"main:{path}")
        return out.stdout if out.returncode == 0 else None

    def jsonl(self, name: str) -> list[dict[str, Any]]:
        path = self.dir / "fake" / f"{name}.jsonl"
        return [json.loads(x) for x in path.read_text().splitlines()] if path.is_file() else []

    def prompts(self, key: str) -> list[str]:
        folder = self.dir / "fake" / "prompts"
        found = sorted(folder.glob(f"{key}-*.md"), key=lambda p: int(p.stem.rsplit("-", 1)[1]))
        return [p.read_text() for p in found]

    def gh(self) -> dict[str, Any]:
        path = self.dir / "fake" / "gh.json"
        return json.loads(path.read_text()) if path.is_file() else {"prs": {}}

    def release(self, key: str) -> None:
        """Let task `key`'s worker scripted `hold:N` go on (fast_run_fakes.py)."""
        path = self.dir / "fake" / f"release-{key}"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()


def phases(engine: engines.Engine) -> dict[str, str]:
    return {k: t["phase"] for k, t in engine.state["tasks"].items()}


def waits(state: dict[str, Any]) -> dict[str, str]:
    """What each task waits for, where the engine recorded a reason (a load or memory hold, a backoff)."""
    return {k: t["waiting_for"] for k, t in state.get("tasks", {}).items() if t.get("waiting_for")}


def events(run_dir: Path) -> list[dict[str, Any]]:
    path = run_dir / "events.jsonl"
    return [json.loads(x) for x in path.read_text().splitlines()] if path.is_file() else []


def ledger_of(run_dir: Path) -> ledgers.LocalLedger:
    return ledgers.LocalLedger(run_dir / "ledger.json")


def ledger_task(run_dir: Path, engine: engines.Engine, key: str) -> dict[str, Any]:
    data = json.loads((run_dir / "ledger.json").read_text())
    return data["tasks"][engine.state["tasks"][key]["task_id"]]


def compile_plan() -> Callable[..., Any]:
    helper = ledgers.locate_helper()
    if helper is None:
        raise Failure("tasks.py (the /tasks helper) was not found next to this script")
    return ledgers.load_tasks_module(helper).compile_plan


# ─── End-to-end scenarios ─────────────────────────────────────────────

@scenario
def happy_path_with_a_dependency(root: Path) -> None:
    w = World(root, "happy")
    (w.repo / ".venv").mkdir()
    w.commit_push({"CLAUDE.md": '# test\n- Env bootstrap: echo "$CLADE_FAST_RUN_TASK" >> ../bootstrap.log\n'},
                  "docs: an env bootstrap line")
    run_dir = w.start(w.plan([{"key": "a"}, {"key": "b", "depends_on": ["a"]}]))
    e = w.run(run_dir)
    check(phases(e) == {"a": "merged", "b": "merged"}, f"phases {phases(e)}")
    check(w.remote_file("a.txt") == "good\n" and w.remote_file("b.txt") == "good\n", "main lacks the merged work")
    a, b = e.state["tasks"]["a"], e.state["tasks"]["b"]
    check(w.git_remote("cat-file", "-e", f"{b['base_sha']}:a.txt").returncode == 0,
          "b's worktree was cut before a merged: its base has no a.txt")
    log = [ev for ev in events(run_dir) if ev["event"] in ("merged", "launch")]
    check([(ev["task"], ev["event"]) for ev in log] == [("a", "launch"), ("a", "merged"), ("b", "launch"), ("b", "merged")],
          f"launch/merge order {[(ev['task'], ev['event']) for ev in log]}")
    boot = (Path(e.manifest["worktree_root"]) / e.run_id / "bootstrap.log").read_text().split()
    check(boot == ["a", "b"], f"the env bootstrap ran for {boot}, not once per task")
    check("/.venv" in (w.common / "info" / "exclude").read_text(), "the .venv link was not excluded")
    check(not Path(a["worktree"]).exists() and not Path(b["worktree"]).exists(), "worktrees were left behind")
    left = w.git_remote("for-each-ref", "--format=%(refname)", "refs/heads/fast-run").stdout.strip()
    check(not left, f"remote branches were left behind: {left}")
    prs = w.gh()["prs"]
    check(len(prs) == 2 and all(p["state"] == "MERGED" for p in prs.values()), f"pull requests {prs}")
    for pr in prs.values():
        body = pr["body"]
        check("Review depth: none" in body and "Could not verify: none" in body, f"PR body lacks the lines: {body}")
        check("- Gate: ci-local pass" in body, f"the PR body never got the gate's result: {body}")
        check(pr["title"].startswith("feat("), f"PR title {pr['title']}")
    states = {k: ledger_of(run_dir).show(t["task_id"])["state"] for k, t in e.state["tasks"].items()}
    check(states == {"a": "accepted", "b": "accepted"}, f"ledger states {states}")
    summary = (run_dir / "summary.md").read_text().splitlines()
    check(summary[2] == "**All 2 tasks merged. Nothing needed from you.**", f"the summary opens with {summary[:3]}")
    calls = w.jsonl("agent-calls")
    check(len(calls) == 2, f"{len(calls)} worker launches for 2 tasks")
    check(not any(c["nested"] for c in calls), "a worker inherited CLAUDECODE from the parent session")
    check(all((c["task_id"] or "").startswith(f"fast-run-{e.run_id}-") for c in calls),
          f"workers ran without CLADE_WORKER_TASK_ID: {[c['task_id'] for c in calls]}")
    check(all(c["no_prompt"] == "0" for c in calls), "a worker's git may wait on a terminal prompt")
    check(all(Path(c["cwd"]).name == c["key"] for c in calls), "a worker ran outside its own worktree")
    check(not any(c["nested"] for c in w.jsonl("ci-calls")), "the gate inherited CLAUDECODE")
    # test_fast_run.py parses gate_command and land_command with the real ci-local.py and
    # land-pr.py; this pins the dispatcher to those helpers, so a call site that builds its
    # own command line cannot stay green there.
    gate_argv = [c["argv"] for c in w.jsonl("ci-calls")]
    check(gate_argv == [engines.gate_command([])] * 2, f"the gate was called as {gate_argv}")
    for c in w.jsonl("land-calls"):
        t = e.state["tasks"][c["key"]]
        want = engines.land_command([], t["pr"], t["gate"]["record"], t["worktree"], e.remote, allow_partial=False)
        check(c["argv"] == want, f"land-pr was called as {c['argv']}, not {want}")
    check(len(w.jsonl("land-calls")) == 2, f"{len(w.jsonl('land-calls'))} land calls for 2 tasks")
    check(not (run_dir / "env.json").exists(), "the captured environment outlived the run")
    first = w.prompts("a")[0]
    check("grep -qx good a.txt" in first and "  - a.txt" in first, "the brief lacks the verify command or owns")


@scenario
def out_of_scope_commit_goes_back(root: Path) -> None:
    w = World(root, "scope")
    w.script({"agent": {"a": ["outside", "drop-outside"]}})
    run_dir = w.start(w.plan([{"key": "a"}]))
    e = w.run(run_dir)
    check(phases(e) == {"a": "merged"}, f"phases {phases(e)}")
    second = w.prompts("a")[1]
    check("outside the files you own: other.txt" in second, f"attempt 2's brief: {second[-900:]}")
    check(w.remote_file("other.txt") is None, "a file outside the task's owns reached main")
    check(e.state["tasks"]["a"]["attempt"] == 2, f"attempts {e.state['tasks']['a']['attempt']}")


@scenario
def dirty_tree_goes_back(root: Path) -> None:
    w = World(root, "dirty")
    w.script({"agent": {"a": ["dirty", "clean-ok"]}})
    e = w.run(w.start(w.plan([{"key": "a"}])))
    check(phases(e) == {"a": "merged"}, f"phases {phases(e)}")
    second = w.prompts("a")[1]
    check("the tree is not clean" in second and "junk.txt" in second, f"attempt 2's brief: {second[-900:]}")


@scenario
def no_commits_goes_back(root: Path) -> None:
    w = World(root, "nocommit")
    w.script({"agent": {"a": ["nocommit", "ok"]}})
    e = w.run(w.start(w.plan([{"key": "a"}])))
    check(phases(e) == {"a": "merged"}, f"phases {phases(e)}")
    check("no commits on top of origin/main" in w.prompts("a")[1], "attempt 2 was not told it committed nothing")


@scenario
def red_verify_goes_back_with_its_output(root: Path) -> None:
    w = World(root, "verify")
    w.script({"agent": {"a": ["bad", "fix-if:verify command in your worktree and it exited 1"]}})
    run_dir = w.start(w.plan([{"key": "a"}]))
    e = w.run(run_dir)
    check(phases(e) == {"a": "merged"}, f"phases {phases(e)}; calls {w.jsonl('agent-calls')}")
    check("$ grep -qx good a.txt" in w.prompts("a")[1], "attempt 2's brief does not quote the verify command")
    check(e.state["tasks"]["a"]["attempt"] == 2, f"attempts {e.state['tasks']['a']['attempt']}")


@scenario
def stalled_worker_is_stopped_and_continued(root: Path) -> None:
    """A worker silent for stall_seconds (1 s) is stopped by the stall check, not by its 9 s timeout.

    The kill reason is the proof: had the timeout come first, it would have named itself. Until
    2026-12-01 the scenario also had to end within 8 s of this host's clock, both attempts,
    verify, gate and land; a loaded host took 14.3 s, on an unchanged base too. That timed the
    host. Stopping a job on TERM, not on the KILL ten seconds later, is job_lifecycle's check.
    """
    w = World(root, "stall")
    w.script({"agent": {"a": ["stall:60", "ok"]}})
    e = w.run(w.start(w.plan([{"key": "a", "timeout_minutes": 0.15}], stall_seconds=1.0)))
    check(phases(e) == {"a": "merged"}, f"phases {phases(e)}")
    first = e.state["tasks"]["a"]["history"][0]
    check((first.get("kill") or "").startswith("stall:"), f"attempt 1 ended by {first.get('kill')}, not the stall check")
    check("was stopped (stall:" in w.prompts("a")[1], "attempt 2 was not told why attempt 1 stopped")


@scenario
def load_holds_verify_and_gate_never_workers(root: Path) -> None:
    """A load above max_load_per_cpu holds a verify job and a gate, and never a worker.

    The host reads 5 per CPU against a limit of 3. Each time a task waits on the load, the
    load drops so the run can go on, and once a verify job runs it rises again for the gate.
    So `held` names every phase the load held.
    """
    w = World(root, "load")
    host = dict(HOST, load_per_cpu=5.0)
    held: dict[str, str] = {}

    def tick(engine: engines.Engine) -> None:
        t = engine.state["tasks"]["a"]
        why = t.get("waiting_for") or ""
        if why.startswith("load:"):
            held.setdefault(t["phase"], why)
            host["load_per_cpu"] = 0.1
        elif (t.get("job") or {}).get("kind") == "verify":
            host["load_per_cpu"] = 5.0

    e = w.run(w.start(w.plan([{"key": "a"}], max_load_per_cpu=3.0)), on_tick=tick, probe=lambda: dict(host))
    check(phases(e) == {"a": "merged"}, f"phases {phases(e)}")
    check(set(held) == {"verifying", "gate_wait"},
          f"a load of 5 per CPU against a limit of 3 held {held or 'nothing'}; it must hold the verify "
          f"job and the gate, and never the worker")


@scenario
def rate_limit_moves_to_another_runtime_free(root: Path) -> None:
    w = World(root, "ratelimit")
    w.script({"agent": {"a": {"claude": ["rate-limit"], "codex": ["ok"]}}})
    run_dir = w.start(w.plan([{"key": "a"}], slots={"claude": 1, "codex": 1, "kimi": 0}))
    e = w.run(run_dir)
    t = e.state["tasks"]["a"]
    check(phases(e) == {"a": "merged"}, f"phases {phases(e)}")
    check([h["runtime"] for h in t["history"]] == ["claude", "codex"], f"runtimes {[h['runtime'] for h in t['history']]}")
    check(t["history"][0]["outcome"] == "rate-limited", f"attempt 1 outcome {t['history'][0]['outcome']}")
    check(t["attempt"] == 1, f"a rate limit spent an attempt: {t['attempt']} counted")
    # Counted from when the dispatcher saw the limit, not from the end of the scenario, which a
    # loaded host can reach more than 30 s later (2026-12-01).
    seen = datetime.fromisoformat(t["history"][0]["ended"]).timestamp()
    cooled = e.state["runtimes"]["claude"]["cooldown_until"] - seen
    check(cooled >= 59, f"claude was cooled down for {cooled:.0f} s after its rate limit, not the 60 s set")
    handoff = ledger_task(run_dir, e, "a")["metadata"].get("clade_handoff") or {}
    check(handoff.get("from", "").startswith("claude-") and handoff.get("to", "").startswith("codex-"),
          f"the ledger shows no claude → codex handoff: {handoff}")


@scenario
def red_and_flaky_gates_go_back(root: Path) -> None:
    w = World(root, "gate")
    w.script({"agent": {"a": ["ok", "fix-if:AssertionError: boom", "fix-if:TimeoutError: flaked once"]},
              "ci": {"a": ["fail", "flaky", "pass"]}})
    run_dir = w.start(w.plan([{"key": "a"}]))
    e = w.run(run_dir)
    check(phases(e) == {"a": "merged"}, f"phases {phases(e)}; calls {[c['act'] for c in w.jsonl('agent-calls')]}")
    prompts = w.prompts("a")
    check(len(prompts) == 3, f"{len(prompts)} attempts for a red, a flaky and a green gate")
    check("The repository gate is FAIL" in prompts[1], "attempt 2 was not told the gate failed")
    check("The repository gate is FLAKY" in prompts[2], "attempt 3 was not told the gate was flaky")
    heads = [c["head"] for c in w.jsonl("ci-calls") if c["key"] == "a"]
    check(len(heads) == 3 and len(set(heads)) == 3, f"the gate ran {len(heads)} times on {len(set(heads))} heads")
    # The red gate also gated a's base once (green: the brief above is what it always was); FLAKY never does.
    check([c["key"] for c in w.jsonl("ci-calls")].count("base") == 1, "the FAIL did not gate the base once")
    check(len([c for c in w.jsonl("gh-calls") if c["op"] == "create"]) == 1, "a second pull request was opened")
    task = ledger_task(run_dir, e, "a")
    check(task["status"] == "closed" and task["metadata"].get("clade_review"), "request-changes never reached the ledger")


@scenario
def merge_conflict_goes_back(root: Path) -> None:
    w = World(root, "conflict")
    w.script({"agent": {"a": ["ok", "merge-main"]}})
    moved: list[Any] = []

    def move_main(engine: engines.Engine) -> None:
        if not moved and engine.state["tasks"]["a"]["phase"] in ("gate_wait", "gating"):
            moved.append(1)
            w.commit_push({"shared.txt": "base\ntheirs\n"}, "fix: main moves under the task")

    e = w.run(w.start(w.plan([{"key": "a", "owns": ["shared.txt"]}])), on_tick=move_main)
    check(moved, "the scenario never moved main")
    check(phases(e) == {"a": "merged"}, f"phases {phases(e)}")
    check("conflicts with the current default branch" in w.prompts("a")[1], "attempt 2 was not told about the conflict")
    check(w.remote_file("shared.txt") == "base\ngood\n", f"main's shared.txt: {w.remote_file('shared.txt')!r}")


@scenario
def unchanged_head_is_not_tested_twice(root: Path) -> None:
    # After a failed verify, gate or merge, an attempt that commits nothing leaves the same commit,
    # which would fail the same way (2026-11-30: a test red on the base sent a worker back, it
    # rightly changed nothing, and the dispatcher verified the same head again and would have
    # re-run a 15-minute gate). Exit 0 blocks with the worker's report; a crash goes back without
    # a verify or gate; the owner's unblock lets the same commit run once more. Runtimes are
    # pinned because the fake's script counts calls per runtime.
    w = World(root, "unchanged")
    w.script({"agent": {"a": ["ok", "decline:testRelaunch fails on the base too"],
                        "b": ["ok", "crash", "ok"],
                        "c": ["bad", "decline:the verify fails on the base too"],
                        "d": ["ok", "decline:the conflict is outside my files"]},
              "ci": {"a": ["fail", "pass"], "b": ["fail", "pass"]},
              "land": {"d": ["exit:17"]}})
    run_dir = w.start(w.plan([{"key": "a", "runtime": "claude"}, {"key": "b", "runtime": "codex"},
                              {"key": "c", "runtime": "claude"}, {"key": "d", "runtime": "codex"}]))
    e = w.run(run_dir)
    check(phases(e) == {"a": "blocked", "b": "merged", "c": "blocked", "d": "blocked"},
          f"phases {phases(e)}; reasons {[t['reason'] for t in e.state['tasks'].values()]}")
    for key, what, said in (("a", "gate", "testRelaunch fails on the base too"),
                            ("c", "verify", "the verify fails on the base too"),
                            ("d", "merge", "the conflict is outside my files")):
        reason = e.state["tasks"][key]["reason"] or ""
        check(f"committed nothing after the {what} failed" in reason and said in reason,
              f"{key} blocked with {reason!r}")
    seen = events(run_dir)

    def ran(key: str, kind: str) -> int:
        return sum(1 for x in seen if x.get("task") == key and x.get("event") == kind)

    gates = {k: [c["head"] for c in w.jsonl("ci-calls") if c["key"] == k] for k in "abcd"}
    lands = [c for c in w.jsonl("land-calls") if c["key"] == "d"]
    check(ran("a", "verify") == 1 and len(gates["a"]) == 1,
          f"a's unchanged head ran again: {ran('a', 'verify')} verifies, gates on {gates['a']}")
    check(ran("c", "verify") == 1, f"c's unchanged head was verified {ran('c', 'verify')} times")
    check(ran("d", "verify") == 1 and len(gates["d"]) == 1 and len(lands) == 1,
          f"d's unchanged head ran again: {ran('d', 'verify')} verifies, {len(gates['d'])} gates, {len(lands)} lands")
    check(ran("b", "verify") == 2 and len(gates["b"]) == 2 and len(set(gates["b"])) == 2,
          f"b's crash was verified or gated: {ran('b', 'verify')} verifies, gates on {gates['b']}")
    brief = w.prompts("b")[2]
    check("committed nothing, so this still stands" in brief and "AssertionError: boom" in brief,
          "b's third brief lost the gate failure it was given")
    check("not tested again on the same commit" in w.prompts("a")[1], "a retry's brief does not say so")
    (run_dir / "commands").mkdir(exist_ok=True)
    (run_dir / "commands" / "1-unblock-a.json").write_text(json.dumps(
        {"op": "unblock", "task": "a", "note": "testRelaunch is fixed on main", "reset_attempts": False,
         "clear_runtimes": False}))
    e = w.run(run_dir)
    gated = [c["head"] for c in w.jsonl("ci-calls") if c["key"] == "a"]
    check(e.state["tasks"]["a"]["phase"] == "merged" and len(gated) == 2 and len(set(gated)) == 1,
          f"after unblock: a is {e.state['tasks']['a']['phase']}, gated on {gated}")
    check("testRelaunch is fixed on main" in w.prompts("a")[2], "the unblock note did not reach the worker")


FORGE_SAID = "Required status check \"build\" is expected; merging is blocked"


@scenario
def refused_merge_is_landed_again_without_a_new_gate(root: Path) -> None:
    # land-pr exit 18 is the forge refusing the merge: a required check still running, a review
    # not given yet, a merge window (2026-11-30: four tasks of one run blocked at once on it while
    # they waited for a release slot). The dispatcher lands again with the same gate record after
    # a growing delay, and blocks with the forge's last answer only after land_refused_minutes.
    # Runtimes are pinned because the fakes count calls per runtime. No check here times the host:
    # task a gets the default hour, so its two retries never race the window, and b's window is
    # read back from the dispatcher's own land-refused records.
    refusal = f"exit:18:{FORGE_SAID}"

    def lands(w: World, key: str) -> list[dict[str, Any]]:
        return [c for c in w.jsonl("land-calls") if c["key"] == key]

    def gates(w: World, key: str) -> list[str]:
        return [c["head"] for c in w.jsonl("ci-calls") if c["key"] == key]

    def landed_once_gated_once(w: World, key: str) -> None:
        check(len(gates(w, key)) == 1 and len(w.prompts(key)) == 1,
              f"{key}'s refused merge ran a new gate or worker: gates on {gates(w, key)}, "
              f"{len(w.prompts(key))} briefs")
        records = {c["argv"][c["argv"].index("--record") + 1] for c in lands(w, key)}
        check(len(records) == 1, f"{key} landed with more than one gate record: {records}")

    def refusals(run_dir: Path, key: str, since: int = 0) -> list[dict[str, Any]]:
        return [x for x in events(run_dir)[since:] if x.get("task") == key and x.get("event") == "land-refused"]

    wa = World(root, "refused")
    wa.script({"land": {"a": [refusal, refusal, "merge"]}})
    run_a = wa.start(wa.plan([{"key": "a", "runtime": "claude"}]))
    e = wa.run(run_a)
    check(phases(e) == {"a": "merged"}, f"phases {phases(e)}; reason {e.state['tasks']['a']['reason']}")
    landed_once_gated_once(wa, "a")
    check(len(lands(wa, "a")) == 3, f"a was landed {len(lands(wa, 'a'))} times, not 3")
    seen_a = refusals(run_a, "a")
    check(len(seen_a) == 2 and all(x.get("retry") for x in seen_a) and FORGE_SAID in seen_a[-1].get("detail", ""),
          f"a's refusals were not logged, retried, with the forge's answer: {seen_a}")

    w = World(root, "refused-window")
    w.script({"land": {"b": [refusal]}})
    run_dir = w.start(w.plan([{"key": "b", "runtime": "codex"}], land_refused_minutes=0.05))
    e = w.run(run_dir)
    check(phases(e) == {"b": "blocked"}, f"phases {phases(e)}; reason {e.state['tasks']['b']['reason']}")
    landed_once_gated_once(w, "b")
    b = e.state["tasks"]["b"]
    reason = b["reason"] or ""
    count = len(lands(w, "b"))
    seen = refusals(run_dir, "b")
    # The first refusal always fits the window (its delay is shorter), so b is landed at least twice
    # however slow the host is; every land is one record, and only the last one stops retrying.
    check(count >= 2 and [x.get("refusal") for x in seen] == list(range(1, count + 1)),
          f"b was landed {count} times with refusal records {[x.get('refusal') for x in seen]}")
    early = [x for x in seen[:-1]
             if not (x["retry"] and x["window"] == 3.0 and x["elapsed"] + x["delay"] <= x["window"])]
    check(not early, f"b blocked or retried against its window before it had passed: {early}")
    last = seen[-1]
    check(not last["retry"] and last["elapsed"] + last["delay"] > last["window"],
          f"b's last refusal did not end its window: {last}")
    check(f"refused to merge PR #{b['pr']} {count} time(s)" in reason and FORGE_SAID in reason,
          f"b blocked after {count} lands with {reason!r}")
    check(b["resume_phase"] == "landing", f"b resumes in {b['resume_phase']}, not landing")

    # The unblock resets the clock: the forge refuses once more, and that is retried, not blocked.
    w.script({"land": {"b": [refusal] * (count + 1) + ["merge"]}})
    (run_dir / "commands").mkdir(exist_ok=True)
    (run_dir / "commands" / "1-unblock-b.json").write_text(json.dumps(
        {"op": "unblock", "task": "b", "note": "the build check is required again", "reset_attempts": False,
         "clear_runtimes": False}))
    before = len(events(run_dir))
    e = w.run(run_dir)
    after = events(run_dir)[before:]
    check(e.state["tasks"]["b"]["phase"] == "merged" and len(lands(w, "b")) == count + 2,
          f"after unblock: b is {e.state['tasks']['b']['phase']} ({e.state['tasks']['b']['reason']}) "
          f"after {len(lands(w, 'b')) - count} more lands")
    again = refusals(run_dir, "b", before)
    check([(x.get("refusal"), x.get("retry")) for x in again] == [(1, True)]
          and not any(x.get("task") == "b" and x.get("event") == "blocked" for x in after),
          f"b's refusal after the unblock was not retried on a fresh clock: {again}")
    landed_once_gated_once(w, "b")

    # Refused lands are counted apart: a git or gh failure after two refusals is still retried.
    t = e.state["tasks"]["b"]
    log = w.dir / "land-20.log"
    log.write_text("land: gh failed\n")
    for refused_tries, retried in ((2, True), (0, False)):
        probe = dict(t, phase="landing", land_tries=3, land_refused_tries=refused_tries, not_before=0.0,
                     waiting_for=None)
        e.state["tasks"]["b"] = probe
        e.after_land(probe, {"log": str(log)}, "exited", 20, time.time())
        check((probe["phase"] == "landing" and probe["not_before"] > 0) == retried,
              f"exit 20 on the third land with {refused_tries} refused: {probe['phase']} "
              f"({probe.get('waiting_for') or probe.get('reason')})")


@scenario
def refused_merge_blocks_at_once_without_a_window(root: Path) -> None:
    w = World(root, "refused0")
    w.script({"land": {"a": [f"exit:18:{FORGE_SAID}", "merge"]}})
    e = w.run(w.start(w.plan([{"key": "a", "runtime": "claude"}], land_refused_minutes=0)))
    reason = e.state["tasks"]["a"]["reason"] or ""
    lands = [c for c in w.jsonl("land-calls") if c["key"] == "a"]
    check(phases(e) == {"a": "blocked"} and len(lands) == 1 and "1 time(s)" in reason and FORGE_SAID in reason,
          f"land_refused_minutes 0: a is {phases(e)['a']} after {len(lands)} lands, reason {reason!r}")


BAD_GATEWAY = "gh pr merge refused: non-200 OK status code: 502 Bad Gateway"


@scenario
def merge_seen_late_still_starts_its_dependents(root: Path) -> None:
    # 2026-12-01, a run in a private repository: `gh pr merge` answered 502 though the forge went
    # on to merge the pull request, so the land counted as refused and start_lands, not the land
    # job, was the first to read the pull request merged. That came after the tick's
    # release_ready, and the run judged itself finished with a task whose every dependency had
    # merged still waiting. Here a's land merges and still exits 18, which takes the same path.
    w = World(root, "late-merge")
    w.script({"land": {"a": [f"merge-then-exit:18:{BAD_GATEWAY}"]}})
    early: list[dict[str, str]] = []

    def finished_while_b_waits(engine: engines.Engine) -> None:
        if engine.finished() and engine.state["tasks"]["b"]["phase"] == "waiting":
            early.append(phases(engine))

    run_dir = w.start(w.plan([{"key": "a"}, {"key": "b", "depends_on": ["a"]}]))
    e = w.run(run_dir, on_tick=finished_while_b_waits)
    seen = [(x["event"], x.get("detail", "")) for x in events(run_dir) if x["task"] == "a"]
    check(any(kind == "land-refused" and BAD_GATEWAY in said for kind, said in seen)
          and ("merged", f"PR #{e.state['tasks']['a']['pr']} was already merged") in seen,
          f"a's merge was not first read by start_lands after a refused land: {seen[-3:]}")
    check(not early, f"the run judged itself finished while b waited on a merged a: {early[:1]}")
    check(phases(e) == {"a": "merged", "b": "merged"} and w.remote_file("b.txt") == "good\n",
          f"b never ran after a merged: phases {phases(e)}")


GH_502 = "gh pr view failed: HTTP 502: Bad Gateway (https://api.github.com/graphql)"


@scenario
def transient_forge_error_waits_like_a_refusal(root: Path) -> None:
    # A forge answering 502 for a few minutes made land-pr exit 20 (git or gh failed) three times,
    # and three tries 30 and 60 s apart blocked the task: the run ended with b waiting on a. An
    # exit 19 or 20 that names a 5xx, a timeout or a dropped connection now waits like a refusal.
    w = World(root, "transient")
    w.script({"land": {"a": [f"exit:20:{GH_502}"] * 3 + ["merge"]}})
    run_dir = w.start(w.plan([{"key": "a"}, {"key": "b", "depends_on": ["a"]}]))
    e = w.run(run_dir)
    seen = [x for x in events(run_dir) if x["task"] == "a" and x["event"] == "land-refused"]
    check(phases(e) == {"a": "merged", "b": "merged"} and w.remote_file("b.txt") == "good\n",
          f"phases {phases(e)}; a: {e.state['tasks']['a']['reason']}")
    check(len(seen) == 3 and all(x.get("transient") and x.get("retry") for x in seen),
          f"a's 502s were not retried as transient: {seen}")
    # The 502 must be named: a plain gh failure keeps its three tries, and PR #502 is not a 502.
    t = e.state["tasks"]["a"]
    log = w.dir / "land-20.log"
    for said, retried in (("gh failed", False), ("PR #502 is not mergeable", False), (GH_502, True)):
        log.write_text(f"land: {said}\n")
        probe = dict(t, phase="landing", land_tries=3, land_refused_tries=0, not_before=0.0, waiting_for=None)
        e.after_land(probe, {"log": str(log)}, "exited", 20, time.time())
        check((probe["phase"] == "landing") == retried, f"exit 20 {said!r} on the third land: {probe['phase']}")


@scenario
def merge_after_a_blocked_land_still_starts_its_dependents(root: Path) -> None:
    # The forge merged behind a 502 later than every land read it: the land blocked, and the run
    # ended with b waiting on a merged a. Before the run ends it reads each blocked land once more.
    w = World(root, "merged-after-block")
    w.script({"land": {"a": [f"merge-then-exit:18:{BAD_GATEWAY}"]}})
    run_dir = w.start(w.plan([{"key": "a"}, {"key": "b", "depends_on": ["a"]}], land_refused_minutes=0))
    e = w.run(run_dir)
    seen = [x["event"] for x in events(run_dir) if x["task"] == "a"]
    lands = [c for c in w.jsonl("land-calls") if c["key"] == "a"]
    check("blocked" in seen and seen[-1] == "merged" and len(lands) == 1,
          f"a's merge was not read after its land blocked: {seen[-4:]}")
    check(phases(e) == {"a": "merged", "b": "merged"} and w.remote_file("b.txt") == "good\n",
          f"b never ran after a merged behind a blocked land: phases {phases(e)}")
    # Only a land's block, and only the gated head: a task blocked before landing was never gated,
    # and a head someone else pushed is not what fast-run checked.
    t = e.state["tasks"]["a"]
    for resume, head in (("gating", t["head"]), ("landing", "0" * 40)):
        e.state["tasks"]["a"] = probe = dict(t, phase="blocked", resume_phase=resume, head=head)
        check(not e.merged_after_block() and probe["phase"] == "blocked",
              f"a merged PR was accepted for a task blocked in {resume} at head {head[:12]}")


@scenario
def blocked_task_strands_only_its_dependents(root: Path) -> None:
    w = World(root, "blocked")
    note = "the staging password is in the team vault"
    w.script({"agent": {"b": ["blocked:the staging password", f"fix-if:{note}"]}})
    run_dir = w.start(w.plan([{"key": "a"}, {"key": "b"}, {"key": "c", "depends_on": ["b"]}]))
    e = w.run(run_dir)
    check(phases(e) == {"a": "merged", "b": "blocked", "c": "waiting"}, f"phases {phases(e)}")
    check("staging password" in (e.state["tasks"]["b"]["reason"] or ""), f"reason {e.state['tasks']['b']['reason']}")
    blockers = (run_dir / "blockers.md").read_text()
    check("- b (blocked)" in blockers and "fast-run.py unblock --run st-blocked --task b" in blockers,
          f"blockers.md: {blockers}")
    summary = (run_dir / "summary.md").read_text().splitlines()
    check(summary[2] == "**1 of 3 tasks merged; 1 need you and 1 wait on them.**", f"summary opens with {summary[:3]}")
    # The owner answers: `unblock` starts a real daemon process, as it would for them.
    CLI.cmd_unblock(SimpleNamespace(repo=str(w.repo), run="st-blocked", task="b", note=note,
                                    reset_attempts=False, clear_runtimes=False, own=[], no_systemd=True))
    deadline = time.time() + hang_guard(45)
    state: dict[str, Any] = {}
    while time.time() < deadline:
        state = json.loads((run_dir / "state.json").read_text())
        done = all(t["phase"] == "merged" for t in state["tasks"].values())
        if done and state.get("phase") == "finished" and not CLI.daemon_alive(run_dir):
            break
        if ABORT.is_set():
            break
        time.sleep(0.1)
    else:
        pid = CLI.daemon_pid(run_dir)
        if pid:
            os.kill(pid, signal.SIGTERM)
        raise Failure(f"the daemon did not finish the unblocked tasks: "
                      f"{ {k: t['phase'] for k, t in state.get('tasks', {}).items()} }; "
                      f"waiting for {waits(state)}; log: {(run_dir / 'daemon.log').read_text()[-600:] if (run_dir / 'daemon.log').exists() else ''}")
    if ABORT.is_set():
        pid = CLI.daemon_pid(run_dir)
        if pid and CLI.daemon_alive(run_dir):
            os.kill(pid, signal.SIGTERM)
        raise Aborted()
    # On a roomy, idle host the daemon finishes either way; only its status shows which host it measured.
    measured = json.loads((run_dir / "status.json").read_text())["host"]
    check((measured.get("mem_available_gib") or 0) > 4000,
          f"the daemon measured the host this runs on, not CLADE_FAST_RUN_FIXED_HOST: {measured}")
    second = w.prompts("b")[1]
    check("## Note from the owner" in second and note in second, "the unblock note never reached the worker")
    check(w.remote_file("c.txt") == "good\n", "c did not run once b merged")


@contextmanager
def daemon_lock_held(run_dir: Path) -> Iterator[None]:
    """Another process holds the run's daemon lock, as a live dispatcher does, so the CLI's
    `unblock` only queues its command and starts no daemon of its own."""
    holder = subprocess.Popen([sys.executable, "-S", "-c",
                               "import fcntl, sys; f = open(sys.argv[1], 'a+'); fcntl.flock(f, fcntl.LOCK_EX); "
                               "print('held', flush=True); sys.stdin.read()", str(run_dir / "daemon.lock")],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert holder.stdout is not None and holder.stdin is not None  # both are PIPE above
    try:
        check(holder.stdout.readline().strip() == "held", "the lock-holder fixture did not take the lock")
        yield
    finally:
        holder.stdin.close()
        holder.wait(timeout=30)


@scenario
def unblock_adds_a_file_to_a_task(root: Path) -> None:
    """A worker that needs a file outside its task reports BLOCKED, and `unblock --own` lets it in.

    Until 2026-12-01 nothing could: the scope check reads the whole branch, so a file the owner
    committed for the task went back as out of scope, and a follow-up run for the file was
    refused while the blocked task held the rest. That day a worker stopped at a count of
    scripts that docs/facts.json states, a file its task did not own.
    """
    w = World(root, "own")
    w.script({"agent": {"a": ["blocked:other.txt is outside my files", "outside"], "b": ["blocked:needs a key"]}})
    run_dir = w.start(w.plan([{"key": "a"}, {"key": "b"}, {"key": "c", "depends_on": ["a"]}]))
    e = w.run(run_dir)
    check(phases(e) == {"a": "blocked", "b": "blocked", "c": "waiting"}, f"phases {phases(e)}")
    # Refused, with nothing queued: a path b holds (nothing orders a and b), the root, a path
    # outside the repository, and a path an unfinished task of another run holds.
    w.start(w.plan([{"key": "x", "owns": ["held.txt"]}], plan_id="st-own-2"))
    for paths, needles in ((["b.txt"], ("task b (blocked)", "b.txt")), (["."], ("repository root",)),
                           (["../up.txt"], ("parent traversal",)), (["held.txt"], ("run st-own-2", "held.txt"))):
        refused(partial(CLI.queue_unblock, run_dir, "a", own=paths), *needles, kind=CLI.Refused)
    check(not list((run_dir / "commands").glob("*")), "a refused unblock --own queued a command")
    # Accepted through the command line: other.txt, and c.txt, which c owns but c waits for a.
    # a.txt is a's already and adds nothing.
    with daemon_lock_held(run_dir):
        rc = CLI.main(["unblock", "--repo", str(w.repo), "--run", "st-own", "--task", "a", "--note",
                       "other.txt is yours now", "--own", "other.txt", "--own", "c.txt", "--own", "a.txt"])
    check(rc == 0, f"unblock --own exited {rc}")
    queued = [json.loads(p.read_text()) for p in (run_dir / "commands").glob("*.json")]
    check([q.get("own") for q in queued] == [["c.txt", "other.txt"]], f"queued {queued}")
    # The run holds other.txt from the moment the owner asks, not from the daemon's next tick.
    refused(lambda: w.start(w.plan([{"key": "y", "owns": ["other.txt"]}], plan_id="st-own-3")),
            "run st-own task a", "other.txt", kind=CLI.Refused)
    e = w.run(run_dir)
    check(phases(e) == {"a": "merged", "b": "blocked", "c": "merged"}, f"after unblock --own: phases {phases(e)}")
    check(w.remote_file("other.txt") == "not mine\n", "the file the owner added did not reach main")
    check(e.state["tasks"]["a"]["owns_added"] == ["c.txt", "other.txt"],
          f"owns_added {e.state['tasks']['a']['owns_added']}")
    check("  - other.txt" in w.prompts("a")[1], "the brief after unblock --own does not list the added file")
    body = (run_dir / "pr" / "a.md").read_text()
    check("`other.txt`" in body and "added by the owner" in body, f"the PR body hides the added files: {body[:700]}")
    check(any(x["event"] == "owns-added" and "other.txt" in x.get("detail", "") for x in events(run_dir)),
          "no owns-added event")


@scenario
def attempts_run_out(root: Path) -> None:
    w = World(root, "exhausted")
    w.script({"agent": {"a": ["nocommit"]}})
    run_dir = w.start(w.plan([{"key": "a"}], max_attempts=2))
    e = w.run(run_dir)
    check(phases(e) == {"a": "failed"}, f"phases {phases(e)}")
    check(len(w.jsonl("agent-calls")) == 2, f"{len(w.jsonl('agent-calls'))} attempts with max_attempts 2")
    summary = (run_dir / "summary.md").read_text().splitlines()
    check(summary[2] == "**0 of 1 tasks merged; 1 need you.**", f"summary opens with {summary[:3]}")
    check("- a (failed)" in (run_dir / "blockers.md").read_text(), "blockers.md does not list the failed task")
    shown = CLI.render_status(run_dir, json.loads((run_dir / "status.json").read_text()))
    check("finished (none)" in shown and "Needs you:" in shown, f"status: {shown}")
    # The owner fixes the cause and unblocks: a failed task starts again from attempt 1,
    # and that must not overwrite what the earlier attempts left behind.
    w.script({"agent": {"a": ["nocommit", "nocommit", "ok"]}})
    first_log = (run_dir / "attempts" / "a" / "a1.log").read_bytes()
    (run_dir / "commands").mkdir(exist_ok=True)
    (run_dir / "commands" / "1-unblock-a.json").write_text(json.dumps(
        {"op": "unblock", "task": "a", "note": "fixed", "reset_attempts": False, "clear_runtimes": False}))
    e = w.run(run_dir)
    check(phases(e) == {"a": "merged"}, f"after unblock: phases {phases(e)}")
    t = e.state["tasks"]["a"]
    check(t["attempt"] == 1, f"an unblocked failed task restarts its count; attempt {t['attempt']}")
    briefs = sorted(p.name for p in (run_dir / "attempts" / "a").glob("a*.prompt.md"))
    check(briefs == ["a1.prompt.md", "a2.prompt.md", "a3.prompt.md"], f"briefs after unblock: {briefs}")
    check((run_dir / "attempts" / "a" / "a1.log").read_bytes() == first_log, "the first attempt's log was overwritten")
    ids = [c["task_id"] for c in w.jsonl("agent-calls")]
    check(len(set(ids)) == 3, f"worker task ids repeat across the unblock: {ids}")


@scenario
def overlapping_runs_and_bad_starts_are_refused(root: Path) -> None:
    w = World(root, "overlap")
    first = w.start(w.plan([{"key": "a"}], plan_id="st-overlap-1"))
    refused(lambda: w.start(w.plan([{"key": "x", "owns": ["a.txt"]}], plan_id="st-overlap-2")),
            "st-overlap-1", "a.txt", kind=CLI.Refused)
    check(not (first.parent / "st-overlap-2").exists(), "a refused start left a run directory")
    w.start(w.plan([{"key": "y", "owns": ["b.txt"]}], plan_id="st-overlap-3"))
    # A path an `unblock --own` added is held as the plan's own paths are, until the task merges.
    (first / "state.json").write_text(json.dumps({"tasks": {"a": {"phase": "blocked", "owns_added": ["more.txt"]}}}))
    refused(lambda: w.start(w.plan([{"key": "m", "owns": ["more.txt"]}], plan_id="st-overlap-7")),
            "st-overlap-1", "more.txt", kind=CLI.Refused)
    (first / "state.json").write_text(json.dumps({"tasks": {"a": {"phase": "merged"}}}))
    w.start(w.plan([{"key": "x", "owns": ["a.txt"]}], plan_id="st-overlap-4"))
    refused(lambda: w.start(w.plan([{"key": "a"}], plan_id="st-overlap-1")), "already exists", kind=CLI.Refused)
    refused(lambda: w.start(w.plan([{"key": "z", "owns": ["z.txt"], "title": "add z"}], plan_id="st-overlap-5")),
            "not valid", "Conventional Commit", kind=CLI.Refused)
    failing = [sys.executable, "-c", "import json,sys; sys.stderr.write(json.dumps({'error': 'no such workspace'}));"
               " sys.exit(2)"]
    refused(lambda: w.start(w.plan([{"key": "q", "owns": ["q.txt"]}], plan_id="st-overlap-6",
                                   commands={**w.settings()["commands"], "tasks_helper": failing}), ledger="beads"),
            "ledger refused", "no such workspace", kind=CLI.Refused)
    check(not (first.parent / "st-overlap-6").exists(), "a start the ledger refused left a run directory")
    # A second dispatcher on the same run refuses to start while the first holds the lock. The
    # holder is another process, as a real dispatcher is: a lock taken in this one would be
    # copied into every child another scenario's thread forks, until that child execs.
    third = first.parent / "st-overlap-3"
    holder = subprocess.Popen([sys.executable, "-S", "-c",
                               "import fcntl, sys; f = open(sys.argv[1], 'a+'); fcntl.flock(f, fcntl.LOCK_EX); "
                               "print('held', flush=True); sys.stdin.read()", str(third / "daemon.lock")],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert holder.stdout is not None and holder.stdin is not None  # both are PIPE above
    try:
        check(holder.stdout.readline().strip() == "held", "the lock-holder fixture did not take the lock")
        check(CLI.daemon_alive(third), "a held daemon lock reads as no daemon")
        check(CLI.run_daemon(third) == 0 and not (third / "state.json").exists(),
              "a second dispatcher ran the run while the first held its lock")
    finally:
        holder.stdin.close()
        holder.wait(timeout=30)
    check(not CLI.daemon_alive(third), "a released lock still reads as a live daemon")


@scenario
def abandon_releases_a_stopped_runs_files(root: Path) -> None:
    """A stopped run holds its files against new runs until `abandon` gives it up (T4986).

    Through the /tasks backend, whose claims tasks.py cannot release: the new run must pass
    both overlap checks, the other runs' files and the ledger's in-progress tasks.
    """
    w = World(root, "abandon")
    w.script({"agent": {"a": ["blocked:needs a key"]}})
    store = w.dir / "beads-store.json"
    helper = [sys.executable, "-S", str(HERE / "fast_run_ledger.py"), "local-cli", "--store", str(store)]
    commands = {**w.settings()["commands"], "tasks_helper": helper}
    run_dir = w.start(w.plan([{"key": "a"}], plan_id="st-abandon-1", commands=commands), ledger="beads")
    e = w.run(run_dir)
    check(phases(e) == {"a": "blocked"}, f"phases {phases(e)}")
    claimed = [t["status"] for t in json.loads(store.read_text())["tasks"].values()]
    check(claimed == ["in_progress"], f"the ledger's task is {claimed}, so its overlap check proves nothing")
    worktree = Path(e.state["tasks"]["a"]["worktree"])
    second = w.plan([{"key": "x", "owns": ["a.txt"]}], plan_id="st-abandon-2", commands=commands)
    refused(lambda: w.start(second, ledger="beads"), "run st-abandon-1 task a", "a.txt", kind=CLI.Refused)
    # Refused while a daemon holds the run, and while a job it started still runs without one.
    with daemon_lock_held(run_dir):
        rc = CLI.main(["abandon", "--repo", str(w.repo), "--run", "st-abandon-1"])
    check(rc == CLI.EXIT_REFUSED, f"abandon under a live daemon exited {rc}")
    check(not (run_dir / ledgers.ABANDONED_FILE).exists(), "abandon wrote its record under a live daemon")
    kept = (run_dir / "state.json").read_text()
    job = subprocess.Popen([sys.executable, "-S", "-c", "import sys; sys.stdin.read()"], stdin=subprocess.PIPE)
    try:
        state = json.loads(kept)
        state["tasks"]["a"]["job"] = {"kind": "worker", "pid": job.pid, "boot": procs.boot_id(),
                                      "identity": procs.process_identity(job.pid),
                                      "status_file": str(w.dir / "no-status")}
        (run_dir / "state.json").write_text(json.dumps(state))
        refused(partial(CLI.abandon_run, run_dir), f"worker pid {job.pid}", kind=CLI.Refused)
    finally:
        assert job.stdin is not None
        job.stdin.close()
        job.wait(timeout=30)
        (run_dir / "state.json").write_text(kept)
    check(not (run_dir / ledgers.ABANDONED_FILE).exists(), "abandon wrote its record while a job ran")
    # Abandoned: the record lists what it leaves, and the worktree and branch stay.
    record, wrote = CLI.abandon_run(run_dir)
    check(wrote and record["released"]["a"]["owns"] == ["a.txt"], f"the record: {record}")
    left = CLI.leftovers(run_dir, record["released"])
    check(left == [f"a (blocked): worktree {worktree}, branch fast-run/st-abandon-1/a"], f"leftovers {left}")
    check(worktree.is_dir(), "abandon removed the task's worktree")
    again, wrote = CLI.abandon_run(run_dir)
    check(not wrote and again == record, "a second abandon changed the record")
    check(CLI.main(["abandon", "--repo", str(w.repo), "--run", "st-abandon-1"]) == 0, "a repeated abandon failed")
    for argv in (["resume", "--run", "st-abandon-1", "--no-systemd"],
                 ["unblock", "--run", "st-abandon-1", "--task", "a", "--no-systemd"]):
        check(CLI.main([*argv, "--repo", str(w.repo)]) == CLI.EXIT_REFUSED, f"{argv[0]} ran an abandoned run")
    seen = len(events(run_dir))
    check(CLI.run_daemon(run_dir) == 0 and len(events(run_dir)) == seen, "a dispatcher ran an abandoned run")
    w.start(second, ledger="beads")


@scenario
def restarted_dispatcher_adopts_its_worker(root: Path) -> None:
    """A dispatcher that restarts while its worker runs adopts it and launches no second one.

    The worker holds until the restarted dispatcher has ticked once, so it is still running
    when that dispatcher starts. Until 2026-12-01 it slept 1.5 s, and on a loaded host it
    had ended before the restart came up: no `adopted` event, on an unchanged base too.
    """
    w = World(root, "restart")
    w.script({"agent": {"a": ["hold:30"]}})
    run_dir = w.start(w.plan([{"key": "a"}]))

    class Crash(Exception):
        pass

    def crash(engine: engines.Engine) -> None:
        if engine.state["tasks"]["a"]["phase"] == "working":
            raise Crash()

    first = w.engine(run_dir, crash)
    try:
        try:
            first.run(deadline=time.time() + hang_guard(30))
            if ABORT.is_set():
                raise Aborted()
            raise Failure("the first dispatcher never crashed")
        except Crash:
            pass
        # A dispatcher adopts its jobs before its first tick, so the release comes after that.
        e = w.run(run_dir, on_tick=lambda engine: w.release("a"))
    finally:
        w.release("a")   # a failure above must not leave the held worker waiting out its 30 s
        for proc in first.popens.values():
            proc.wait(timeout=30)
    check(phases(e) == {"a": "merged"}, f"phases {phases(e)}")
    check(len(w.jsonl("agent-calls")) == 1, f"{len(w.jsonl('agent-calls'))} workers ran; the restart launched another")
    names = [ev["event"] for ev in events(run_dir)]
    check("crash" in names and "restart" in names and "adopted" in names, f"events {names}")


@scenario
def slots_cap_the_width(root: Path) -> None:
    w = World(root, "slots")
    w.script({"agent": {"*": ["rendezvous:2"]}})
    seen = []
    run_dir = w.start(w.plan([{"key": k} for k in "abcd"], slots={"claude": 2, "codex": 0, "kimi": 0}))
    e = w.run(run_dir, on_tick=lambda eng: seen.append(eng.used("claude")))
    check(set(phases(e).values()) == {"merged"}, f"phases {phases(e)}")
    check(max(seen) == 2, f"{max(seen)} claude workers at once with 2 slots")
    calls = w.jsonl("agent-calls")
    # The first two workers start together and each waits for the other, so two met:
    # they ran as processes at once. Not every worker meets one. A later worker meets a
    # peer only if another is still running when it starts, and that depends on when
    # the others end, not on the dispatcher: under load the first two end in different
    # ticks, and the last worker then starts alone. A dispatcher that ran workers one at
    # a time leaves every worker alone.
    check(len(calls) == 4 and sum(1 for c in calls if c["met"]) >= 2,
          f"no two workers ran at once with 2 slots: {[(c['key'], c['met']) for c in calls]}")
    peak = int((w.dir / "fake" / "running.peak").read_text())
    check(peak == 2, f"{peak} fake workers were alive at once with 2 slots")


@scenario
def tasks_helper_command_line_contract(root: Path) -> None:
    """The /tasks backend through a subprocess that parses with tasks.py's own parser."""
    w = World(root, "beads")
    store = w.dir / "beads-store.json"
    helper = [sys.executable, "-S", str(HERE / "fast_run_ledger.py"), "local-cli", "--store", str(store)]
    commands = {**w.settings()["commands"], "tasks_helper": helper}
    run_dir = w.start(w.plan([{"key": "a"}, {"key": "b", "depends_on": ["a"]}], commands=commands), ledger="beads")
    e = w.run(run_dir)
    check(e.ledger.kind == "beads", "the run did not use the subprocess ledger")
    check(phases(e) == {"a": "merged", "b": "merged"}, f"phases {phases(e)}")
    tasks = json.loads(store.read_text())["tasks"]
    check(len(tasks) == 2 and all(t["status"] == "closed" for t in tasks.values()),
          f"the store's tasks: {[(t['key'], t['status']) for t in tasks.values()]}")


@scenario
def logged_out_runtime_blocks_with_a_reason(root: Path) -> None:
    w = World(root, "auth")
    w.script({"agent": {"a": ["auth"]}})
    run_dir = w.start(w.plan([{"key": "a"}], slots={"claude": 1, "codex": 0, "kimi": 0}))
    e = w.run(run_dir)
    check(phases(e) == {"a": "blocked"}, f"phases {phases(e)}")
    check(len(w.jsonl("agent-calls")) == 1, "a logged-out runtime was launched again")
    blockers = (run_dir / "blockers.md").read_text()
    check("Runtime claude: not logged in" in blockers, f"blockers.md: {blockers}")


@scenario
def partial_gate_blocks_without_opt_in(root: Path) -> None:
    w = World(root, "partial")
    w.script({"ci": {"a": ["partial"]}})
    run_dir = w.start(w.plan([{"key": "a"}]))
    e = w.run(run_dir)
    check(phases(e) == {"a": "blocked"}, f"phases {phases(e)}")
    check("macOS" in (e.state["tasks"]["a"]["reason"] or ""), f"reason {e.state['tasks']['a']['reason']}")
    check(not w.jsonl("land-calls"), "a PARTIAL gate reached land-pr")


# ─── Unit checks ──────────────────────────────────────────────────────

def raw_task(key: str, **over: Any) -> dict[str, Any]:
    base = {"key": key, "title": f"feat({key}): build", "description": "d", "acceptance": "a",
            "owns": [f"{key}.txt"], "verify": "true"}
    base.update(over)
    return base


@scenario
def plan_rules(root: Path) -> None:
    cp = compile_plan()
    plan = plans.validate({"plan_id": "p1", "tasks": [raw_task("a"), raw_task("b", depends_on=["a"]),
                                                      raw_task("c", kind="verify"),
                                                      raw_task("d", kind="collect", effort="max")]}, compile_plan=cp)
    check(plan.levels() == [["a", "c", "d"], ["b"]], f"levels {plan.levels()}")
    efforts = {t.key: t.resolved_effort for t in plan.tasks}
    check(efforts == {"a": None, "b": None, "c": "medium", "d": "max"}, f"efforts {efforts}")
    check(all(set(t) == set(plans.LEDGER_FIELDS) for t in plan.ledger_plan()["tasks"]), "extras reached the ledger")

    def bad(tasks: list[dict[str, Any]], *needles: str, **top: Any) -> None:
        refused(lambda: plans.validate({"plan_id": "p2", "tasks": tasks, **top}, compile_plan=cp), *needles,
                kind=plans.PlanError)

    bad([raw_task("a", title="add a thing")], "Conventional Commit")
    bad([raw_task("a", owns=["."])], "repository root")
    bad([raw_task("a", verify="  ")], "verify must be a non-empty string")
    bad([raw_task("a", foo=1)], "unknown fields ['foo']")
    bad([raw_task("a", runtime="gpt")], "runtime must be")
    bad([raw_task("a", owns=["src"]), raw_task("b", owns=["src/x.py"])], "overlapping ownership needs a dependency")
    bad([raw_task("a", depends_on=["b"]), raw_task("b", depends_on=["a"])], "dependency cycle")
    bad([raw_task("a", title="nope", owns=["."])], "Conventional Commit", "repository root")
    bad([raw_task("a")], "allows no worker", settings={"slots": {"claude": 0, "codex": 0, "kimi": 0}})
    bad([raw_task("a")], "unknown keys", settings={"speed": "max"})
    bad([raw_task("a")], "allow_partial", settings={"allow_partial": "yes"})
    bad([raw_task("a")], "check_base must be true or false", settings={"check_base": "yes"})
    check(CLI.parse_slots("claude=1,codex=0") == {"claude": 1, "codex": 0}, "slot overrides misparsed")
    refused(lambda: CLI.parse_slots("gpt=3"), "runtime=count", kind=CLI.Refused)
    check(plans.in_scope("src/a.py", ["src"]) and not plans.in_scope("srcx/a.py", ["src"]), "in_scope is a prefix match")
    check(plans.overlapping(["src"], ["src/a.py"]) and not plans.overlapping(["a"], ["ab"]), "overlapping misjudged")


@scenario
def agent_command_lines(root: Path) -> None:
    wt, pf, lm = root / "wt", root / "prompt.md", root / "last.md"

    def cmd(runtime: str, effort: str | None, exe: list[str] | None = None, templated: bool = False):
        return agents.command(runtime, exe or [runtime], worktree=wt, prompt_file=pf, prompt_text="PROMPT",
                              last_message=lm, effort=effort, model=None, templated=templated)

    argv, stdin = cmd("claude", "high")
    check(argv[:2] == ["claude", "-p"] and "--dangerously-skip-permissions" in argv and stdin == pf, f"claude {argv}")
    check(argv[argv.index("--effort") + 1] == "high", f"claude effort {argv}")
    check("--effort" not in cmd("claude", None)[0], "claude got an effort flag with no effort set")
    argv, stdin = cmd("codex", "max")
    check(argv[1] == "exec" and argv[-1] == "-" and stdin == pf and argv[argv.index("-C") + 1] == str(wt), f"codex {argv}")
    check('model_reasoning_effort="xhigh"' in argv, f"codex effort max → xhigh missing: {argv}")
    argv, stdin = cmd("kimi", "high")
    check(argv[argv.index("-p") + 1] == "PROMPT" and stdin is None, f"kimi {argv}")
    check("--auto" not in argv, f"kimi refuses --auto beside -p (Cannot combine --prompt with --auto): {argv}")
    check(not any("effort" in a for a in argv), f"kimi got an effort flag it does not have: {argv}")
    check(agents.effort_applied("kimi", "high") == "not controllable on kimi", "kimi's effort is claimed")
    huge, _ = agents.command("kimi", ["kimi"], worktree=wt, prompt_file=pf, prompt_text="x" * 200_000,
                             last_message=lm, effort=None, model=None, templated=False)
    brief = huge[huge.index("-p") + 1]
    check(len(brief) < 1000 and str(pf) in brief, "a 200 KB brief went to kimi as one argument, past Linux's 128 KiB")
    templ, _ = cmd("claude", "low", ["x", "{prompt_file}", "{effort}"], templated=True)
    check(templ == ["x", str(pf), "low"], f"template {templ}")
    env = agents.worker_env({"CLAUDECODE": "1", "PATH": "/bin"}, task_id="t1", worktree=wt, shadow=root, report=lm)
    check("CLAUDECODE" not in env and env["PATH"] == "/bin" and env["CLADE_WORKER_TASK_ID"] == "t1", f"env {env}")
    check(env["GIT_TERMINAL_PROMPT"] == "0" and env["CLADE_FAST_RUN_REPORT"] == str(lm), "worker env incomplete")
    check(agents.classify("ok\n" * 5 + "Error: 429 Too Many Requests") == "rate_limit", "429 not read as a rate limit")
    check(agents.classify("Please run /login") == "auth", "a login prompt not read as auth")
    check(agents.classify("a rate limit was mentioned early\n" + "fine\n" * 40) is None,
          "words early in a long log were read as the attempt's own fatal error")
    spec = plans.TaskSpec(key="k", title="feat: k", description="Do k.", acceptance="k works", depends_on=[],
                          owns=["k.py"], priority=2, verify="pytest -q k_test.py")
    ctx = {"worktree": str(wt), "branch": "fast-run/r/k", "base": "main", "base_sha": "a" * 40,
           "report": str(lm), "attempt": 1, "feedback": None, "history": "", "note": None, "committer": True}
    first = agents.render_prompt(spec, ctx)
    for needle in ("pytest -q k_test.py", "  - k.py", "BLOCKED:", str(lm), "Do NOT push", "committer"):
        check(needle in first, f"the brief lacks {needle!r}")
    again = agents.render_prompt(spec, {**ctx, "attempt": 2, "feedback": "FEEDBACK-X", "note": "NOTE-Y"})
    check("This is attempt 2" in again and "FEEDBACK-X" in again and "NOTE-Y" in again, "attempt 2's brief lost context")


@scenario
def ledger_guards(root: Path) -> None:
    repo = root / "ledger-repo"
    sh(["git", "init", "-q", "-b", "main", repo])
    (repo / "x.txt").write_text("x\n")
    sh(["git", "add", "."], cwd=repo)
    sh(["git", "commit", "-q", "-m", "chore: x"], cwd=repo)
    head = sh(["git", "rev-parse", "HEAD"], cwd=repo).stdout.strip()
    ledger = ledgers.LocalLedger(root / "guards.json", project="guards")
    d = ledger.session("fast-run")["session_id"]
    w1, w2 = ledger.session("claude", d)["session_id"], ledger.session("codex", d)["session_id"]
    plan: dict[str, Any] = {"plan_id": "g1", "tasks": [raw_task("a"), raw_task("b", depends_on=["a"])]}
    for t in plan["tasks"]:
        t.pop("verify")
    plan_file = root / "guards-plan.json"
    plan_file.write_text(json.dumps(plan))
    ids = ledger.plan(d, plan_file)["ids"]
    check(ledger.plan(d, plan_file)["already_imported"], "re-importing the same plan was not idempotent")
    plan["tasks"][0]["title"] = "feat(a): changed"
    plan_file.write_text(json.dumps(plan))
    refused(lambda: ledger.plan(d, plan_file), "different content", kind=ledgers.LedgerError)
    refused(lambda: ledger.claim(ids["b"], w1), "not ready", kind=ledgers.LedgerError)
    ledger.claim(ids["a"], w1)
    ledger.claim(ids["a"], w1)
    refused(lambda: ledger.claim(ids["a"], w2), "another session holds it", kind=ledgers.LedgerError)
    refused(lambda: ledger.handoff(ids["a"], w1, w1, "in_progress", "x"), "fresh destination", kind=ledgers.LedgerError)
    refused(lambda: ledger.handoff(ids["a"], w2, d, "in_progress", "x"), "owner or status changed",
            kind=ledgers.LedgerError)
    refused(lambda: ledger.claim(ids["a"], "claude-unknown"), "different project", kind=ledgers.LedgerError)
    (repo / "x.txt").write_text("changed\n")
    refused(lambda: ledger.submit(ids["a"], w1, head, "v", "r", repo), "checkout must be clean", kind=ledgers.LedgerError)
    sh(["git", "checkout", "--", "x.txt"], cwd=repo)
    refused(lambda: ledger.submit(ids["a"], w1, "f" * 40, "v", "r", repo), "must match", kind=ledgers.LedgerError)
    check(ledger.submit(ids["a"], w1, head, "v", "r", repo)["task"]["state"] == "submitted", "submit did not submit")
    refused(lambda: ledger.accept(ids["a"], w1, w1, head, "ok"), "separate reviewing session", kind=ledgers.LedgerError)
    refused(lambda: ledger.accept(ids["a"], d, w1, "e" * 40, "ok"), "exact submitted head", kind=ledgers.LedgerError)
    back = ledger.request_changes(ids["a"], d, w1, head, "again")["task"]
    check(back["state"] == "in_progress" and back["assignee"] == w1, f"request-changes left {back}")
    ledger.submit(ids["a"], w1, head, "v", "r", repo)
    check(ledger.accept(ids["a"], d, w1, head, "ok")["task"]["state"] == "accepted", "accept did not accept")
    ledger.claim(ids["b"], w2)
    unknown = [sys.executable, "-c", "import json,sys; sys.stderr.write(json.dumps("
               "{'error': 'Beads timed out; write outcome is unknown'})); sys.exit(2)"]
    try:
        ledgers.TasksLedger(unknown, repo).claim("t", "s")
        raise Failure("a failing helper was read as success")
    except ledgers.LedgerError as exc:
        check(exc.unknown, f"'write outcome is unknown' was read as a plain failure: {exc}")


@scenario
def job_lifecycle(root: Path) -> None:
    folder = root / "procs"
    folder.mkdir()
    wrapper = procs.write_wrapper(folder / "job.sh")

    def start(argv: list[str], name: str, **kw: Any) -> dict[str, Any]:
        return procs.launch(argv, cwd=folder, env=dict(os.environ), log=folder / f"{name}.log",
                            status_file=folder / f"{name}.status", wrapper=wrapper, scope=False, **kw)

    def settle(job: dict[str, Any], popens: dict | None = None, seconds: float = 10) -> tuple[str, int | None]:
        deadline = time.time() + seconds
        while time.time() < deadline:
            state = procs.job_state(job, popens)
            if state[0] != "running":
                return state
            time.sleep(0.02)
        return procs.job_state(job, popens)

    popens: dict[int, Any] = {}
    job = start(["sh", "-c", "echo hi; exit 7"], "exit7", popens=popens)
    check(settle(job, popens) == ("exited", 7) and "hi" in procs.tail(job["log"]), f"exit 7 read as {settle(job, popens)}")
    sleeper = start(["sleep", "30"], "sleeper", popens=popens)
    check(procs.job_state(sleeper, popens)[0] == "running", "a sleeping job is not running")
    stop_at = time.time()
    procs.request_stop(sleeper, "stop: the test is over")
    check(settle(sleeper, popens, 3) == ("killed", None), "TERM did not stop a sleeping job within 3 s")
    check(time.time() - stop_at < 3 and sleeper["kill_reason"] == "stop: the test is over", "stop reason lost")
    # A zombie (exited, parent has not reaped it) is gone, though kill(pid, 0) succeeds on it.
    child = subprocess.Popen(["sh", "-c", "exit 0"])
    os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
    try:
        check(procs.pid_alive(child.pid), "the zombie fixture is not a zombie")
        check(procs.process_identity(child.pid) is None, "a zombie still has an identity: an exited job reads as live")
        ghost = {"pid": child.pid, "identity": "Mon Jan  1 00:00:00 2024", "boot": procs.boot_id(),
                 "status_file": str(folder / "none.status")}
        check(procs.job_state(ghost) == ("killed", None), "an exited, unreaped, unrecorded job reads as running")
    finally:
        child.wait()
    check(procs.process_identity(os.getpid()), "a live process has no identity")
    (folder / "done.status").write_text("0\n")
    me = {"pid": os.getpid(), "identity": procs.process_identity(os.getpid()), "boot": procs.boot_id(),
          "status_file": str(folder / "done.status")}
    check(procs.job_state(me) == ("exited", 0), "a job whose status file exists still reads as running")
    # A scoped job's pid starts in the dispatcher's own cgroup, and is measured there until it
    # moves into its scope. Read before the move, that cgroup must not become the job's: from a
    # terminal it is a ".scope" too, and the dispatcher would measure itself as the worker. A job
    # record whose pid is this process stands in for one read before the move, on any Linux.
    mine = procs.job_cgroup(os.getpid())
    if mine:
        early = {"scoped": True, "pid": os.getpid(), "cgroup": None}
        procs.job_usage(early)
        check(early["cgroup"] is None, f"the dispatcher's own cgroup {mine} was taken as a scoped job's")
    if procs.systemd_user_ok():
        # The job runs until its cgroup has been read. It was `sleep 1` until 2026-12-01, and on a
        # loaded host it could end first: an ended scope's path reads "... (deleted)", so no
        # cgroup was found.
        go = folder / "scoped.go"
        wait = 'n=0; while [ ! -e "$1" ] && [ "$n" -lt 1500 ]; do sleep 0.02; n=$((n + 1)); done'
        scoped = procs.launch(["sh", "-c", wait, "sh", str(go)], cwd=folder, env=dict(os.environ),
                              log=folder / "scoped.log", status_file=folder / "scoped.status", wrapper=wrapper,
                              scope=True, memory_max_gib=1, popens=popens)
        try:
            deadline = time.time() + 20
            while time.time() < deadline:
                if procs.job_usage(scoped) and scoped.get("cgroup"):
                    break
                time.sleep(0.02)
        finally:
            go.touch()
        check(scoped["scoped"] and (scoped.get("cgroup") or "").endswith(".scope")
              and scoped["cgroup"] != mine, f"scoped job {scoped}; this process is in {mine}")
        check(settle(scoped, popens) == ("exited", 0), "a scoped job did not exit 0")


@scenario
def admission_shedding_and_unknown_writes(root: Path) -> None:
    w = World(root, "admit")
    run_dir = w.start(w.plan([{"key": "a"}, {"key": "b"}, {"key": "c"}], memory_floor_gib=8, max_load_per_cpu=3.0))
    host = {"mem_available": 10 * GIB, "cgroup_room": None, "load_per_cpu": 0.1}
    e = engines.Engine(run_dir, env=w.env(), scopes=False, probe=lambda: dict(host))
    e.sample_host()
    check(e.admit("worker", load_matters=False) is None, "10 GiB free, an 8 GiB floor and a 2 GiB worker: refused")
    why = e.admit("worker", load_matters=False) or ""
    check(why.startswith("memory:"), f"a second worker in one tick was admitted on the same free memory ({why!r})")
    host.update(mem_available=64 * GIB, load_per_cpu=5.0)
    e.sample_host()
    check((e.admit("verify", load_matters=True) or "").startswith("load:"), "a verify job ignored a load of 5 per CPU")
    check(e.admit("worker", load_matters=False) is None, "load gated a worker")
    e.state["measured"]["worker"] = [12 * GIB] * 3
    host.update(mem_available=16 * GIB, load_per_cpu=0.1)
    e.sample_host()
    check((e.admit("worker", load_matters=False) or "").startswith("memory:"), "a measured 12 GiB peak was ignored")
    tasks = e.state["tasks"]
    for key, kind in (("a", "worker"), ("b", "worker"), ("c", "land")):
        tasks[key]["job"] = procs.launch(["sleep", "30"], cwd=w.repo, env=dict(os.environ),
                                         log=run_dir / f"{key}.log", status_file=run_dir / f"{key}.status",
                                         wrapper=e.wrapper, scope=False, kind=kind, popens=e.popens)
        time.sleep(0.02)
    try:
        host["mem_available"] = 6 * GIB
        e.sample_host()
        e.shed(time.time())
        check((tasks["b"]["job"].get("kill_reason") or "").startswith("shed:"), "the youngest worker was not shed")
        check(not tasks["a"]["job"].get("kill_reason") and not tasks["c"]["job"].get("kill_reason"),
              "shedding stopped an older worker or a land job")
        e.shed(time.time())
        check(not tasks["a"]["job"].get("kill_reason"), "a second job was shed within 30 s")
        e.last_shed = 0.0
        e.shed(time.time())
        check(not tasks["a"]["job"].get("kill_reason"), "the last job was shed above half the floor")
        host["mem_available"] = 3 * GIB
        e.sample_host()
        e.shed(time.time())
        check((tasks["a"]["job"].get("kill_reason") or "").startswith("shed:"), "the last job survived below half the floor")
    finally:
        procs.terminate_all([t["job"] for t in tasks.values()], "stop: test over", grace=5, popens=e.popens)

    # A doubling wait stops at its cap instead of raising OverflowError once its count passes 1,024.
    # Each call site is driven, not backoff() alone, so a site that doubles by hand again turns this
    # red. land_refused is the one a run reaches: a short backoff_cap_seconds in a long window.
    now, cap = 1000.0, float(e.settings["backoff_cap_seconds"])
    t = tasks["b"]
    t.update(land_refusals=5000, land_refused_since=now, pr=7)
    e.land_refused(t, "the forge refused", now)
    check(t.get("not_before") == now + cap, f"refusal 5001 did not wait the {cap:g} s cap: {t.get('not_before')}")
    t = tasks["c"]
    t["abnormal_streak"] = 5000
    e.retry(t, "the worker crashed", abnormal=True, now=now)
    check(t["phase"] == "queued" and t.get("not_before") == now + cap,
          f"abnormal exit 5001 did not wait the {cap:g} s cap: {t['phase']}, {t.get('not_before')}")
    runtime = next(iter(e.state["runtimes"]))
    e.state["runtimes"][runtime]["strikes"] = 5000
    e.cool_down(runtime, now)
    check(e.state["runtimes"][runtime]["cooldown_until"] == now + 3600.0,
          f"rate-limit strike 5001 did not rest the 1 h cap: {e.state['runtimes'][runtime]['cooldown_until']}")

    class Stub:
        def __init__(self, landed: bool):
            self.landed = landed

        def show(self, task_id: str) -> dict[str, Any]:
            return {"state": "in_progress" if self.landed else "open"}

    def unknown() -> None:
        raise ledgers.LedgerError("tasks claim: Beads timed out; write outcome is unknown", unknown=True)

    t = tasks["a"]
    e.ledger = Stub(True)
    e.ledger_write(t, unknown, lambda task: task["state"] == "in_progress")
    e.ledger = Stub(False)
    refused(lambda: e.ledger_write(t, unknown, lambda task: task["state"] == "in_progress"), "did not land",
            kind=ledgers.LedgerError)


@scenario
def git_paths_and_env_links(root: Path) -> None:
    repo = root / "git-repo"
    sh(["git", "init", "-q", "-b", "main", repo])
    for name in ("a.txt", "b.txt"):
        (repo / name).write_text(f"{name}\n" * 20)
    sh(["git", "add", "."], cwd=repo)
    sh(["git", "commit", "-q", "-m", "chore: two files"], cwd=repo)
    base = gitops.head(repo)
    sh(["git", "mv", "a.txt", "c.txt"], cwd=repo)
    (repo / "b.txt").write_text("changed\n")
    (repo / "u.txt").write_text("untracked\n")
    dirty = gitops.dirty_paths(repo)
    check(sorted(dirty) == ["b.txt", "c.txt", "u.txt"], f"dirty paths {dirty}")
    (repo / "u.txt").unlink()
    sh(["git", "commit", "-q", "-am", "refactor: rename"], cwd=repo)
    changed = gitops.changed_paths(repo, base)
    check(sorted(changed) == ["a.txt", "b.txt", "c.txt"], f"a rename must count as both names: {changed}")
    # The liveness probe runs while an agent works in the tree, so it must never take index.lock:
    # a stale index (a touched file) is what makes a plain `git status` rewrite it.
    index = repo / ".git" / "index"
    before = index.stat().st_mtime_ns
    time.sleep(0.05)
    os.utime(repo / "b.txt")
    gitops.tree_fingerprint(repo)
    gitops.dirty_paths(repo)
    check(index.stat().st_mtime_ns == before, "the status probe rewrote the index: it takes index.lock, "
                                              "which an agent's own git commit then trips over")
    (repo / ".venv").mkdir()
    # Git records a worktree under its real path; reach it through a symlink, as macOS
    # /tmp and /var are, so a lookup by the given spelling fails here too, not only on a Mac.
    (root / "wt-real").mkdir()
    (root / "wt-link").symlink_to(root / "wt-real", target_is_directory=True)
    worktree = root / "wt-link" / "git-wt"
    gitops.add_worktree(repo, worktree, "fast-run/t/x", base)
    gitops.add_worktree(repo, worktree, "fast-run/t/x", base)   # a crash left it: reused, not refused
    links = gitops.link_env(repo, worktree)
    check(links == [".venv"] and (worktree / ".venv").is_symlink(), f"links {links}")
    check(gitops.dirty_paths(worktree) == [".venv"], "the fixture's link is not visible to git; the next check proves nothing")
    gitops.exclude_paths(gitops.common_dir(repo), links)
    check(gitops.dirty_paths(worktree) == [], f"an excluded env link still dirties the tree: {gitops.dirty_paths(worktree)}")
    shutil.rmtree(root / "wt-real" / "git-wt")   # a crash took the directory; git still holds the worktree
    problems = gitops.remove_worktree(repo, worktree, "fast-run/t/x", None)
    check(not problems and not gitops.branch_exists(repo, "fast-run/t/x")
          and gitops.registered_ref(repo, worktree) is None,
          f"a worktree whose directory is gone was not cleaned up: {problems}")
    # The base check's tree: detached at exactly the commit asked for. A leftover at another
    # commit, or one with an untracked file, is replaced; the same clean tree is reused.
    detached, later = root / "git-base", gitops.head(repo)
    gitops.add_detached_worktree(repo, detached, base)
    (detached / "stray.txt").write_text("left by a crash\n")
    gitops.add_detached_worktree(repo, detached, base)
    check(not (detached / "stray.txt").exists(), "a base worktree left dirty was reused")
    gitops.add_detached_worktree(repo, detached, later)
    check(gitops.head(detached) == later and gitops.registered_ref(repo, detached) == "",
          f"a base worktree left at {base[:12]} was reused for {later[:12]}: HEAD {gitops.head(detached)[:12]}")
    check(gitops.is_ancestor(repo, base, later) and not gitops.is_ancestor(repo, later, base), "is_ancestor misjudged")
    for line, want in (("- Env bootstrap: [the command]", None), ("- Env bootstrap: N/A", None),
                       ("- Env bootstrap: make deps", "make deps")):
        (repo / "CLAUDE.md").write_text(f"# x\n{line}\n")
        check(gitops.env_bootstrap_command(repo) == want, f"{line!r} read as {gitops.env_bootstrap_command(repo)!r}")


# ─── Runner ───────────────────────────────────────────────────────────

def main(argv: list[str]) -> int:
    global CLI
    only = set()
    if "--only" in argv:
        only = set(argv[argv.index("--only") + 1].split(","))
    keep = "--keep" in argv
    import fast_run_selftest_base  # noqa: F401,E402  (the base check's scenarios register on import)
    selected = [fn for fn in SCENARIOS if not only or fn.__name__ in only]
    unknown = only - {fn.__name__ for fn in SCENARIOS}
    if unknown:
        print(f"fast-run self-test: no scenario {sorted(unknown)}")
        return 2
    root = Path(tempfile.mkdtemp(prefix="fast-run-selftest-"))
    configure_env(root)
    CLI = load_cli()
    started = time.time()

    first_failure = threading.Lock()

    def one(fn: Callable[[Path], None]) -> tuple[str, str, str, float]:
        t0 = time.time()
        try:
            fn(root)
            return fn.__name__, "PASS", "", time.time() - t0
        except Aborted:
            return fn.__name__, "SKIP", "", time.time() - t0
        except Exception as exc:
            detail = str(exc) if isinstance(exc, Failure) else traceback.format_exc(limit=8)
            with first_failure:
                if ABORT.is_set():
                    # Another scenario failed first and stopped this one's dispatcher mid-run:
                    # what this check read may be that stop, not a defect of its own.
                    return fn.__name__, "SKIP", f"(after another failure) {detail}", time.time() - t0
                ABORT.set()
            return fn.__name__, "FAIL", detail, time.time() - t0

    with ThreadPoolExecutor(max_workers=len(selected)) as pool:
        rows = list(pool.map(one, selected))
    failed = [r for r in rows if r[1] == "FAIL"]
    for name, verdict, detail, seconds in rows:
        if verdict != "SKIP" or detail:
            print(f"{verdict} {name} ({seconds:.1f} s)" + (f"\n    {detail}" if detail else ""))
    skipped = sum(r[1] == "SKIP" for r in rows)
    print(f"fast-run self-test: {len(rows) - len(failed) - skipped} passed, {len(failed)} failed"
          + (f", {skipped} stopped early" if skipped else "") + f" in {time.time() - started:.1f} s")
    if keep or failed:
        print(f"scratch kept: {root}" if keep else "", end="")
    if not keep:
        shutil.rmtree(root, ignore_errors=True)
    return 1 if failed else 0
