"""Private fast-run host ceilings survive plan and CLI overrides."""

import importlib.util
import json
import os
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "configs/scripts/fast-run.py"


def load_fast_run():
    spec = importlib.util.spec_from_file_location("fast_run_caps_target", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_explicit_private_limits_cap_a_plan_and_cli_values():
    fast = load_fast_run()
    private = {
        "slots": {"claude": 2, "codex": 1},
        "gate_slots": 1,
        "worker_memory_max_gib": 8,
        "max_load_per_cpu": 1.5,
        "memory_floor_gib": 12,
    }
    requested = fast.plans.merge_settings({
        "slots": {"claude": 8, "codex": 4, "kimi": 3},
        "gate_slots": 6,
        "worker_memory_max_gib": 32,
        "max_load_per_cpu": 6,
        "memory_floor_gib": 4,
    })
    result = fast.apply_private_caps(requested, private)
    assert result["slots"] == {"claude": 2, "codex": 1, "kimi": 3}
    assert result["gate_slots"] == 1
    assert result["worker_memory_max_gib"] == 8
    assert result["max_load_per_cpu"] == 1.5
    assert result["memory_floor_gib"] == 12


def test_private_zero_memory_is_unlimited_but_finite_plan_stays_finite():
    fast = load_fast_run()
    private = {"worker_memory_max_gib": 0}
    assert fast.apply_private_caps(fast.plans.merge_settings({"worker_memory_max_gib": 16}), private)[
        "worker_memory_max_gib"
    ] == 16
    assert fast.apply_private_caps(fast.plans.merge_settings({"worker_memory_max_gib": 0}), private)[
        "worker_memory_max_gib"
    ] == 0


def test_private_config_with_invalid_limits_fails_closed():
    fast = load_fast_run()
    with pytest.raises(fast.Refused, match="private fast-run config is invalid"):
        fast.apply_private_caps(fast.plans.merge_settings(), {"gate_slots": 0})


def test_resume_reapplies_a_tightened_private_limit(tmp_path, monkeypatch):
    fast = load_fast_run()
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    manifest = {
        "settings": fast.plans.merge_settings({"slots": {"claude": 4}}),
        "run_id": "r1",
        "repo": str(tmp_path),
        "common_dir": str(tmp_path),
    }
    (run_dir / "manifest.json").write_text(json.dumps(manifest))
    (run_dir / "env.json").write_text(json.dumps({"PATH": os.environ["PATH"]}))
    (run_dir / "daemon.lock").write_text("")
    monkeypatch.setenv(fast.CONFIG_ENV, str(tmp_path / "fast-run.json"))
    Path(os.environ[fast.CONFIG_ENV]).write_text(json.dumps({"slots": {"claude": 1}}))
    monkeypatch.setattr(fast, "daemon_alive", lambda _: False)
    monkeypatch.setattr(fast, "unit_name", lambda *_: "test")
    class FakeEngine:
        stopping = False
        stopping_jobs = False
        def __init__(self, *_args, **_kwargs):
            pass
        def run(self):
            return 0
    import fast_run_engine
    monkeypatch.setattr(fast_run_engine, "Engine", FakeEngine)
    monkeypatch.setattr(fast.signal, "signal", lambda *_: None)
    assert fast.run_daemon(run_dir) == 0
    assert json.loads((run_dir / "manifest.json").read_text())["settings"]["slots"]["claude"] == 1


def test_a_plan_cannot_remove_a_finite_fuse_but_can_change_poll_time():
    fast = load_fast_run()
    plan = fast.plans.merge_settings({"worker_memory_max_gib": 0, "poll_seconds": 12})
    host = {"worker_memory_max_gib": 9, "poll_seconds": 3}
    actual = fast.apply_private_caps(plan, host)
    assert actual["worker_memory_max_gib"] == 9
    assert actual["poll_seconds"] == 12
    assert plan["worker_memory_max_gib"] == 0


def test_load_plan_applies_caps_after_cli_overrides(tmp_path, monkeypatch):
    fast = load_fast_run()
    cfg = tmp_path / "private.json"
    cfg.write_text(json.dumps({"slots": {"codex": 1, "kimi": 0}}))
    monkeypatch.setenv(fast.CONFIG_ENV, str(cfg))
    p = tmp_path / "plan.json"
    p.write_text(json.dumps({"plan_id": "p1", "settings": {"slots": {"codex": 8}},
                             "tasks": [{"key": "a", "title": "feat(a): a", "description": "d",
                                        "acceptance": "x", "owns": ["a.txt"], "verify": "true"}]}))
    plan, _ = fast.load_plan(p, ROOT, fast.parse_slots("claude=1,codex=5,kimi=2"))
    assert plan.settings["slots"] == {"claude": 1, "codex": 1, "kimi": 0}
