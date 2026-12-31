#!/usr/bin/env python3
"""fast_run_engine.py — the fast-run (快跑) dispatcher's state machine.

One engine owns one run: a validated plan (fast_run_plan.py) whose tasks it moves
through these phases, each in its own worktree and branch, without a human:

  waiting    a dependency has not merged yet
  queued     ready; waits for a runtime slot, memory, or a backoff to pass
  preparing  the project's env bootstrap command runs in the new worktree
  working    a worker (claude -p, codex exec or kimi -p) runs the task
  verifying  the DISPATCHER runs the task's verify command (worker reports are not evidence)
  gate_wait  submitted locally, waiting for a gate slot
  gating     the repository's full gate (ci-local.py --json, or a configured command)
  base_wait  the gate failed on named steps; the commit the branch was built on is gated
             once per run (fast_run_base.py): red on the same steps holds the task as
             blocked, reported once per red base, and anything else sends it back
  landing    publish the gated commit, then land-pr.py merges the pull request into the current default branch
  merged     accepted in the ledger; dependents become ready, worktree removed
  blocked    needs a human (the reason and the unblock command are in blockers.md)
  failed     max_attempts attempts did not pass

After a worker exits, however it exited, the engine checks the worktree itself:
the branch has commits on top of the base, nothing is modified or untracked, and
every changed path is inside the task's `owns`. A failed check, a red verify, a
red gate or a merge conflict becomes the next attempt's brief, with the failure
quoted. A rate limit cools that runtime down and moves the task to another one
without spending an attempt; a stalled worker (no log output, no worktree change
and almost no CPU for `stall_seconds`) is stopped and continued.

Width is the number of ready tasks, capped by free runtime slots, live memory
admission (MemAvailable stays above `memory_floor_gib` after the job's measured
peak) and, for verify and gate jobs, load. Below the floor the youngest of our
jobs is stopped and requeued without penalty: the owner's compute policy.

Every tick ends with state.json written atomically. A restarted dispatcher re-adopts
running jobs by pid, process start time and boot id (fast_run_procs.py), so a crash
or reboot continues the run instead of starting it over.

Stdlib only.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import fast_run_agents as agents
import fast_run_base as basecheck
import fast_run_git as gitops
import fast_run_ledger as ledgers
import fast_run_plan as plans
import fast_run_procs as procs
import fast_run_quota as quota

ACTIVE = ("queued", "preparing", "working", "verifying", "gate_wait", "gating", "base_wait", "landing")
TERMINAL = ("merged", "blocked", "failed")
UNCHARGED: tuple[str, ...] = basecheck.UNCHARGED  # kill reasons that do not spend an attempt
GIB = 1024 ** 3
DEFAULT_ESTIMATE_GIB = {"prepare": 2.0, "worker": 2.0, "verify": 4.0, "gate": 8.0, "land": 0.5}
LEDGER_REFUSALS = ("not ready or another session holds it", "owner or status changed",
                   "exact submitted head", "separate reviewing session", "checkout must be clean",
                   "submission head must match", "fresh destination session",
                   "belongs to a different project", "different content", "no task ")
LAND_EXIT = {10: "the pull request is not open", 11: "the pull request is a draft",
             12: "its base is not the default branch", 13: "no gate record",
             14: "the gate record is red", 15: "the gate record names another head",
             16: "the gate record certifies nothing (dirty, PARTIAL, FLAKY or no verdict)",
             17: "it conflicts with the current default branch", 18: "the forge refused the merge",
             19: "the forge never reported mergedAt", 20: "git or gh failed",
             21: "no allowed merge method", 22: "the repository's merge check failed"}
# A git or gh failure (19, 20) that passes on its own: the forge answering 5xx, a timeout, a dropped
# connection. Such a land waits like a refused merge (land_refused_minutes), not for three quick tries.
TRANSIENT = re.compile(r"\bHTTP 5\d\d\b|status code:? 5\d\d\b|bad gateway|service unavailable|gateway time-?out"
                       r"|internal server error|timed out|connection reset|could not resolve host|unexpected eof", re.I)


def iso(ts: float | None = None) -> str:
    return datetime.fromtimestamp(time.time() if ts is None else ts, timezone.utc).isoformat(timespec="seconds")


def write_json(path: Path, data: Any, mode: int | None = None) -> None:
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(json.dumps(data, indent=1, sort_keys=True, default=str))
    if mode is not None:
        os.chmod(tmp, mode)
    os.replace(tmp, path)


def read_json(path: Path) -> Any:
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None


def short(text: str, limit: int = 300) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def last_lines(text: str, count: int = 40, limit: int = 4000) -> str:
    lines = text.rstrip().splitlines()[-count:]
    out = "\n".join(lines)
    return out[-limit:]


def backoff(base: float, n: int, cap: float) -> float:
    """The nth wait of a doubling backoff: base, twice base, four times base and so on, never more
    than cap. The exponent stops at 64, where every base the settings allow is already past every
    cap they allow. Without that stop, 2 ** 1024 does not convert to a float, and the OverflowError
    ended the dispatcher at every restart until the run was marked crash-looping."""
    return min(base * 2 ** min(n - 1, 64), cap)


def gate_command(ci_cmd: list[str]) -> list[str]:
    """ci-local.py's command line; its --json record is the job's stdout."""
    return [*ci_cmd, "--json"]


def land_command(land_cmd: list[str], pr: int, record: Path | str, worktree: Path | str, remote: str,
                 allow_partial: bool) -> list[str]:
    """land-pr.py's command line (orchestrator/tests/test_fast_run.py parses it with land-pr's own parser)."""
    argv = [*land_cmd, str(pr), "--record", str(record), "--repo", str(worktree), "--remote", remote]
    return argv + (["--allow-partial"] if allow_partial else [])


class StopRun(Exception):
    """Raised inside a tick to end the loop cleanly (a stop request)."""


class Engine(basecheck.BaseCheck):
    def __init__(self, run_dir: Path, *, env: dict[str, str] | None = None, scopes: bool = True,
                 on_tick: Callable[["Engine"], None] | None = None,
                 probe: Callable[[], dict[str, Any]] | None = None):
        self.run_dir = Path(run_dir)
        self.manifest = read_json(self.run_dir / "manifest.json")
        if not isinstance(self.manifest, dict):
            raise SystemExit(f"fast-run: {self.run_dir}/manifest.json is missing or not JSON")
        self.plan = plans.from_manifest(self.manifest["plan"], self.manifest["settings"])
        self.settings = self.plan.settings
        self.run_id = self.manifest["run_id"]
        self.repo = Path(self.manifest["repo"])
        self.common = Path(self.manifest["common_dir"])
        self.remote = self.manifest["remote"]
        self.base = self.manifest["base"]
        self.env = dict(env if env is not None else os.environ)
        self.scopes = scopes
        self.on_tick = on_tick
        self.probe = probe   # the self-test's fixed host; None = measure this host
        self.popens: dict[int, Any] = {}
        self.stopping = False
        self.stopping_jobs = False   # stop_jobs is reaping: a job that ended starts no follow-on
        self.last_shed = 0.0
        self.host: dict[str, Any] = {}
        commands = self.settings.get("commands") or {}
        self.usage = quota.Usage()
        self.commands = commands
        self.exes = agents.available(commands, self.settings["slots"])
        here = Path(__file__).absolute().parent
        python = self.manifest.get("python") or sys.executable
        self.gh = commands.get("gh") or ["gh"]
        self.land_cmd = commands.get("land") or [python, str(here / "land-pr.py")]
        self.ci_cmd = commands.get("ci_local") or [python, str(here / "ci-local.py")]
        self.wrapper = procs.write_wrapper(self.run_dir / "job.sh")
        self.ledger = self._open_ledger()
        loaded = read_json(self.run_dir / "state.json")
        self.state = loaded if isinstance(loaded, dict) else self._new_state()
        self.state.setdefault("bases", {})   # a state written before the base check has none
        for spec in self.plan.tasks:    # a task added by no one cannot appear; a missing one is new
            self.state["tasks"].setdefault(spec.key, self._new_task(spec))

    # ─── Setup and persistence ───────────────────────────────────────

    def _open_ledger(self):
        if self.manifest["ledger"] == "local":
            return ledgers.LocalLedger(self.run_dir / "ledger.json", project=self.run_id)
        prefix = self.commands.get("tasks_helper") or [self.manifest.get("python") or sys.executable,
                                                       self.manifest["tasks_helper"]]
        return ledgers.TasksLedger(prefix, self.repo)

    def _new_state(self) -> dict[str, Any]:
        return {"schema": "clade.fast-run.state/v1", "run_id": self.run_id, "phase": "running",
                "started": time.time(), "updated": time.time(), "tasks": {},
                "runtimes": {r: {"cooldown_until": 0.0, "strikes": 0, "unavailable": None}
                             for r in agents.PREFERENCE},
                "measured": {}, "daemon": {"starts": [], "clean_exit": True}, "bases": {}}

    def _new_task(self, spec: plans.TaskSpec) -> dict[str, Any]:
        return {"key": spec.key, "task_id": self.manifest["task_ids"][spec.key], "phase": "waiting",
                "since": time.time(), "attempt": 0, "launches": 0, "seq": 0, "abnormal_streak": 0,
                "fail_streak": 0, "runtime": None, "sessions": {}, "worktree": None,
                "branch": f"fast-run/{self.run_id}/{spec.key}", "base_sha": None,
                "env_links": [], "prepared": False, "claimed": False, "job": None,
                "not_before": 0.0, "feedback": None, "failed_at": None, "head": None, "submitted_head": None,
                "submitted_by": None, "pushed_head": None, "pr": None, "pr_url": None,
                "gate": None, "land_tries": 0, "land_refused_tries": 0, "land_refused_since": None,
                "land_refusals": 0, "reason": None, "resume_phase": None, "owns_added": [],
                "note": None, "waiting_for": None, "history": [], "live": None,
                "last_event": None, "heartbeat_at": 0.0, "ledger_error_since": None, "peaks": {},
                "held_on": None, "base_check": None}

    def save(self) -> None:
        self.state["updated"] = time.time()
        write_json(self.run_dir / "state.json", self.state)

    def event(self, key: str | None, kind: str, **detail: Any) -> None:
        record = {"at": iso(), "task": key, "event": kind, **detail}
        with open(self.run_dir / "events.jsonl", "a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, default=str) + "\n")
        if key:
            self.state["tasks"][key]["last_event"] = f"{kind}: {short(detail.get('detail', ''), 160)}".rstrip(": ")

    def spec(self, key: str) -> plans.TaskSpec:
        """The plan's task, owning also the paths an `unblock --own` added (state: owns_added),
        so the scope check, the worker's brief and the PR body all read one list."""
        spec = self.plan.task(key)
        added = [p for p in self.state["tasks"][key].get("owns_added") or [] if p not in spec.owns]
        return dataclasses.replace(spec, owns=[*spec.owns, *added]) if added else spec

    def setphase(self, t: dict[str, Any], phase: str, **fields: Any) -> None:
        if t["phase"] != phase:
            t["since"] = time.time()
        t["phase"] = phase
        t["waiting_for"] = None
        t.update(fields)

    # ─── The loop ────────────────────────────────────────────────────

    def run(self, *, deadline: float | None = None) -> int:
        """Run until nothing can progress (0), a stop request (0) or `deadline` (3)."""
        self.record_start()
        self.adopt()
        try:
            while True:
                if self.stopping:
                    raise StopRun()
                self.consume_commands()
                self.tick()
                if self.on_tick:
                    self.on_tick(self)
                if self.finished() and not self.merged_after_block():
                    break
                self.save()
                if deadline is not None and time.time() > deadline:
                    self.event(None, "deadline", detail="the caller's deadline passed")
                    self.stop_jobs("stop: the caller's deadline passed")
                    self.state["phase"] = "stopped"
                    self.state["daemon"]["clean_exit"] = True
                    self.save()
                    return 3
                time.sleep(float(self.settings["poll_seconds"]))
        except StopRun:
            self.stop_jobs("stop: the owner stopped the run")
            self.state["phase"] = "stopped"
            self.state["daemon"]["clean_exit"] = True
            self.write_status()
            self.save()
            return 0
        except Exception as exc:
            # Jobs keep running in their own scopes; the restarted daemon adopts them.
            self.event(None, "crash", detail=f"{type(exc).__name__}: {exc}")
            self.save()
            raise
        self.finish()
        return 0

    def record_start(self) -> None:
        daemon = self.state["daemon"]
        now = time.time()
        if not daemon.get("clean_exit", True):
            daemon["crashes"] = [t for t in daemon.get("crashes", []) if now - t < 1800] + [now]
            self.event(None, "restart", detail=f"the dispatcher restarted after an unclean exit "
                                               f"({len(daemon['crashes'])} in 30 min)")
            if len(daemon["crashes"]) >= 5:
                self.state["phase"] = "crash-looping"
                self.write_blockers(extra=["The dispatcher exited uncleanly 5 times in 30 minutes; "
                                           f"read {self.run_dir}/daemon.log, fix the cause, then "
                                           f"`fast-run.py resume --run {self.run_id}`."])
                self.save()
                raise SystemExit(0)   # exit 0: a supervisor must not restart a crash loop
        daemon["starts"] = daemon.get("starts", [])[-20:] + [now]
        daemon["clean_exit"] = False
        daemon["pid"] = os.getpid()
        self.state["phase"] = "running"
        self.save()

    def tick(self) -> None:
        now = time.time()
        self.sample_host()
        self.poll_jobs(now)
        self.watch(now)
        self.shed(now)
        self.heartbeats(now)
        self.release_ready()
        self.dispatch(now)
        self.start_verifies(now)
        self.base_refetch_due(now)
        self.start_base_gates(now)
        self.start_gates(now)
        self.start_lands(now)
        # start_lands accepts a pull request the forge merged though its land failed or was stopped
        # (a 502, a restart), after the release above: queue its dependents now, or run() finds
        # nothing active and finishes with them still waiting.
        self.release_ready()
        self.write_status()

    def finished(self) -> bool:
        # A fetch of the base that failed after a merge is tried again (BaseCheck.base_refetch_later):
        # until then the tasks it may release are held, and holding them alone would end the run.
        return not (self.state.get("base_refetch")
                    or any(t["phase"] in ACTIVE or t.get("job") for t in self.state["tasks"].values()))

    def adopt(self) -> None:
        """After a restart: keep polling live jobs; jobs that ended while we were down are read normally."""
        for key, t in self.state["tasks"].items():
            job = t.get("job")
            if not job:
                continue
            state, _ = procs.job_state(job, self.popens)
            if state == "running":
                self.event(key, "adopted", detail=f"{job['kind']} pid {job['pid']} still running")
            elif state == "killed" and not job.get("kill_reason"):
                job["kill_reason"] = "restart: the job was gone when the dispatcher restarted"

    def stop_jobs(self, reason: str) -> None:
        jobs = [t["job"] for t in self.state["tasks"].values() if t.get("job")]
        procs.terminate_all(jobs, reason, popens=self.popens)
        self.stopping_jobs = True
        try:
            for t in self.state["tasks"].values():
                if t.get("job"):
                    self.poll_one(t, time.time())
        finally:
            self.stopping_jobs = False

    def finish(self) -> None:
        tasks = self.state["tasks"].values()
        merged = sum(t["phase"] == "merged" for t in tasks)
        self.state["phase"] = "finished"
        self.state["outcome"] = "merged" if merged == len(self.state["tasks"]) else ("partial" if merged else "none")
        self.state["daemon"]["clean_exit"] = True
        self.remove_base_worktrees()
        self.write_status()
        self.write_blockers()
        self.write_summary()
        self.save()
        env_file = self.run_dir / "env.json"
        if env_file.exists():
            env_file.unlink()   # the captured environment can hold credentials; resume captures it afresh
        self.event(None, "finished", detail=f"{merged} of {len(self.state['tasks'])} merged")

    # ─── Commands from the CLI (unblock) ─────────────────────────────

    def consume_commands(self) -> None:
        inbox = self.run_dir / "commands"
        if not inbox.is_dir():
            return
        for path in sorted(inbox.glob("*.json")):
            command = read_json(path) or {}
            path.unlink()
            t = self.state["tasks"].get(command.get("task"))
            if command.get("op") != "unblock" or t is None:
                continue
            job = t.get("job")
            if job and job["kind"] in basecheck.BASE_KINDS and t["phase"] == "base_wait" and t.get("held_on"):
                self.hand_on_base_job(t)   # to another task waiting on that base, or stopped
            if t.get("job"):
                path.write_text(json.dumps(command))   # its job is still stopping: apply next tick
                continue
            t.pop("unblocking", None)   # consumed, applied or not: t may carry a base gate again
            own = [p for p in command.get("own") or [] if p not in (t.get("owns_added") or [])]
            if own and t["phase"] != "merged":
                # Checked by the CLI against every task that may run at the same time. Applied even
                # when a second unblock finds the task already back at work: the paths are the owner's.
                t["owns_added"] = sorted({*(t.get("owns_added") or []), *own})
                self.event(t["key"], "owns-added", detail=", ".join(own))
            rechecking = t["phase"] == "base_wait" and t.get("held_on")   # a merge moved a held task here
            if t["phase"] not in ("blocked", "failed") and not rechecking:
                self.event(t["key"], "unblock-ignored", detail=f"the task is {t['phase']}, not blocked")
                continue
            if t["phase"] == "failed" or command.get("reset_attempts"):
                t["attempt"], t["launches"], t["abnormal_streak"], t["fail_streak"] = 0, 0, 0, 0
            t["note"] = command.get("note") or t.get("note")
            t["reason"], t["ledger_error_since"] = None, None
            t["failed_at"] = None   # the owner says something changed: the same commit may run again
            t["land_refused_since"], t["land_refusals"] = None, 0   # and a refused merge gets a full window
            t["held_on"], t["base_check"] = None, None   # a held task goes back, whatever the base says
            resume = t.get("resume_phase") or "queued"
            if command.get("clear_runtimes"):
                for r in self.state["runtimes"].values():
                    r["unavailable"], r["cooldown_until"], r["strikes"] = None, 0.0, 0
            self.setphase(t, resume, not_before=0.0, resume_phase=None)
            self.event(t["key"], "unblocked", detail=command.get("note") or "")

    # ─── Host admission ──────────────────────────────────────────────

    def sample_host(self) -> None:
        if self.probe is not None:
            self.host = dict(self.probe())
            return
        avail, room, load = procs.mem_available(), procs.cgroup_room(), procs.load_per_cpu()
        self.host = {"mem_available": avail, "cgroup_room": room, "load_per_cpu": load}

    def estimate(self, kind: str) -> float:
        peaks = self.state["measured"].get(kind) or []
        default = DEFAULT_ESTIMATE_GIB.get(kind, 2.0) * GIB
        return max(peaks[-10:]) if len(peaks) >= 3 else default

    def admit(self, kind: str, *, load_matters: bool) -> str | None:
        """None when a `kind` job may start now; otherwise what it waits for."""
        floor = float(self.settings["memory_floor_gib"]) * GIB
        need = self.estimate(kind)
        avail, room = self.host.get("mem_available"), self.host.get("cgroup_room")
        if avail is not None and avail - need < floor:
            return (f"memory: {avail / GIB:.1f} GiB available, the floor is {floor / GIB:g} GiB "
                    f"and a {kind} job needs about {need / GIB:.1f} GiB")
        if room is not None and room - need < floor:
            return f"memory: {room / GIB:.1f} GiB left under this user's cgroup limit"
        load = self.host.get("load_per_cpu")
        if load_matters and load is not None and load > float(self.settings["max_load_per_cpu"]):
            return f"load: {load:.2f} per CPU, above {self.settings['max_load_per_cpu']}"
        # Reserve it: the next admission in this tick must not count the same free memory.
        if avail is not None:
            self.host["mem_available"] = avail - need
        if room is not None:
            self.host["cgroup_room"] = room - need
        return None

    def note_peak(self, t: dict[str, Any], kind: str) -> None:
        peak = t["peaks"].pop(kind, 0)
        if peak:
            self.state["measured"].setdefault(kind, []).append(peak)
            self.state["measured"][kind] = self.state["measured"][kind][-20:]

    # ─── Dispatch ────────────────────────────────────────────────────

    def release_ready(self) -> None:
        tasks = self.state["tasks"]
        for key, t in tasks.items():
            if t["phase"] == "waiting" and all(tasks[d]["phase"] == "merged" for d in self.spec(key).depends_on):
                self.setphase(t, "queued", not_before=0.0)
                self.event(key, "ready", detail="every dependency merged")

    def used(self, runtime: str) -> int:
        return sum(1 for t in self.state["tasks"].values()
                   if t["phase"] in ("preparing", "working") and t["runtime"] == runtime)

    def choose_runtime(self, t: dict[str, Any], spec: plans.TaskSpec, free: dict[str, int],
                       now: float) -> tuple[str | None, str]:
        names = [spec.runtime] if spec.runtime != "any" else list(agents.PREFERENCE)
        states = self.state["runtimes"]
        installed = [r for r in names if r in self.exes]
        alive = [r for r in installed if not states[r]["unavailable"]]
        if not alive:
            why = "; ".join(f"{r}: {states[r]['unavailable'] or 'not installed or no slots'}" for r in names)
            return None, f"BLOCK:no runtime can take it ({why})"
        cool = [r for r in alive if states[r]["cooldown_until"] <= now]
        if not cool:
            until = min(states[r]["cooldown_until"] for r in alive)
            return None, f"rate limits: every runtime is cooling down until {iso(until)}"
        open_ = [r for r in cool if free.get(r, 0) > 0]
        if not open_:
            return None, f"a free slot on {', '.join(cool)}"
        # Custom commands need not use the login of the CLI on PATH.
        if len(open_) > 1 and not any(r in self.commands for r in open_):
            open_ = self.usage.prefer(open_, self.env, now)
        current = t.get("runtime")
        if current in open_ and not (t["fail_streak"] >= 2 and len(open_) > 1):
            return current, ""
        others = [r for r in open_ if r != current] or open_
        return max(others, key=lambda r: (free[r], -agents.PREFERENCE.index(r))), ""

    def dispatch(self, now: float) -> None:
        free = {r: int(self.settings["slots"].get(r, 0)) - self.used(r) for r in self.exes}
        order = {spec.key: i for i, spec in enumerate(self.plan.tasks)}
        queued = [t for t in self.state["tasks"].values() if t["phase"] == "queued"]
        queued.sort(key=lambda t: (0 if t["attempt"] else 1, self.spec(t["key"]).priority, order[t["key"]]))
        cap = 3 * int(self.settings["max_attempts"])
        for t in queued:
            if t["launches"] >= cap:
                # Rate limits, stops and restarts spend no attempt, so they are capped here instead.
                self.setphase(t, "failed", resume_phase="queued",
                              reason=f"{t['launches']} launches without passing ({t['attempt']} counted attempts; "
                                     "rate limits, sheds and restarts are not counted but are capped at "
                                     f"{cap})")
                self.event(t["key"], "failed", detail=t["reason"])
                self.write_blockers()
                continue
            if t["not_before"] > now:
                t["waiting_for"] = f"backoff until {iso(t['not_before'])}"
                continue
            spec = self.spec(t["key"])
            runtime, why = self.choose_runtime(t, spec, free, now)
            if runtime is None:
                if why.startswith("BLOCK:"):
                    self.block(t, why[len("BLOCK:"):], resume="queued")
                else:
                    t["waiting_for"] = why
                continue
            refused = self.admit("prepare" if not t["prepared"] else "worker", load_matters=False)
            if refused:
                t["waiting_for"] = refused
                break   # memory is host-wide: nothing later in the queue fits either
            if self.start_attempt(t, spec, runtime, now):
                free[runtime] -= 1

    def session_for(self, t: dict[str, Any], runtime: str) -> str:
        if runtime not in t["sessions"]:
            parent = self.manifest["dispatcher_session"]
            t["sessions"][runtime] = self.ledger.session(runtime, parent)["session_id"]
        return t["sessions"][runtime]

    def holder(self, t: dict[str, Any]) -> str | None:
        return t["sessions"].get(t["runtime"]) if t.get("runtime") else None

    def start_attempt(self, t: dict[str, Any], spec: plans.TaskSpec, runtime: str, now: float) -> bool:
        key = t["key"]
        try:
            session = self.session_for(t, runtime)
            if not t["claimed"]:
                self.ledger_write(t, lambda: self.ledger.claim(t["task_id"], session),
                                  lambda task: task.get("assignee") == session and task.get("state") == "in_progress")
                t["claimed"] = True
                self.event(key, "claimed", detail=f"{t['task_id']} as {session}")
            elif t.get("runtime") and t["runtime"] != runtime:
                previous = self.holder(t)
                context = (f"fast-run {self.run_id}: moving {key} from {t['runtime']} to {runtime} "
                           f"after: {short(t.get('feedback') or 'a rate limit or unavailable runtime', 200)}")
                self.ledger_write(t, lambda: self.ledger.handoff(t["task_id"], previous, session, "in_progress", context),
                                  lambda task: task.get("assignee") == session)
                self.event(key, "handoff", detail=f"{t['runtime']} → {runtime}")
                t["fail_streak"] = 0   # the new runtime gets its own two tries before another switch
        except ledgers.LedgerError as exc:
            return self.ledger_trouble(t, exc, "queued")
        t["runtime"] = runtime
        t["ledger_error_since"] = None
        if not t["worktree"]:
            try:
                self.create_worktree(t)
            except gitops.GitError as exc:
                self.block(t, f"cannot create its worktree: {exc}", resume="queued")
                return False
        if not t["prepared"]:
            command = self.manifest.get("env_bootstrap")
            if command:
                job = self.launch(t, "prepare", ["/bin/sh", "-c", command], Path(t["worktree"]),
                                  self.attempt_path(t, "prepare.log", launch=False))
                self.setphase(t, "preparing", job=job)
                self.event(key, "preparing", detail=command)
                return True
            self.finish_prepare(t)
        self.launch_worker(t, spec, now)
        return True

    def create_worktree(self, t: dict[str, Any]) -> None:
        base_sha = gitops.fetch_base(self.repo, self.remote, self.base, self.env)
        path = Path(self.manifest["worktree_root"]) / self.run_id / t["key"]
        gitops.add_worktree(self.repo, path, t["branch"], base_sha)
        t["worktree"], t["base_sha"] = str(path), base_sha
        self.event(t["key"], "worktree", detail=f"{path} on {t['branch']} from {base_sha[:12]}")

    def finish_prepare(self, t: dict[str, Any]) -> None:
        links = gitops.link_env(self.repo, Path(t["worktree"]))
        gitops.exclude_paths(self.common, links)
        t["env_links"] = sorted(set(t["env_links"]) | set(links))
        t["prepared"] = True

    def attempt_path(self, t: dict[str, Any], suffix: str, *, launch: bool = True) -> Path:
        directory = self.run_dir / "attempts" / t["key"]
        directory.mkdir(parents=True, exist_ok=True)
        # `seq` counts every launch and, unlike `launches`, is never reset by an unblock, so a
        # later attempt never overwrites an earlier attempt's brief, log or report.
        return directory / (f"a{t['seq']}.{suffix}" if launch else suffix)

    def child_env(self, t: dict[str, Any], *, drop: bool = True) -> dict[str, str]:
        """A job's environment. Workers pass drop=False: agents.worker_env is their one filter."""
        env = {k: v for k, v in self.env.items() if not (drop and k in agents.DROP_ENV)}
        env.pop("CLADE_FAST_RUN_BASE", None)   # set only on a base gate: a dispatcher run inside one must not pass it on
        env.update({"CLADE_FAST_RUN_RUN": self.run_id, "CLADE_FAST_RUN_TASK": t["key"]})
        return env

    def launch(self, t: dict[str, Any], kind: str, argv: list[str], cwd: Path, log: Path, *,
               env: dict[str, str] | None = None, stdin: Path | None = None,
               out: Path | None = None, fields: dict[str, Any] | None = None) -> dict[str, Any]:
        status = log.with_name(log.name + ".status")
        fuse = (float(self.settings["worker_memory_max_gib"])
                if kind in ("worker", "prepare", "verify", "base_prepare") else 0.0)
        job = procs.launch(argv, cwd=cwd, env=env or self.child_env(t), log=log, status_file=status,
                           wrapper=self.wrapper, stdin_path=stdin, out_path=out, memory_max_gib=fuse,
                           scope=self.scopes, kind=kind, popens=self.popens)
        job.update(fields or {})
        t["job"] = job
        self.save()   # a dispatcher that dies right now must find this job and adopt it
        return job

    def launch_worker(self, t: dict[str, Any], spec: plans.TaskSpec, now: float) -> None:
        runtime = t["runtime"]
        t["attempt"] += 1
        t["launches"] += 1
        t["seq"] = t.get("seq", 0) + 1
        t["checked"], t["verified_head"] = False, None
        wt = Path(t["worktree"])
        report = self.attempt_path(t, "report.md")
        if report.exists():
            report.unlink()
        try:
            mb = gitops.merge_base(wt, "HEAD", f"refs/remotes/{self.remote}/{self.base}")
            history = gitops.log_since(wt, mb)
        except gitops.GitError:
            history = ""
        ctx = {"worktree": str(wt), "branch": t["branch"], "base": self.base,
               "base_sha": t["base_sha"] or "", "report": str(report), "attempt": t["attempt"],
               "feedback": t.get("feedback"), "history": history, "note": t.get("note"),
               "committer": bool(shutil.which("committer", path=self.env.get("PATH")))}
        prompt = agents.render_prompt(spec, ctx)
        prompt_file = self.attempt_path(t, "prompt.md")
        prompt_file.write_text(prompt)
        effort = spec.resolved_effort
        argv, stdin = agents.command(runtime, self.exes[runtime], worktree=wt, prompt_file=prompt_file,
                                     prompt_text=prompt, last_message=self.attempt_path(t, "last.md"),
                                     effort=effort, model=(self.settings.get("models") or {}).get(runtime),
                                     templated=runtime in self.commands)
        env = agents.worker_env(self.child_env(t, drop=False),
                                task_id=f"fast-run-{self.run_id}-{t['key']}-a{t['seq']}",
                                worktree=wt, shadow=self.run_dir / "shadow" / t["key"], report=report)
        job = self.launch(t, "worker", argv, wt, self.attempt_path(t, "log"), env=env, stdin=stdin)
        job["report"], job["attempt"], job["runtime"] = str(report), t["attempt"], runtime
        try:
            tree = gitops.tree_fingerprint(wt)
        except gitops.GitError:
            tree = ""
        t["live"] = {"at": now, "size": 0, "tree": tree, "cpu": 0.0, "progress_at": now}
        self.setphase(t, "working", job=job)
        t["history"].append({"attempt": t["attempt"], "launch": t["launches"], "seq": t["seq"], "runtime": runtime,
                             "effort": agents.effort_applied(runtime, effort), "started": iso(now),
                             "log": job["log"], "outcome": None})
        self.event(t["key"], "launch", detail=f"attempt {t['attempt']} on {runtime} "
                                              f"(effort: {agents.effort_applied(runtime, effort)})")

    # ─── Jobs ending ─────────────────────────────────────────────────

    def poll_jobs(self, now: float) -> None:
        for t in self.state["tasks"].values():
            if t.get("job"):
                self.poll_one(t, now)

    def poll_one(self, t: dict[str, Any], now: float) -> None:
        job = t["job"]
        state, rc = procs.job_state(job, self.popens)
        if state == "running":
            return
        t["job"] = None
        kind = job["kind"]
        self.note_peak(t, kind)
        if kind in basecheck.BASE_KINDS:
            self.after_base_job(t, job, state, rc, now)   # whatever became of the task carrying it
            return
        if t["phase"] in TERMINAL:
            return   # stopped because the task was blocked; nothing to move
        if kind == "prepare":
            if (job.get("kill_reason") or "").startswith(UNCHARGED):
                self.setphase(t, "queued", not_before=now)   # the bootstrap runs again next time
                return
            if rc != 0:
                self.event(t["key"], "prepare-failed", detail=f"exit {rc}; continuing without it (see {job['log']})")
            self.finish_prepare(t)
            self.launch_worker(t, self.spec(t["key"]), now)
        elif kind == "worker":
            self.after_worker(t, job, state, rc, now)
        elif kind == "verify":
            self.after_verify(t, job, state, rc, now)
        elif kind == "gate":
            self.after_gate(t, job, state, rc, now)
        elif kind == "land":
            self.after_land(t, job, state, rc, now)

    def after_worker(self, t: dict[str, Any], job: dict[str, Any], state: str, rc: int | None, now: float) -> None:
        key, runtime = t["key"], job.get("runtime") or t["runtime"]
        reason = job.get("kill_reason") or ""
        log_tail = procs.tail(job["log"], 6000)
        record = t["history"][-1] if t["history"] else {}
        record.update({"ended": iso(now), "exit": rc, "state": state, "kill": reason or None})
        report = ""
        try:
            report = Path(job["report"]).read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            pass
        record["report"] = short(report, 400) if report else None
        if report.startswith("BLOCKED:"):
            record["outcome"] = "blocked"
            self.block(t, f"the worker needs a human: {short(report.splitlines()[0][len('BLOCKED:'):], 400)}",
                       resume="queued")
            return
        if reason.startswith(UNCHARGED):
            record["outcome"] = "interrupted"
            t["attempt"] -= 1
            self.setphase(t, "queued", not_before=now)
            self.event(key, "interrupted", detail=reason)
            return
        failed_exit = state != "exited" or rc != 0
        if failed_exit and not reason:
            kind = agents.classify(log_tail)
            if kind == "rate_limit":
                record["outcome"] = "rate-limited"
                t["attempt"] -= 1
                self.cool_down(runtime, now)
                self.setphase(t, "queued", not_before=now)
                self.event(key, "rate-limited", detail=f"{runtime} reports a limit; the task moves on")
                return
            if kind == "auth":
                record["outcome"] = "auth"
                t["attempt"] -= 1
                self.state["runtimes"][runtime]["unavailable"] = f"not logged in (see {job['log']})"
                self.setphase(t, "queued", not_before=now)
                self.event(key, "runtime-unavailable", detail=f"{runtime}: authentication failed")
                return
        if not failed_exit:
            self.state["runtimes"][runtime]["strikes"] = 0
        problems = self.check_tree(t)
        if problems is None:
            return   # check_tree blocked the task
        how = ("exited 0" if not failed_exit else
               (f"was stopped ({reason})" if reason else f"exited {rc}" if state == "exited" else "was killed"))
        failed = t.get("failed_at") or {}
        if not problems and failed.get("head") == t["head"]:
            # Nothing was committed since the verify, gate or merge failed at this head, so running
            # them again tests the same tree and fails the same way (a red base, a broken machine),
            # holding a gate slot others wait for. A worker that chose to change nothing hands the
            # task to the owner with its report; one that crashed or was stopped tries again.
            if failed_exit:
                record["outcome"] = "rejected"
                self.retry(t, f"The previous attempt (on {runtime}) {how} and committed nothing, so this still "
                              f"stands:\n{failed.get('feedback') or '(no detail recorded)'}\n\n"
                              f"The last lines of its log:\n{last_lines(log_tail, 25, 2500)}",
                           abnormal=True, now=now)
                return
            record["outcome"] = "blocked"
            self.block(t, f"attempt {t['attempt']} committed nothing after the {failed.get('what')} failed at "
                          f"{t['head'][:12]}, and fast-run never tests the same commit twice on its own. "
                          f"The worker's report: {short(report, 500) if report else '(none)'}", resume="queued")
            return
        if not problems:
            record["outcome"] = "checked"
            t["abnormal_streak"] = 0
            t["checked"] = True
            self.setphase(t, "verifying", job=None)
            self.event(key, "checked", detail=f"the worker {how}; {t['head'][:12]} passed the tree checks")
            return
        record["outcome"] = "rejected"
        feedback = [f"The previous attempt (on {runtime}) {how}. The dispatcher found:"]
        feedback += [f"- {p}" for p in problems]
        if failed_exit:
            feedback += ["", "The last lines of its log:", last_lines(log_tail, 25, 2500)]
        self.retry(t, "\n".join(feedback), abnormal=failed_exit, now=now)

    def check_tree(self, t: dict[str, Any]) -> list[str] | None:
        """What is wrong with the worktree after an attempt; [] when it may be verified."""
        wt, spec = Path(t["worktree"]), self.spec(t["key"])
        try:
            try:
                gitops.fetch_base(wt, self.remote, self.base, self.env)
            except gitops.GitError as exc:
                self.event(t["key"], "fetch-failed", detail=f"{exc}; checking against the last fetched base")
            mb = gitops.merge_base(wt, "HEAD", f"refs/remotes/{self.remote}/{self.base}")
            problems = []
            if gitops.commits_since(wt, mb) == 0:
                problems.append(f"no commits on top of {self.remote}/{self.base}: commit your work "
                                "(only the files you own) before you exit")
            dirty = gitops.dirty_paths(wt)
            if dirty:
                problems.append("the tree is not clean; modified or untracked: " + ", ".join(dirty[:20])
                                + (f" and {len(dirty) - 20} more" if len(dirty) > 20 else "")
                                + ". Commit what belongs to the task and delete the rest")
            outside = [p for p in gitops.changed_paths(wt, mb) if not plans.in_scope(p, spec.owns)]
            if outside:
                problems.append("these changed paths are outside the files you own: " + ", ".join(outside[:20])
                                + ". Revert those changes in new commits (never rewrite history); "
                                  "if the task truly needs them, report BLOCKED instead")
            t["head"] = gitops.head(wt)
            return problems
        except gitops.GitError as exc:
            t["checked"] = False   # unblocking re-runs these checks before verify
            self.block(t, f"git failed while checking the worktree: {exc}", resume="verifying")
            return None

    def backoff_after(self, n: int) -> float:
        """The run's nth doubling wait: backoff_seconds, twice that and so on, up to backoff_cap_seconds."""
        return backoff(float(self.settings["backoff_seconds"]), n, float(self.settings["backoff_cap_seconds"]))

    def retry(self, t: dict[str, Any], feedback: str, *, abnormal: bool, now: float,
              failed: str | None = None) -> None:
        """Send the task back to a worker. `failed` names the check (verify, gate, merge) that failed
        at the current head: after_worker refuses to run that head again unchanged."""
        limit = int(self.settings["max_attempts"])
        if failed:
            t["failed_at"] = {"head": t["head"], "what": failed, "feedback": feedback}
        t["feedback"] = feedback
        t["fail_streak"] += 1
        t["abnormal_streak"] = t["abnormal_streak"] + 1 if abnormal else 0
        if t["attempt"] >= limit or t["launches"] >= 3 * limit:
            self.setphase(t, "failed", reason=f"{t['attempt']} attempts did not pass; the last: "
                                               f"{short(feedback, 400)}", resume_phase="queued")
            self.event(t["key"], "failed", detail=t["reason"])
            self.write_blockers()
            return
        if abnormal:
            delay = self.backoff_after(t["abnormal_streak"])
        else:
            delay = min(1.0, float(self.settings["backoff_seconds"]))
        self.setphase(t, "queued", not_before=now + delay)
        self.event(t["key"], "retry", detail=short(feedback, 300))

    def cool_down(self, runtime: str, now: float) -> None:
        r = self.state["runtimes"][runtime]
        r["strikes"] = r.get("strikes", 0) + 1
        base = float(self.settings["rate_limit_cooldown_seconds"])
        r["cooldown_until"] = now + backoff(base, r["strikes"], 3600.0)

    # ─── Verify ──────────────────────────────────────────────────────

    def start_verifies(self, now: float) -> None:
        for t in list(self.state["tasks"].values()):
            if t["phase"] != "verifying" or t.get("job") or t["not_before"] > now:
                continue
            if not t.get("checked"):
                problems = self.check_tree(t)
                if problems is None:
                    continue
                if problems:
                    self.retry(t, "The dispatcher re-checked the worktree and found:\n"
                                  + "\n".join(f"- {p}" for p in problems), abnormal=False, now=now)
                    continue
                t["checked"] = True
            if t.get("verified_head") and t["verified_head"] == t["head"]:
                self.submit(t, now)   # verify already passed at this head; only the ledger write failed
                continue
            refused = self.admit("verify", load_matters=True)
            if refused:
                t["waiting_for"] = refused
                continue
            spec = self.spec(t["key"])
            job = self.launch(t, "verify", ["/bin/sh", "-c", spec.verify], Path(t["worktree"]),
                              self.attempt_path(t, "verify.log"))
            t["job"] = job
            t["waiting_for"] = None
            self.event(t["key"], "verify", detail=spec.verify)

    def after_verify(self, t: dict[str, Any], job: dict[str, Any], state: str, rc: int | None, now: float) -> None:
        spec, wt = self.spec(t["key"]), Path(t["worktree"])
        reason = job.get("kill_reason") or ""
        if reason.startswith(UNCHARGED):
            self.event(t["key"], "verify-interrupted", detail=reason)
            return   # phase stays verifying with no job: it runs again when admitted
        output = last_lines(procs.tail(job["log"], 8000), 40, 3500)
        if state != "exited" or rc != 0:
            what = f"was stopped ({reason})" if reason else (f"exited {rc}" if state == "exited" else "was killed")
            self.retry(t, f"The dispatcher ran the verify command in your worktree and it {what}:\n"
                          f"$ {spec.verify}\n{output}", abnormal=False, now=now, failed="verify")
            return
        try:
            dirty, head = gitops.dirty_paths(wt), gitops.head(wt)
        except gitops.GitError as exc:
            self.block(t, f"git failed after verify: {exc}", resume="verifying")
            return
        if head != t["head"]:
            self.retry(t, f"The verify command `{spec.verify}` created commits ({t['head'][:12]} → {head[:12]}). "
                          "A verify command must only check; commit the work in the task itself.",
                       abnormal=False, now=now)
            return
        if dirty:
            self.retry(t, f"The verify command passed but left files in the tree: {', '.join(dirty[:20])}. "
                          "Make it clean up after itself, or ignore its outputs in a .gitignore you own.",
                       abnormal=False, now=now)
            return
        self.event(t["key"], "verified", detail=f"{spec.verify} → exit 0 at {head[:12]}")
        t["verified_head"] = head
        self.submit(t, now)

    # ─── Submit and publish ──────────────────────────────────────────

    def submit(self, t: dict[str, Any], now: float) -> None:
        spec, wt, session = self.spec(t["key"]), Path(t["worktree"]), self.holder(t)
        report = (t["history"][-1].get("report") if t["history"] else None) or "the worker wrote no report"
        verification = f"`{spec.verify}` exited 0, run by the fast-run dispatcher in the task worktree"
        try:
            self.ledger_write(t, lambda: self.ledger.submit(t["task_id"], session, t["head"], verification,
                                                            report, wt),
                              lambda task: task.get("state") == "submitted"
                              and (task.get("submission") or {}).get("head_sha") == t["head"])
        except ledgers.LedgerError as exc:
            self.ledger_trouble(t, exc, "verifying")
            return
        t["submitted_head"], t["submitted_by"] = t["head"], session
        self.setphase(t, "gate_wait", gate=None)
        self.event(t["key"], "submitted", detail=f"{t['head'][:12]} by {session}")

    def publish(self, t: dict[str, Any], now: float) -> bool:
        """Push the branch and open (or reuse) its pull request. False when it must wait or retry."""
        wt = Path(t["worktree"])
        if t.get("pushed_head") != t["head"]:
            state, detail = gitops.push(wt, self.remote, t["branch"], t["head"], self.env)
            if state == "rejected":
                self.request_changes(t, "the push was rejected: the branch no longer contains what was pushed")
                self.retry(t, "Your branch rewrote history that was already pushed, so the push was rejected:\n"
                              f"{detail}\nRestore the pushed commits (merge, never rebase) and continue.",
                           abnormal=False, now=now)
                return False
            if state == "error":
                t["waiting_for"] = f"push failed, retrying: {short(detail, 200)}"
                t["not_before"] = now + 30
                return False
            t["pushed_head"] = t["head"]
            self.event(t["key"], "pushed", detail=f"{t['branch']} at {t['head'][:12]}")
        try:
            body = self.write_pr_body(t)
            digest = hashlib.sha256(body.read_bytes()).hexdigest()
            if not t.get("pr"):
                found = gitops.find_pr(self.gh, wt, t["branch"], self.env)
                if found and found.get("state") == "CLOSED" and found.get("headRefOid") == t["head"]:
                    self.block(t, f"pull request #{found['number']} for {t['branch']} was closed by someone; "
                                  "unblock to open a new one", resume="gate_wait")
                    return False
                # A merged or closed PR with another head is an earlier run's, reusing this plan_id.
                if not found or found.get("state") != "OPEN":
                    found = gitops.create_pr(self.gh, wt, self.base, t["branch"], self.spec(t["key"]).title,
                                             body, self.env)
                    found["created"] = True
                    self.event(t["key"], "pr-opened", detail=found.get("url", ""))
                t["pr"], t["pr_url"] = found["number"], found.get("url")
                t["pr_body"] = digest if found.get("created") else None
            if t.get("pr_body") != digest:
                gitops.edit_pr_body(self.gh, wt, t["pr"], body, self.env)
                t["pr_body"] = digest
        except (gitops.GitError, ValueError, KeyError) as exc:
            t["waiting_for"] = f"the pull request step failed, retrying: {short(str(exc), 200)}"
            t["not_before"] = now + 30
            return False
        return True

    def write_pr_body(self, t: dict[str, Any]) -> Path:
        spec = self.spec(t["key"])
        last = t["history"][-1] if t["history"] else {}
        gate = t.get("gate") or {}
        if gate.get("verdict") == "pass":
            gate_line, unverified = f"{gate.get('summary', 'green')} at `{t['head'][:12]}`", gate.get("unproven") or "none"
        elif gate.get("verdict") == "partial":
            gate_line = f"PARTIAL at `{t['head'][:12]}`, accepted by allow_partial"
            unverified = gate.get("unproven") or "lanes the gate could not run here"
        else:
            raise ValueError("cannot publish without an accepted gate")
        owns = ", ".join(f"`{p}`" for p in spec.owns)
        added = t.get("owns_added") or []
        if added:
            owns += (f" ({', '.join(f'`{p}`' for p in added)} added by the owner with "
                     f"`unblock --own` after the plan was made)")
        body = [spec.description.strip(), "", f"**Acceptance:** {spec.acceptance.strip()}", "",
                "## What the dispatcher checked", "",
                f"- Scope: every changed path is inside {owns}.",
                f"- Verify: `{spec.verify}` exited 0 in the task's worktree at `{t['head'][:12]}`.",
                f"- Gate: {gate_line}.", "",
                "## Worker report", "", (last.get("report") or "(the worker wrote no report)"), "",
                f"Fast-run `{self.run_id}`, task `{t['key']}`, attempt {t['attempt']} on "
                f"{last.get('runtime', t['runtime'])} (effort: {last.get('effort', 'runtime default')}).", "",
                "Review depth: none",
                f"Could not verify: {unverified}"]
        path = self.run_dir / "pr" / f"{t['key']}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(body) + "\n")
        return path

    def request_changes(self, t: dict[str, Any], review: str) -> None:
        holder, head = t.get("submitted_by"), t.get("submitted_head")
        if not holder or not head:
            return
        try:
            self.ledger_write(t, lambda: self.ledger.request_changes(t["task_id"], self.manifest["dispatcher_session"],
                                                                     holder, head, review),
                              lambda task: task.get("state") == "in_progress")
        except ledgers.LedgerError as exc:
            self.event(t["key"], "ledger-warning", detail=f"request-changes: {exc}")
        t["submitted_head"] = None   # the branch keeps what was pushed; new commits push on top

    # ─── Gate ────────────────────────────────────────────────────────

    def launch_gate(self, t: dict[str, Any], kind: str, wt: Path, record: Path, *,
                    env: dict[str, str] | None = None, fields: dict[str, Any] | None = None) -> dict[str, Any]:
        """Run the repository gate in `wt`: ci-local.py --json (the record is its stdout), or the configured command."""
        record.parent.mkdir(parents=True, exist_ok=True)
        gate = self.settings["gate"]
        if gate == "ci-local":
            return self.launch(t, kind, gate_command(self.ci_cmd), wt, record.with_suffix(".log"), out=record,
                               env=env, fields=fields)
        return self.launch(t, kind, ["/bin/sh", "-c", gate["command"]], wt, record.with_suffix(".log"),
                           env=env, fields=fields)

    def start_gates(self, now: float) -> None:
        slots = int(self.settings["gate_slots"]) - self.gate_jobs()   # base gates hold slots too
        for t in self.state["tasks"].values():
            if t["phase"] != "gate_wait" or t["not_before"] > now:
                continue
            if slots <= 0:
                t["waiting_for"] = "a free gate slot"
                continue
            refused = self.admit("gate", load_matters=True)
            if refused:
                t["waiting_for"] = refused
                continue
            record = self.run_dir / "gates" / f"{t['key']}-{t['head'][:12]}.json"
            job = self.launch_gate(t, "gate", Path(t["worktree"]), record,
                                   fields={"record": str(record), "head": t["head"]})
            self.setphase(t, "gating", job=job)
            slots -= 1
            gate = self.settings["gate"]
            self.event(t["key"], "gate", detail="ci-local.py --json" if gate == "ci-local" else gate["command"])

    def read_gate(self, job: dict[str, Any], state: str, rc: int | None) -> dict[str, Any]:
        """{"verdict", "summary", "feedback", "unproven", "failed"} from the job's record; `failed`
        names each failing step ("<workflow> › <job> › <step>"), which the base check compares."""
        record_path = Path(job["record"])
        if self.settings["gate"] != "ci-local":
            ok = state == "exited" and rc == 0
            tail = last_lines(procs.tail(job["log"], 8000), 40, 3500)
            write_json(record_path, {"head": job["head"], "exit": rc if rc is not None else 137,
                                     "summary": "custom gate exit 0" if ok else f"custom gate exit {rc}",
                                     "ended": iso()})
            return {"verdict": "pass" if ok else "fail", "summary": f"the gate command exited {rc}",
                    "feedback": tail, "unproven": None, "failed": [] if ok else [basecheck.GATE_COMMAND]}
        data = read_json(record_path)
        if not isinstance(data, dict) or "verdict" not in data:
            tail = last_lines(procs.tail(job["log"], 8000), 30, 2500)
            return {"verdict": "unreadable", "summary": f"ci-local exited {rc} without a JSON record",
                    "feedback": tail, "unproven": None}
        verdict = data["verdict"]
        if data.get("head") and data["head"] != job["head"]:
            return {"verdict": "unreadable", "summary": f"the record names {data['head'][:12]}, not {job['head'][:12]}",
                    "feedback": "", "unproven": None}
        if data.get("dirty"):
            return {"verdict": "fail", "summary": "the gate ran on a dirty tree",
                    "feedback": "ci-local reported the worktree dirty; commit or remove the files it lists",
                    "unproven": None}
        # PARTIAL outranks FLAKY in ci-local's verdict and still lists the flaky steps: a flake goes back
        # to a worker, and allow_partial answers only for lanes this host cannot run.
        if verdict == "partial" and data.get("flaky"):
            verdict = "flaky"
        lines = []
        for item in data.get("failed") or []:
            lines.append(f"- {item.get('job')} › {item.get('step')} exited {item.get('exit_code')}"
                         f"{' (' + item['reason'] + ')' if item.get('reason') else ''}")
            if item.get("command"):
                lines.append(f"  $ {short(item['command'], 300)}")
            if item.get("output_tail"):
                lines.append(last_lines(item["output_tail"], 30, 2500))
        for item in data.get("flaky") or []:
            lines.append(f"- FLAKY {item.get('job')} › {item.get('step')}: failed first (exit "
                         f"{item.get('first_exit')}), passed on rerun. The first failure is real:")
            if item.get("first_output_tail"):
                lines.append(last_lines(item["first_output_tail"], 30, 2500))
        unproven = "; ".join(f"{u.get('job')} › {u.get('step')} ({u.get('reason')})"
                             for u in data.get("unproven") or []) or None
        seconds = data.get("seconds")
        summary = f"ci-local {verdict}" + (f" in {seconds:.0f} s" if isinstance(seconds, (int, float)) else "")
        failed = sorted({basecheck.step_name(item) for item in data.get("failed") or []}) if verdict == "fail" else []
        return {"verdict": verdict, "summary": summary, "feedback": "\n".join(lines)[-6000:], "unproven": unproven,
                "failed": failed}

    def after_gate(self, t: dict[str, Any], job: dict[str, Any], state: str, rc: int | None, now: float) -> None:
        reason = job.get("kill_reason") or ""
        if reason.startswith(UNCHARGED):
            self.setphase(t, "gate_wait")
            self.event(t["key"], "gate-interrupted", detail=reason)
            return
        if reason.startswith("timeout"):
            self.block(t, f"the gate did not finish within {self.settings['gate_timeout_minutes']} minutes "
                          f"(log: {job['log']})", resume="gate_wait")
            return
        result = self.read_gate(job, state, rc)
        t["gate"] = {**result, "record": job["record"]}
        verdict = result["verdict"]
        self.event(t["key"], "gated", detail=result["summary"])
        if verdict == "pass" or (verdict == "partial" and self.settings.get("allow_partial")):
            self.setphase(t, "landing", job=None, publish_pending=True, land_tries=0, land_refused_tries=0,
                          land_refused_since=None, land_refusals=0)
            return
        if verdict in ("fail", "flaky"):
            review = f"gate {verdict}: {result['summary']}"
            feedback = (f"The repository gate is {verdict.upper()} on your branch at {t['head'][:12]} "
                        f"({result['summary']}):\n{result['feedback']}")
            if verdict == "fail" and self.base_check(t, result, review, feedback, now):
                return   # it waits for the base's verdict, or was resolved from one
            self.send_back(t, review, feedback, now)
            return
        detail = result["unproven"] or result["summary"]
        self.block(t, f"the gate could not prove the change here ({verdict}): {short(detail, 500)}. Prove those "
                      "lanes where they can run, or set allow_partial and unblock", resume="gate_wait")

    def send_back(self, t: dict[str, Any], review: str, feedback: str, now: float) -> None:
        """A red gate goes back to a worker, remembered at its head."""
        self.request_changes(t, review)
        self.retry(t, feedback, abnormal=False, now=now, failed="gate")

    # ─── Land ────────────────────────────────────────────────────────

    def start_lands(self, now: float) -> None:
        for t in self.state["tasks"].values():
            if t["phase"] != "landing" or t.get("job") or t["not_before"] > now:
                continue
            wt = Path(t["worktree"])
            # Keep transient push and forge retries here so they reuse the gate.
            # Older runs already opened the PR before they entered landing.
            if t.get("publish_pending") or not t.get("pr"):
                if not self.publish(t, now):
                    continue
                t["publish_pending"] = False
                t["waiting_for"] = None
            try:
                pr = gitops.pr_state(self.gh, wt, t["pr"], self.env)
            except (gitops.GitError, ValueError) as exc:
                t["waiting_for"] = f"reading the pull request failed, retrying: {short(str(exc), 200)}"
                t["not_before"] = now + 30
                continue
            if pr.get("state") == "MERGED" or pr.get("mergedAt"):
                self.merged(t, f"PR #{t['pr']} was already merged")
                continue
            if pr.get("state") == "CLOSED":
                self.block(t, f"PR #{t['pr']} was closed by someone", resume="landing")
                continue
            if pr.get("headRefOid") and pr["headRefOid"] != t["head"]:
                self.block(t, f"PR #{t['pr']}'s head moved to {pr['headRefOid'][:12]}; fast-run gated "
                              f"{t['head'][:12]} and pushed nothing else", resume="landing")
                continue
            argv = land_command(self.land_cmd, t["pr"], t["gate"]["record"], wt, self.remote,
                                allow_partial=t["gate"].get("verdict") == "partial")
            t["land_tries"] += 1
            job = self.launch(t, "land", argv, wt, self.run_dir / "land" / f"{t['key']}-{t['land_tries']}.log")
            t["job"] = job
            self.event(t["key"], "land", detail=f"PR #{t['pr']} (try {t['land_tries']})")

    def after_land(self, t: dict[str, Any], job: dict[str, Any], state: str, rc: int | None, now: float) -> None:
        tail = last_lines(procs.tail(job["log"], 6000), 25, 2500)
        if state == "exited" and rc == 0:
            self.merged(t, f"land-pr merged PR #{t['pr']}")
            return
        reason = job.get("kill_reason") or ""
        if reason.startswith(UNCHARGED):
            # A merge may have landed before the kill: start_lands reads the PR state first.
            self.event(t["key"], "land-interrupted", detail=reason)
            return
        meaning = LAND_EXIT.get(rc, f"exit {rc}") if state == "exited" and rc is not None else "it was killed"
        if rc in (17, 22):
            self.request_changes(t, f"land-pr: {meaning}")
            fix = (f"Merge {self.remote}/{self.base} into your branch (git fetch {self.remote} {self.base} && "
                   f"git merge {self.remote}/{self.base}), resolve the conflicts inside the files you own, "
                   "and commit the merge." if rc == 17 else "Fix what the merge check reports.")
            self.retry(t, f"The pull request could not merge: {meaning}.\n{fix}\n{tail}", abnormal=False, now=now,
                       failed="merge")
            return
        if state == "exited" and (rc == 18 or (rc in (19, 20) and TRANSIENT.search(tail))):
            self.land_refused(t, tail, now, transient=rc != 18)
            return
        # Refused lands are counted apart, so they never use up these three tries.
        tries = t["land_tries"] - int(t.get("land_refused_tries") or 0)
        if rc in (19, 20) and tries < 3:
            t["not_before"] = now + 30 * tries
            t["waiting_for"] = f"land-pr: {meaning}; retrying"
            return
        # A record that certifies nothing (16) is refused again however often it is landed: gate anew.
        self.block(t, f"land-pr did not merge PR #{t['pr']}: {meaning}. {short(tail, 600)}",
                   resume="gate_wait" if rc == 16 else "landing")

    def land_refused(self, t: dict[str, Any], tail: str, now: float, *, transient: bool = False) -> None:
        """land-pr exit 18: the forge refused the merge, or (transient) 19/20 on a TRANSIENT error.
        Usually that passes (a required check still running, a review not yet given, a merge window,
        a 502), so land again with the same gate record, waiting longer each time, and block only
        once the refusals outlast land_refused_minutes."""
        t["land_refused_tries"] = int(t.get("land_refused_tries") or 0) + 1
        t["land_refused_since"] = t.get("land_refused_since") or now
        t["land_refusals"] = refusals = int(t.get("land_refusals") or 0) + 1
        window = float(self.settings.get("land_refused_minutes", 60)) * 60
        delay = self.backoff_after(refusals)
        said = short(tail[-600:], 600) or "(no output)"
        elapsed = now - t["land_refused_since"]
        retry = now + delay <= t["land_refused_since"] + window   # 0 minutes: no delay fits
        what = "a passing forge error (a 5xx, a timeout) stopped the merge of" if transient else "the forge refused to merge"
        # Every refusal is recorded with the numbers that decided it, the last one too, so a reader
        # (and the self-test) can check the window from this record instead of timing the host.
        self.event(t["key"], "land-refused", refusal=refusals, elapsed=elapsed, delay=delay,
                   window=window, retry=retry, transient=transient,
                   detail=f"refusal {refusals}, " + (f"again in {delay:g} s" if retry else "blocking") + f": {said}")
        if retry:
            t["not_before"] = now + delay
            t["waiting_for"] = (f"{what} PR #{t['pr']} (refusal {refusals}); "
                                f"landing again at {iso(now + delay)}")
            return
        minutes = elapsed / 60
        self.block(t, f"{what} PR #{t['pr']} {refusals} time(s) over {minutes:.1f} minutes "
                      f"(land_refused_minutes is {self.settings.get('land_refused_minutes', 60):g}); its last "
                      f"answer: {said}", resume="landing")

    def merged_after_block(self) -> bool:
        """Before the run ends, read once more each pull request whose land blocked: the forge can
        merge behind a 502 later than every land read it. A merge of the gated head is accepted, and
        its dependents run, instead of the run ending with them waiting on a merged task."""
        found = False
        for t in self.state["tasks"].values():
            if t["phase"] != "blocked" or t.get("resume_phase") != "landing" or not t.get("pr"):
                continue
            try:
                pr = gitops.pr_state(self.gh, self.repo, t["pr"], self.env)
            except (gitops.GitError, ValueError):
                continue   # the forge is still down: the block stands, with its reason
            if (pr.get("state") == "MERGED" or pr.get("mergedAt")) and pr.get("headRefOid") in (None, t["head"]):
                self.merged(t, f"PR #{t['pr']} merged after its land blocked")
                found = True
        return found

    def merged(self, t: dict[str, Any], how: str) -> None:
        review = (f"merged by fast-run {self.run_id}: verify passed, the gate was "
                  f"{(t.get('gate') or {}).get('summary', 'green')}, {how}")
        try:
            self.ledger_write(t, lambda: self.ledger.accept(t["task_id"], self.manifest["dispatcher_session"],
                                                            t["submitted_by"], t["submitted_head"], review),
                              lambda task: task.get("state") == "accepted")
        except ledgers.LedgerError as exc:
            # The merge happened; the ledger disagreeing must not undo it. Dependents still start
            # (their readiness is the merge), and the summary names the mismatch.
            t["ledger_warning"] = str(exc)
            self.event(t["key"], "ledger-warning", detail=f"accept: {exc}")
        self.setphase(t, "merged", reason=None)
        self.event(t["key"], "merged", detail=how)
        self.cleanup(t)
        self.base_moved(time.time())   # held tasks are checked against the new base

    def cleanup(self, t: dict[str, Any]) -> None:
        if not t.get("worktree"):
            return
        wt = Path(t["worktree"])
        gitops.unlink_env(wt, t.get("env_links") or [])
        problems = gitops.remove_worktree(self.repo, wt, t["branch"], self.remote, self.env)
        # The per-write checkpoints answer "when did it go wrong"; merged work has no such question.
        # A blocked or failed task never comes here and keeps its own.
        shadow = self.run_dir / "shadow" / t["key"]
        if shadow.exists():
            try:
                shutil.rmtree(shadow)
            except OSError as exc:
                problems.append(f"checkpoints: {exc}")
        if problems:
            self.event(t["key"], "cleanup-warning", detail="; ".join(problems))
        t["worktree_removed"] = True

    # ─── Liveness, timeouts, memory ──────────────────────────────────

    def watch(self, now: float) -> None:
        stall = float(self.settings["stall_seconds"])
        interval = max(0.05, min(30.0, stall / 5))
        limits = {"verify": float(self.settings["verify_timeout_minutes"]) * 60,
                  "gate": float(self.settings["gate_timeout_minutes"]) * 60,
                  "land": float(self.settings["land_timeout_minutes"]) * 60, "prepare": 300.0,
                  "base_gate": float(self.settings["gate_timeout_minutes"]) * 60, "base_prepare": 300.0}
        due = []
        for t in self.state["tasks"].values():
            job = t.get("job")
            if not job:
                continue
            if job.get("term_at"):
                if now - job["term_at"] > 10:
                    procs.signal_job(job, signal.SIGKILL)
                continue
            limit = (float(self.spec(t["key"]).timeout_minutes) * 60 if job["kind"] == "worker"
                     else limits.get(job["kind"]))
            if limit is not None and now - job["started"] > limit:
                procs.request_stop(job, f"timeout: the {job['kind']} job ran past {limit / 60:g} minutes", now)
                continue
            if now - job.get("sampled_at", job["started"]) >= interval:
                due.append(t)
        usage = procs.usage_for([t["job"] for t in due])
        for t in due:
            job = t["job"]
            job["sampled_at"] = now
            sample = usage.get(job["pid"])
            if sample:
                t["peaks"][job["kind"]] = max(t["peaks"].get(job["kind"], 0), sample["rss"])
            if job["kind"] != "worker":
                continue
            live = t["live"] or {"at": now, "size": 0, "tree": "", "cpu": 0.0, "progress_at": now}
            size = procs.file_size(job["log"])
            try:
                tree = gitops.tree_fingerprint(Path(t["worktree"]))
            except gitops.GitError:
                tree = live["tree"]
            cpu = sample["cpu"] if sample else live["cpu"]
            window = now - live["at"]
            if size > live["size"] or tree != live["tree"] or cpu - live["cpu"] >= max(1.0, 0.02 * window):
                live["progress_at"] = now
            live.update({"at": now, "size": size, "tree": tree, "cpu": cpu})
            t["live"] = live
            if now - live["progress_at"] >= stall:
                procs.request_stop(job, f"stall: no log output, no worktree change and under "
                                        f"{max(1.0, 0.02 * stall):g} CPU-seconds for {stall:g} s", now)

    def shed(self, now: float) -> None:
        avail = self.host.get("mem_available")
        floor = float(self.settings["memory_floor_gib"]) * GIB
        if avail is None or avail >= floor or now - self.last_shed < 30:
            return
        running = [t for t in self.state["tasks"].values()
                   if t.get("job") and not t["job"].get("term_at") and t["job"]["kind"] != "land"]
        if len(running) <= 1 and avail >= floor / 2:
            return   # the last job is shed only when memory is critically low
        if not running:
            return
        youngest = max(running, key=lambda t: t["job"]["started"])
        procs.request_stop(youngest["job"], f"shed: MemAvailable {avail / GIB:.1f} GiB is below the "
                                            f"{floor / GIB:g} GiB floor; our youngest job yields", now)
        self.last_shed = now
        self.event(youngest["key"], "shed", detail=f"{youngest['job']['kind']} stopped for memory")

    def heartbeats(self, now: float) -> None:
        for t in self.state["tasks"].values():
            if t["phase"] in ("preparing", "working", "verifying") and t["claimed"] and now - t["heartbeat_at"] >= 300:
                t["heartbeat_at"] = now
                try:
                    self.ledger.heartbeat(t["task_id"], self.holder(t))
                except ledgers.LedgerError as exc:
                    self.event(t["key"], "ledger-warning", detail=f"heartbeat: {exc}")

    # ─── Ledger errors, blocking ─────────────────────────────────────

    def ledger_write(self, t: dict[str, Any], call: Callable[[], Any], landed: Callable[[dict[str, Any]], bool]) -> None:
        """Run a ledger write; when its outcome is unknown, read the task back and decide from that."""
        try:
            call()
        except ledgers.LedgerError as exc:
            if not exc.unknown:
                raise
            try:
                task = self.ledger.show(t["task_id"])
            except ledgers.LedgerError as again:
                raise ledgers.LedgerError(f"{exc}; reading it back failed too: {again}", unknown=True) from exc
            if not landed(task):
                raise ledgers.LedgerError(f"{exc}; read back, it did not land") from exc

    def ledger_trouble(self, t: dict[str, Any], exc: ledgers.LedgerError, resume: str) -> bool:
        message = str(exc)
        if any(text in message for text in LEDGER_REFUSALS):
            self.block(t, f"the task ledger refused: {message}", resume=resume)
            return False
        now = time.time()
        t["ledger_error_since"] = t.get("ledger_error_since") or now
        if now - t["ledger_error_since"] > 600:
            self.block(t, f"the task ledger has failed for 10 minutes: {message}", resume=resume)
            return False
        self.setphase(t, resume, not_before=now + 30)
        t["waiting_for"] = f"the task ledger failed, retrying: {short(message, 200)}"
        return False

    def block(self, t: dict[str, Any], reason: str, *, resume: str, report: bool = True) -> None:
        """Stop for a human. report=False: a hold on a red base, which report_red_base reports once."""
        if t.get("job"):
            procs.request_stop(t["job"], "stop: the task is blocked")
        self.setphase(t, "blocked", reason=reason, resume_phase=resume)
        self.event(t["key"], "blocked", detail=reason)
        self.write_blockers()
        if report:
            self.append_repo_blocker(t, reason)

    # ─── Reports ─────────────────────────────────────────────────────

    def unblock_command(self, key: str) -> str:
        """Copy-pasteable from anywhere: the script's absolute path, and the repository last."""
        script = shlex.quote(str(Path(__file__).absolute().with_name("fast-run.py")))
        return (f"python3 {script} unblock --run {self.run_id} --task {key} --note \"<what changed>\" "
                f"--repo {shlex.quote(str(self.repo))}")

    def write_blockers(self, extra: list[str] | None = None) -> None:
        lines = [f"# Fast-run {self.run_id}: what needs you", ""]
        rows = [t for t in self.state["tasks"].values() if t["phase"] in ("blocked", "failed")]
        for name, r in self.state["runtimes"].items():
            if r.get("unavailable"):
                lines.append(f"- Runtime {name}: {r['unavailable']}. Log it in, then unblock a task with "
                             "`--clear-runtimes`.")
        held = [t for t in rows if t["phase"] == "blocked" and t.get("held_on")]
        for t in rows:
            if t in held:
                continue
            lines.append(f"- {t['key']} ({t['phase']}): {t['reason']}")
            lines.append(f"  Then: `{self.unblock_command(t['key'])}`")
        lines += self.held_lines(held)
        lines += [f"- {item}" for item in extra or []]
        if len(lines) == 2:
            lines.append("Nothing needed from you.")
        (self.run_dir / "blockers.md").write_text("\n".join(lines) + "\n")

    def append_repo_blocker(self, t: dict[str, Any], reason: str) -> None:
        self.append_repo_note(f"fast-run {self.run_id}, task {t['key']}: {reason}\n"
                              f"Tried: {t['attempt']} attempt(s); details in {self.run_dir}/blockers.md\n"
                              f"Then: `{self.unblock_command(t['key'])}`\n")

    def append_repo_note(self, body: str) -> None:
        """Add one entry to the repository's .claude/blockers.md, only where git ignores that file."""
        target = self.repo / ".claude" / "blockers.md"
        check = gitops.run(["git", "check-ignore", "-q", str(target)], cwd=self.repo)
        if check.returncode != 0:
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "a", encoding="utf-8") as stream:
            stream.write(f"\n## Blocker {iso()}\n{body}")

    def write_status(self) -> None:
        tasks = self.state["tasks"]
        counts: dict[str, int] = {}
        for t in tasks.values():
            counts[t["phase"]] = counts.get(t["phase"], 0) + 1
        avail = self.host.get("mem_available")
        status = {
            "schema": "clade.fast-run.status/v1", "run_id": self.run_id, "phase": self.state["phase"],
            "outcome": self.state.get("outcome"), "updated": iso(), "pid": os.getpid(),
            "repo": str(self.repo), "base": self.base, "ledger": self.ledger.kind, "counts": counts,
            "slots": {r: {"limit": int(self.settings["slots"].get(r, 0)), "used": self.used(r),
                          "installed": r in self.exes, **self.state["runtimes"][r]} for r in agents.PREFERENCE},
            "host": {"mem_available_gib": None if avail is None else round(avail / GIB, 1),
                     "memory_floor_gib": self.settings["memory_floor_gib"],
                     "load_per_cpu": None if self.host.get("load_per_cpu") is None
                     else round(self.host["load_per_cpu"], 2)},
            "tasks": [{"key": k, "title": self.spec(k).title, "phase": t["phase"], "runtime": t["runtime"],
                       "attempt": t["attempt"], "pr": t["pr"], "pr_url": t["pr_url"], "since": iso(t["since"]),
                       "waiting_for": t.get("waiting_for"), "reason": t.get("reason"),
                       "held_on": t.get("held_on"), "last_event": t.get("last_event")} for k, t in tasks.items()],
        }
        write_json(self.run_dir / "status.json", status)

    def write_summary(self) -> None:
        tasks = list(self.state["tasks"].values())
        merged = [t for t in tasks if t["phase"] == "merged"]
        stuck = [t for t in tasks if t["phase"] in ("blocked", "failed")]
        stranded = [t for t in tasks if t["phase"] == "waiting"]
        if len(merged) == len(tasks):
            verdict = f"All {len(tasks)} tasks merged. Nothing needed from you."
        else:
            verdict = (f"{len(merged)} of {len(tasks)} tasks merged; {len(stuck)} need you"
                       + (f" and {len(stranded)} wait on them" if stranded else "") + ".")
        lines = [f"# Fast-run {self.run_id}", "", f"**{verdict}**", ""]
        if stuck:
            lines += ["## Needs you", ""]
            for t in stuck:
                lines += [f"- **{t['key']}** ({t['phase']}): {t['reason']}", f"  `{self.unblock_command(t['key'])}`"]
            lines.append("")
        lines += ["## Tasks", "", "| Task | Phase | Attempts | Runtime | Pull request |", "|---|---|---|---|---|"]
        for t in tasks:
            pr = f"[#{t['pr']}]({t['pr_url']})" if t.get("pr") and t.get("pr_url") else (f"#{t['pr']}" if t.get("pr") else "")
            lines.append(f"| {t['key']} | {t['phase']} | {t['attempt']} | {t['runtime'] or ''} | {pr} |")
        warnings = [t for t in tasks if t.get("ledger_warning")]
        if warnings:
            lines += ["", "## Ledger mismatches", ""]
            lines += [f"- {t['key']}: merged, but the ledger refused acceptance: {t['ledger_warning']}" for t in warnings]
        lines += ["", f"Ledger: {self.ledger.kind}. Base: {self.remote}/{self.base}. Run directory: {self.run_dir}.",
                  f"Started {iso(self.state['started'])}, finished {iso()}."]
        (self.run_dir / "summary.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__" and "--self-test" in sys.argv[1:]:
    import fast_run_selftest  # noqa: E402
    sys.exit(fast_run_selftest.main(sys.argv[1:]))
