#!/usr/bin/env python3
"""fast_run_selftest_base.py — the base check's scenarios in the fast-run self-test.

fast_run_selftest.py imports this before it runs, and each scenario registers
with the same @scenario, so they run beside the others and a mutation of
fast_run_base.py is judged by the whole suite. A red gate's base commit is gated
by the fake ci under the key `base` (fast_run_fakes.py), so a scenario scripts
the base like any task: {"ci": {"base": ["fail", "pass"]}}.

Stdlib only.
"""

from __future__ import annotations

import json
import shlex
import signal
import sys
import time
from pathlib import Path
from typing import Any

import fast_run_selftest  # noqa: E402  (its CLI is loaded in main(), after this module is imported)
from fast_run_selftest import (FAKES, GIB, HOST, World, check, events, hang_guard,  # noqa: E402
                               phases, scenario)
import fast_run_base as basecheck  # noqa: E402
import fast_run_engine as engines  # noqa: E402
import fast_run_git as gitops  # noqa: E402
import fast_run_procs as procs  # noqa: E402

IGNORED_BLOCKERS = {".gitignore": ".claude/blockers.md\n"}   # the dispatcher appends only to an ignored file
MERGE_BRIEF = "git fetch origin main && git merge origin/main"
# What the base check adds to a brief; every brief already names the commit it was cut from.
BASE_WORDS = ("the commit your branch is built on", "These steps fail on", "could not be checked", "no longer fails")


def hold(then: str = "") -> str:
    """A fake `hold` (fast_run_fakes.py) that waits for its release: its cap only catches a hang,
    stretched on a loaded host as hang_guard stretches the run's own limit."""
    return f"hold:{hang_guard(90):.0f}" + (f";{then}" if then else "")


def remote_tip(w: World) -> str:
    return w.git_remote("rev-parse", "main").stdout.strip()


def unblock(run_dir: Path, key: str, note: str, engine: engines.Engine | None = None) -> None:
    """Unblock as the owner does, through the CLI's checks. Inside a tick the state on disk is
    the previous tick's, so the engine saves first: the CLI judges the phase the task is in."""
    if engine is not None:
        engine.save()
    fast_run_selftest.CLI.queue_unblock(run_dir, key, note=note)


def base_calls(w: World) -> list[dict[str, Any]]:
    return [c for c in w.jsonl("ci-calls") if c["key"] == "base"]


def happened(run_dir: Path, kind: str, task: str | None = None) -> list[dict[str, Any]]:
    return [x for x in events(run_dir) if x.get("event") == kind and (task is None or x.get("task") == task)]


def status_rows(run_dir: Path) -> dict[str, dict[str, Any]]:
    return {row["key"]: row for row in json.loads((run_dir / "status.json").read_text())["tasks"]}


def repo_entries(w: World) -> list[str]:
    path = w.repo / ".claude" / "blockers.md"
    return path.read_text().split("## Blocker ")[1:] if path.is_file() else []


@scenario
def red_base_holds_tasks_and_is_reported_once(root: Path) -> None:
    # Both gates fail only on what their base fails: no worker is sent back to rediscover it.
    w = World(root, "redbase")
    w.commit_push(IGNORED_BLOCKERS, "chore: ignore the blockers file")
    base = w.git("rev-parse", "HEAD")
    w.script({"ci": {"a": ["fail"], "b": ["fail"], "base": ["fail"]}})
    run_dir = w.start(w.plan([{"key": "a", "runtime": "claude"}, {"key": "b", "runtime": "codex"}]))
    e = w.run(run_dir)
    check(phases(e) == {"a": "blocked", "b": "blocked"},
          f"phases {phases(e)}; reasons {[t['reason'] for t in e.state['tasks'].values()]}")
    gated = [c["head"] for c in base_calls(w)]
    check(gated == [base], f"the base was gated on {gated}, not once on {base[:12]}")
    check([len(w.prompts(k)) for k in "ab"] == [1, 1], "a held task's worker was sent back to rediscover the base")
    rows = status_rows(run_dir)
    check(rows["a"]["held_on"] == base and rows["b"]["held_on"] == base, f"held on {rows['a']['held_on']}")
    reason = e.state["tasks"]["a"]["reason"] or ""
    check(f"ci.yml › Tests › pytest fail on origin/main at {base[:12]} too" in reason, f"a is held with {reason!r}")
    check(len(happened(run_dir, "red-base")) == 1, f"{len(happened(run_dir, 'red-base'))} red-base reports for one base")
    blockers = (run_dir / "blockers.md").read_text()
    check(blockers.count(f"Red base origin/main at {base[:12]}") == 1 and "--task a" in blockers
          and "--task b" in blockers and "- a (blocked)" not in blockers,
          f"blockers.md does not list both held tasks under one red base:\n{blockers}")
    entries = repo_entries(w)
    check(len(entries) == 1 and "red base" in entries[0] and base[:12] in entries[0],
          f"the repository's blockers.md holds {len(entries)} entries: {entries}")


