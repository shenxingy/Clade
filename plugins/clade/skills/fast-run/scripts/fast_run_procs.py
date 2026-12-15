#!/usr/bin/env python3
"""fast_run_procs.py — detached jobs and host probes for the fast-run dispatcher.

A job (a worker attempt, a verify run, a gate, a land) runs in its own session and
process group under a tiny wrapper that records its exit status ATOMICALLY in a
file. That file is what makes the dispatcher restart-safe:

  * a job the dispatcher launched is also its child, and is reaped with poll();
  * a job it finds after a restart is adopted by pid AND process start time (a
    reused pid after a reboot is not the job), and its status file says how it ended;
  * a job killed by a signal writes nothing, so "process gone, no status file" reads
    as killed, never as "exited 0".

Under a working systemd user manager each job runs in its own transient scope with
a MemoryMax fuse and MemorySwapMax=0 (the owner's compute policy: a per-job fuse,
live MemAvailable admission, shed our youngest job first). A scope also outlives
the dispatcher's own unit, so a crashed or restarted dispatcher re-adopts running
workers instead of killing 30 minutes of their work.

Host probes are capability-detected (/proc, then ps/sysctl/vm_stat), never by
platform name. An unmeasurable value is None, and callers say "not measured".

Stdlib only.
"""

from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

WRAPPER = """#!/bin/sh
# fast-run job wrapper. Arguments: LOG STATUS INPUT OUT -- COMMAND...
# Runs COMMAND with stdin from INPUT, stderr appended to LOG and stdout to OUT
# ("-" = LOG too), then writes its exit status to STATUS atomically. A job killed
# by a signal writes nothing: no STATUS file after the process is gone = killed.
log=$1; status=$2; input=$3; out=$4; shift 5
if [ "$out" = "-" ]; then
  "$@" < "$input" >> "$log" 2>&1
else
  "$@" < "$input" > "$out" 2>> "$log"
fi
rc=$?
printf '%s\\n' "$rc" > "$status.tmp" && mv -f "$status.tmp" "$status"
exit "$rc"
"""


def write_wrapper(path: Path) -> Path:
    if not path.is_file() or path.read_text() != WRAPPER:
        path.write_text(WRAPPER)
        path.chmod(0o700)
    return path


# ─── Process identity ─────────────────────────────────────────────────

