#!/usr/bin/env python3
"""fast-run.py — 快跑: dispatch a task graph to parallel Claude Code, Codex and Kimi workers.

The lead (any session: Claude Code, Codex or Kimi) writes a plan, a /tasks graph
whose tasks also name a verify command, and starts it. A dispatcher daemon
outside the chat then runs the graph to merged pull requests without a human:

  validate PLAN            check the plan exactly as start will, and print its width per level
  start PLAN               import the graph, start the daemon, return at once
  status [--run ID]        what every task is doing, and what needs you
  list                     the runs in this repository
  unblock --run ID --task KEY [--note TEXT]
                           send a blocked, failed or held task back to work (starts the daemon if needed)
  stop --run ID            stop the daemon and every job it started; the work stays in the worktrees
  resume --run ID          start the daemon again for a stopped or crashed run
  abandon --run ID         give a stopped run up: its files stop blocking new runs; worktrees,
                           branches and pull requests stay as they are
  run --run-dir DIR        the daemon itself (start and resume launch it)
  --self-test              the dispatcher's self-test, against fake agents, ledger, forge and gate

What one run does, and the guards it keeps, are in fast_run_engine.py; the plan
format is in fast_run_plan.py; docs/reference/fast-run.md is the guide.

The daemon runs as a `systemd-run --user` service with Restart=on-failure where a
user manager works, else as a detached process. Its jobs run in their own scopes,
so a restarted daemon re-adopts them. Settings come from the defaults, then
~/.clade/fast-run.json (private: hostnames, paths), then the plan's `settings`,
then the flags here. Explicit resource limits in the private config still apply.

Stdlib only.
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path, PurePosixPath
from typing import Any

HERE = Path(__file__).absolute().parent
sys.path.insert(0, str(HERE))

import fast_run_agents as agents  # noqa: E402
import fast_run_git as gitops  # noqa: E402
import fast_run_ledger as ledgers  # noqa: E402
import fast_run_plan as plans  # noqa: E402
import fast_run_procs as procs  # noqa: E402

CONFIG_ENV = "CLADE_FAST_RUN_CONFIG"
EXIT_REFUSED = 2


class Refused(Exception):
    """The run cannot start; the message says why and what to do."""


# ─── Locations ────────────────────────────────────────────────────────

def main_checkout(repo: Path) -> Path:
    """The repository's main worktree: where the env dirs live and new worktrees are cut from."""
    listed = gitops.registered_worktrees(repo)
    return Path(next(iter(listed))) if listed else gitops.toplevel(repo)


def runs_root(common: Path) -> Path:
    return common / "clade" / "fast-run"


def run_dir_for(repo: Path, run_id: str) -> Path:
    return runs_root(gitops.common_dir(repo)) / run_id


def unit_name(run_dir: Path, run_id: str) -> str:
    return f"clade-fast-run-{run_id}-{hashlib.sha256(str(run_dir).encode()).hexdigest()[:8]}"


