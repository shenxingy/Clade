"""The weekly audit must read each skill's actual lock, even after an earlier failure."""

import json
import runpy
import subprocess
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = "configs/scripts/blog/audit_locks.py"
CVE = "CVE-2026-137940"
BEFORE = date(2027, 1, 23)


def test_weekly_job_runs_the_lock_check():
    workflow = (ROOT / ".github/workflows/ci.yml").read_text()
    job = workflow.split("\n  dependency-audit:", 1)[1].split("\n  real-api-loop:", 1)[0]
    assert "pip install pip-audit==2.10.1" in job
    assert "run: python3 " + SCRIPT in job
    assert "if: ${{ !cancelled() }}" in job.split("run: python3 " + SCRIPT)[0].split("- name:")[-1]


@pytest.fixture
def audit(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return runpy.run_path(str(ROOT / SCRIPT))["main"]


def lock(skill, pin="pillow==13.0.0"):
    path = Path(f"configs/skills/blog-{skill}/scripts/requirements.lock")
    path.parent.mkdir(parents=True)
    path.write_text(pin + " \\\n    --hash=sha256:" + "a" * 64 + "\n")
    return str(path)


def report(*advisories):
    return json.dumps({"dependencies": [
        {"name": "pillow", "version": "13.0.0", "vulns": list(advisories)}
    ]})


def stub(monkeypatch, *answers):
    seen = []

    def run(cmd, **kwargs):
        assert cmd[0] == "pip-audit"
        assert {"--no-deps", "--disable-pip", "--strict"} <= set(cmd)
        assert cmd.count("-r") == 1
        seen.append(str(cmd[cmd.index("-r") + 1]))
        answer = answers[len(seen) - 1]
        if isinstance(answer, Exception):
            raise answer
        status, text = answer
        return subprocess.CompletedProcess(cmd, status, stdout=text)

    monkeypatch.setattr(subprocess, "run", run)
    return seen


def test_no_locks_fails(audit):
    assert audit(BEFORE) == 1


def test_all_locks_checked_after_a_failure(audit, monkeypatch, capsys):
    paths = [lock(name) for name in ("audio", "google", "notebooklm", "other")]
    bad = (1, report({"id": "CVE-OTHER", "fix_versions": []}))
    seen = stub(monkeypatch, bad, (0, report()), OSError("tool unavailable"), bad)
    assert audit(BEFORE) == 1
    assert seen == paths
    text = capsys.readouterr().out
    assert all(p in text for p in paths)
    assert text.count("CVE-OTHER") == 2


@pytest.mark.parametrize("status,text", [
    (0, '{"dependencies": []}'),
    (0, '{"dependencies":[{"name":"pillow","skip_reason":"unknown"}]}'),
    (0, report().replace('"vulns": []', '"vulns": {}')),
    (0, report().replace('"vulns": []', '"skip_reason": "unknown", "vulns": []')),
    (0, report({"id": CVE, "fix_versions": []})),
    (0, report().replace("13.0.0", "12.0.0")),
    (1, report()),
    (2, report({"id": CVE, "fix_versions": []})),
    (0, "not JSON"),
])
def test_incomplete_or_failed_scan(audit, monkeypatch, status, text):
    lock("google")
    stub(monkeypatch, (status, text))
    assert audit(BEFORE) == 1


def test_clean(audit, monkeypatch):
    lock("audio")
    stub(monkeypatch, (0, report()))
    assert audit(BEFORE) == 0


@pytest.mark.parametrize("skill,day,fixes,extra,expected", [
    ("google", BEFORE, [], [], 0),
    ("audio", BEFORE, [], [], 1),
    ("google", date(2027, 1, 24), [], [], 1),
    ("google", BEFORE, ["13.1.0"], [], 1),
    ("google", BEFORE, [], [{"id": "OTHER", "fix_versions": []}], 1),
])
def test_only_the_unfixed_notice_until_review(audit, monkeypatch, skill, day, fixes, extra, expected):
    lock(skill)
    stub(monkeypatch, (1, report({"id": "PYSEC-example", "aliases": [CVE], "fix_versions": fixes}, *extra)))
    assert audit(day) == expected


@pytest.mark.parametrize("pin", ["pillow==13.0.1", "other==13.0.0"])
def test_exception_requires_the_exact_pin(audit, monkeypatch, pin):
    lock("google", pin)
    name, version = pin.split("==")
    data = report({"id": CVE, "fix_versions": []})
    stub(monkeypatch, (1, data.replace("pillow", name).replace("13.0.0", version)))
    assert audit(BEFORE) == 1


def test_missing_one_dependency_fails(audit, monkeypatch):
    lock("google", "other==1.0\npillow==13.0.0")
    stub(monkeypatch, (0, report()))
    assert audit(BEFORE) == 1


def test_a_different_notice_still_fails(audit, monkeypatch):
    lock("google")
    stub(monkeypatch, (1, report({"id": "OTHER", "fix_versions": []})))
    assert audit(BEFORE) == 1
