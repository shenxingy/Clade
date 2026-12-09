#!/usr/bin/env python3
"""fast_run_selftest_runs.py — the run-overlap and abandon scenarios in the fast-run self-test.

Split out of fast_run_selftest.py at its 1500-line cap, the same way as
fast_run_selftest_base.py: fast_run_selftest.py imports this in main(), and each
scenario registers with the same @scenario, so they run beside the others and a
mutation of any fast-run module is judged by the whole suite. The CLI is loaded
in main() after this import, so it is read as `st.CLI` at call time.

Stdlib only.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from functools import partial
from pathlib import Path
from typing import Any

import fast_run_selftest as st  # noqa: E402
from fast_run_selftest import (HERE, World, check, daemon_lock_held, events,  # noqa: E402
                               phases, refused, scenario)
import fast_run_ledger as ledgers  # noqa: E402
import fast_run_procs as procs  # noqa: E402


@scenario
def overlapping_runs_and_bad_starts_are_refused(root: Path) -> None:
    w = World(root, "overlap")
    first = w.start(w.plan([{"key": "a"}], plan_id="st-overlap-1"))
    refused(lambda: w.start(w.plan([{"key": "x", "owns": ["a.txt"]}], plan_id="st-overlap-2")),
            "st-overlap-1", "a.txt", kind=st.CLI.Refused)
    check(not (first.parent / "st-overlap-2").exists(), "a refused start left a run directory")
    w.start(w.plan([{"key": "y", "owns": ["b.txt"]}], plan_id="st-overlap-3"))
    # A path an `unblock --own` added is held as the plan's own paths are, until the task merges.
    (first / "state.json").write_text(json.dumps({"tasks": {"a": {"phase": "blocked", "owns_added": ["more.txt"]}}}))
    refused(lambda: w.start(w.plan([{"key": "m", "owns": ["more.txt"]}], plan_id="st-overlap-7")),
            "st-overlap-1", "more.txt", kind=st.CLI.Refused)
    (first / "state.json").write_text(json.dumps({"tasks": {"a": {"phase": "merged"}}}))
    w.start(w.plan([{"key": "x", "owns": ["a.txt"]}], plan_id="st-overlap-4"))
    refused(lambda: w.start(w.plan([{"key": "a"}], plan_id="st-overlap-1")), "already exists", kind=st.CLI.Refused)
    refused(lambda: w.start(w.plan([{"key": "z", "owns": ["z.txt"], "title": "add z"}], plan_id="st-overlap-5")),
            "not valid", "Conventional Commit", kind=st.CLI.Refused)
    failing = [sys.executable, "-c", "import json,sys; sys.stderr.write(json.dumps({'error': 'no such workspace'}));"
               " sys.exit(2)"]
    refused(lambda: w.start(w.plan([{"key": "q", "owns": ["q.txt"]}], plan_id="st-overlap-6",
                                   commands={**w.settings()["commands"], "tasks_helper": failing}), ledger="beads"),
            "ledger refused", "no such workspace", kind=st.CLI.Refused)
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
        check(st.CLI.daemon_alive(third), "a held daemon lock reads as no daemon")
        check(st.CLI.run_daemon(third) == 0 and not (third / "state.json").exists(),
              "a second dispatcher ran the run while the first held its lock")
    finally:
        holder.stdin.close()
        holder.wait(timeout=30)
    check(not st.CLI.daemon_alive(third), "a released lock still reads as a live daemon")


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
    refused(lambda: w.start(second, ledger="beads"), "run st-abandon-1 task a", "a.txt", kind=st.CLI.Refused)
    # Refused while a daemon holds the run, and while a job it started still runs without one.
    with daemon_lock_held(run_dir):
        rc = st.CLI.main(["abandon", "--repo", str(w.repo), "--run", "st-abandon-1"])
    check(rc == st.CLI.EXIT_REFUSED, f"abandon under a live daemon exited {rc}")
    check(not (run_dir / ledgers.ABANDONED_FILE).exists(), "abandon wrote its record under a live daemon")
    kept = (run_dir / "state.json").read_text()
    job = subprocess.Popen([sys.executable, "-S", "-c", "import sys; sys.stdin.read()"], stdin=subprocess.PIPE)
    try:
        state = json.loads(kept)
        state["tasks"]["a"]["job"] = {"kind": "worker", "pid": job.pid, "boot": procs.boot_id(),
                                      "identity": procs.process_identity(job.pid),
                                      "status_file": str(w.dir / "no-status")}
        (run_dir / "state.json").write_text(json.dumps(state))
        refused(partial(st.CLI.abandon_run, run_dir), f"worker pid {job.pid}", kind=st.CLI.Refused)
    finally:
        assert job.stdin is not None
        job.stdin.close()
        job.wait(timeout=30)
        (run_dir / "state.json").write_text(kept)
    check(not (run_dir / ledgers.ABANDONED_FILE).exists(), "abandon wrote its record while a job ran")
    # Abandoned: the record lists what it leaves, and the worktree and branch stay.
    record, wrote = st.CLI.abandon_run(run_dir)
    check(wrote and record["released"]["a"]["owns"] == ["a.txt"], f"the record: {record}")
    left = st.CLI.leftovers(run_dir, record["released"])
    check(left == [f"a (blocked): worktree {worktree}, branch fast-run/st-abandon-1/a"], f"leftovers {left}")
    check(worktree.is_dir(), "abandon removed the task's worktree")
    again, wrote = st.CLI.abandon_run(run_dir)
    check(not wrote and again == record, "a second abandon changed the record")
    check(st.CLI.main(["abandon", "--repo", str(w.repo), "--run", "st-abandon-1"]) == 0, "a repeated abandon failed")
    for argv in (["resume", "--run", "st-abandon-1", "--no-systemd"],
                 ["unblock", "--run", "st-abandon-1", "--task", "a", "--no-systemd"]):
        check(st.CLI.main([*argv, "--repo", str(w.repo)]) == st.CLI.EXIT_REFUSED, f"{argv[0]} ran an abandoned run")
    seen = len(events(run_dir))
    check(st.CLI.run_daemon(run_dir) == 0 and len(events(run_dir)) == seen, "a dispatcher ran an abandoned run")
    w.start(second, ledger="beads")


@scenario
def abandon_unlocks_for_a_forked_child(root: Path) -> None:
    """A child forked while abandon_run holds the run's lock does not keep the run "live".

    The self-test's threads start processes all the time, and a child holds a copy of every
    open file between its fork and its exec. abandon_run used to close its lock without
    unlocking, so such a copy kept the lock and the next `abandon` read a live daemon: the
    abandon scenario failed that way on a loaded host (2026-12-08). Here the child is made to
    keep the copy, so the race is not needed to see it.
    """
    w = World(root, "abandon-fork")
    run_dir = w.start(w.plan([{"key": "a"}], plan_id="st-abandon-fork"))
    lock_path = os.path.realpath(run_dir / "daemon.lock")
    real = ledgers.mark_run_abandoned
    children: list[int] = []

    def forking(run_dir: Path, record: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        if run_dir.name == "st-abandon-fork" and not children:
            pid = os.fork()
            if pid == 0:                      # the child: keep only the lock's copy, then wait
                try:
                    for name in os.listdir("/proc/self/fd"):
                        fd = int(name)
                        try:
                            if fd > 2 and os.path.realpath(f"/proc/self/fd/{fd}") != lock_path:
                                os.close(fd)
                        except OSError:
                            pass
                except OSError:
                    pass                      # no /proc (macOS): keep every copy, for less time
                time.sleep(20 if os.path.isdir("/proc/self/fd") else 2)
                os._exit(0)
            children.append(pid)
        return real(run_dir, record)

    ledgers.mark_run_abandoned = forking
    try:
        _, wrote = st.CLI.abandon_run(run_dir)
        check(wrote and children, "the fixture did not fork while abandon_run held the lock")
        check(not st.CLI.daemon_alive(run_dir), "a child forked while abandon held the lock keeps the run live")
    finally:
        ledgers.mark_run_abandoned = real
        for pid in children:
            try:
                os.kill(pid, 9)
                os.waitpid(pid, 0)
            except OSError:
                pass