@scenario
def a_merge_in_the_run_releases_held_tasks(root: Path) -> None:
    # a and b are held on a red base; c (green) merges and fixes it: the new tip is gated once
    # and both go back to merge it. d fails on the old base after that merge, so it is checked
    # against the new tip at once instead of waiting for another merge. Each worker that must
    # still run at some point holds until then (fast_run_fakes.py `hold`), and so does the
    # new tip's gate, for three ticks with both a and b waiting on it: one gate, not two.
    w = World(root, "release")
    fix = f"fix-if:{MERGE_BRIEF}"
    w.script({"agent": {"a": ["ok", hold(fix)], "b": ["ok", hold(fix)], "c": [hold()], "d": [hold(), fix]},
              "ci": {"a": ["fail", "pass"], "b": ["fail", "pass"], "d": ["fail", "pass"],
                     "base": ["fail", hold("pass")]}})
    start = w.git("rev-parse", "HEAD")
    both_waiting: list[bool] = []   # one per tick: does blockers.md still list a red base?
    tips: list[str] = []

    def tick(engine: engines.Engine) -> None:
        tasks = engine.state["tasks"]
        if all(tasks[k]["phase"] == "blocked" and tasks[k].get("held_on") for k in "ab"):
            w.release("c")
        if all(tasks[k]["phase"] == "base_wait" and (tasks[k].get("base_check") or {}).get("recheck") for k in "ab"):
            both_waiting.append("Red base" in (run_dir / "blockers.md").read_text())
            if len(both_waiting) >= 3:
                w.release("base")
        if tasks["c"]["phase"] == "merged":
            if not tips:
                tips.append(remote_tip(w))   # the tip c's merge made, which the re-check must gate
            w.release("d")
        if tasks["d"]["phase"] == "merged":
            w.release("a")
            w.release("b")

    run_dir = w.start(w.plan([{"key": "a", "runtime": "claude"}, {"key": "b", "runtime": "codex"},
                              {"key": "c", "runtime": "kimi"}, {"key": "d", "runtime": "claude"}]))
    e = w.run(run_dir, on_tick=tick)
    check(phases(e) == {k: "merged" for k in "abcd"},
          f"phases {phases(e)}; reasons {[t['reason'] for t in e.state['tasks'].values()]}")
    gated = [c["head"] for c in base_calls(w)]
    check(len(both_waiting) >= 3, "a and b never waited on the merged tip together")
    check(not any(both_waiting), "blockers.md still listed a and b as held while they waited on the merged tip")
    check(gated == [start, *tips[:1]],
          f"the base was gated on {gated}: once on {start[:12]}, then once on the merged tip {tips[:1]}")
    check(len(happened(run_dir, "red-base")) == 1, "the red base was reported more than once")
    for key in "abd":
        brief = w.prompts(key)[1]
        check("no longer fails" in brief and MERGE_BRIEF in brief, f"{key}'s brief does not say to merge the base")
    check(not happened(run_dir, "blocked", "d"), "d was held on a base a merge in this run had already fixed")
    check([len(happened(run_dir, "blocked", k)) for k in "ab"] == [1, 1], "a and b were not each held once")


@scenario
def green_base_sends_back_and_is_gated_once(root: Path) -> None:
    w = World(root, "greenbase")
    w.script({"ci": {"a": ["fail", "fail", "pass"]}})   # the base passes
    run_dir = w.start(w.plan([{"key": "a", "runtime": "claude"}]))
    e = w.run(run_dir)
    check(phases(e) == {"a": "merged"}, f"phases {phases(e)}")
    check(len(base_calls(w)) == 1, f"the base was gated {len(base_calls(w))} times for two failures on it")
    for brief in w.prompts("a")[1:]:
        check("The repository gate is FAIL" in brief and not any(words in brief for words in BASE_WORDS),
              "a green base changed what the worker was told")


@scenario
def a_step_the_base_passes_goes_back(root: Path) -> None:
    # A head that fails a step its base passes goes back, and the brief says which failing steps
    # the base shares (not this change) and which it passes (this change). b shares none.
    w = World(root, "diffbase")
    w.script({"ci": {"a": ["fail:Tests/pytest+Docs/links+Lint/ruff", "pass"], "b": ["fail:Lint/ruff", "pass"],
                     "base": ["fail:Tests/pytest+Docs/links"]}})
    run_dir = w.start(w.plan([{"key": "a", "runtime": "claude"}, {"key": "b", "runtime": "codex"}]))
    e = w.run(run_dir)
    check(phases(e) == {"a": "merged", "b": "merged"}, f"phases {phases(e)}")
    check(len(base_calls(w)) == 1 and not happened(run_dir, "red-base"),
          f"{len(base_calls(w))} base gates, {len(happened(run_dir, 'red-base'))} red-base reports")
    shared, mine = "fails there too, so not caused by this change: ", "passes there, so this change breaks it: "
    a, b = w.prompts("a")[1], w.prompts("b")[1]
    check(f"{shared}ci.yml › Docs › links" in a and f"{shared}ci.yml › Tests › pytest" in a
          and f"{mine}ci.yml › Lint › ruff" in a, f"a's brief does not split its steps by the base:\n{a[-900:]}")
    check(f"{mine}ci.yml › Lint › ruff" in b and shared not in b, f"b's brief:\n{b[-600:]}")


