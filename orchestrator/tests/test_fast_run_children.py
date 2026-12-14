"""Cancelling a worker also stops shell tools that started their own session."""

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "configs" / "scripts"))
import fast_run_procs as procs  # noqa: E402

CHILD = """
import os, signal, sys, time
from pathlib import Path
if sys.argv[1] == "ignore":
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
Path("ready").write_text(str(os.getpid()))
time.sleep(30)
"""
PARENT = """
import subprocess, sys
subprocess.run([sys.executable, "-c", *sys.argv[1:]], start_new_session=True)
"""


@pytest.mark.parametrize("mode", ["stop", "ignore"])
def test_stop_tracks_a_new_session_after_wrapper_exit(tmp_path, mode):
    popens = {}
    sibling = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], start_new_session=True)
    job = procs.launch([sys.executable, "-c", PARENT, CHILD, mode], cwd=tmp_path,
                       env=os.environ.copy(), log=tmp_path / "log", status_file=tmp_path / "status",
                       wrapper=procs.write_wrapper(tmp_path / "wrapper"), scope=False, popens=popens)
    proc = popens[job["pid"]]
    child = None
    try:
        ready = tmp_path / "ready"
        until = time.monotonic() + 8
        while not (ready.exists() and ready.read_text()) and time.monotonic() < until:
            time.sleep(.02)
        child = int(ready.read_text())
        assert os.getsid(child) == child
        procs.request_stop(job, "test")
        proc.wait(timeout=5)
        # Recovery has no Popen objects. The dispatcher must keep the job
        # until the child stops or the grace period expires.
        restored = json.loads(json.dumps(job))
        if mode == "ignore":
            assert procs.job_state(restored)[0] == "running"
            procs.terminate_all([restored], "test", grace=0)
        until = time.monotonic() + 3
        while procs.process_identity(child) and time.monotonic() < until:
            time.sleep(.02)
        assert procs.process_identity(child) is None
        assert procs.job_state(restored)[0] != "running"
        assert sibling.poll() is None
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait(timeout=5)
        if child is not None and procs.process_identity(child):
            os.kill(child, signal.SIGKILL)
        sibling.kill()
        sibling.wait(timeout=5)


def test_reused_pids_and_reboots_are_ignored(monkeypatch):
    sent = []
    monkeypatch.setattr(procs, "process_identity", lambda pid: "new")
    monkeypatch.setattr(procs, "boot_id", lambda: "boot")
    monkeypatch.setattr(os, "kill", lambda pid, sig: sent.append(pid))
    monkeypatch.setattr(os, "killpg", lambda pid, sig: sent.append(pid))
    job = {"pid": 101, "boot": "boot", "identity": "old", "stopping_children": [[102, "old"]]}
    assert not procs.signal_job(job, signal.SIGKILL)
    job.update(boot="earlier", identity="new", stopping_children=[[102, "new"]])
    assert not procs.signal_job(job, signal.SIGKILL)
    assert sent == []


def test_table_unavailable_preserves_group_signal(monkeypatch):
    sent = []
    monkeypatch.setattr(procs, "process_identity", lambda pid: "same")
    monkeypatch.setattr(procs, "boot_id", lambda: "boot")
    monkeypatch.setattr(os, "killpg", lambda pid, sig: sent.append(pid))

    def unavailable(*args, **kwargs):
        raise OSError

    monkeypatch.setattr(subprocess, "run", unavailable)
    job = {"pid": 101, "boot": "boot", "identity": "same"}
    assert procs.signal_job(job, signal.SIGTERM)
    assert sent == [101]