def private_config() -> dict[str, Any]:
    path = Path(os.environ.get(CONFIG_ENV) or Path.home() / ".clade" / "fast-run.json")
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text())
    except ValueError as exc:
        raise Refused(f"{path} is not JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise Refused(f"{path} must hold a settings object")
    return data


_PRIVATE_CAP_KEYS = ("gate_slots", "max_load_per_cpu", "memory_floor_gib", "worker_memory_max_gib")


def apply_private_caps(settings: dict[str, Any], private: dict[str, Any]) -> dict[str, Any]:
    """Apply explicit host ceilings after plan and CLI overrides.

    A private limit is an operator safety boundary.  A missing key imposes no
    boundary.  Zero for worker memory means unlimited, so it cannot cap a
    finite plan value.  A memory floor is the one lower-bound setting.
    """
    private_merged = plans.merge_settings(private)
    problems = plans.settings_problems(private_merged)
    if problems:
        path = Path(os.environ.get(CONFIG_ENV) or Path.home() / ".clade" / "fast-run.json")
        raise Refused(f"private fast-run config is invalid ({path}):\n" + "\n".join(problems))
    problems = plans.settings_problems(settings)
    if problems:
        raise Refused("fast-run settings are invalid:\n" + "\n".join(problems))
    capped = plans.merge_settings(settings)
    private_slots = private.get("slots")
    if isinstance(private_slots, dict):
        capped["slots"] = {
            runtime: min(int(capped["slots"][runtime]), int(private_slots[runtime]))
            if runtime in private_slots else capped["slots"][runtime]
            for runtime in plans.RUNTIMES
        }
    for key in _PRIVATE_CAP_KEYS:
        if key not in private:
            continue
        limit = private_merged[key]
        current = capped[key]
        if key == "memory_floor_gib":
            capped[key] = max(current, limit)
        elif key == "worker_memory_max_gib" and (not limit or not current):
            capped[key] = current or limit
        else:
            capped[key] = min(current, limit)
    problems = plans.settings_problems(capped)
    if problems:
        raise Refused("private fast-run caps make the plan invalid:\n" + "\n".join(problems))
    return capped


def parse_slots(text: str | None) -> dict[str, int]:
    if not text:
        return {}
    slots = {}
    for part in text.split(","):
        name, _, count = part.partition("=")
        if name.strip() not in agents.PREFERENCE or not count.strip().isdigit():
            raise Refused(f"--slots takes runtime=count pairs such as claude=4,codex=4,kimi=2, not {part!r}")
        slots[name.strip()] = int(count)
    return slots


# ─── Daemon liveness ──────────────────────────────────────────────────

def daemon_alive(run_dir: Path) -> bool:
    lock = run_dir / "daemon.lock"
    if not lock.exists():
        return False
    with open(lock, "a+") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except OSError:
            return True
        fcntl.flock(stream, fcntl.LOCK_UN)
    return False


def daemon_pid(run_dir: Path) -> int | None:
    try:
        text = (run_dir / "daemon.lock").read_text().strip()
        return int(text) if text.isdigit() else None
    except OSError:
        return None


# ─── Preparing a run ──────────────────────────────────────────────────

def load_plan(path: Path, repo: Path, slots: dict[str, int]) -> tuple[plans.Plan, Path | None]:
    helper = ledgers.locate_helper()
    if helper is None:
        raise Refused("the /tasks helper (tasks.py) was not found, and its plan compiler is what keeps "
                      "concurrent tasks off the same files; install Clade's skills (./install.sh)")
    compile_plan = ledgers.load_tasks_module(helper).compile_plan
    private = private_config()
    try:
        plan = plans.load(path, compile_plan=compile_plan, settings_layers=(private,))
    except plans.PlanError as exc:
        raise Refused(f"the plan is not valid:\n{exc}") from exc
    if slots:
        plan.settings = plans.merge_settings(plan.settings, {"slots": slots})
    plan.settings = apply_private_caps(plan.settings, private)
    return plan, helper


def runtime_problems(plan: plans.Plan) -> tuple[dict[str, list[str]], list[str]]:
    exes = agents.available(plan.settings.get("commands") or {}, plan.settings["slots"])
    problems = []
    if not exes:
        problems.append("no worker runtime is installed with a slot: install claude, codex or kimi, "
                        "or give one a slot (--slots)")
    for spec in plan.tasks:
        if spec.runtime != "any" and spec.runtime not in exes:
            problems.append(f"task {spec.key} needs {spec.runtime}, which is not installed or has no slot")
    return exes, problems


def holds(run_dir: Path) -> dict[str, tuple[str, list[str]]]:
    """What each unmerged task of a run holds: key -> (phase, paths). That is the plan's owns,
    the paths an `unblock --own` added, and those a queued one is adding: a run holds a path
    from the moment the owner asks for it, not from the daemon's next tick."""
    manifest = json.loads((run_dir / "manifest.json").read_text())
    state_file = run_dir / "state.json"
    tasks = json.loads(state_file.read_text()).get("tasks", {}) if state_file.is_file() else {}
    queued: dict[str, list[str]] = {}
    for path in sorted((run_dir / "commands").glob("*.json")):
        try:
            command = json.loads(path.read_text())
        except (OSError, ValueError):   # consumed, or half-written: the next reader sees it whole
            continue
        if command.get("op") == "unblock":
            queued.setdefault(command.get("task"), []).extend(command.get("own") or [])
    held = {}
    for spec in manifest["plan"]["tasks"]:
        t = tasks.get(spec["key"], {})
        # A run whose daemon has not written state yet holds every file it owns.
        phase = t.get("phase", "waiting")
        if phase == "merged":
            continue
        held[spec["key"]] = (phase, [*spec.get("owns", []), *(t.get("owns_added") or []),
                                     *queued.get(spec["key"], [])])
    return held


def other_runs_overlap(common: Path, run_id: str, owned: dict[str, list[str]]) -> list[str]:
    """Paths in `owned` (task key -> paths) that an unfinished task of another fast-run run still holds."""
    found = []
    for manifest_file in sorted(runs_root(common).glob("*/manifest.json")):
        other = manifest_file.parent.name
        if other == run_id:
            continue
        if ledgers.run_abandoned(manifest_file.parent) is not None:
            continue   # given up with `abandon`: what it held is free
        for key, (phase, paths) in holds(manifest_file.parent).items():
            for mine, wanted in owned.items():
                pairs = plans.overlapping(wanted, paths)
                if pairs:
                    found.append(f"{mine} owns {pairs[0][0]}, which run {other} task {key} "
                                 f"({phase}) still holds as {pairs[0][1]}")
    return found


def abandoned_task_ids(common: Path) -> set[str]:
    """The /tasks ids of every abandoned run: Beads still shows them claimed, since tasks.py
    cannot release a claim, and fast-run reads them as released."""
    ids: set[str] = set()
    for manifest_file in sorted(runs_root(common).glob("*/manifest.json")):
        if ledgers.run_abandoned(manifest_file.parent) is not None:
            ids.update(json.loads(manifest_file.read_text()).get("task_ids", {}).values())
    return ids


def ledger_overlap(snapshot: dict[str, Any], plan: plans.Plan, skip_ids: set[str]) -> tuple[list[str], list[str]]:
    """(refusals, warnings): other tasks in /tasks whose files overlap this plan's."""
    refusals: list[str] = []
    warnings: list[str] = []
    for task in snapshot.get("tasks", []):
        if task.get("task_id") in skip_ids or task.get("state") == "accepted":
            continue
        for spec in plan.tasks:
            pairs = plans.overlapping(spec.owns, task.get("owns") or [])
            if not pairs:
                continue
            line = (f"{spec.key} owns {pairs[0][0]}; /tasks {task['task_id']} ({task.get('state')}, "
                    f"\"{task.get('title', '')[:60]}\") owns {pairs[0][1]}")
            (refusals if task.get("state") in ("in_progress", "submitted", "blocked") else warnings).append(line)
    return refusals, warnings


def prepare_run(plan_path: Path, repo: Path, *, slots: dict[str, int] | None = None,
                ledger_kind: str = "auto", remote: str = "origin",
                env: dict[str, str] | None = None) -> tuple[Path, list[str]]:
    """Validate everything, import the graph and write the run directory. Returns (run_dir, warnings)."""
    repo = main_checkout(repo)
    common = gitops.common_dir(repo)
    plan, helper = load_plan(plan_path, repo, slots or {})
    exes, problems = runtime_problems(plan)
    if problems:
        raise Refused("\n".join(problems))
    if gitops.run(["git", "remote", "get-url", remote], cwd=repo).returncode != 0:
        raise Refused(f"the repository has no remote named {remote}; fast-run lands work as pull requests")
    base = gitops.default_branch(repo, remote, env)
    run_dir = runs_root(common) / plan.plan_id
    if run_dir.exists():
        raise Refused(f"run {plan.plan_id} already exists ({run_dir}). See it with "
                      f"`fast-run.py status --run {plan.plan_id}`; resume it, or give the plan a new plan_id")
    overlap = other_runs_overlap(common, plan.plan_id, {spec.key: spec.owns for spec in plan.tasks})
    if overlap:
        raise Refused("another fast-run run still holds files this plan owns:\n" + "\n".join(overlap)
                      + "\nResume that run, or give a stopped one up: `fast-run.py abandon --run <id>`")
    if ledger_kind == "auto":
        ledger_kind = "beads" if ledgers.beads_bound(common) else "local"
    run_dir.mkdir(parents=True)
    warnings = []
    try:
        ledger_plan = run_dir / "ledger-plan.json"
        ledger_plan.write_text(json.dumps(plan.ledger_plan(), indent=1))
        commands = plan.settings.get("commands") or {}
        ledger: ledgers.LocalLedger | ledgers.TasksLedger
        if ledger_kind == "local":
            ledger = ledgers.LocalLedger(run_dir / "ledger.json", project=plan.plan_id)
            warnings.append("this repository is not bound to /tasks, so the run keeps its own ledger; "
                            "other sessions cannot see its tasks (bind it: docs/reference/shared-tasks.md)")
        else:
            prefix = commands.get("tasks_helper") or [sys.executable, str(helper)]
            ledger = ledgers.TasksLedger(prefix, repo)
        try:
            dispatcher = ledger.session("fast-run")["session_id"]
            if ledger_kind == "beads":
                refusals, warns = ledger_overlap(ledger.snapshot(), plan, abandoned_task_ids(common))
                if refusals:
                    raise Refused("tasks in /tasks are working on files this plan owns:\n" + "\n".join(refusals))
                warnings += [f"an open /tasks task overlaps: {w}" for w in warns]
            imported = ledger.plan(dispatcher, ledger_plan)
        except ledgers.LedgerError as exc:
            raise Refused(f"the task ledger refused the plan: {exc}") from exc
        root = plan.settings.get("worktree_root")
        manifest = {
            "schema": "clade.fast-run.manifest/v1", "run_id": plan.plan_id, "repo": str(repo),
            "common_dir": str(common), "remote": remote, "base": base,
            "plan": {k: v for k, v in plan.raw.items() if k != "settings"}, "settings": plan.settings,
            "ledger": ledger_kind, "tasks_helper": str(helper), "python": sys.executable,
            "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "worktree_root": str(Path(root).expanduser()) if root else str(repo.parent / f"{repo.name}-fast-run"),
            "dispatcher_session": dispatcher, "task_ids": imported["ids"],
            "env_bootstrap": gitops.env_bootstrap_command(repo), "runtimes": sorted(exes),
        }
        (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True))
        write_env(run_dir, env if env is not None else dict(os.environ))
    except BaseException:
        shutil.rmtree(run_dir, ignore_errors=True)
        raise
    return run_dir, warnings


