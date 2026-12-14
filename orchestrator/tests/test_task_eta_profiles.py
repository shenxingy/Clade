"""Shared ETA models use a single refit lock without merging independent roots."""
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "configs/scripts/task-eta.py"


@pytest.fixture
def eta_home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setenv("CLADE_RUNTIME_DIR", str(tmp_path / "runtime"))
    eta = runpy.run_path(str(SCRIPT))
    root = tmp_path / ".claude"
    root.mkdir()
    (root / "settings.json").write_text("{}")
    return eta, root


def _shared(root, name):
    profile = root.parent / ".claude-profiles" / name
    profile.mkdir(parents=True)
    (profile / "settings.json").symlink_to(root / "settings.json")
    return profile


@pytest.mark.parametrize("kind", ["copy", "missing", "nested", "external", "broken"])
def test_unrelated_roots_keep_their_own_model(eta_home, monkeypatch, kind):
    eta, root = eta_home
    assert eta["model_dir"](eta["config_dir"]()) == str(root)
    directory = root.parent / ".claude-profiles" / "profile"
    if kind == "nested":
        directory /= "child"
    if kind == "external":
        directory = root.parent / "custom"
    directory.mkdir(parents=True)
    settings = directory / "settings.json"
    if kind == "copy":
        settings.write_text("{}")
    elif kind != "missing":
        settings.symlink_to(root / "settings.json")
        if kind == "broken":
            (root / "settings.json").unlink()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(directory))
    assert eta["model_dir"](eta["config_dir"]()) == str(directory)


def test_foreground_fit_from_one_profile_supplies_another(eta_home):
    eta, root = eta_home
    writer, reader = _shared(root, "writer"), _shared(root, "reader")
    start = eta["_T0"]
    history = eta["_Synth"]()
    for i in range(30):
        t = start + i * 7200000
        history.prompt(t).turn_end(t + 600000)
    history.write(str(writer / "projects" / "synthetic" / "past.jsonl"), age_s=86400)
    env = dict(os.environ, CLAUDE_CONFIG_DIR=str(writer))
    subprocess.run([sys.executable, str(SCRIPT), "--fit"], env=env, check=True, timeout=15)
    assert (root / "task-eta-model.json").is_file()
    assert "fit ok" in (root / "task-eta-fit.log").read_text()
    live = eta["_Synth"]().prompt(start).write(str(reader / "live.jsonl"))
    env.update(CLAUDE_CONFIG_DIR=str(reader), CLADE_TASK_ETA_NOW=str(start / 1000 + 60))
    result = subprocess.check_output([sys.executable, str(SCRIPT), "--json", "--transcript", live],
                                     env=env, text=True, timeout=15)
    assert json.loads(result)["task"]["p50"] == 540
    for profile in (reader, writer):
        assert not list(profile.glob("task-eta-*"))


def test_shared_profiles_contend_for_one_lock_and_plain_status_never_fits(eta_home, monkeypatch):
    eta, root = eta_home
    profiles = [_shared(root, "one"), _shared(root, "two"), root]
    private = root.parent / ".claude-profiles" / "copy"
    private.mkdir()
    (private / "settings.json").write_text("{}")
    live = eta["_Synth"]().prompt(eta["_T0"]).write(str(root / "live.jsonl"))
    starts = []
    status = eta["cmd_statusline"]
    monkeypatch.setitem(status.__globals__, "_SPAWN", lambda cfg, token: starts.append((cfg, token)))
    for profile in profiles + [private]:
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(profile))
        assert status(["--transcript", live], stdout=io.StringIO()) == 0
    assert not starts
    for profile in profiles + [private, private]:
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(profile))
        assert status(["--json", "--transcript", live], stdout=io.StringIO()) == 0
    assert [cfg for cfg, _ in starts] == [str(root), str(private)]
    for cfg, token in starts:
        assert (Path(cfg) / "task-eta-model.lock").read_text().strip() == token