@scenario
def a_head_failing_part_of_its_base_red_is_held(root: Path) -> None:
    # The base fails two steps and the head one of them: every step the head fails fails on the
    # base too, so no worker could fix it. Held like an exact match, not sent back, and the red
    # base is reported with both of its steps, not only the one the held task fails.
    w = World(root, "subsetbase")
    w.commit_push(IGNORED_BLOCKERS, "chore: ignore the blockers file")
    base = w.git("rev-parse", "HEAD")
    w.script({"ci": {"a": ["fail:Tests/pytest"], "base": ["fail:Tests/pytest+Docs/links"]}})
    run_dir = w.start(w.plan([{"key": "a", "runtime": "claude"}]))
    e = w.run(run_dir)
    reason = e.state["tasks"]["a"]["reason"] or ""
    check(phases(e) == {"a": "blocked"}, f"phases {phases(e)}; reason {reason!r}")
    check(len(w.prompts("a")) == 1, "a task failing only steps its base fails was sent back to a worker")
    check(status_rows(run_dir)["a"]["held_on"] == base, f"held on {status_rows(run_dir)['a']['held_on']}")
    check(f"ci.yml › Tests › pytest fail on origin/main at {base[:12]} too" in reason, f"a is held with {reason!r}")
    reports = happened(run_dir, "red-base")
    check(len(reports) == 1 and reports[0].get("failed") == ["ci.yml › Docs › links", "ci.yml › Tests › pytest"],
          f"the red base was reported as {[r.get('failed') for r in reports]}")
    entries = repo_entries(w)
    check(len(entries) == 1 and "ci.yml › Docs › links" in entries[0],
          f"the repository's blockers.md does not name every step the base fails: {entries}")


@scenario
def configured_gate_command_red_on_the_base_holds(root: Path) -> None:
    # A configured gate command names one step, itself. a is held; c's merge does not fix the
    # base, so a is held again on the new tip, with no second report.
    w = World(root, "cmdbase")
    w.commit_push(IGNORED_BLOCKERS, "chore: ignore the blockers file")
    command = shlex.join([sys.executable, "-S", str(FAKES), "ci", "--plain"])
    w.script({"agent": {"c": [hold()]}, "ci": {"a": ["fail"], "c": ["pass"], "base": ["fail"]}})

    def tick(engine: engines.Engine) -> None:
        if engine.state["tasks"]["a"]["phase"] == "blocked":
            w.release("c")

    run_dir = w.start(w.plan([{"key": "a", "runtime": "claude"}, {"key": "c", "runtime": "codex"}],
                             gate={"command": command}))
    e = w.run(run_dir, on_tick=tick)
    check(phases(e) == {"a": "blocked", "c": "merged"},
          f"phases {phases(e)}; reasons {[t['reason'] for t in e.state['tasks'].values()]}")
    check("the gate command fail on origin/main at" in (e.state["tasks"]["a"]["reason"] or ""),
          f"a is held with {e.state['tasks']['a']['reason']!r}")
    check(len(base_calls(w)) == 2 and len(happened(run_dir, "base-recheck", "a")) == 1,
          f"{len(base_calls(w))} base gates and {len(happened(run_dir, 'base-recheck', 'a'))} re-checks")
    check(len(w.prompts("a")) == 1, "a was released although the merged base still fails its step")
    check(len(happened(run_dir, "red-base")) == 1 and len(repo_entries(w)) == 1,
          f"{len(happened(run_dir, 'red-base'))} red-base events, {len(repo_entries(w))} repository entries")


@scenario
def check_base_off_sends_back_without_gating_the_base(root: Path) -> None:
    w = World(root, "nocheck")
    w.script({"ci": {"a": ["fail", "pass"], "base": ["fail"]}})
    run_dir = w.start(w.plan([{"key": "a", "runtime": "claude"}], check_base=False))
    e = w.run(run_dir)
    check(phases(e) == {"a": "merged"}, f"phases {phases(e)}")
    check(not base_calls(w) and not happened(run_dir, "base-gate"), "check_base false still gated the base")
    check(not any(words in w.prompts("a")[1] for words in BASE_WORDS),
          "check_base false still told the worker about the base")


@scenario
def unknown_base_sends_back_and_says_so(root: Path) -> None:
    # The base's env bootstrap fails: its verdict is unknown, never red, and the brief says why.
    w = World(root, "unknownbase")
    w.commit_push({"CLAUDE.md": '# x\n- Env bootstrap: test -z "$CLADE_FAST_RUN_BASE"\n'}, "chore: a bootstrap")
    w.script({"ci": {"a": ["fail", "pass"], "base": ["fail"]}})
    run_dir = w.start(w.plan([{"key": "a", "runtime": "claude"}]))
    e = w.run(run_dir)
    check(phases(e) == {"a": "merged"}, f"phases {phases(e)}")
    check(not base_calls(w), "the base was gated although its env bootstrap failed")
    verdicts = [x.get("verdict") for x in happened(run_dir, "base-gated")]
    check(verdicts == ["unknown"], f"base verdicts {verdicts}")
    brief = w.prompts("a")[1]
    check("could not be checked: the env bootstrap exited 1" in brief, f"a's brief:\n{brief[-600:]}")