def write_env(run_dir: Path, env: dict[str, str]) -> None:
    """The caller's environment for the daemon's jobs (PATH, HOME, agent credentials). Mode 600."""
    path = run_dir / "env.json"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump({k: v for k, v in env.items() if k not in agents.DROP_ENV}, stream)


# ─── Launching the daemon ─────────────────────────────────────────────

def launch_daemon(run_dir: Path, *, systemd: bool = True) -> str:
    """Start `run --run-dir` detached; returns how it was started."""
    argv = [sys.executable, str(HERE / "fast-run.py"), "run", "--run-dir", str(run_dir)]
    manifest = json.loads((run_dir / "manifest.json").read_text())
    log = run_dir / "daemon.log"
    if systemd and procs.systemd_user_ok():
        unit = unit_name(run_dir, manifest["run_id"])
        subprocess.run(["systemctl", "--user", "reset-failed", f"{unit}.service"], capture_output=True)
        out = subprocess.run(["systemd-run", "--user", "--quiet", "--collect", "--unit", unit,
                              "-p", "Restart=on-failure", "-p", "RestartSec=10",
                              "-p", f"WorkingDirectory={manifest['repo']}",
                              "-p", f"StandardOutput=append:{log}", "-p", f"StandardError=append:{log}",
                              "--", *argv], capture_output=True, text=True)
        if out.returncode == 0:
            (run_dir / "daemon.unit").write_text(unit + "\n")
            return f"systemd --user unit {unit}.service (restarts on failure)"
        print(f"fast-run: systemd-run refused ({out.stderr.strip()[-200:]}); starting a detached process",
              file=sys.stderr)
    with open(log, "ab") as stream:
        subprocess.Popen(argv, cwd=manifest["repo"], stdin=subprocess.DEVNULL, stdout=stream, stderr=stream,
                         start_new_session=True)
    return "a detached process (no supervisor restarts it; `fast-run.py resume` does)"


