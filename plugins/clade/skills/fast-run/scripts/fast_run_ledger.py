#!/usr/bin/env python3
"""fast_run_ledger.py — the fast-run dispatcher's task ledger: /tasks (Beads), or a local file.

Two backends behind one interface; the engine cannot tell them apart.

  TasksLedger  every call is a subprocess of the real /tasks helper
               (configs/skills/tasks/scripts/tasks.py), so the dispatcher holds no
               copy of Beads' rules. Claims, handoffs, submissions and reviews go
               through the same guarded transactions an interactive session uses,
               and `/tasks snapshot` in any Claude Code, Codex or Kimi session shows
               the run's work. Used when the repository is bound to Beads.
  LocalLedger  the same state machine over one JSON file in the run directory, for a
               repository that is not bound. Nothing outside the run can see it, and
               the run's status says so.

The guards are the same in both: a claim needs every dependency accepted and no
other holder; a submission needs a clean checkout whose HEAD is the submitted
head; acceptance needs the exact submitted head and a session other than the one
that did the work; a handoff checks the expected holder and status.

The helper's timeout result is "unknown", not "failed" (a claim may have landed
before the reply was lost), so such a call raises LedgerError(unknown=True) and
the caller reads the task back before deciding anything.

`python3 fast_run_ledger.py local-cli --store FILE <tasks.py arguments>` serves the
local backend through tasks.py's own argument parser, so the self-test drives the
subprocess client against the exact command line the real helper accepts.

Stdlib only.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

HELPER_ENV = "CLADE_TASKS_HELPER"
_MODULES: dict[str, Any] = {}


class LedgerError(RuntimeError):
    def __init__(self, message: str, *, unknown: bool = False):
        super().__init__(message)
        self.unknown = unknown


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ─── Locating the /tasks helper ───────────────────────────────────────

def helper_candidates(here: Path | None = None) -> list[Path]:
    """Where tasks.py lives in each layout this script ships in, most specific first."""
    here = here or Path(__file__).absolute().parent
    found = []
    env = os.environ.get(HELPER_ENV)
    if env:
        found.append(Path(env))
    found += [
        here.parent / "skills" / "tasks" / "scripts" / "tasks.py",   # a checkout's configs/scripts
        here.parent.parent / "tasks" / "scripts" / "tasks.py",       # <plugin>/skills/<name>/scripts
        Path.home() / ".claude" / "skills" / "tasks" / "scripts" / "tasks.py",
    ]
    return found


def locate_helper(explicit: str | Path | None = None) -> Path | None:
    for path in ([Path(explicit)] if explicit else []) + helper_candidates():
        if path.is_file():
            return path.absolute()
    return None


def load_tasks_module(helper: Path) -> Any:
    """Import tasks.py by path, for its plan compiler and parser (no Beads call is made)."""
    key = str(helper)
    if key not in _MODULES:
        spec = importlib.util.spec_from_file_location("clade_tasks_for_fast_run", helper)
        if spec is None or spec.loader is None:
            raise LedgerError(f"cannot import {helper}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _MODULES[key] = module
    return _MODULES[key]


def beads_bound(common_dir: Path) -> bool:
    """True when /tasks bound this repository to a Beads workspace (its binding file exists)."""
    return (common_dir / "clade" / "tasks" / "binding.json").is_file()


# ─── The /tasks helper as a subprocess ────────────────────────────────

class TasksLedger:
    kind = "beads"

    def __init__(self, prefix: list[str], repo: Path, *, timeout: int = 30):
        # `prefix` starts the helper: [python, tasks.py], or the local CLI in the self-test.
        self.prefix = list(prefix)
        self.repo = Path(repo)
        self.timeout = timeout

    def argv(self, command: str, *args: str, repo: Path | None = None) -> list[str]:
        # Global options go BEFORE the subcommand: tasks.py's parser takes them there only.
        return [*self.prefix, "--repo", str(repo or self.repo), "--timeout", str(self.timeout),
                command, *args]

    def call(self, command: str, *args: str, repo: Path | None = None) -> Any:
        argv = self.argv(command, *args, repo=repo)
        # One helper command makes several Beads calls (claim: show, ready --claim,
        # update, show), each bounded by --timeout; wait for all of them.
        try:
            proc = subprocess.run(argv, capture_output=True, text=True, timeout=self.timeout * 4 + 15)
        except subprocess.TimeoutExpired as exc:
            raise LedgerError(f"tasks {command} timed out; its outcome is unknown", unknown=True) from exc
        except OSError as exc:
            raise LedgerError(f"cannot run the tasks helper: {exc}") from exc
        if proc.returncode != 0:
            message = proc.stderr.strip()[-600:] or f"exit {proc.returncode}"
            try:
                message = json.loads(proc.stderr.strip().splitlines()[-1]).get("error", message)
            except (ValueError, IndexError, AttributeError):
                pass
            # tasks.py says "write outcome is unknown" when Beads timed out or replied
            # with garbage after a write: the change may or may not have landed.
            raise LedgerError(f"tasks {command}: {message}", unknown="unknown" in str(message))
        try:
            return json.loads(proc.stdout)
        except ValueError as exc:
            raise LedgerError(f"tasks {command} printed no JSON: {proc.stdout[-300:]!r}") from exc

    def session(self, runtime: str, parent: str | None = None) -> dict[str, Any]:
        return self.call("session", "--runtime", runtime, *(("--parent-session", parent) if parent else ()))

    def plan(self, session: str, file: Path, *, dry_run: bool = False) -> dict[str, Any]:
        return self.call("plan", "--session", session, "--file", str(file), *(("--dry-run",) if dry_run else ()))

    def snapshot(self) -> dict[str, Any]:
        return self.call("snapshot")

    def show(self, task_id: str) -> dict[str, Any]:
        return self.call("show", task_id)

    def claim(self, task_id: str, session: str) -> dict[str, Any]:
        return self.call("claim", task_id, "--session", session)

    def heartbeat(self, task_id: str, session: str) -> dict[str, Any]:
        return self.call("heartbeat", task_id, "--session", session)

    def handoff(self, task_id: str, session: str, to_session: str, expected_status: str,
                context: str) -> dict[str, Any]:
        return self.call("handoff", task_id, "--session", session, "--to-session", to_session,
                         "--expected-status", expected_status, "--context", context)

    def submit(self, task_id: str, session: str, head: str, verification: str, result: str,
               repo: Path) -> dict[str, Any]:
        return self.call("submit", task_id, "--session", session, "--head", head,
                         "--verification", verification, "--result", result, repo=repo)

    def accept(self, task_id: str, session: str, holder: str, head: str, review: str) -> dict[str, Any]:
        return self.call("accept", task_id, "--session", session, "--holder", holder,
                         "--head", head, "--review", review)

    def request_changes(self, task_id: str, session: str, holder: str, head: str,
                        review: str) -> dict[str, Any]:
        return self.call("request-changes", task_id, "--session", session, "--holder", holder,
                         "--head", head, "--review", review)


# ─── The same state machine over a local file ─────────────────────────

class LocalLedger:
    kind = "local"
    STATUS_FOR = {"closed": "accepted"}

    def __init__(self, store: Path, project: str = "local"):
        self.store = Path(store)
        self.project = project

    @contextlib.contextmanager
    def _locked(self) -> Iterator[dict[str, Any]]:
        self.store.parent.mkdir(parents=True, exist_ok=True)
        with open(f"{self.store}.lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                data = json.loads(self.store.read_text()) if self.store.is_file() else {}
            except ValueError as exc:
                raise LedgerError(f"the local ledger {self.store} is not JSON: {exc}") from exc
            data.setdefault("schema", "clade.fast-run.ledger/v1")
            data.setdefault("project_id", f"local-{self.project}")
            data.setdefault("sessions", {})
            data.setdefault("tasks", {})
            data.setdefault("plans", {})
            yield data
            tmp = self.store.with_name(self.store.name + ".tmp")
            tmp.write_text(json.dumps(data, indent=1, sort_keys=True))
            os.replace(tmp, self.store)

    # A task as tasks.py's project_task() shows it, so callers read one shape.
    @staticmethod
    def _project(task: dict[str, Any], tasks: dict[str, Any]) -> dict[str, Any]:
        meta = task["metadata"]
        submission = meta.get("clade_submission")
        state = "accepted" if task["status"] == "closed" else (
            "submitted" if task["status"] == "blocked" and submission else task["status"])
        owner = submission.get("session_id") if state in ("submitted", "accepted") and submission else task["assignee"]
        return {"task_id": task["id"], "title": task["title"], "state": state, "assignee": owner,
                "updated_at": task["updated_at"], "heartbeat_at": task.get("heartbeat_at"),
                "lease_expires_at": None, "session": meta.get("clade_session"),
                "owns": task["owns"], "submission": submission,
                "dependency_count": len(task["depends_on"]),
                "dependencies": [{"task_id": d, "type": "blocks", "state": tasks[d]["status"]}
                                 for d in task["depends_on"]],
                "acceptance": task["acceptance"], "handoff": meta.get("clade_handoff")}

    @staticmethod
    def _ready(task: dict[str, Any], tasks: dict[str, Any]) -> bool:
        return (task["status"] == "open" and not task["assignee"]
                and all(tasks[d]["status"] == "closed" for d in task["depends_on"]))

    def _task(self, data: dict[str, Any], task_id: str) -> dict[str, Any]:
        task = data["tasks"].get(task_id)
        if task is None:
            raise LedgerError(f"no task {task_id} in the local ledger")
        return task

    def _actor(self, data: dict[str, Any], session: str) -> str:
        if session not in data["sessions"]:
            raise LedgerError("session belongs to a different project")
        return session

    @staticmethod
    def _guarded(task: dict[str, Any], holder: str, status: str) -> None:
        if task["assignee"] != holder or task["status"] != status:
            raise LedgerError("task owner or status changed; this session's update was rejected")

    def _reply(self, data: dict[str, Any], task: dict[str, Any]) -> dict[str, Any]:
        task["updated_at"] = _now()
        return {"project_id": data["project_id"], "task": self._project(task, data["tasks"])}

    def session(self, runtime: str, parent: str | None = None) -> dict[str, Any]:
        with self._locked() as data:
            record = {"session_id": f"{runtime}-{uuid.uuid4().hex}", "runtime": runtime,
                      "parent_session_id": parent, "started_at": _now(), "project_id": data["project_id"]}
            data["sessions"][record["session_id"]] = record
            return record

    def plan(self, session: str, file: Path, *, dry_run: bool = False) -> dict[str, Any]:
        plan = json.loads(Path(file).read_text())
        digest = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
        ids = {}
        for spec in plan["tasks"]:
            token = hashlib.sha256(f"{plan['plan_id']}/{spec['key']}".encode()).hexdigest()[:16]
            ids[spec["key"]] = f"local-{token}"
        with self._locked() as data:
            self._actor(data, session)
            known = data["plans"].get(plan["plan_id"])
            if known:
                if known["digest"] != digest:
                    raise LedgerError("plan ID already exists with different content; use a new plan ID")
                return {"ids": known["ids"], "already_imported": True}
            if dry_run:
                return {"ids": ids, "already_imported": False, "dry_run": True}
            for spec in plan["tasks"]:
                data["tasks"][ids[spec["key"]]] = {
                    "id": ids[spec["key"]], "key": spec["key"], "title": spec["title"],
                    "status": "open", "assignee": None, "acceptance": spec["acceptance"],
                    "depends_on": [ids[d] for d in spec.get("depends_on", [])],
                    "owns": list(spec.get("owns", [])), "metadata": {}, "updated_at": _now(),
                    "plan_id": plan["plan_id"]}
            data["plans"][plan["plan_id"]] = {"digest": digest, "ids": ids}
            return {"ids": ids, "already_imported": False}

    def snapshot(self) -> dict[str, Any]:
        with self._locked() as data:
            tasks = data["tasks"]
            return {"schema_version": "clade.task-snapshot/v1", "project_id": data["project_id"],
                    "observed_at": _now(), "source": "fast-run-local", "consistency": "locked-file",
                    "ready_task_ids": [t["id"] for t in tasks.values() if self._ready(t, tasks)],
                    "tasks": [self._project(t, tasks) for t in tasks.values()],
                    "liveness": "unknown; heartbeats are observations, not proof a process is alive"}

    def show(self, task_id: str) -> dict[str, Any]:
        with self._locked() as data:
            return self._project(self._task(data, task_id), data["tasks"])

    def claim(self, task_id: str, session: str) -> dict[str, Any]:
        with self._locked() as data:
            actor = self._actor(data, session)
            task = self._task(data, task_id)
            if task["assignee"] != actor or task["status"] != "in_progress":
                if not self._ready(task, data["tasks"]):
                    raise LedgerError("task is not ready or another session holds it; no claim granted")
                task["status"], task["assignee"] = "in_progress", actor
            task["metadata"]["clade_session"] = data["sessions"][actor]
            return self._reply(data, task)

    def heartbeat(self, task_id: str, session: str) -> dict[str, Any]:
        with self._locked() as data:
            self._actor(data, session)
            task = self._task(data, task_id)
            task["heartbeat_at"] = _now()
            return self._reply(data, task)

    def handoff(self, task_id: str, session: str, to_session: str, expected_status: str,
                context: str) -> dict[str, Any]:
        with self._locked() as data:
            actor = self._actor(data, session)
            task = self._task(data, task_id)
            if to_session == actor:
                raise LedgerError("handoff requires a fresh destination session")
            if not context.strip():
                raise LedgerError("context must be a non-empty string")
            self._guarded(task, actor, expected_status)
            task["status"], task["assignee"] = "in_progress", to_session
            task["metadata"].update({"clade_session": {"session_id": to_session}, "clade_submission": None,
                                     "clade_handoff": {"from": actor, "to": to_session,
                                                       "context": context, "at": _now()}})
            return self._reply(data, task)

    def submit(self, task_id: str, session: str, head: str, verification: str, result: str,
               repo: Path) -> dict[str, Any]:
        status = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"], capture_output=True, text=True)
        if status.returncode or status.stdout.strip():
            raise LedgerError("commit or preserve task work before submitting; checkout must be clean")
        current = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True)
        if current.stdout.strip() != head:
            raise LedgerError("submission head must match the current committed checkout")
        with self._locked() as data:
            actor = self._actor(data, session)
            task = self._task(data, task_id)
            self._guarded(task, actor, "in_progress")
            token = f"review-{uuid.uuid4().hex}"
            task["metadata"]["clade_submission"] = {
                "head_sha": head, "verification": verification, "result": result,
                "submitted_at": _now(), "review_token": token, "session_id": actor, "delivery_id": None}
            task["status"], task["assignee"] = "blocked", token
            return self._reply(data, task)

    def _review(self, task_id: str, session: str, holder: str, head: str, review: str,
                accept: bool) -> dict[str, Any]:
        with self._locked() as data:
            actor = self._actor(data, session)
            task = self._task(data, task_id)
            submission = task["metadata"].get("clade_submission")
            if not isinstance(submission, dict) or submission.get("head_sha") != head or submission.get("session_id") != holder:
                raise LedgerError("acceptance must name the exact submitted head")
            if actor == holder:
                raise LedgerError("accept from a separate reviewing session or human session")
            self._guarded(task, submission["review_token"], "blocked")
            record = {"head_sha": head, "review": review, "reviewer": actor, "reviewed_at": _now()}
            if accept:
                task["status"] = "closed"
                task["metadata"]["clade_acceptance"] = record
            else:
                task["status"], task["assignee"] = "in_progress", holder
                task["metadata"].update({"clade_submission": None, "clade_review": record})
            return self._reply(data, task)

    def accept(self, task_id: str, session: str, holder: str, head: str, review: str) -> dict[str, Any]:
        return self._review(task_id, session, holder, head, review, True)

    def request_changes(self, task_id: str, session: str, holder: str, head: str,
                        review: str) -> dict[str, Any]:
        return self._review(task_id, session, holder, head, review, False)


# ─── A run given up ───────────────────────────────────────────────────
# `fast-run.py abandon` records here that a stopped run is given up, so its unmerged
# tasks stop holding their files against new runs' overlap check (fast-run.py
# other_runs_overlap and ledger_overlap). The record is per run, in its run directory,
# and is the same for both backends: tasks.py has no command that releases a claim, so
# a run's /tasks tasks stay as Beads has them, and only fast-run reads them as released.

ABANDONED_FILE = "abandoned.json"


def run_abandoned(run_dir: Path) -> dict[str, Any] | None:
    """The record `abandon` wrote for this run, or None for a run nobody gave up.

    A record that exists but cannot be read still says the run was given up."""
    path = Path(run_dir) / ABANDONED_FILE
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return {"unreadable": str(path)}
    return data if isinstance(data, dict) else {"unreadable": str(path)}


def mark_run_abandoned(run_dir: Path, record: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Write the record once: (the record in force, whether this call wrote it).

    The caller holds the run's daemon lock, so no dispatcher starts while it writes."""
    existing = run_abandoned(run_dir)
    if existing is not None:
        return existing, False
    path = Path(run_dir) / ABANDONED_FILE
    partial = path.with_name(path.name + ".part")   # a reader sees the record whole or not at all
    partial.write_text(json.dumps(record, indent=1, sort_keys=True))
    os.replace(partial, path)
    return record, True


