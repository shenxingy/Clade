"""Round-trip a fitted model through the real status-line process."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "configs/scripts/task-eta.py"


@pytest.fixture
def live(tmp_path, monkeypatch, request):
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    eta = runpy.run_path(str(SCRIPT))
    start = eta["_T0"]
    history = tmp_path / "projects"
    synth = eta["_Synth"]()
    for index in range(80):
        t = start + index * 3600000
        tid = f"job{index}"
        workflow = index < 20
        kind = "Workflow" if workflow else "Bash"
        meta = {"taskId": "t-" + tid} if workflow else {"backgroundTaskId": "t-" + tid}
        synth.prompt(t).tool(t + 1000, tid, kind, run_in_background=True)
        synth.result(t + 2000, tid, **meta).turn_end(t + 3000)
        duration = 1200000 if workflow else 180000
        if index == 0 and getattr(request, "param", None) == "thin":
            duration = 30000
        done = t + 1000 + duration
        synth.notification(done, tid).turn_end(done + 1000)
    synth.write(str(history / "sample" / "past.jsonl"), age_s=86400)
    model = eta["fit_model"](roots=[history])
    assert model["bg"]["n_items"] == 80

    def run(kind="Workflow", age=60, as_json=True):
        meta = {"backgroundTaskId": "t-job"} if kind == "Bash" else {"taskId": "t-job"}
        prompt = eta["_Synth"]().prompt(start).tool(start + 1000, "job", kind, run_in_background=True)
        prompt.result(start + 2000, "job", **meta).turn_end(start + 3000)
        path = prompt.write(str(tmp_path / "current.jsonl"))
        eta["write_model"](model, eta["model_path"](tmp_path))
        env = dict(os.environ, HOME=str(tmp_path), CLAUDE_CONFIG_DIR=str(tmp_path),
                   CLADE_TASK_ETA_NOW=str(start / 1000 + 1 + age))
        args = [sys.executable, str(SCRIPT), "--transcript", path]
        out = subprocess.check_output(args + (["--json"] if as_json else []),
                                      env=env, text=True, timeout=15)
        return json.loads(out)["bg"]["range"] if as_json else out.strip()
    return model, run


def test_workflow_uses_its_own_history_only_in_json(live):
    model, run = live
    assert run() == {"p25": 1140, "p50": 1140, "p75": 1140, "n": 20}
    assert run("Bash")["p50"] == 120
    assert run("Monitor") is None
    assert run(as_json=False) == "1m workflow"
    assert run(age=14400) == "beyond"


@pytest.mark.parametrize("live", ["thin"], indirect=True)
def test_old_or_thin_history_uses_the_pool(live):
    model, run = live
    # Twenty starts, only nineteen survive the requested checkpoint.
    assert model["workflow"]["n_items"] == 20
    assert model["workflow"]["global"][3] is None
    assert run()["p50"] == 120
    del model["workflow"]
    assert run()["p50"] == 120