@scenario
def a_base_gate_holds_a_gate_slot_and_is_shed_like_one(root: Path) -> None:
    # A base gate is a gate job: it waits on the load (raised while a's own gate runs), and
    # with gate_slots 1 b's gate waits while a's base is gated. Memory then drops below half
    # the floor: the base gate, the only job, is shed, keeps no verdict, and runs again later.
    w = World(root, "baseslot")
    host = dict(HOST)
    w.script({"agent": {"b": [hold()]},
              "ci": {"a": ["fail"], "b": ["pass"], "base": [hold("fail"), "fail"]}})
    seen: list[tuple[bool, list[str]]] = []
    flags = {"waited": False, "low": False, "loaded": False, "load_waited": False}

    def tick(engine: engines.Engine) -> None:
        tasks = engine.state["tasks"]
        if tasks["a"]["phase"] == "gating" and not flags["loaded"]:
            flags["loaded"] = True
            host["load_per_cpu"] = 5.0
        if tasks["a"]["phase"] == "base_wait" and "load:" in (tasks["a"].get("waiting_for") or ""):
            flags["load_waited"] = True
            host["load_per_cpu"] = HOST["load_per_cpu"]
        base_running = any(t.get("job") and t["job"]["kind"] in ("base_prepare", "base_gate") for t in tasks.values())
        seen.append((base_running, [k for k, t in tasks.items() if t["phase"] == "gating"]))
        if base_running:
            check(flags["load_waited"], "a base gate started before the high load cleared")
            check(not seen[-1][1], "a task gate started while the base held the only slot")
            w.release("b")
        if base_running and "a free gate slot" in (tasks["b"].get("waiting_for") or "") and not flags["low"]:
            flags["waited"] = flags["low"] = True
            host["mem_available"] = 1 * GIB
        elif flags["low"] and not base_running:
            host["mem_available"] = HOST["mem_available"]

    run_dir = w.start(w.plan([{"key": "a", "runtime": "claude"}, {"key": "b", "runtime": "codex"}],
                             gate_slots=1, memory_floor_gib=8))
    e = w.run(run_dir, on_tick=tick, probe=lambda: dict(host))
    check(not any(base and gating for base, gating in seen), "a base gate and a task's gate ran at once on 1 slot")
    check(flags["waited"], "b never waited for the slot the base gate held")
    check(flags["load_waited"], "the base gate did not wait on a load above max_load_per_cpu")
    check(phases(e) == {"a": "blocked", "b": "merged"}, f"phases {phases(e)}")
    check(len(happened(run_dir, "base-gate-interrupted")) == 1 and len(base_calls(w)) == 3,
          f"{len(happened(run_dir, 'base-gate-interrupted'))} interrupted, {len(base_calls(w))} base gates "
          "(the shed one, its rerun, the merged tip)")
    verdicts = [x.get("verdict") for x in happened(run_dir, "base-gated")]
    check(verdicts == ["fail", "fail"], f"the shed base gate kept a verdict: {verdicts}")


@scenario
def unblock_releases_a_held_task(root: Path) -> None:
    w = World(root, "unblockbase")
    note = "the base is green again"
    w.script({"agent": {"a": ["ok", f"fix-if:{note}"]}, "ci": {"a": ["fail", "pass"], "base": ["fail"]}})
    run_dir = w.start(w.plan([{"key": "a", "runtime": "claude"}]))
    e = w.run(run_dir)
    check(phases(e) == {"a": "blocked"} and e.state["tasks"]["a"]["held_on"], f"phases {phases(e)}")
    unblock(run_dir, "a", note)
    e = w.run(run_dir)
    check(phases(e) == {"a": "merged"}, f"after unblock: phases {phases(e)}")
    brief = w.prompts("a")[1]
    check(note in brief and MERGE_BRIEF in brief, "the unblocked brief lost the note or the merge instruction")
    check(status_rows(run_dir)["a"]["held_on"] is None, "an unblocked task is still held on the base")
    check(len(base_calls(w)) == 1, f"the unblock gated the base again: {len(base_calls(w))} base gates")


@scenario
def a_merge_during_a_recheck_is_not_missed(root: Path) -> None:
    # a is held on a red base. c merges without fixing it; while c's tip is gated (held), d
    # merges and fixes it. c's tip still fails, so a goes straight on to d's tip, which
    # passes: a is released and lands, held once, not left blocked to the end of the run.
    w = World(root, "recheck")
    w.script({"agent": {"a": ["ok", f"fix-if:{MERGE_BRIEF}"], "c": [hold()], "d": [hold()]},
              "ci": {"a": ["fail", "pass"], "base": ["fail", hold("fail"), "pass"]}})
    start = w.git("rev-parse", "HEAD")
    tips: dict[str, str] = {}

    def tick(engine: engines.Engine) -> None:
        tasks = engine.state["tasks"]
        a = tasks["a"]
        if a["phase"] == "blocked" and a.get("held_on"):
            w.release("c")
        if a["phase"] == "base_wait" and (a.get("base_check") or {}).get("recheck") and a.get("job"):
            w.release("d")   # c's tip is being gated
        for key in "cd":
            if tasks[key]["phase"] == "merged" and key not in tips:
                tips[key] = remote_tip(w)
        if "d" in tips:
            w.release("base")

    run_dir = w.start(w.plan([{"key": "a", "runtime": "claude"}, {"key": "c", "runtime": "codex"},
                              {"key": "d", "runtime": "kimi"}]))
    e = w.run(run_dir, on_tick=tick)
    check(phases(e) == {"a": "merged", "c": "merged", "d": "merged"},
          f"phases {phases(e)}; reasons {[t['reason'] for t in e.state['tasks'].values()]}")
    gated = [c["head"] for c in base_calls(w)]
    check(gated == [start, tips.get("c"), tips.get("d")],
          f"the base was gated on {gated}, not on {start[:12]}, then c's tip, then d's ({tips})")
    check(len(happened(run_dir, "blocked", "a")) == 1, "a was held again on c's tip although d's had passed")
    brief = w.prompts("a")[1]
    check("no longer fails" in brief and MERGE_BRIEF in brief, f"a's brief:\n{brief[-600:]}")


