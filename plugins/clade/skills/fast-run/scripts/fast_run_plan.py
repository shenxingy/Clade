#!/usr/bin/env python3
"""fast_run_plan.py — the 快跑 (fast-run) plan: a /tasks graph plus what a dispatcher needs.

A fast-run plan is a /tasks plan (``plan_id`` + ``tasks``, each with key, title,
description, acceptance, depends_on, owns and priority) whose tasks carry five
more fields:

  verify           the command the DISPATCHER runs in the task's worktree after the
                   worker exits. Exit 0 is the task's own acceptance. Required: a
                   worker's own "done" is never read as done.
  runtime          claude | codex | kimi | any (default any)
  kind             implement | fix | review | docs | verify | collect | inventory |
                   classify (default implement); sets the effort, EFFORT_BY_KIND
  effort           an explicit override: low | medium | high | xhigh | max
  timeout_minutes  the wall-clock cap of ONE worker attempt (default 60, at most 480)

plus an optional top-level ``goal`` (one line) and ``settings`` (SETTINGS_DEFAULTS).

The extras are stripped before the graph reaches tasks.py. Its own compiler
(``compile_plan``) checks cycles, unknown dependencies and overlapping ownership,
so this module holds no second copy of those rules: ``validate`` runs it.

Effort is a table, not a judgement made mid-run (owner, 2026-11-23: never lower
effort or width to go faster). Implementation, fixes, review and docs keep the
runtime's own configured default; only collecting, inventorying and classifying
run at low, and checking one claim at medium.

Stdlib only.
"""

from __future__ import annotations

import copy
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

SCHEMA = "clade.fast-run.plan/v1"
RUNTIMES = ("claude", "codex", "kimi")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
# None = the runtime's own configured default. Never lowered for speed.
EFFORT_BY_KIND: dict[str, str | None] = {
    "implement": None, "fix": None, "review": None, "docs": None,
    "verify": "medium",
    "collect": "low", "inventory": "low", "classify": "low",
}
LEDGER_FIELDS = ("key", "title", "description", "acceptance", "depends_on", "owns", "priority")
EXTRA_FIELDS = ("verify", "runtime", "kind", "effort", "timeout_minutes")
TOP_FIELDS = ("plan_id", "goal", "tasks", "settings")
# The run id names a directory, a branch prefix and a systemd unit, so it is
# narrower than tasks.py's ID rule: no dots (`..` and `.lock` are not refs).
RUN_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}\Z")
# A task title becomes the PR title, and a squash merge makes it the commit
# subject on main, so it must already be a Conventional Commit subject.
CONVENTIONAL = re.compile(r"(feat|fix|refactor|test|chore|docs|perf|ci|build|style)(\([^)\s]+\))?!?: \S")

SETTINGS_DEFAULTS: dict[str, Any] = {
    # Workers at once per runtime. The sum is the run's width ceiling; the live
    # width is min(ready tasks with disjoint files, free slots, memory admission).
    "slots": {"claude": 4, "codex": 4, "kimi": 2},
    "gate_slots": 2,               # full repository gates at once
    "stall_seconds": 300,          # no log, tree or CPU progress for this long = stalled
    "max_attempts": 4,             # worker attempts per task, rate-limit retries excluded
    "poll_seconds": 5.0,
    "backoff_seconds": 10.0,       # first wait after an abnormal exit; doubles, capped below
    "backoff_cap_seconds": 300.0,
    "memory_floor_gib": 8.0,       # admit a job only while MemAvailable stays above this
    "worker_memory_max_gib": 24,   # per-job MemoryMax fuse under systemd; 0 = none
    "max_load_per_cpu": 3.0,       # verify and gate jobs wait while load1/cpus is above this
    "rate_limit_cooldown_seconds": 300,  # a rate-limited runtime rests this long, doubling per strike (cap 1 h)
    "gate": "ci-local",            # or {"command": "<shell command>"}: exit 0 is green
    "allow_partial": False,        # land a PARTIAL gate (land-pr --allow-partial); off: PARTIAL blocks
    "check_base": True,            # a red gate also gates the base once; red there too: hold, report once
    "verify_timeout_minutes": 30,
    "gate_timeout_minutes": 180,
    "land_timeout_minutes": 30,
    "land_refused_minutes": 60,    # a refused merge (land-pr 18) or a 5xx (19/20) is retried this long; 0 = block at once
    "worktree_root": None,         # default: <repo parent>/<repo name>-fast-run
    "models": {"claude": None, "codex": None, "kimi": None},
    # Executables and argv templates. Real runs leave these empty; the self-test
    # and custom agent CLIs fill them. A runtime entry is an argv list whose
    # items may hold {prompt_file}, {worktree}, {last_message} and {effort}.
    "commands": {},
}
NUMERIC_RANGES: dict[str, tuple[float, float]] = {
    "gate_slots": (1, 16), "stall_seconds": (0.1, 7200), "max_attempts": (1, 20),
    "poll_seconds": (0.05, 120), "backoff_seconds": (0.01, 3600),
    "backoff_cap_seconds": (0.01, 86400), "memory_floor_gib": (0, 4096),
    "worker_memory_max_gib": (0, 4096), "max_load_per_cpu": (0.1, 1000),
    "verify_timeout_minutes": (0.01, 1440), "gate_timeout_minutes": (0.01, 1440),
    "land_timeout_minutes": (0.01, 1440), "rate_limit_cooldown_seconds": (0.01, 86400),
    "land_refused_minutes": (0, 1440),
}
COMMAND_KEYS = ("claude", "codex", "kimi", "tasks_helper", "gh", "land", "ci_local", "git")