def process_identity(pid: int) -> str | None:
    """The process's start time as ps prints it: equal pid + equal start = the same process.

    None for a zombie: an exited job whose parent has not reaped it yet (a dispatcher
    restarted inside the process that launched it) is gone, though kill(pid, 0) works.
    """
    if pid <= 0:
        return None
    try:
        out = subprocess.run(["ps", "-o", "stat=", "-o", "lstart=", "-p", str(pid)], capture_output=True,
                             text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    parts = out.stdout.strip().split(None, 1)
    if len(parts) != 2 or parts[0].startswith("Z"):
        return None
    return parts[1].strip() or None


def boot_id() -> str | None:
    """Changes on every boot: a job recorded under another boot id is gone, whatever its pid holds now."""
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip() or None
    except OSError:
        pass
    try:
        out = subprocess.run(["sysctl", "-n", "kern.boottime"], capture_output=True, text=True, timeout=10)
        return out.stdout.strip() or None
    except (OSError, subprocess.TimeoutExpired):
        return None


def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


# ─── Launch, poll, terminate ──────────────────────────────────────────

_SCOPE_OK: bool | None = None


def systemd_user_ok() -> bool:
    """True when `systemd-run --user --scope` actually runs a command here (probed once)."""
    global _SCOPE_OK
    if _SCOPE_OK is None:
        _SCOPE_OK = False
        if shutil.which("systemd-run") and shutil.which("systemctl"):
            try:
                probe = subprocess.run(["systemd-run", "--user", "--scope", "--quiet", "--collect", "--", "true"],
                                       capture_output=True, timeout=20)
                _SCOPE_OK = probe.returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                _SCOPE_OK = False
    return _SCOPE_OK


def launch(argv: list[str], *, cwd: Path, env: dict[str, str], log: Path, status_file: Path,
           wrapper: Path, stdin_path: Path | None = None, out_path: Path | None = None,
           memory_max_gib: float = 0, scope: bool = True, kind: str = "job",
           popens: dict[int, Any] | None = None) -> dict[str, Any]:
    """Start `argv` detached; return the job record the dispatcher persists.

    With `scope` and a working systemd user manager the job gets its own transient
    scope: MemorySwapMax=0 always, MemoryMax when `memory_max_gib` is set. The scope
    is what lets a job outlive a restart of the dispatcher's own service unit.
    """
    log.parent.mkdir(parents=True, exist_ok=True)
    for stale in (status_file, Path(str(status_file) + ".tmp")):
        if stale.exists():
            stale.unlink()
    command = ["/bin/sh", str(wrapper), str(log), str(status_file),
               str(stdin_path or os.devnull), str(out_path) if out_path else "-", "--", *argv]
    scoped = scope and systemd_user_ok()
    if scoped:
        props = ["-p", "MemorySwapMax=0"]
        if memory_max_gib:
            props += ["-p", f"MemoryMax={int(memory_max_gib * 1024)}M"]
        command = ["systemd-run", "--user", "--scope", "--quiet", "--collect", *props, "--", *command]
    with open(log, "ab") as early:
        # systemd-run's own refusal (before the wrapper exists) lands in the log too.
        proc = subprocess.Popen(command, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL,
                                stdout=early, stderr=early, start_new_session=True)
    if popens is not None:
        popens[proc.pid] = proc
    return {"kind": kind, "pid": proc.pid, "identity": process_identity(proc.pid), "boot": boot_id(),
            "started": time.time(), "log": str(log), "status_file": str(status_file),
            "out": str(out_path) if out_path else None, "scoped": scoped, "cgroup": None,
            "argv0": argv[0] if argv else "", "kill_reason": None, "term_at": None}


def read_status(job: dict[str, Any]) -> int | None:
    try:
        text = Path(job["status_file"]).read_text().strip()
    except OSError:
        return None
    return int(text) if re.fullmatch(r"-?\d+", text) else None


def job_state(job: dict[str, Any], popens: dict[int, Any] | None = None) -> tuple[str, int | None]:
    """('running', None) | ('exited', rc) | ('killed', None)."""
    pid = job["pid"]
    proc = popens.get(pid) if popens is not None else None
    if popens is not None and proc is not None:
        if proc.poll() is None:
            return "running", None
        popens.pop(pid, None)
    elif read_status(job) is None and job.get("boot") == boot_id() and pid_alive(pid) and (
            job.get("identity") is None or process_identity(pid) == job["identity"]):
        # An unknown identity (ps failed at launch) falls back to the pid alone: a
        # second worker on the same worktree is worse than a rare reused pid.
        return "running", None
    # The wrapper can die on TERM while a tool in another session ignores
    # it. Keep the job until that tool exits or the grace-period KILL fires.
    if job.get("stopping_children") and job.get("boot") == boot_id():
        if any(process_identity(pid) == start for pid, start in job["stopping_children"]):
            return "running", None
    rc = read_status(job)
    return ("exited", rc) if rc is not None else ("killed", None)


def _other_groups(job: dict[str, Any]) -> list[tuple[int, str]]:
    """Snapshot descendants outside the wrapper's group before TERM can orphan them.

    Do not infer ownership from a session or group ID alone. Keep each child's
    start time so a later KILL (including after a restart) can check it again.
    """
    try:
        ps = subprocess.run(["ps", "-e", "-o", "pid=", "-o", "ppid=", "-o", "pgid=",
                             "-o", "stat=", "-o", "lstart="], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return []
    root = job["pid"]
    children: dict[int, list[int]] = {}
    table: dict[int, tuple[int, str]] = {}
    for row in ps.stdout.splitlines():
        parts = row.split(None, 4)
        if len(parts) != 5 or not all(x.isdigit() for x in parts[:3]) or parts[3].startswith("Z"):
            continue
        pid, parent, group = map(int, parts[:3])
        children.setdefault(parent, []).append(pid)
        table[pid] = group, parts[4].strip()
    if table.get(root) != (root, job.get("identity")):
        return []
    pending = [root]
    seen = {root}
    others = []
    while pending:
        for pid in children.get(pending.pop(), []):
            if pid in seen:
                continue
            seen.add(pid)
            pending.append(pid)
            group, started = table[pid]
            if group != root:
                others.append((pid, started))
    return others


def signal_job(job: dict[str, Any], sig: int) -> bool:
    """Signal the wrapper group and its tools that started separate groups."""
    if job.get("boot") != boot_id():
        return False
    root = job["pid"]
    if "stopping_children" not in job:
        job["stopping_children"] = _other_groups(job)
    sent = False
    for pid, start in reversed(job["stopping_children"]):
        if process_identity(pid) == start:
            try:
                os.kill(pid, sig)
                sent = True
            except (ProcessLookupError, PermissionError):
                pass
    # Never signal a new group leader after the original wrapper has exited.
    if job.get("identity") is None or process_identity(root) == job["identity"]:
        try:
            os.killpg(root, sig)
            sent = True
        except (ProcessLookupError, PermissionError):
            pass
    return sent


def request_stop(job: dict[str, Any], reason: str, now: float | None = None) -> None:
    """TERM the job's group without waiting; the caller KILLs it after a grace period."""
    if not job.get("kill_reason"):
        job["kill_reason"] = reason
    if job.get("term_at") is None:
        job["term_at"] = time.time() if now is None else now
        signal_job(job, signal.SIGTERM)


def terminate_all(jobs: list[dict[str, Any]], reason: str, *, grace: float = 10.0,
                  popens: dict[int, Any] | None = None) -> None:
    """TERM every job's group, wait up to `grace` seconds in total, then KILL what is left."""
    live = [j for j in jobs if job_state(j, popens)[0] == "running"]
    for job in live:
        request_stop(job, reason)
    deadline = time.time() + grace
    while live and time.time() < deadline:
        live = [j for j in live if job_state(j, popens)[0] == "running"]
        if live:
            time.sleep(0.1)
    for job in live:
        signal_job(job, signal.SIGKILL)


# ─── Liveness samples ─────────────────────────────────────────────────

_TIME = re.compile(r"(?:(\d+)-)?(?:(\d+):)?(\d+):(\d+(?:\.\d+)?)\Z")


def _ps_seconds(text: str) -> float:
    m = _TIME.fullmatch(text.strip())
    if not m:
        return 0.0
    days, hours, minutes, seconds = m.groups()
    return int(days or 0) * 86400 + int(hours or 0) * 3600 + int(minutes) * 60 + float(seconds)


def group_usage(pgids: set[int]) -> dict[int, dict[str, float]]:
    """CPU seconds (with reaped children) and resident bytes per process group."""
    usage = {g: {"cpu": 0.0, "rss": 0.0} for g in pgids}
    if not pgids:
        return usage
    proc = Path("/proc")
    if (proc / "self" / "stat").is_file():
        tick = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
        page = os.sysconf("SC_PAGE_SIZE") if hasattr(os, "sysconf") else 4096
        for entry in proc.iterdir():
            if not entry.name.isdigit():
                continue
            try:
                stat = (entry / "stat").read_text()
                fields = stat[stat.rindex(")") + 2:].split()
                pgrp = int(fields[2])
                if pgrp not in usage:
                    continue
                usage[pgrp]["cpu"] += sum(int(x) for x in fields[11:15]) / tick
                usage[pgrp]["rss"] += int((entry / "statm").read_text().split()[1]) * page
            except (OSError, ValueError, IndexError):
                continue
        return usage
    try:
        out = subprocess.run(["ps", "-A", "-o", "pgid=,time=,rss="], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return usage
    for line in out.stdout.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[0].isdigit() and int(parts[0]) in usage:
            usage[int(parts[0])]["cpu"] += _ps_seconds(parts[1])
            usage[int(parts[0])]["rss"] += float(parts[2]) * 1024 if parts[2].isdigit() else 0
    return usage


def job_cgroup(pid: int) -> str | None:
    """The cgroup v2 path a process is in, or None (no /proc, or the process is gone)."""
    try:
        for line in Path(f"/proc/{pid}/cgroup").read_text().splitlines():
            if line.startswith("0::"):
                return line[3:]
    except OSError:
        pass
    return None


def job_usage(job: dict[str, Any]) -> dict[str, float] | None:
    """CPU seconds and resident bytes of everything the job started, or None when unmeasurable.

    A scoped job is measured by its scope's cgroup, which counts every descendant even
    if it left the process group. Otherwise the process group is summed, and so is a
    scoped job's until it is in its scope: its pid is systemd-run's, which starts in the
    dispatcher's own cgroup and moves itself into the scope before it execs the command.
    That cgroup is never the job's, whatever it is called; a dispatcher started from a
    terminal runs in a ".scope" of its own.
    """
    if job.get("scoped"):
        if not job.get("cgroup"):
            path, own = job_cgroup(job["pid"]), job_cgroup(os.getpid())
            if path and own and path != own:
                job["cgroup"] = path
        if job.get("cgroup"):
            node = Path("/sys/fs/cgroup") / job["cgroup"].lstrip("/")
            try:
                stat = dict(line.split() for line in (node / "cpu.stat").read_text().splitlines())
                rss = int((node / "memory.current").read_text().strip())
                return {"cpu": int(stat["usage_usec"]) / 1e6, "rss": float(rss)}
            except (OSError, ValueError, KeyError):
                pass
    usage = group_usage({job["pid"]}).get(job["pid"])
    if usage is None or (usage["cpu"] == 0 and usage["rss"] == 0 and not pid_alive(job["pid"])):
        return None
    return usage


def usage_for(jobs: list[dict[str, Any]]) -> dict[int, dict[str, float]]:
    """job_usage for many jobs, reading /proc once for every job that has no scope cgroup."""
    out: dict[int, dict[str, float]] = {}
    grouped = []
    for job in jobs:
        if job.get("scoped"):
            sample = job_usage(job)
            if sample and job.get("cgroup"):
                out[job["pid"]] = sample
                continue
        grouped.append(job["pid"])
    if grouped:
        for pid, sample in group_usage(set(grouped)).items():
            if sample["cpu"] or sample["rss"]:
                out[pid] = sample
    return out


def file_size(path: str | Path) -> int:
    try:
        return os.stat(path).st_size
    except OSError:
        return 0


def tail(path: str | Path, limit: int = 4000) -> str:
    try:
        with open(path, "rb") as stream:
            stream.seek(0, os.SEEK_END)
            size = stream.tell()
            stream.seek(max(0, size - limit))
            return stream.read().decode("utf-8", errors="replace")
    except OSError:
        return ""


# ─── Host admission ───────────────────────────────────────────────────

def mem_available() -> int | None:
    """Bytes the kernel says can be allocated without swapping; None when unmeasurable."""
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    if shutil.which("vm_stat"):
        try:
            out = subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=10).stdout
        except (OSError, subprocess.TimeoutExpired):
            return None
        page = re.search(r"page size of (\d+) bytes", out)
        pages = {m.group(1): int(m.group(2)) for m in re.finditer(r"Pages (\w+):\s+(\d+)\.", out)}
        if page and pages:
            return int(page.group(1)) * sum(pages.get(k, 0) for k in ("free", "inactive", "speculative"))
    return None


def cgroup_room() -> int | None:
    """The least room under any memory-capped cgroup above this process (cgroup v2), or None."""
    try:
        line = next(x for x in Path("/proc/self/cgroup").read_text().splitlines() if x.startswith("0::"))
    except (OSError, StopIteration):
        return None
    node = Path("/sys/fs/cgroup") / line[3:].lstrip("/")
    room = None
    while True:
        try:
            limit = (node / "memory.max").read_text().strip()
            if limit != "max":
                left = int(limit) - int((node / "memory.current").read_text().strip())
                room = left if room is None else min(room, left)
        except (OSError, ValueError):
            pass
        if node == Path("/sys/fs/cgroup") or node.parent == node:
            return room
        node = node.parent


def load_per_cpu() -> float | None:
    try:
        return os.getloadavg()[0] / (os.cpu_count() or 1)
    except (OSError, AttributeError):
        return None


if __name__ == "__main__" and "--self-test" in sys.argv[1:]:
    import fast_run_selftest  # noqa: E402
    sys.exit(fast_run_selftest.main(sys.argv[1:]))
