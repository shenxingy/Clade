#!/usr/bin/env python3
"""task_ledger.py — a task queue in one local file: `/tasks` without Beads, and a fast-run's own ledger.

One JSON file, one lock beside it. Two programs use it:

  tasks.py            after `bind --local`: one queue for all worktrees of a clone,
                      shared by every agent session on this machine.
  fast_run_ledger.py  one file per run, for a repository that is not bound to Beads.

The states are those of tasks.py over Beads: open, in_progress, submitted,
accepted. So are the guards: a claim needs every dependency accepted and no other
holder; a submission needs a clean checkout whose HEAD is the submitted head;
acceptance needs the exact submitted head and a session other than the one that did
the work; a handoff checks the expected holder and status. A task handed in without
a commit has no head that says what was read, so only the session that took the
reading can answer.

What the shared queue adds, each for a loss measured while many sessions worked side
by side (docs/research/2026-12-24-leading-many-agents.md):

  next       hands out one task and claims it in the same locked step, so two
             sessions never start the same one, and never one whose files another
             task in work holds.
  a claim    ends when its holder is gone. Where the holder's process is known (a
  that ends  Claude Code session on this machine), that is the moment the process no
             longer runs, and never while it runs: a long quiet job is not taken
             away. Where it is not known, or cannot be seen from a sandbox with
             process numbers of its own, it is the end of the lease, which every
             change the holder makes to the queue renews. The next session gets the
             task with a note of who had it. The old holder's submission is then
             refused.
  limits     at most so many tasks in work, waiting for a reader, or accepted and
             not landed. A full stage stops new work, because work that waits for
             the next stage is stock, not progress.
  events     every step with its time and session, so waiting can be measured from
             the queue instead of from transcripts.

A claim without a lease (fast-run's) does not end by itself.

Limits: flock on a local disk of one machine. For several machines bind to Beads.
Stdlib only.
"""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import platform
import subprocess
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Iterable, Iterator

# What a task hands in when it produced no commit: a reading, a measurement, a page.
NO_COMMIT = "none"
GONE_OR_CHANGED = "task owner or status changed; this session's update was rejected"
STAGES = {"doing": "in work", "to_review": "finished and waiting for a reader", "to_land": "accepted and not landed"}


class LedgerError(RuntimeError):
    def __init__(self, message: str, *, unknown: bool = False):
        super().__init__(message)
        self.unknown = unknown


def _utc() -> datetime:
    return datetime.now(timezone.utc)


def _now() -> str:
    return _utc().isoformat()


# ─── Is the holder still there ────────────────────────────────────────


def process_mark(pid: int) -> str | None:
    """When process ``pid`` started, as the system records it: "" when there is no such process, None when unknown.

    The number alone does not name a process: the system gives it out again.
    """
    if Path("/proc/self/stat").exists():
        try:
            return Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[19]
        except (FileNotFoundError, ProcessLookupError):
            return ""
        except (OSError, IndexError):
            return None
    try:
        done = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True, timeout=10,
                              env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() or (None if done.stderr.strip() else "")


def process_space() -> str | None:
    """Which process numbers this program sees: a sandbox can have its own, where a running process looks gone.
    "" where the system has only one set; None when it is not known."""
    if not Path("/proc/self/stat").exists():
        return ""
    try:
        return os.readlink("/proc/self/ns/pid")
    except OSError:
        return None


def process(pid: int | None) -> dict[str, Any]:
    """What a claim records of its holder's process; empty when it is not known."""
    mark, space = process_mark(pid) if pid else None, process_space()
    return {"host": platform.node(), "space": space, "pid": pid, "mark": mark} if mark and space is not None else {}


def runs(holder: dict[str, Any]) -> bool | None:
    """Whether the recorded process still runs; None when it cannot be told from here."""
    if not holder.get("mark") or holder.get("host") != platform.node() or holder.get("space") != process_space():
        return None
    mark = process_mark(int(holder["pid"]))
    return None if mark is None else mark == holder["mark"]