class PlanError(ValueError):
    """The plan cannot be dispatched; the message lists every problem found."""


@dataclass
class TaskSpec:
    key: str
    title: str
    description: str
    acceptance: str
    depends_on: list[str]
    owns: list[str]
    priority: int
    verify: str
    runtime: str = "any"
    kind: str = "implement"
    effort: str | None = None
    timeout_minutes: float = 60

    @property
    def resolved_effort(self) -> str | None:
        """The effort a worker runs at: the explicit value, else the kind's table entry."""
        return self.effort if self.effort else EFFORT_BY_KIND.get(self.kind)


@dataclass
class Plan:
    plan_id: str
    goal: str
    tasks: list[TaskSpec]
    settings: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)

    def task(self, key: str) -> TaskSpec:
        for spec in self.tasks:
            if spec.key == key:
                return spec
        raise KeyError(key)

    def upstream(self, key: str) -> set[str]:
        """Every task `key` waits for, directly or through others. Two tasks may own the same
        path when one is upstream of the other: they never run at once (tasks.py's rule)."""
        found: set[str] = set()
        stack = list(self.task(key).depends_on)
        while stack:
            dep = stack.pop()
            if dep not in found:
                found.add(dep)
                stack.extend(self.task(dep).depends_on)
        return found

    def ledger_plan(self) -> dict[str, Any]:
        """The graph tasks.py imports: its seven fields only, in plan order."""
        return {"plan_id": self.plan_id,
                "tasks": [{name: (getattr(t, name)) for name in LEDGER_FIELDS} for t in self.tasks]}

    def levels(self) -> list[list[str]]:
        """Keys by dependency depth: everything in one level can run at once."""
        depth: dict[str, int] = {}

        def visit(key: str) -> int:
            if key not in depth:
                deps = self.task(key).depends_on
                depth[key] = 1 + max((visit(d) for d in deps), default=-1)
            return depth[key]

        for spec in self.tasks:
            visit(spec.key)
        out: list[list[str]] = [[] for _ in range(max(depth.values(), default=-1) + 1)]
        for spec in self.tasks:
            out[depth[spec.key]].append(spec.key)
        return out


# ─── Paths ────────────────────────────────────────────────────────────

def _norm(path: str) -> PurePosixPath:
    return PurePosixPath(path)


def owns_entry_problem(path: Any) -> str | None:
    """Why `path` cannot be an owns entry, or None: tasks.py's rule (a literal relative path,
    without parent traversal or globs), and never the repository root. `unblock --own` takes
    a path no compiler sees, so this is the whole check there."""
    if not isinstance(path, str) or not path or _norm(path) == PurePosixPath("."):
        return f"owns entry {path!r} must name a real path, not the repository root"
    if _norm(path).is_absolute() or ".." in _norm(path).parts or any(c in path for c in "*?[]\\"):
        return f"owns entry {path!r} must be a literal relative path, without parent traversal or globs"
    return None


def in_scope(path: str, owns: list[str]) -> bool:
    """True when `path` is one of `owns` or lies under one of them (tasks.py's own rule)."""
    p = _norm(path)
    return any(p == _norm(o) or _norm(o) in p.parents for o in owns)