@scenario
def an_unblock_reaches_a_task_waiting_on_a_recheck(root: Path) -> None:
    # a and b are held; c's merge moves both to a re-check of its tip, one carrying the base
    # gate. An unblock of the other one then is not dropped: it goes back at once with the
    # note. The carrier stays: the tip still fails its step, and so does the tip the
    # unblocked task's own merge made, so it is held again, on that newest tip.
    w = World(root, "recheckunblock")
    note = "the owner says go ahead"
    w.script({"agent": {"a": ["ok", f"fix-if:{note}"], "b": ["ok", f"fix-if:{note}"], "c": [hold()]},
              "ci": {"a": ["fail", "pass"], "b": ["fail", "pass"], "base": ["fail", hold("fail"), "fail"]}})
    sent: list[str] = []

    def tick(engine: engines.Engine) -> None:
        tasks = engine.state["tasks"]
        if all(tasks[k]["phase"] == "blocked" and tasks[k].get("held_on") for k in "ab"):
            w.release("c")
        waiting = [k for k in "ab" if tasks[k]["phase"] == "base_wait" and tasks[k].get("held_on")]
        if not sent and len(waiting) == 2 and any(tasks[k].get("job") for k in waiting):
            sent.append(next(k for k in waiting if not tasks[k].get("job")))
            unblock(run_dir, sent[0], note, engine)
        if sent and (tasks[sent[0]]["phase"] == "merged" or happened(run_dir, "unblock-ignored")):
            w.release("base")   # an ignored unblock ends the run at once, red, instead of at its limit

    run_dir = w.start(w.plan([{"key": "a", "runtime": "claude"}, {"key": "b", "runtime": "codex"},
                              {"key": "c", "runtime": "kimi"}]))
    e = w.run(run_dir, on_tick=tick)
    check(len(sent) == 1, "a and b never waited on c's tip together")
    freed = sent[0]
    carrier = "b" if freed == "a" else "a"
    check(phases(e) == {freed: "merged", carrier: "blocked", "c": "merged"},
          f"phases {phases(e)}; reasons {[t['reason'] for t in e.state['tasks'].values()]}")
    check(not happened(run_dir, "unblock-ignored"), f"the unblock of {freed}, waiting on a re-check, was dropped")
    brief = w.prompts(freed)[1]
    check(note in brief and MERGE_BRIEF in brief, f"{freed}'s brief lost the note or the merge instruction")
    check(len(w.prompts(carrier)) == 1 and len(base_calls(w)) == 3 and len(happened(run_dir, "red-base")) == 1,
          f"{len(w.prompts(carrier))} briefs for {carrier}, {len(base_calls(w))} base gates, "
          f"{len(happened(run_dir, 'red-base'))} red-base reports")
    tip, held = remote_tip(w), e.state["tasks"][carrier]
    blockers = (run_dir / "blockers.md").read_text()
    check(held["held_on"] == tip and f"fail on origin/main at {tip[:12]} too" in (held["reason"] or "")
          and f"Red base origin/main at {tip[:12]}" in blockers,
          f"{carrier} is held on {str(held['held_on'])[:12]}, not on the newest tip {tip[:12]}, which still "
          f"fails its step; reason {held['reason']!r}")