def run_daemon(run_dir: Path) -> int:
    lock = open(run_dir / "daemon.lock", "a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        lock.close()
        print(f"fast-run: a dispatcher already runs {run_dir.name}", file=sys.stderr)
        return 0
    if ledgers.run_abandoned(run_dir) is not None:
        # A supervisor restart that was due when the run was given up ends here. Unlock before the
        # close, for the reason abandon_run gives.
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()
        print(f"fast-run: run {run_dir.name} was abandoned; no dispatcher runs it again", file=sys.stderr)
        return 0
    lock.seek(0)
    lock.truncate()
    lock.write(str(os.getpid()))
    lock.flush()
    import fast_run_engine  # noqa: E402  (here: `status` and `list` never pay for it)
    env_file = run_dir / "env.json"
    env = json.loads(env_file.read_text()) if env_file.is_file() else dict(os.environ)
    # A systemd --user service starts with the manager's bare environment; git, gh and the
    # gate need the caller's PATH and credentials (an nvm node outside it broke a gate once).
    os.environ.update(env)
    # Re-apply the current private host ceilings when a stopped run resumes.
    # The manifest is private run state, so tightening it here also covers a
    # direct `run --run-dir` invocation that bypasses the resume subcommand.
    manifest_path = run_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    capped = apply_private_caps(manifest["settings"], private_config())
    if capped != manifest["settings"]:
        manifest["settings"] = capped
        fast_run_engine.write_json(manifest_path, manifest, mode=0o600)
    # CLADE_FAST_RUN_SCOPES=0 runs jobs without systemd scopes (a host whose user manager misbehaves).
    # CLADE_FAST_RUN_FIXED_HOST, a JSON object, replaces this host's memory and load in every
    # admission. The self-test sets it, so the daemon `unblock` starts there never waits on the
    # host that runs the test.
    fixed = os.environ.get("CLADE_FAST_RUN_FIXED_HOST")
    host = json.loads(fixed) if fixed else None
    if host is not None and not isinstance(host, dict):
        raise SystemExit("fast-run: CLADE_FAST_RUN_FIXED_HOST must be a JSON object")
    engine = fast_run_engine.Engine(run_dir, env=env, scopes=os.environ.get("CLADE_FAST_RUN_SCOPES", "1") != "0",
                                    probe=None if host is None else host.copy)

    def request_stop(signum: int, _frame: Any) -> None:
        engine.stopping = True

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    print(f"[{time.strftime('%H:%M:%S')}] dispatcher {os.getpid()} runs {run_dir.name}", flush=True)
    if host is not None:
        print(f"[{time.strftime('%H:%M:%S')}] memory and load come from CLADE_FAST_RUN_FIXED_HOST, "
              f"not this host: {fixed}", flush=True)
    return engine.run()


# ─── Reading runs ─────────────────────────────────────────────────────

def find_run(repo: Path, run_id: str | None) -> Path:
    root = runs_root(gitops.common_dir(repo))
    if run_id:
        path = root / run_id
        if not (path / "manifest.json").is_file():
            raise Refused(f"no run {run_id} in this repository (see `fast-run.py list`)")
        return path
    runs = sorted(root.glob("*/manifest.json"), key=lambda p: p.stat().st_mtime)
    if not runs:
        raise Refused("this repository has no fast-run runs")
    return runs[-1].parent


def render_status(run_dir: Path, status: dict[str, Any]) -> str:
    alive = daemon_alive(run_dir)
    age = time.time() - (run_dir / "status.json").stat().st_mtime
    daemon = (f"daemon alive, updated {age:.0f} s ago" if alive else
              "no daemon running" + ("" if status.get("phase") in ("finished", "stopped")
                                     else f" (last update {age:.0f} s ago: `fast-run.py resume --run {status['run_id']}`)"))
    counts = " · ".join(f"{k} {v}" for k, v in sorted(status.get("counts", {}).items()))
    given_up = ledgers.run_abandoned(run_dir)
    if given_up is not None:
        daemon = f"abandoned {given_up.get('abandoned_at', '')}".rstrip() + "; its files are free"
    lines = [f"fast-run {status['run_id']}: {status['phase']}"
             + (f" ({status['outcome']})" if status.get("outcome") else "") + f", {daemon}",
             f"{counts}  |  ledger {status['ledger']}, base {status['base']}", ""]
    rows = [("TASK", "PHASE", "RUNTIME", "TRY", "PR", "NOW")]
    for t in status.get("tasks", []):
        note = t.get("reason") or t.get("waiting_for") or t.get("last_event") or ""
        rows.append((t["key"], t["phase"], t.get("runtime") or "", str(t.get("attempt") or ""),
                     f"#{t['pr']}" if t.get("pr") else "", note[:110]))
    widths = [max(len(r[i]) for r in rows) for i in range(5)]
    lines += ["  ".join(r[i].ljust(widths[i]) for i in range(5)) + "  " + r[5] for r in rows]
    host = status.get("host", {})
    lines += ["", f"memory {host.get('mem_available_gib')} GiB available (floor {host.get('memory_floor_gib')}), "
                  f"load {host.get('load_per_cpu')} per CPU"]
    slots = ", ".join(f"{name} {s['used']}/{s['limit']}" + ("" if s.get("installed") else " (not installed)")
                      + (f" UNAVAILABLE: {s['unavailable']}" if s.get("unavailable") else "")
                      for name, s in status.get("slots", {}).items() if s["limit"])
    lines.append(f"workers {slots}")
    if any(t["phase"] in ("blocked", "failed") for t in status.get("tasks", [])):
        lines.append(f"Needs you: {run_dir / 'blockers.md'}")
    return "\n".join(lines)


# ─── Commands ─────────────────────────────────────────────────────────

def cmd_validate(args: argparse.Namespace) -> int:
    repo = main_checkout(Path(args.repo))
    plan, _ = load_plan(Path(args.plan), repo, parse_slots(args.slots))
    exes, problems = runtime_problems(plan)
    slots = plan.settings["slots"]
    width = sum(slots.get(r, 0) for r in exes)
    print(f"plan {plan.plan_id}: {len(plan.tasks)} tasks, valid for tasks.py's compiler")
    for depth, keys in enumerate(plan.levels()):
        print(f"  level {depth}: {len(keys)} at once: {', '.join(keys)}")
    runtimes = ", ".join(f"{r} x{slots[r]}" for r in exes) or "none"
    print(f"  runtimes: {runtimes} (at most {width} workers at once)")
    for spec in plan.tasks:
        effort = spec.resolved_effort or "runtime default"
        print(f"  {spec.key}: {spec.kind}, effort {effort}, runtime {spec.runtime}, verify `{spec.verify}`")
    for line in problems:
        print(f"  PROBLEM: {line}")
    return EXIT_REFUSED if problems else 0


def cmd_start(args: argparse.Namespace) -> int:
    run_dir, warnings = prepare_run(Path(args.plan), Path(args.repo), slots=parse_slots(args.slots),
                                    ledger_kind=args.ledger, remote=args.remote)
    for line in warnings:
        print(f"fast-run: note: {line}")
    manifest = json.loads((run_dir / "manifest.json").read_text())
    if args.foreground:
        return run_daemon(run_dir)
    how = launch_daemon(run_dir, systemd=not args.no_systemd)
    print(f"fast-run: started run {manifest['run_id']} ({len(manifest['task_ids'])} tasks, ledger "
          f"{manifest['ledger']}, base {manifest['remote']}/{manifest['base']}) as {how}.")
    print(f"  watch:   python3 {HERE / 'fast-run.py'} status --run {manifest['run_id']}")
    print(f"  run dir: {run_dir}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    run_dir = find_run(Path(args.repo), args.run)
    status = json.loads((run_dir / "status.json").read_text()) if (run_dir / "status.json").is_file() else None
    if status is None:
        print(f"fast-run {run_dir.name}: no status yet (daemon {'alive' if daemon_alive(run_dir) else 'not running'})")
        return 0
    if args.json:
        print(json.dumps({**status, "daemon_alive": daemon_alive(run_dir), "run_dir": str(run_dir)}, indent=1))
    else:
        print(render_status(run_dir, status))
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    root = runs_root(gitops.common_dir(main_checkout(Path(args.repo))))
    runs = sorted(root.glob("*/manifest.json"), key=lambda p: p.stat().st_mtime)
    if not runs:
        print("no fast-run runs in this repository")
    for manifest in runs:
        run_dir = manifest.parent
        status = json.loads((run_dir / "status.json").read_text()) if (run_dir / "status.json").is_file() else {}
        counts = ", ".join(f"{k} {v}" for k, v in sorted((status.get("counts") or {}).items()))
        print(f"{run_dir.name}: {status.get('phase', 'new')}"
              f"{' (' + status['outcome'] + ')' if status.get('outcome') else ''}"
              f"{', daemon alive' if daemon_alive(run_dir) else ''}"
              f"{', abandoned' if ledgers.run_abandoned(run_dir) is not None else ''}  {counts}")
    return 0


def cmd_stop(args: argparse.Namespace) -> int:
    run_dir = find_run(Path(args.repo), args.run)
    if not daemon_alive(run_dir):
        print(f"fast-run {run_dir.name}: no daemon is running")
        return 0
    unit_file = run_dir / "daemon.unit"
    if unit_file.is_file():
        subprocess.run(["systemctl", "--user", "stop", f"{unit_file.read_text().strip()}.service"],
                       capture_output=True, timeout=120)
    pid = daemon_pid(run_dir)
    if daemon_alive(run_dir) and pid:
        os.kill(pid, signal.SIGTERM)
    deadline = time.time() + 60
    while daemon_alive(run_dir) and time.time() < deadline:
        time.sleep(0.5)
    if daemon_alive(run_dir):
        print(f"fast-run {run_dir.name}: the daemon (pid {pid}) did not stop within 60 s", file=sys.stderr)
        return 1
    print(f"fast-run {run_dir.name}: stopped; its work stays in the worktrees. Resume: "
          f"`fast-run.py resume --run {run_dir.name}`")
    return 0


def refuse_abandoned(run_dir: Path, verb: str) -> None:
    if ledgers.run_abandoned(run_dir) is not None:
        raise Refused(f"run {run_dir.name} was abandoned, and another run may hold its files now; "
                      f"nothing can {verb} it. Start a new plan for what is left")


def cmd_resume(args: argparse.Namespace) -> int:
    run_dir = find_run(Path(args.repo), args.run)
    refuse_abandoned(run_dir, "resume")
    if daemon_alive(run_dir):
        print(f"fast-run {run_dir.name}: the daemon is already running")
        return 0
    write_env(run_dir, dict(os.environ))
    if args.foreground:
        return run_daemon(run_dir)
    print(f"fast-run {run_dir.name}: resumed as {launch_daemon(run_dir, systemd=not args.no_systemd)}")
    return 0


def owns_to_add(run_dir: Path, key: str, paths: list[str]) -> list[str]:
    """The paths `unblock --own` adds to task `key`, judged as start judges a plan's owns:
    each a literal relative path, and none held by an unfinished task that may run at the
    same time, in this run (no dependency orders the two) or in another run."""
    if not paths:
        return []
    problems = [problem for problem in map(plans.owns_entry_problem, paths) if problem]
    if problems:
        raise Refused("; ".join(problems))
    manifest = json.loads((run_dir / "manifest.json").read_text())
    plan = plans.from_manifest(manifest["plan"], manifest["settings"])
    mine = plan.task(key).owns
    paths = sorted({str(PurePosixPath(p)) for p in paths if not plans.in_scope(p, mine)})
    if not paths:
        return []
    clashes = []
    for other, (phase, held) in holds(run_dir).items():
        if other == key or other in plan.upstream(key) or key in plan.upstream(other):
            continue
        pairs = plans.overlapping(paths, held)
        if pairs:
            clashes.append(f"{key} would own {pairs[0][0]}, which task {other} ({phase}) of this run "
                           f"holds as {pairs[0][1]}, and neither task waits for the other")
    clashes += other_runs_overlap(Path(manifest["common_dir"]), run_dir.name, {key: paths})
    if clashes:
        raise Refused("--own would let two tasks change the same files at once:\n" + "\n".join(clashes))
    return paths


def queue_unblock(run_dir: Path, key: str, *, note: str | None = None, reset_attempts: bool = False,
                  clear_runtimes: bool = False, own: list[str] | None = None) -> Path:
    """Check an unblock and leave it in the run's inbox for the daemon's next tick."""
    refuse_abandoned(run_dir, "unblock")
    state = json.loads((run_dir / "state.json").read_text())
    task = state["tasks"].get(key)
    if task is None:
        raise Refused(f"run {run_dir.name} has no task {key}")
    # A held task that a merge sent to be re-checked on the new base is still held: the daemon
    # releases it too (Engine.consume_commands).
    rechecking = task["phase"] == "base_wait" and task.get("held_on")
    if task["phase"] not in ("blocked", "failed") and not rechecking:
        raise Refused(f"task {key} is {task['phase']}, not blocked or failed")
    command = {"op": "unblock", "task": key, "note": note, "reset_attempts": reset_attempts,
               "clear_runtimes": clear_runtimes, "own": owns_to_add(run_dir, key, own or [])}
    inbox = run_dir / "commands"
    inbox.mkdir(exist_ok=True)
    path = inbox / f"{time.time_ns()}-unblock-{key}.json"
    partial = path.with_suffix(".part")   # holds() reads the inbox too: it sees a command whole or not at all
    partial.write_text(json.dumps(command))
    partial.replace(path)
    return path


def cmd_unblock(args: argparse.Namespace) -> int:
    run_dir = find_run(Path(args.repo), args.run)
    queue_unblock(run_dir, args.task, note=args.note, reset_attempts=args.reset_attempts,
                  clear_runtimes=args.clear_runtimes, own=args.own)
    if daemon_alive(run_dir):
        print(f"fast-run {run_dir.name}: {args.task} goes back to work on the daemon's next tick")
        return 0
    write_env(run_dir, dict(os.environ))
    print(f"fast-run {run_dir.name}: {args.task} unblocked; daemon started as "
          f"{launch_daemon(run_dir, systemd=not args.no_systemd)}")
    return 0


# ─── Giving a run up ──────────────────────────────────────────────────

def live_jobs(run_dir: Path) -> list[str]:
    """The run's jobs still running with no daemon over them (a crashed daemon leaves its scoped jobs)."""
    state_file = run_dir / "state.json"
    tasks = json.loads(state_file.read_text()).get("tasks", {}) if state_file.is_file() else {}
    return [f"{key}: {t['job'].get('kind', 'job')} pid {t['job'].get('pid')}" for key, t in sorted(tasks.items())
            if t.get("job") and procs.job_state(t["job"])[0] == "running"]


def leftovers(run_dir: Path, released: dict[str, Any]) -> list[str]:
    """What `abandon` leaves as it is, one line per released task: its worktree, branch and pull request."""
    manifest = json.loads((run_dir / "manifest.json").read_text())
    lines = []
    for key, held in sorted(released.items()):
        parts = []
        if held.get("worktree") and Path(held["worktree"]).exists():
            parts.append(f"worktree {held['worktree']}")
        branch = held.get("branch")
        if branch and gitops.run(["git", "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"],
                                 cwd=Path(manifest["repo"])).returncode == 0:
            parts.append(f"branch {branch}")
        if held.get("pr"):
            parts.append(f"pull request #{held['pr']} (still open unless closed by hand)")
        lines.append(f"{key} ({held.get('phase')}): " + (", ".join(parts) or "nothing left on disk"))
    return lines


def abandon_run(run_dir: Path) -> tuple[dict[str, Any], bool]:
    """Give a run up: (the record in force, whether this call wrote it). Refused while a daemon
    or a job of the run is alive. Worktrees, branches, pull requests and the ledger's tasks are
    left as they are; only the overlap checks stop reading the run's files as held."""
    with open(run_dir / "daemon.lock", "a+") as lock:
        # Held through the write, so no dispatcher starts between the check and the record.
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            pid = daemon_pid(run_dir)
            raise Refused(f"run {run_dir.name} has a live daemon{f' (pid {pid})' if pid else ''}; "
                          f"`fast-run.py stop --run {run_dir.name}` first") from None
        try:
            running = live_jobs(run_dir)
            if running:
                raise Refused(f"run {run_dir.name} has no daemon, but jobs it started still run ("
                              + "; ".join(running) + f"). Stop them: `fast-run.py resume --run {run_dir.name}`, "
                              f"then `stop --run {run_dir.name}`, then abandon")
            state_file = run_dir / "state.json"
            tasks = json.loads(state_file.read_text()).get("tasks", {}) if state_file.is_file() else {}
            released = {key: {"phase": phase, "owns": paths, "worktree": tasks.get(key, {}).get("worktree"),
                              "branch": tasks.get(key, {}).get("branch"), "pr": tasks.get(key, {}).get("pr")}
                        for key, (phase, paths) in holds(run_dir).items()}
            record = {"schema": "clade.fast-run.abandoned/v1", "run_id": run_dir.name,
                      "abandoned_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "released": released}
            return ledgers.mark_run_abandoned(run_dir, record)
        finally:
            # Unlock, not only close: a child forked meanwhile (by another thread, before it execs)
            # holds a copy of this open file, and a close leaves the lock held while that copy lives,
            # so the next caller read a live daemon (fast-run self-test, a loaded host, 2026-12-08).
            fcntl.flock(lock, fcntl.LOCK_UN)


def cmd_abandon(args: argparse.Namespace) -> int:
    run_dir = find_run(Path(args.repo), args.run)
    record, wrote = abandon_run(run_dir)
    released = record.get("released") or {}
    if wrote:
        print(f"fast-run {run_dir.name}: abandoned; its {len(released)} unmerged task(s) no longer hold "
              f"files against new runs, and it cannot be resumed or unblocked.")
    else:
        print(f"fast-run {run_dir.name}: already abandoned ({record.get('abandoned_at', 'record unreadable')}); "
              f"nothing changed.")
    lines = leftovers(run_dir, released)
    if lines:
        print("  Left as they were; remove them by hand once nothing in them is wanted:")
        print("\n".join(f"    {line}" for line in lines))
    if json.loads((run_dir / "manifest.json").read_text()).get("ledger") == "beads":
        print("  /tasks keeps these tasks as it has them: other sessions still see them claimed.")
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="fast-run.py", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--self-test", action="store_true", help="run the dispatcher's self-test and exit")
    sub = p.add_subparsers(dest="command")

    def common(child: argparse.ArgumentParser) -> argparse.ArgumentParser:
        child.add_argument("--repo", default=".", help="any checkout of the repository (default: cwd)")
        return child

    v = common(sub.add_parser("validate", help="check a plan exactly as start will"))
    v.add_argument("plan")
    v.add_argument("--slots", help="override worker slots, e.g. claude=4,codex=4,kimi=2")
    s = common(sub.add_parser("start", help="import a plan and start its dispatcher"))
    s.add_argument("plan")
    s.add_argument("--slots", help="override worker slots, e.g. claude=4,codex=4,kimi=2")
    s.add_argument("--ledger", choices=("auto", "beads", "local"), default="auto",
                   help="auto: /tasks (Beads) when the repository is bound, else a local ledger")
    s.add_argument("--remote", default="origin")
    s.add_argument("--foreground", action="store_true", help="run the dispatcher in this terminal")
    s.add_argument("--no-systemd", action="store_true", help="never use systemd-run for the daemon")
    st = common(sub.add_parser("status", help="show a run (default: the newest)"))
    st.add_argument("--run")
    st.add_argument("--json", action="store_true")
    common(sub.add_parser("list", help="list this repository's runs"))
    sp = common(sub.add_parser("stop", help="stop a run's daemon and its jobs"))
    sp.add_argument("--run", required=True)
    r = common(sub.add_parser("resume", help="start a stopped or crashed run's daemon again"))
    r.add_argument("--run", required=True)
    r.add_argument("--foreground", action="store_true")
    r.add_argument("--no-systemd", action="store_true")
    a = common(sub.add_parser("abandon", help="give a stopped run up, so its files stop blocking new runs"))
    a.add_argument("--run", required=True)
    u = common(sub.add_parser("unblock", help="send a blocked, failed or held task back to work"))
    u.add_argument("--run", required=True)
    u.add_argument("--task", required=True)
    u.add_argument("--note", help="what changed; the next attempt's brief quotes it")
    u.add_argument("--reset-attempts", action="store_true", help="give the task a fresh attempt budget")
    u.add_argument("--clear-runtimes", action="store_true",
                   help="forget runtimes marked unavailable (after logging them in) and their cooldowns")
    u.add_argument("--own", action="append", default=[], metavar="PATH",
                   help="let the task also change PATH for the rest of this run (repeatable); refused "
                        "while an unfinished task that may run at the same time holds it")
    u.add_argument("--no-systemd", action="store_true")
    d = sub.add_parser("run", help="the dispatcher daemon (start and resume launch it)")
    d.add_argument("--run-dir", required=True)
    return p


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--self-test" in argv:   # before argparse: the self-test takes its own --only and --keep
        import fast_run_selftest  # noqa: E402
        return fast_run_selftest.main(argv)
    args = parser().parse_args(argv)
    handlers = {"validate": cmd_validate, "start": cmd_start, "status": cmd_status, "list": cmd_list,
                "stop": cmd_stop, "resume": cmd_resume, "abandon": cmd_abandon, "unblock": cmd_unblock,
                "run": lambda a: run_daemon(Path(a.run_dir))}
    if not args.command:
        parser().print_help()
        return EXIT_REFUSED
    try:
        return handlers[args.command](args)
    except (Refused, gitops.GitError) as exc:
        print(f"fast-run: {exc}", file=sys.stderr)
        return EXIT_REFUSED


if __name__ == "__main__":
    sys.exit(main())