def session_in(holder: dict[str, Any]) -> str | None:
    """The session that runs in this process now, in Claude Code's own words; None when it does not say.

    Claude Code keeps one note per process and changes it at `/clear` and `/resume`. The note is not documented, so
    it counts only when it names this very process, by number and start.
    """
    home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    try:
        note = json.loads((home / "sessions" / f"{holder['pid']}.json").read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(note, dict) or note.get("procStart") != holder["mark"]:
        return None
    named = note.get("sessionId")
    return f"claude-{named}" if isinstance(named, str) and named else None


def claim_state(claim: dict[str, Any] | None) -> str:
    """held, late (the lease is over, the holder still runs), or over (somebody else may take the task)."""
    if not claim:
        return "held"                   # a claim without a lease ends only by its holder's word
    there = runs(claim)
    if there is False:
        return "over"
    if _utc() < datetime.fromisoformat(claim["expires_at"]):
        return "held"
    return "late" if there else "over"


def record_process(claim: dict[str, Any], holder: dict[str, Any]) -> None:
    """Tie a claim to this process and to no other; to none when it is not known."""
    for key in ("host", "space", "pid", "mark"):
        claim.pop(key, None)
    claim.update(holder)


def overlap(left: Iterable[str], right: Iterable[str]) -> bool:
    """Whether two lists of owned files or directories share a file."""
    return any(x == y or x in y.parents or y in x.parents
               for x in map(PurePosixPath, left) for y in map(PurePosixPath, right))


# ─── The queue ────────────────────────────────────────────────────────


class LocalLedger:
    kind = "local"

    def __init__(self, store: Path, project: str = "local", holder: dict[str, Any] | None = None):
        self.store = Path(store)
        self.project = project
        self.holder = holder or {}      # process() of the session that calls, when it is known

    @contextlib.contextmanager
    def _locked(self) -> Iterator[dict[str, Any]]:
        """The whole file, locked; written back only when it changed."""
        self.store.parent.mkdir(parents=True, exist_ok=True)
        with open(f"{self.store}.lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            text = self.store.read_text() if self.store.is_file() else None
            try:
                data = {} if text is None else json.loads(text)
            except ValueError as exc:
                raise LedgerError(f"the local ledger {self.store} is not JSON: {exc}") from exc
            data.setdefault("schema", "clade.fast-run.ledger/v1")
            data.setdefault("project_id", f"local-{self.project}")
            for part in ("sessions", "processes", "tasks", "plans", "limits"):
                data.setdefault(part, {})
            yield data
            changed = json.dumps(data, indent=1, sort_keys=True)
            if changed != text:
                tmp = self.store.with_name(self.store.name + ".tmp")
                with open(tmp, "w") as stream:
                    stream.write(changed)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(tmp, self.store)

    # ─── Reading a task ───────────────────────────────────────────────

    # A task as tasks.py's project_task() shows it, so callers read one shape.
    @staticmethod
    def _project(task: dict[str, Any], tasks: dict[str, Any]) -> dict[str, Any]:
        meta = task["metadata"]
        submission = meta.get("clade_submission")
        state = "accepted" if task["status"] == "closed" else (
            "submitted" if task["status"] == "blocked" and submission else task["status"])
        owner = submission.get("session_id") if state in ("submitted", "accepted") and submission else task["assignee"]
        claim = meta.get("clade_claim") if state == "in_progress" else None
        reader = meta.get("clade_reviewer")
        reader = {**reader, "state": claim_state(reader)} if reader else None
        waits = state == "submitted" and submission and (not reader or reader["state"] == "over")
        events = task.get("events") or [{"at": task["updated_at"]}]
        return {"task_id": task["id"], "title": task["title"], "state": state, "assignee": owner,
                "updated_at": task["updated_at"], "heartbeat_at": task.get("heartbeat_at"),
                "lease_expires_at": claim["expires_at"] if claim else None,
                "claim": claim_state(claim) if state == "in_progress" else None,
                "since": submission["submitted_at"] if waits else events[-1]["at"], "priority": task.get("priority", 2),
                "session": meta.get("clade_session"), "reviewer": reader,
                "owns": task["owns"], "submission": submission, "landed": meta.get("clade_landed"),
                "description": task.get("description"),
                "dependency_count": len(task["depends_on"]),
                "dependencies": [{"task_id": d, "type": "blocks", "state": tasks[d]["status"]}
                                 for d in task["depends_on"]],
                "acceptance": task["acceptance"], "handoff": meta.get("clade_handoff"),
                "review": meta.get("clade_review"), "had_before": meta.get("clade_had_before")}

    @staticmethod
    def _ready(task: dict[str, Any], tasks: dict[str, Any]) -> bool:
        return (task["status"] == "open" and not task["assignee"]
                and all(tasks[d]["status"] == "closed" for d in task["depends_on"]))

    @staticmethod
    def _over(task: dict[str, Any]) -> bool:
        return task["status"] == "in_progress" and claim_state(task["metadata"].get("clade_claim")) == "over"

    @staticmethod
    def _finished(task: dict[str, Any]) -> bool:
        return task["status"] == "blocked" and bool(task["metadata"].get("clade_submission"))

    @staticmethod
    def _reader(task: dict[str, Any]) -> dict[str, Any] | None:
        """The claim of the session that reads this finished task; None when there is none, or it is gone."""
        claim: dict[str, Any] | None = task["metadata"].get("clade_reviewer")
        return claim if claim and claim_state(claim) != "over" else None

    def _in_the_way(self, data: dict[str, Any], task: dict[str, Any]) -> list[str]:
        """The tasks in work or in review that hold a file of this one."""
        return [other["id"] for other in data["tasks"].values()
                if other["status"] in ("in_progress", "blocked") and overlap(task["owns"], other["owns"])]

    @staticmethod
    def _order(task: dict[str, Any]) -> tuple[int, int]:
        return task.get("priority", 2), task.get("seq", 0)

    def _task(self, data: dict[str, Any], task_id: str) -> dict[str, Any]:
        task = data["tasks"].get(task_id)
        if task is None:
            raise LedgerError(f"no task {task_id} in the local ledger")
        return task

    def _speaks(self, data: dict[str, Any], session: str) -> None:
        """Refuse a command of a session that is no longer in its process. A process has one session at a time, but
        `/clear` leaves the commands of the one before running, a `next --wait` too, and they must take nothing from
        the one that came after. Claude Code says which is there; where it does not, it is the last that came."""
        came = data["processes"].setdefault(" ".join(str(part) for part in self.holder.values()), [])
        here = session_in(self.holder)
        if here not in (None, session):
            raise LedgerError(f"{here} runs in this window now; nothing was changed for {session}")
        if here is None and session in came[:-1]:
            raise LedgerError(f"{came[-1]} runs in this window now; nothing was changed for {session}. "
                              f"If that session came back with /resume, add --session {session}")
        came[:] = [other for other in came if other != session] + [session]

    def _actor(self, data: dict[str, Any], session: str) -> str:
        """The session behind a write. Each one is a sign of life, so it renews what the session holds, and a
        session resumed in a new process holds it from there on."""
        if session not in data["sessions"]:
            raise LedgerError("session belongs to a different project")
        if self.holder:
            self._speaks(data, session)
        for task in data["tasks"].values():
            for kind in ("clade_claim", "clade_reviewer"):
                claim = task["metadata"].get(kind)
                if not claim or task["status"] not in ("in_progress", "blocked"):
                    continue
                if claim["session"] == session:
                    if self.holder or not runs(claim):      # called by hand, without a process: the old one says nothing
                        record_process(claim, self.holder)
                    claim["expires_at"] = (_utc() + timedelta(minutes=claim["minutes"])).isoformat()
                elif self.holder and self.holder.items() <= claim.items():
                    # The other one was in this process before (/clear, /resume).
                    record_process(claim, {})
                    claim["expires_at"] = _now()
        return session

    @staticmethod
    def _guarded(task: dict[str, Any], holder: str | None, status: str) -> None:
        if task["assignee"] != holder or task["status"] != status:
            raise LedgerError(GONE_OR_CHANGED)

    def _reply(self, data: dict[str, Any], task: dict[str, Any], event: str = "", actor: str = "",
               note: str = "") -> dict[str, Any]:
        task["updated_at"] = _now()
        if event:
            task.setdefault("events", []).append(
                {"at": task["updated_at"], "event": event, "session": actor, **({"note": note} if note else {})})
        return {"project_id": data["project_id"], "task": self._project(task, data["tasks"])}

    # ─── Sessions and plans ───────────────────────────────────────────

    def session(self, runtime: str, parent: str | None = None, *, session_id: str = "",
                name: str | None = None) -> dict[str, Any]:
        """A new identity, or, with ``session_id``, the one record of a session that has an identity already."""
        with self._locked() as data:
            session_id = session_id or f"{runtime}-{uuid.uuid4().hex}"
            record = data["sessions"].setdefault(session_id, {
                "session_id": session_id, "runtime": runtime, "parent_session_id": parent, "started_at": _now(),
                "project_id": data["project_id"]})
            if name:
                record["name"] = name
            return record

    def plan(self, session: str, file: Path, *, dry_run: bool = False) -> dict[str, Any]:
        return self.import_plan(session, json.loads(Path(file).read_text()), dry_run=dry_run)

    def import_plan(self, session: str, plan: dict[str, Any], *, after: Iterable[str] = (),
                    dry_run: bool = False) -> dict[str, Any]:
        """Add a plan's tasks, all or none. ``after``: tasks already here that each of them waits for."""
        digest = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
        ids = {}
        for spec in plan["tasks"]:
            token = hashlib.sha256(f"{plan['plan_id']}/{spec['key']}".encode()).hexdigest()[:16]
            ids[spec["key"]] = f"local-{token}"
        with self._locked() as data:
            actor = self._actor(data, session)
            known = data["plans"].get(plan["plan_id"])
            if known:
                if known["digest"] != digest:
                    raise LedgerError("plan ID already exists with different content; use a new plan ID")
                return {"ids": known["ids"], "already_imported": True}
            earlier = [self._task(data, task_id)["id"] for task_id in after]
            dropped = [task_id for task_id in earlier if data["tasks"][task_id]["status"] == "dropped"]
            if dropped:
                raise LedgerError(f"{', '.join(dropped)} was dropped and will never be accepted; nothing can wait for it")
            if dry_run:
                return {"ids": ids, "already_imported": False, "dry_run": True}
            for spec in plan["tasks"]:
                task = data["tasks"][ids[spec["key"]]] = {
                    "id": ids[spec["key"]], "key": spec["key"], "title": spec["title"],
                    "description": spec.get("description"), "priority": spec.get("priority", 2),
                    "seq": len(data["tasks"]), "status": "open", "assignee": None, "acceptance": spec["acceptance"],
                    "depends_on": [ids[d] for d in spec.get("depends_on", [])] + earlier,
                    "owns": list(spec.get("owns", [])), "metadata": {}, "plan_id": plan["plan_id"]}
                task["updated_at"] = _now()
                task["events"] = [{"at": task["updated_at"], "event": "added", "session": actor}]
            data["plans"][plan["plan_id"]] = {"digest": digest, "ids": ids}
            return {"ids": ids, "already_imported": False}

    # ─── Looking ──────────────────────────────────────────────────────

    def snapshot(self) -> dict[str, Any]:
        with self._locked() as data:
            tasks = data["tasks"]
            ordered = sorted(tasks.values(), key=self._order)
            return {"schema_version": "clade.task-snapshot/v1", "project_id": data["project_id"],
                    "observed_at": _now(), "source": "fast-run-local", "consistency": "locked-file",
                    "ready_task_ids": [t["id"] for t in ordered if self._ready(t, tasks)],
                    "counts": self._counts(data), "limits": data["limits"], "full": self._full(data),
                    "sessions": data["sessions"],
                    "tasks": [self._project(t, tasks) for t in ordered],
                    "liveness": "unknown; heartbeats are observations, not proof a process is alive"}

    def show(self, task_id: str) -> dict[str, Any]:
        with self._locked() as data:
            return self._project(self._task(data, task_id), data["tasks"])

    def history(self, task_id: str) -> list[dict[str, Any]]:
        with self._locked() as data:
            return self._task(data, task_id).get("events", [])

    # ─── Taking work ──────────────────────────────────────────────────

    def _take(self, data: dict[str, Any], task: dict[str, Any], actor: str, lease_min: float | None) -> dict[str, Any]:
        meta, before = task["metadata"], task["assignee"]
        if before and before != actor:
            claim = meta.get("clade_claim") or {}
            meta["clade_had_before"] = {"session": before, "since": claim.get("since"), "found_gone_at": _now()}
        task["status"], task["assignee"] = "in_progress", actor
        meta["clade_session"] = data["sessions"][actor]
        meta["clade_claim"] = self._claim(actor, lease_min, self.holder) if lease_min else None
        return self._reply(data, task, "claimed", actor, f"taken over from {before}" if before and before != actor else "")

    @staticmethod
    def _claim(actor: str, minutes: float, holder: dict[str, Any]) -> dict[str, Any]:
        return {"session": actor, "since": _now(), "minutes": minutes,
                "expires_at": (_utc() + timedelta(minutes=minutes)).isoformat(), **holder}

    def claim(self, task_id: str, session: str, *, lease_min: float | None = None) -> dict[str, Any]:
        """Take the named task: to work on it, or, when it is finished, to read it. In the shared queue (a claim with
        a lease) the rules of `next` hold here too; a fast-run orders its own tasks."""
        with self._locked() as data:
            actor = self._actor(data, session)
            task = self._task(data, task_id)
            if task["assignee"] == actor and task["status"] == "in_progress":
                task["metadata"]["clade_session"] = data["sessions"][actor]
                return self._reply(data, task)
            if lease_min and self._finished(task):
                return self._read(data, task, actor, lease_min)
            if not self._over(task):
                if not self._ready(task, data["tasks"]):
                    raise LedgerError("task is not ready or another session holds it; no claim granted")
                if lease_min and self._full(data):
                    raise LedgerError(self._full(data))
                if lease_min and self._in_the_way(data, task):
                    raise LedgerError(f"its files are held by {', '.join(self._in_the_way(data, task))}; no claim granted")
            return self._take(data, task, actor, lease_min)

    def next(self, session: str, *, lease_min: float, review: bool = False) -> dict[str, Any]:
        """Hand this session one task, claimed: its own unfinished one, one whose holder is gone, or the next
        ready one. With ``review``, a finished one to read. {"task": None, "why": …} when there is none.
        ``still_reading`` names the finished tasks this session took to read and has not answered."""
        with self._locked() as data:
            actor = self._actor(data, session)
            if review:
                return self._next_reading(data, actor, lease_min)
            reads = [t["id"] for t in data["tasks"].values()
                     if self._finished(t) and (self._reader(t) or {}).get("session") == actor]
            return {**self._next_work(data, actor, lease_min), **({"still_reading": reads} if reads else {})}

    def _next_work(self, data: dict[str, Any], actor: str, lease_min: float) -> dict[str, Any]:
        tasks = sorted(data["tasks"].values(), key=self._order)
        for task in tasks:
            if task["status"] == "in_progress" and task["assignee"] == actor:
                return {**self._reply(data, task), "yours_already": True}
        for task in tasks:
            if self._over(task):        # it has its files already, and adds no stock, so a limit does not stop it
                return self._take(data, task, actor, lease_min)
        if full := self._full(data):
            return {"task": None, "why": full}
        ready = [t for t in tasks if self._ready(t, data["tasks"])]
        for task in ready:
            if not self._in_the_way(data, task):
                return self._take(data, task, actor, lease_min)
        if ready:
            return {"task": None, "why": f"{len(ready)} ready, but tasks in work or in review hold their files"}
        counts = self._counts(data)
        return {"task": None, "why": "nothing is ready: " + ", ".join(f"{counts[stage]} {text}"
                                                                     for stage, text in STAGES.items())}

    def _next_reading(self, data: dict[str, Any], actor: str, lease_min: float) -> dict[str, Any]:
        finished = sorted(filter(self._finished, data["tasks"].values()),
                          key=lambda t: t["metadata"]["clade_submission"]["submitted_at"])
        mine = [t for t in finished if (self._reader(t) or {}).get("session") == actor]
        free = [t for t in finished
                if not self._reader(t) and t["metadata"]["clade_submission"]["session_id"] != actor]
        if mine or free:
            return self._read(data, (mine or free)[0], actor, lease_min)
        return {"task": None, "why": f"{len(finished)} finished, each is being read or is your own" if finished
                else "nothing is finished and waiting for a reader"}

    def _read(self, data: dict[str, Any], task: dict[str, Any], actor: str, lease_min: float) -> dict[str, Any]:
        """Take a finished task to read it."""
        reader = self._reader(task)
        if task["metadata"]["clade_submission"]["session_id"] == actor:
            raise LedgerError("a session does not read its own work")
        if reader and reader["session"] == actor:
            return {**self._reply(data, task), "yours_already": True}
        if reader:
            raise LedgerError(f"{reader['session']} has been reading this since {reader['since']}")
        task["metadata"]["clade_reviewer"] = self._claim(actor, lease_min, self.holder)
        return self._reply(data, task, "reading", actor)

    # ─── Limits ───────────────────────────────────────────────────────

    @staticmethod
    def _counts(data: dict[str, Any]) -> dict[str, int]:
        tasks = data["tasks"].values()
        return {"doing": sum(t["status"] == "in_progress" for t in tasks),
                "to_review": sum(t["status"] == "blocked" for t in tasks),
                "to_land": sum(t["status"] == "closed" and not t["metadata"].get("clade_landed")
                               and (t["metadata"].get("clade_submission") or {}).get("head_sha") not in (None, NO_COMMIT)
                               for t in tasks)}

    def _full(self, data: dict[str, Any]) -> str:
        """Which stage holds as much as it may, in words; "" when none does."""
        counts = self._counts(data)
        for stage in reversed(STAGES):      # the last full stage is the one that holds up the others
            limit = data["limits"].get(stage)
            if limit is not None and counts[stage] >= limit:
                return f"no new work: {counts[stage]} tasks are {STAGES[stage]}, the limit is {limit}"
        return ""

    def limits(self, changes: dict[str, int | None]) -> dict[str, Any]:
        """Set (a number) or take away (None) the limit of a stage."""
        with self._locked() as data:
            for stage, limit in changes.items():
                if stage not in STAGES:
                    raise LedgerError(f"no stage {stage}; there are {', '.join(STAGES)}")
                if limit is None:
                    data["limits"].pop(stage, None)
                else:
                    data["limits"][stage] = limit
            return {"limits": data["limits"], "counts": self._counts(data), "full": self._full(data)}

    # ─── Working, giving back, handing in ─────────────────────────────

    def heartbeat(self, task_id: str, session: str) -> dict[str, Any]:
        with self._locked() as data:
            actor = self._actor(data, session)
            task = self._task(data, task_id)
            submission, reader = task["metadata"].get("clade_submission"), self._reader(task)
            holders = [task["assignee"]] if task["status"] == "in_progress" else [
                claim[key] for claim, key in ((submission, "session_id"), (reader, "session"))
                if claim and self._finished(task)]
            if actor not in holders:
                raise LedgerError("this session does not hold the task, or no longer; stop working on it")
            task["heartbeat_at"] = _now()
            return self._reply(data, task)

    def release(self, task_id: str, session: str, reason: str, *, holder: str | None = None) -> dict[str, Any]:
        """Put a task back into the queue: one's own, or, by naming its holder, somebody else's. A finished one that
        its reader gives back waits for another reader."""
        with self._locked() as data:
            actor = self._actor(data, session)
            task = self._task(data, task_id)
            if not reason.strip():
                raise LedgerError("say why, for whoever takes it next")
            if self._finished(task):
                if (task["metadata"].get("clade_reviewer") or {}).get("session") != (holder or actor):
                    raise LedgerError(GONE_OR_CHANGED)
                task["metadata"]["clade_reviewer"] = None
                return self._reply(data, task, "reading given back", actor, reason)
            self._guarded(task, holder or actor, "in_progress")
            task["metadata"].update({"clade_claim": None, "clade_session": None, "clade_had_before": {
                "session": holder or actor, "released_by": actor, "reason": reason, "at": _now()}})
            task["status"], task["assignee"] = "open", None
            return self._reply(data, task, "released", actor, reason)

    def drop(self, task_id: str, session: str, reason: str) -> dict[str, Any]:
        """Take a task out of the queue that nobody works on and no other task waits for."""
        with self._locked() as data:
            actor = self._actor(data, session)
            task = self._task(data, task_id)
            if not reason.strip():
                raise LedgerError("say why it is not needed")
            self._guarded(task, None, "open")
            waiting = [t["id"] for t in data["tasks"].values() if t["status"] == "open" and task_id in t["depends_on"]]
            if waiting:
                raise LedgerError(f"{', '.join(waiting)} would wait for it without end; drop that first")
            task["status"] = "dropped"
            return self._reply(data, task, "dropped", actor, reason)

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
            claim = task["metadata"].get("clade_claim")
            task["metadata"].update({"clade_session": {"session_id": to_session}, "clade_submission": None,
                                     "clade_claim": self._claim(to_session, claim["minutes"], {}) if claim else None,
                                     "clade_handoff": {"from": actor, "to": to_session,
                                                       "context": context, "at": _now()}})
            return self._reply(data, task, "handed over", actor, f"to {to_session}")

    def submit(self, task_id: str, session: str, head: str, verification: str, result: str,
               repo: Path) -> dict[str, Any]:
        if head != NO_COMMIT:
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
            task["metadata"].update({"clade_submission": {
                "head_sha": head, "verification": verification, "result": result,
                "submitted_at": _now(), "review_token": token, "session_id": actor, "delivery_id": None}})
            task["status"], task["assignee"] = "blocked", token
            return self._reply(data, task, "submitted", actor)

    # ─── Reading and landing ──────────────────────────────────────────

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
            reader = self._reader(task)
            if reader and reader["session"] != actor:
                raise LedgerError(f"{reader['session']} has been reading this since {reader['since']}")
            if head == NO_COMMIT and not reader:
                raise LedgerError("without a commit nothing says what was read; take it first (claim, or next --review)")
            self._guarded(task, submission["review_token"], "blocked")
            record = {"head_sha": head, "review": review, "reviewer": actor, "reviewed_at": _now()}
            task["metadata"]["clade_reviewer"] = None
            if accept:
                task["status"] = "closed"
                task["metadata"]["clade_acceptance"] = record
                return self._reply(data, task, "accepted", actor)
            task["status"], task["assignee"] = "in_progress", holder
            task["metadata"].update({"clade_submission": None, "clade_review": record})
            claim = task["metadata"].get("clade_claim")
            if claim:       # its lease ran out while the task was read; the holder gets a whole one to answer
                claim["expires_at"] = (_utc() + timedelta(minutes=claim["minutes"])).isoformat()
            return self._reply(data, task, "changes requested", actor)

    def accept(self, task_id: str, session: str, holder: str, head: str, review: str) -> dict[str, Any]:
        return self._review(task_id, session, holder, head, review, True)

    def request_changes(self, task_id: str, session: str, holder: str, head: str,
                        review: str) -> dict[str, Any]:
        return self._review(task_id, session, holder, head, review, False)

    def landed(self, task_id: str, session: str, commit: str) -> dict[str, Any]:
        """Say that an accepted task has landed as ``commit``: for a squash, which leaves no trace of the head."""
        with self._locked() as data:
            actor = self._actor(data, session)
            task = self._task(data, task_id)
            if task["status"] != "closed":
                raise LedgerError("only an accepted task can land")
            task["metadata"]["clade_landed"] = {"commit": commit, "at": _now()}
            return self._reply(data, task, "landed", actor, commit)

    def note_landed(self, has_landed: Callable[[str], bool]) -> None:
        """Mark each accepted task whose own head is where finished work goes."""
        def waiting(data: dict[str, Any]) -> dict[str, str]:
            heads = {t["id"]: (t["metadata"].get("clade_submission") or {}).get("head_sha")
                     for t in data["tasks"].values() if t["status"] == "closed" and not t["metadata"].get("clade_landed")}
            return {task_id: head for task_id, head in heads.items() if head and head != NO_COMMIT}

        with self._locked() as data:
            heads = waiting(data)
        there = {task_id for task_id, head in heads.items() if has_landed(head)}     # git runs outside the lock
        if there:
            with self._locked() as data:
                for task_id in there & waiting(data).keys():
                    task = data["tasks"][task_id]
                    task["metadata"]["clade_landed"] = {"commit": heads[task_id], "at": _now()}
                    self._reply(data, task, "landed", "", heads[task_id])