@scenario
def an_unblock_hands_a_recheck_gate_on_or_stops_it(root: Path) -> None:
    # a and b are held; c's merge moves both to a re-check of its tip, one carrying the base
    # gate, which holds. An unblock of the carrier frees it on the next tick and hands the
    # gate to the other task. An unblock of that one, with no task left to take the gate,
    # stops it and frees it once the stop lands. The stopped gate is not started again.
    w = World(root, "handon")
    note = "the owner says go ahead"
    w.script({"agent": {"a": ["ok", f"fix-if:{note}"], "b": ["ok", f"fix-if:{note}"], "c": [hold()]},
              "ci": {"a": ["fail", "pass"], "b": ["fail", "pass"], "base": ["fail", hold("fail")]}})
    sent: list[tuple[str, float]] = []
    problems: list[str] = []

    def tick(engine: engines.Engine) -> None:
        tasks = engine.state["tasks"]
        if all(tasks[k]["phase"] == "blocked" and tasks[k].get("held_on") for k in "ab"):
            w.release("c")
        if len(base_calls(w)) > 2:
            problems.append(f"the base was gated {len(base_calls(w))} times: the stopped gate started again")
        elif sent and tasks[sent[0][0]]["phase"] == "base_wait":
            problems.append(f"the unblock of {sent[0][0]}, which carried the gate, waited for it")
        elif len(sent) == 2 and tasks[sent[1][0]]["phase"] == "base_wait" and time.time() - sent[1][1] > hang_guard(15):
            problems.append(f"the unblock of {sent[1][0]} did not stop the gate it carried")
        if problems:
            raise engines.StopRun()
        waiting = [k for k in "ab" if tasks[k]["phase"] == "base_wait" and tasks[k].get("held_on")]
        carrying = [k for k in waiting if tasks[k].get("job")]
        if carrying and (len(sent) == 1 or (not sent and len(waiting) == 2 and len(base_calls(w)) == 2)):
            sent.append((carrying[0], time.time()))
            unblock(run_dir, carrying[0], note, engine)

    run_dir = w.start(w.plan([{"key": "a", "runtime": "claude"}, {"key": "b", "runtime": "codex"},
                              {"key": "c", "runtime": "kimi"}]))
    e = w.run(run_dir, on_tick=tick)
    check(not problems, "; ".join(problems))
    check(len(sent) == 2, f"unblocked {[k for k, _ in sent]}: a and b never both carried c's tip's gate")
    check(phases(e) == {"a": "merged", "b": "merged", "c": "merged"},
          f"phases {phases(e)}; reasons {[t['reason'] for t in e.state['tasks'].values()]}")
    handed = [x.get("task") for x in happened(run_dir, "base-gate-handed-on")]
    check(handed == [sent[1][0]], f"the gate was handed on to {handed}, not once to {sent[1][0]}")
    check(len(happened(run_dir, "base-gate-interrupted")) == 1 and len(base_calls(w)) == 2,
          f"{len(happened(run_dir, 'base-gate-interrupted'))} interrupted base gates of {len(base_calls(w))}")
    check(not happened(run_dir, "unblock-ignored"), "an unblock was dropped")
    check(not any(t.get("unblocking") for t in e.state["tasks"].values()), "an applied unblock left its task marked")
    for key in "ab":
        check(note in w.prompts(key)[1], f"{key}'s brief lost the owner's note")


@scenario
def a_stop_as_the_base_bootstrap_ends_starts_no_gate(root: Path) -> None:
    # The base's env bootstrap ends on its own just as the run is stopped: stop_jobs reads it,
    # and must not start the base's gate, which would outlive the stopped run. The run that
    # resumes prepares and gates the base, once.
    w = World(root, "basestop")
    flag = shlex.quote(str(w.dir / "fake" / "release-boot"))
    w.commit_push({"CLAUDE.md": f'# x\n- Env bootstrap: test -z "$CLADE_FAST_RUN_BASE" || {{ i=0; while '
                                f'[ ! -e {flag} ] && [ $i -lt 1200 ]; do sleep 0.05; i=$((i+1)); done; }}\n'},
                  "chore: a bootstrap the base waits in")
    w.script({"ci": {"a": ["fail", "pass"], "base": ["pass"]}})
    ended: list[tuple[str, int | None]] = []

    def tick(engine: engines.Engine) -> None:
        job = engine.state["tasks"]["a"].get("job")
        if ended or not job or job["kind"] != "base_prepare":
            return
        w.release("boot")
        deadline = time.time() + hang_guard(20)
        while procs.job_state(job, engine.popens)[0] == "running" and time.time() < deadline:
            time.sleep(0.02)
        ended.append(procs.job_state(job, engine.popens))
        raise engines.StopRun()

    run_dir = w.start(w.plan([{"key": "a", "runtime": "claude"}]))
    e = w.run(run_dir, on_tick=tick)
    check(ended and ended[0][0] == "exited", f"the base's bootstrap did not end before the stop: {ended}")
    check(e.state["phase"] == "stopped" and e.state["tasks"]["a"]["job"] is None,
          f"the stopped run left a job behind: {e.state['tasks']['a']['job']}")
    e = w.run(run_dir)
    check(phases(e) == {"a": "merged"}, f"after resuming: phases {phases(e)}")
    check(len(base_calls(w)) == 1, f"the base was gated {len(base_calls(w))} times")


@scenario
def a_hold_rechecked_at_once_is_reported_on_the_tip(root: Path) -> None:
    # c merges without fixing the red base before a's gate fails. The commit a was cut from
    # fails its step, but a merge has moved the base since, so a is checked against the tip
    # at once; the tip fails it too. a is held on the tip, and the one report names the tip.
    w = World(root, "holdtip")
    w.commit_push(IGNORED_BLOCKERS, "chore: ignore the blockers file")
    start = w.git("rev-parse", "HEAD")
    w.script({"agent": {"a": [hold()]}, "ci": {"a": ["fail"], "base": ["fail", "fail"]}})

    def tick(engine: engines.Engine) -> None:
        if engine.state["tasks"]["c"]["phase"] == "merged":
            w.release("a")

    run_dir = w.start(w.plan([{"key": "a", "runtime": "claude"}, {"key": "c", "runtime": "codex"}]))
    e = w.run(run_dir, on_tick=tick)
    tip = remote_tip(w)
    check(phases(e) == {"a": "blocked", "c": "merged"},
          f"phases {phases(e)}; reasons {[t['reason'] for t in e.state['tasks'].values()]}")
    gated = [c["head"] for c in base_calls(w)]
    check(gated == [start, tip], f"the base was gated on {gated}, not on {start[:12]}, then the tip {tip[:12]}")
    reds = [x.get("sha") for x in happened(run_dir, "red-base")]
    check(reds == [tip] and e.state["tasks"]["a"]["held_on"] == tip,
          f"red-base reports for {reds}; a is held on {e.state['tasks']['a']['held_on']}; the tip is {tip}")
    entries = repo_entries(w)
    check(len(entries) == 1 and tip[:12] in entries[0], f"the repository's blockers.md holds {entries}")