def overlapping(a: list[str], b: list[str]) -> list[tuple[str, str]]:
    """Every (x, y) pair where x in a and y in b name the same file or one contains the other."""
    pairs = []
    for x in a:
        for y in b:
            px, py = _norm(x), _norm(y)
            if px == py or px in py.parents or py in px.parents:
                pairs.append((x, y))
    return pairs


# ─── Settings ─────────────────────────────────────────────────────────

def merge_settings(*layers: dict[str, Any] | None) -> dict[str, Any]:
    """Defaults, then each layer in order; nested dicts merge one level deep."""
    merged = copy.deepcopy(SETTINGS_DEFAULTS)
    for layer in layers:
        for key, value in (layer or {}).items():
            if isinstance(value, dict) and isinstance(merged.get(key), dict):
                merged[key] = {**merged[key], **value}
            else:
                merged[key] = value
    return merged


def settings_problems(settings: dict[str, Any]) -> list[str]:
    problems = []
    unknown = sorted(set(settings) - set(SETTINGS_DEFAULTS))
    if unknown:
        problems.append(f"settings: unknown keys {unknown}")
    slots = settings.get("slots")
    if not isinstance(slots, dict) or set(slots) - set(RUNTIMES):
        problems.append(f"settings.slots must map {list(RUNTIMES)} to counts")
    else:
        for name, count in slots.items():
            if type(count) is not int or not 0 <= count <= 64:
                problems.append(f"settings.slots.{name} must be an integer 0-64")
        if not any(slots.values()):
            problems.append("settings.slots allows no worker at all")
    for name, (low, high) in NUMERIC_RANGES.items():
        value = settings.get(name)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
            problems.append(f"settings.{name} must be a number {low:g}-{high:g}")
    if not isinstance(settings.get("allow_partial"), bool):
        problems.append("settings.allow_partial must be true or false")
    if not isinstance(settings.get("check_base"), bool):
        problems.append("settings.check_base must be true or false")
    gate = settings.get("gate")
    if gate != "ci-local" and not (isinstance(gate, dict) and set(gate) == {"command"}
                                   and isinstance(gate["command"], str) and gate["command"].strip()):
        problems.append('settings.gate must be "ci-local" or {"command": "<shell command>"}')
    root = settings.get("worktree_root")
    if root is not None and (not isinstance(root, str) or not Path(root).expanduser().is_absolute()):
        problems.append("settings.worktree_root must be an absolute path")
    models = settings.get("models")
    if not isinstance(models, dict) or set(models) - set(RUNTIMES) or not all(
            m is None or (isinstance(m, str) and m.strip()) for m in models.values()):
        problems.append("settings.models maps a runtime to a model name or null")
    commands = settings.get("commands")
    if not isinstance(commands, dict) or set(commands) - set(COMMAND_KEYS):
        problems.append(f"settings.commands keys are {list(COMMAND_KEYS)}")
    else:
        for name, value in commands.items():
            if not (isinstance(value, list) and value and all(isinstance(x, str) and x for x in value)):
                problems.append(f"settings.commands.{name} must be a non-empty argv list")
    return problems


# ─── Validation ───────────────────────────────────────────────────────

def _task_problems(index: int, raw: Any) -> list[str]:
    where = f"tasks[{index}]"
    if not isinstance(raw, dict):
        return [f"{where} is not an object"]
    problems = []
    key = raw.get("key")
    if isinstance(key, str):
        where = f"task {key!r}"
    unknown = sorted(set(raw) - set(LEDGER_FIELDS) - set(EXTRA_FIELDS))
    if unknown:
        problems.append(f"{where}: unknown fields {unknown}")
    if not isinstance(key, str) or not KEY.fullmatch(key):
        problems.append(f"{where}: key must match {KEY.pattern} (it names a branch and a directory)")
    title = raw.get("title")
    if not isinstance(title, str) or not CONVENTIONAL.match(title):
        problems.append(f"{where}: title must be a Conventional Commit subject, e.g. 'fix(scope): ...' "
                        "(it becomes the PR title and the squash-merge subject)")
    elif len(title) > 120:
        problems.append(f"{where}: title is longer than 120 characters")
    for name in ("description", "acceptance", "verify"):
        value = raw.get(name)
        if not isinstance(value, str) or not value.strip():
            problems.append(f"{where}: {name} must be a non-empty string")
    verify = raw.get("verify")
    if isinstance(verify, str) and len(verify) > 4000:
        problems.append(f"{where}: verify is longer than 4000 characters; put it in a script the task owns")
    owns = raw.get("owns")
    if not isinstance(owns, list) or not owns:
        problems.append(f"{where}: owns must list at least one file or directory; a task that owns "
                        "nothing cannot change anything")
    else:
        for path in owns:
            problem = owns_entry_problem(path)
            if problem:
                problems.append(f"{where}: {problem}")
    runtime = raw.get("runtime", "any")
    if runtime != "any" and runtime not in RUNTIMES:
        problems.append(f"{where}: runtime must be any or one of {list(RUNTIMES)}")
    kind = raw.get("kind", "implement")
    if kind not in EFFORT_BY_KIND:
        problems.append(f"{where}: kind must be one of {sorted(EFFORT_BY_KIND)}")
    effort = raw.get("effort")
    if effort is not None and effort not in EFFORTS:
        problems.append(f"{where}: effort must be one of {list(EFFORTS)}")
    timeout = raw.get("timeout_minutes", 60)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 0.01 <= timeout <= 480:
        problems.append(f"{where}: timeout_minutes must be a number up to 480")
    return problems