# ─── The local backend behind tasks.py's own command line ─────────────

def _local_cli(argv: list[str]) -> int:
    """`local-cli --store FILE <tasks.py argv>`: parse with tasks.py's parser when it can be found."""
    if len(argv) < 2 or argv[0] != "--store":
        print(json.dumps({"error": "usage: local-cli --store FILE <tasks.py arguments>"}), file=sys.stderr)
        return 2
    store, rest = Path(argv[1]), argv[2:]
    helper = locate_helper()
    if helper is not None:
        args = load_tasks_module(helper).parser().parse_args(rest)
    else:   # the plugin layout may ship without tasks.py; keep the same global-options rule
        top = argparse.ArgumentParser()
        top.add_argument("--repo", type=Path, default=Path.cwd())
        top.add_argument("--timeout", type=int, default=30)
        top.add_argument("command")
        args, extra = top.parse_known_args(rest)
        sub = argparse.ArgumentParser()
        for flag in ("--session", "--runtime", "--parent-session", "--file", "--to-session",
                     "--expected-status", "--context", "--head", "--verification", "--result",
                     "--holder", "--review"):
            sub.add_argument(flag)
        sub.add_argument("--dry-run", action="store_true")
        sub.add_argument("task_id", nargs="?")
        args = argparse.Namespace(**{**vars(args), **vars(sub.parse_args(extra))})
    ledger = LocalLedger(store)
    try:
        command = args.command
        if command == "session":
            out = ledger.session(args.runtime, args.parent_session)
        elif command == "plan":
            out = ledger.plan(args.session, args.file, dry_run=args.dry_run)
        elif command == "snapshot":
            out = ledger.snapshot()
        elif command == "show":
            out = ledger.show(args.task_id)
        elif command == "claim":
            out = ledger.claim(args.task_id, args.session)
        elif command == "heartbeat":
            out = ledger.heartbeat(args.task_id, args.session)
        elif command == "handoff":
            out = ledger.handoff(args.task_id, args.session, args.to_session, args.expected_status, args.context)
        elif command == "submit":
            out = ledger.submit(args.task_id, args.session, args.head, args.verification, args.result, args.repo)
        elif command == "accept":
            out = ledger.accept(args.task_id, args.session, args.holder, args.head, args.review)
        elif command == "request-changes":
            out = ledger.request_changes(args.task_id, args.session, args.holder, args.head, args.review)
        else:
            raise LedgerError(f"the local ledger does not serve {command}")
    except LedgerError as exc:
        print(json.dumps({"schema_version": "clade.tasks/v1", "error": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["local-cli"]:
        sys.exit(_local_cli(sys.argv[2:]))
    if "--self-test" in sys.argv[1:]:
        import fast_run_selftest  # noqa: E402
        sys.exit(fast_run_selftest.main(sys.argv[1:]))