@scenario
def a_base_gate_killed_from_outside_is_unknown(root: Path) -> None:
    # A configured gate command. a's base gate dies by a signal, as the OOM killer kills one
    # (the job wrapper records 137); b, cut from a's merge, has its base gate's whole process
    # group killed (no exit status). Neither base fails "the gate command": both are unknown,
    # never red, so a and b go back told so, and land.
    w = World(root, "killedbase")
    command = shlex.join([sys.executable, "-S", str(FAKES), "ci", "--plain"])
    w.script({"ci": {"a": ["fail", "pass"], "b": ["fail", "pass"], "base": ["kill", hold("fail")]}})
    killed: list[str] = []

    def tick(engine: engines.Engine) -> None:
        job = engine.state["tasks"]["b"].get("job")
        if not killed and job and job["kind"] == "base_gate" and len(base_calls(w)) == 2:
            killed.append(job["sha"])
            procs.signal_job(job, signal.SIGKILL)

    run_dir = w.start(w.plan([{"key": "a", "runtime": "claude"},
                              {"key": "b", "runtime": "codex", "depends_on": ["a"]}], gate={"command": command}))
    e = w.run(run_dir, on_tick=tick)
    check(phases(e) == {"a": "merged", "b": "merged"},
          f"phases {phases(e)}; reasons {[t['reason'] for t in e.state['tasks'].values()]}")
    verdicts = [x.get("verdict") for x in happened(run_dir, "base-gated")]
    check(verdicts == ["unknown", "unknown"] and len(base_calls(w)) == 2 and killed,
          f"base verdicts {verdicts} over {len(base_calls(w))} base gates; b's killed: {killed}")
    check(not happened(run_dir, "red-base"), "a base gate killed from outside was reported red")
    for key, how in (("a", "by signal 9 (exit 137)"), ("b", "with no exit status")):
        brief = w.prompts(key)[1]
        check(f"could not be checked: the gate was killed {how}" in brief, f"{key}'s brief:\n{brief[-600:]}")


@scenario
def a_failed_fetch_of_the_base_is_tried_again(root: Path) -> None:
    # a is held on a red base; c's merge fixes it, but the two fetches after that merge fail.
    # The run neither ends with a held nor waits for another merge: it fetches again, backing
    # off, re-checks the tip, and a goes back and lands.
    w = World(root, "refetch")
    w.script({"agent": {"a": ["ok", f"fix-if:{MERGE_BRIEF}"], "c": [hold()]},
              "ci": {"a": ["fail", "pass"], "base": ["fail", "pass"]}})
    fetches: list[str] = []
    stuck: list[str] = []

    def tick(engine: engines.Engine) -> None:
        a = engine.state["tasks"]["a"]
        if a["phase"] == "blocked" and a.get("held_on") and "base_tip" not in vars(engine):
            fetch = engine.base_tip

            def failing_twice() -> str:
                fetches.append("failed" if len(fetches) < 2 else "fetched")
                if fetches[-1] == "failed":
                    raise gitops.GitError("fatal: unable to access the remote (scripted)")
                return fetch()

            setattr(engine, "base_tip", failing_twice)   # this engine only: the scenarios share the class
            w.release("c")
        due = engine.state.get("base_refetch")
        if due and time.time() > due["at"] + hang_guard(10):
            stuck.append(f"a fetch of the base due {time.time() - due['at']:.1f} s ago never ran")
            raise engines.StopRun()

    run_dir = w.start(w.plan([{"key": "a", "runtime": "claude"}, {"key": "c", "runtime": "codex"}]))
    e = w.run(run_dir, on_tick=tick)
    check(not stuck, "; ".join(stuck))
    check(phases(e) == {"a": "merged", "c": "merged"},
          f"phases {phases(e)}; reasons {[t['reason'] for t in e.state['tasks'].values()]}")
    check(fetches[:3] == ["failed", "failed", "fetched"], f"fetches after c's merge: {fetches}")
    waits = [x["detail"] for x in happened(run_dir, "base-unknown")]
    check(len(waits) == 2 and all("fetching again in" in d for d in waits), f"base-unknown events: {waits}")
    brief = w.prompts("a")[1]
    check(len(base_calls(w)) == 2 and "no longer fails" in brief,
          f"{len(base_calls(w))} base gates; a's brief:\n{brief[-500:]}")