def validate(raw: Any, *, compile_plan=None, settings_layers: tuple = ()) -> Plan:
    """Check a plan and return it typed. Raises PlanError naming EVERY problem found.

    `compile_plan` is tasks.py's own compiler. With it, cycles, unknown dependencies and
    overlapping ownership are judged by the exact rules the import will apply.
    """
    if not isinstance(raw, dict):
        raise PlanError("a plan is a JSON object")
    problems = []
    unknown = sorted(set(raw) - set(TOP_FIELDS))
    if unknown:
        problems.append(f"plan: unknown top-level fields {unknown}")
    plan_id = raw.get("plan_id")
    if not isinstance(plan_id, str) or not RUN_ID.fullmatch(plan_id):
        problems.append(f"plan_id must match {RUN_ID.pattern} (it names the run, its branches and its unit)")
    goal = raw.get("goal", "")
    if not isinstance(goal, str):
        problems.append("goal must be a string")
    tasks = raw.get("tasks")
    if not isinstance(tasks, list) or not 1 <= len(tasks) <= 500:
        problems.append("tasks must be a list of 1-500 tasks")
        tasks = []
    for index, task in enumerate(tasks):
        problems.extend(_task_problems(index, task))
    settings = merge_settings(*settings_layers, raw.get("settings") if isinstance(raw.get("settings"), dict) else None)
    if raw.get("settings") is not None and not isinstance(raw.get("settings"), dict):
        problems.append("settings must be an object")
    problems.extend(settings_problems(settings))
    if problems:
        raise PlanError("\n".join(problems))
    specs = [TaskSpec(key=t["key"], title=t["title"], description=t["description"],
                      acceptance=t["acceptance"], depends_on=list(t.get("depends_on", [])),
                      owns=list(t["owns"]), priority=t.get("priority", 2), verify=t["verify"],
                      runtime=t.get("runtime", "any"), kind=t.get("kind", "implement"),
                      effort=t.get("effort"), timeout_minutes=t.get("timeout_minutes", 60))
             for t in tasks]
    plan = Plan(plan_id=str(plan_id), goal=goal, tasks=specs, settings=settings, raw=copy.deepcopy(raw))
    if compile_plan is not None:
        try:
            compile_plan(plan.ledger_plan(), "fastrun")
        except Exception as exc:  # tasks.TaskError, raised by the import's own rules
            raise PlanError(f"tasks.py refuses this graph: {exc}") from exc
    return plan


def load(path: Path, *, compile_plan=None, settings_layers: tuple = ()) -> Plan:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PlanError(f"cannot read plan {path}: {exc}") from exc
    return validate(raw, compile_plan=compile_plan, settings_layers=settings_layers)


def from_manifest(raw: dict[str, Any], settings: dict[str, Any]) -> Plan:
    """Rebuild a plan a run already validated (its manifest keeps the raw plan and final settings)."""
    plan = validate({k: v for k, v in raw.items() if k != "settings"})
    plan.settings = settings
    return plan


if __name__ == "__main__" and "--self-test" in sys.argv[1:]:
    import fast_run_selftest  # noqa: E402  (lazy: the self-test imports this module itself)
    sys.exit(fast_run_selftest.main(sys.argv[1:]))
