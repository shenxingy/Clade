"""Usage combines only the active profile's stats, transcripts and weekly reading."""

import hashlib
import json
import time
from datetime import date, datetime, timedelta, timezone

import pytest

import server


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    profile = tmp_path / ".claude"
    profile.mkdir()
    (profile / "stats-cache.json").write_text('{"totalSessions":99}')
    (profile / "usage-watch-cache.json").write_text(json.dumps(reading(67)))
    return tmp_path


def reading(percent, days=3.5):
    reset = datetime.now(timezone.utc) + timedelta(days=days)
    return {"_at": time.time(), "seven_day": {"utilization": percent, "resets_at": reset.isoformat()}}


def test_active_profile(home, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "~/alt")
    assert server._get_usage()["total_sessions"] == 0
    assert "pace" not in server._get_usage()
    profile = home / "alt"
    project = profile / "projects" / "p"
    project.mkdir(parents=True)
    (project / "chat.jsonl").write_text(
        json.dumps({"type": "user", "sessionId": "test", "timestamp": date.today().isoformat()}) + "\n"
    )
    (profile / "stats-cache.json").write_text('{"totalSessions":3}')
    (profile / "usage-watch-cache.json").write_text(json.dumps(reading(55)))
    usage = server._get_usage()
    assert usage["total_sessions"] == 3
    assert usage["today"] == {"messages": 1, "sessions": 1, "tool_calls": 0}
    assert usage["pace"] == {
        "usage_pct": 55, "elapsed_pct": 50, "delta": 7.5, "symbol": "🐣", "remaining": "3.5d"
    }


def test_account_swap_is_read_only(home, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "")
    config = home / ".claude.json"
    config.write_text(json.dumps({"oauthAccount": {"accountUuid": "first", "organizationUuid": "org"}}))
    cache = home / ".claude" / "usage-watch-cache.json"
    assert "pace" not in server._get_usage()
    data = reading(0)
    data["_account"] = hashlib.sha256(b"first\0org").hexdigest()[:16]
    cache.write_text(json.dumps(data))
    assert server._get_usage()["pace"]["usage_pct"] == 0
    config.write_text(json.dumps({"oauthAccount": {"accountUuid": "second"}}))
    assert "pace" not in server._get_usage()
    assert json.loads(cache.read_text()) == data


@pytest.mark.parametrize("case", [
    None, {}, {"usage_pct": 40}, reading(None), reading(True), reading(-1), reading(101),
    reading(float("nan")), reading(50, -1), reading(50, 8), {**reading(50), "seven_day": None},
])
def test_unknown_reading_is_not_zero(home, case):
    # The full suite can take longer than the TTL between collection and
    # this test. A stale fixture would hide incorrect field validation.
    if isinstance(case, dict) and "_at" in case:
        case = {**case, "_at": time.time()}
    cache = home / ".claude" / "usage-watch-cache.json"
    cache.write_text(json.dumps(case))
    assert "pace" not in server._get_usage()
    assert server._get_usage()["total_sessions"] == 99


@pytest.mark.parametrize("offset", [-301, 300])
def test_cache_age_is_checked_at_read_time(home, offset):
    cache = home / ".claude" / "usage-watch-cache.json"
    cache.write_text(json.dumps({**reading(50), "_at": time.time() + offset}))
    assert "pace" not in server._get_usage()
