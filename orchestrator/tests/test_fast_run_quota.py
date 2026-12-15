"""Exercise selection at the same point the dispatcher checks slots and cooldowns."""
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "configs" / "scripts"))
import fast_run_engine as engine  # noqa: E402

NOW = 1800000000.0


def setup_engine(home):
    e = engine.Engine.__new__(engine.Engine)
    e.env = {"HOME": str(home), "CLAUDE_CONFIG_DIR": str(home / "profile"), "KIMI_CODE_HOME": str(home / "kimi")}
    e.usage = engine.quota.Usage()
    e.commands = {}
    e.exes = {"claude": ["claude"], "kimi": ["kimi"]}
    e.state = {"runtimes": {r: {"unavailable": None, "cooldown_until": 0} for r in (*e.exes, "codex")}}
    return e


def choose(e, runtime="any", current=None, now=NOW):
    return e.choose_runtime({"runtime": current, "fail_streak": 0}, SimpleNamespace(runtime=runtime),
                            {"claude": 4, "kimi": 1, "codex": 2}, now)[0]


def caches(e, used=100, age=10, account="one", reset="2030-01-01T00:00:00Z"):
    profile = Path(e.env["CLAUDE_CONFIG_DIR"])
    profile.mkdir(exist_ok=True)
    (profile / ".claude.json").write_text(json.dumps({"oauthAccount": {"accountUuid": "one"}}))
    identity = hashlib.sha256((account + "\0").encode()).hexdigest()[:16]
    (profile / "usage-watch-cache.json").write_text(json.dumps({
        "_at": NOW - age, "_account": identity, "seven_day": {"utilization": used, "resets_at": reset}}))
    kimi = Path(e.env["KIMI_CODE_HOME"])
    kimi.mkdir(exist_ok=True)
    (kimi / ".clade-usage-cache.json").write_text(json.dumps({
        "fetched_at": NOW, "rows": [{"id": "limit5h", "used_percent": 20, "resets_at": NOW + 60}]}))


def test_exhausted_cache_changes_selection_without_changing_slots_or_strikes(tmp_path):
    e = setup_engine(tmp_path)
    caches(e)
    assert choose(e, current="claude") == "kimi"
    assert choose(e, "claude") == "claude"
    assert e.state["runtimes"]["claude"]["cooldown_until"] == 0
    e.state["runtimes"]["kimi"]["cooldown_until"] = NOW + 1
    assert choose(e) == "claude"


@pytest.mark.parametrize("options", [
    {"used": 99.9}, {"used": True}, {"used": float("nan")}, {"used": "100"},
    {"reset": "2023-01-01T00:00:00Z"}, {"reset": "bad"}, {"reset": None},
    {"account": "two"}, {"age": -1}, {"age": 301},
])
def test_bad_stale_or_nonempty_readings_do_not_redirect(tmp_path, options):
    e = setup_engine(tmp_path)
    caches(e, **options)
    assert choose(e) == "claude"


def test_requires_a_fresh_alternative(tmp_path):
    e = setup_engine(tmp_path)
    caches(e)
    assert choose(e, now=NOW + 61) == "claude"
    path = tmp_path / "kimi" / ".clade-usage-cache.json"
    for value in ("not json", "null", '{"rows":42}', '{"error":"offline","fetched_at":1800000000,"rows":[]}'):
        path.write_text(value)
        assert choose(e) == "claude"
    caches(e)
    e.commands["kimi"] = ["custom"]
    assert choose(e) == "claude"


def test_non_default_bucket_is_ignored_and_the_snapshot_expires(tmp_path, monkeypatch):
    e = setup_engine(tmp_path)
    caches(e, used=20)
    e.exes = {"codex": ["codex"], "claude": ["claude"]}
    calls = []

    def snapshot(env):
        calls.append(env)
        return [{"limit_id": "other", "used_percent": 100, "resets_at": NOW + 600},
                {"limit_id": "codex", "used_percent": 100 if len(calls) == 1 else 50, "resets_at": NOW + 600}]

    monkeypatch.setattr(engine.quota, "_codex_rows", snapshot)
    assert choose(e, "codex") == "codex" and not calls
    assert choose(e, current="codex") == "claude"
    assert choose(e, current="codex", now=NOW + 59) == "claude"
    assert len(calls) == 1
    assert choose(e, current="codex", now=NOW + 60) == "codex"
    assert calls == [e.env, e.env]


def test_reader_errors_are_cached_without_stopping_dispatch(tmp_path, monkeypatch):
    e = setup_engine(tmp_path)
    e.exes["codex"] = ["codex"]
    calls = []

    def broken(env):
        calls.append(env)
        raise OSError("offline")

    monkeypatch.setattr(engine.quota, "_codex_rows", broken)
    assert choose(e, current="codex") == "codex"
    assert choose(e, current="codex", now=NOW + 1) == "codex"
    assert len(calls) == 1


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX process group")
@pytest.mark.parametrize("layout", ["configs/scripts", "plugin/skills/fast-run/scripts"])
def test_reader_uses_bundled_helper_and_times_out_a_wedged_reader(tmp_path, monkeypatch, layout):
    here = tmp_path / layout
    here.mkdir(parents=True)
    root = tmp_path / ("configs/skills" if layout.startswith("configs") else "plugin/skills")
    reader = root / "codex-usage/scripts/codex_usage.py"
    reader.parent.mkdir(parents=True)
    reader.write_text('import sys\nassert sys.argv[1:] == ["show", "--json"]\nprint("[42]")')
    monkeypatch.setattr(engine.quota, "__file__", str(here / "fast_run_quota.py"))
    assert engine.quota._codex_rows({}) == [42]
    reader.write_text('import time\ntime.sleep(30)')
    assert engine.quota._codex_rows({}) == []