@scenario
def a_fetch_that_keeps_failing_is_given_up(root: Path) -> None:
    # As a unit, over an engine on a scratch run: after a merge, a held task's base fetch that
    # keeps failing is tried again BASE_REFETCH_TRIES times, never before it is due, each wait
    # no shorter than the last, and the run may not end meanwhile; then it gives up. With no
    # held task, a failed fetch is not tried again.
    w = World(root, "refetchbound")
    run_dir = w.start(w.plan([{"key": "a"}]))
    e = engines.Engine(run_dir, env=w.env(), scopes=False, probe=lambda: dict(HOST))
    calls: list[int] = []

    def broken() -> str:
        calls.append(len(calls))
        raise gitops.GitError("fatal: unable to access the remote (scripted)")

    setattr(e, "base_tip", broken)
    a = e.state["tasks"]["a"]
    a["phase"], a["held_on"] = "blocked", "0" * 40
    now = 1000.0
    e.base_moved(now)
    waits: list[float] = []
    while e.state.get("base_refetch"):
        check(len(calls) <= 1 + basecheck.BASE_REFETCH_TRIES, f"{len(calls)} fetches, and still trying")
        check(not e.finished(), "the run may end while a fetch of the base is still to be tried")
        due = e.state["base_refetch"]["at"]
        waits.append(due - now)
        e.base_refetch_due(due - 0.001)
        check(len(calls) == len(waits), "a fetch of the base ran before it was due")
        now = due
        e.base_refetch_due(now)
    check(len(calls) == 1 + basecheck.BASE_REFETCH_TRIES,
          f"{len(calls)} fetches, not the first and {basecheck.BASE_REFETCH_TRIES} more")
    check(waits == sorted(waits) and waits[0] < waits[-1], f"the waits did not grow: {waits}")
    check(e.finished(), "the run may not end after its fetches gave up")
    last = happened(run_dir, "base-unknown")[-1]["detail"]
    check("gave up after" in last, f"the last base-unknown event: {last}")
    a["held_on"] = None
    calls.clear()
    e.base_moved(now)
    check(len(calls) == 1 and not e.state.get("base_refetch"), "a failed fetch with no held task is tried again")


@scenario
def mainline_record_diagnoses_the_same_tree(root: Path) -> None:
    import platform

    w = World(root, "mainline-cache")
    state = w.common / "clade-mainline"
    (state / "logs").mkdir(parents=True)
    sha = w.git("rev-parse", "HEAD")
    tree = w.git("rev-parse", "HEAD^{tree}")
    log = state / "logs" / f"{sha[:8]}-head.log"
    latest = state / "latest.json"
    meta = dict(kind="mainline", branch="main", head=sha, tree=tree, log=str(log), status="red", exit=1)
    gate = dict(head=sha, dirty=False, platform=platform.system(), verdict="fail", exit=1,
                failed=[dict(workflow="ci.yml", job="Tests", step="pytest")])
    latest.write_text(json.dumps(meta))
    log.write_text(json.dumps(gate) + "\n--- stderr ---\nsaved a record")
    # Different commit, same Git tree. The candidate must still get a full gate.
    w.git("commit", "--allow-empty", "-qm", "chore: another commit")
    w.git("push", "-q", "origin", "main")
    base = w.git("rev-parse", "HEAD")
    w.script({"ci": {"a": ["fail"], "base": ["pass"]}})
    run_dir = w.start(w.plan([{"key": "a"}]))
    e = w.run(run_dir)
    check(phases(e) == {"a": "blocked"} and not base_calls(w), "failed to reuse the red base")
    check([row["key"] for row in w.jsonl("ci-calls")] == ["a"], "the candidate still needs its own gate")
    check(e.state["bases"][base]["failed"] == ["ci.yml › Tests › pytest"], "lost the base's failed steps")
    for change in ({"tree": "0" * 40}, {"branch": "other"}, {"status": "flaky"}, {"log": "other"},
                   {"rerun": dict(status="red", exit=1, log=str(log.with_name("missing")))}):
        latest.write_text(json.dumps({**meta, **change}))
        check(basecheck.mainline_result(w.repo, "main", base) is None, f"reused invalid metadata {change}")
    latest.write_text(json.dumps(meta))
    invalid: dict[str, Any]
    for invalid in ({"head": base}, {"dirty": True}, {"failed": []}, {"failed": [{}]},
                    {"verdict": "partial"}, {"platform": "other"}, {"unproven": ["Lint"]}):
        log.write_text(json.dumps({**gate, **invalid}))
        check(basecheck.mainline_result(w.repo, "main", base) is None, f"reused invalid report {invalid}")
    rerun = log.with_name(f"{sha[:8]}-rerun.log")
    latest.write_text(json.dumps({**meta, "rerun": dict(status="red", exit=1, log=str(rerun))}))
    log.write_text(json.dumps(gate))
    rerun.write_text(json.dumps(gate))
    check(basecheck.mainline_result(w.repo, "main", base) is not None, "missed a confirmed red")
    rerun.write_text(json.dumps({**gate, "failed": [dict(workflow="ci.yml", job="Lint", step="ruff")]}))
    check(basecheck.mainline_result(w.repo, "main", base) is None, "ignored conflicting steps on rerun")
    latest.write_text(json.dumps(meta))
    log.write_text("{")
    check(basecheck.mainline_result(w.repo, "main", base) is None, "read a partial write")
    latest.write_text(json.dumps({**meta, "exit": 0, "status": "green"}))
    log.write_text(json.dumps({**gate, "exit": 0, "verdict": "pass", "failed": [], "passed": ["Tests"]}))
    green = basecheck.mainline_result(w.repo, "main", base)
    check(green is not None and green["verdict"] == "pass", "a matching green record was missed")
