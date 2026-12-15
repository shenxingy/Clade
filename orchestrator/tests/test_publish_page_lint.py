"""An HTML advisory must never change the release decision."""

import json
from pathlib import Path
import runpy
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def check(monkeypatch, tmp_path):
    ns = runpy.run_path(str(ROOT / "configs/scripts/publish-check.py"))["main"].__globals__
    monkeypatch.setitem(ns, "layer_gitleaks",
                        lambda report, name, argv: report.add(name, ns["PASS"], "fixture scanner"))
    deny = tmp_path / "deny"
    deny.write_text("[internal]\nfixture-private-name\n[public]\nfixture-public-name\n")
    pages = tmp_path / "pages"
    pages.mkdir()
    (pages / "index.HTML").write_text("<p>Untrusted page text</p>")
    (pages / "other.css").write_text("body {}")
    return ns["main"], pages, ["--file", str(pages), "--denylist", str(deny)]


def test_real_linter_for_directory_and_generated_plugin(check, capsys, monkeypatch):
    main, pages, args = check
    packaged = ROOT / "plugins/clade/skills/create-pr/scripts/publish-check.py"
    for script in [main, runpy.run_path(str(packaged))["main"]]:
        monkeypatch.setitem(script.__globals__, "layer_gitleaks", main.__globals__["layer_gitleaks"])
        assert script([*args, "--target", "internal"]) == 0
        out = capsys.readouterr()
        assert "WARN" in out.err and "index.HTML" in out.err and "head-standard" in out.err
        assert "Untrusted page text" not in out.err and "other.css" not in out.err
        assert "verdict: PASS" in out.out


def test_no_linter_for_public_or_blocked_input(check, monkeypatch):
    main, pages, args = check
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: pytest.fail("unexpected advisory"))
    assert main(args) == 0
    (pages / "index.HTML").write_text("fixture-private-name")
    assert main([*args, "--target", "internal"]) == 1
    (pages.parent / "deny").unlink()
    assert main([*args, "--target", "internal"]) == 2


@pytest.mark.parametrize("response", ["timeout", "unavailable", "malformed", "clean"])
def test_advisory_is_bounded_and_nonblocking(check, monkeypatch, response, capsys):
    main, pages, args = check

    def fake(argv, **options):
        assert 0 < options["timeout"] <= 15
        if response == "timeout":
            raise subprocess.TimeoutExpired(argv, 10)
        if response == "unavailable":
            raise OSError("not installed")
        payload = [{"path": str(pages / "index.HTML"), "findings": []}]
        return subprocess.CompletedProcess(argv, 0, "bad" if response == "malformed" else json.dumps(payload))

    monkeypatch.setattr(subprocess, "run", fake)
    assert main([*args, "--target", "internal"]) == 0
    assert ("WARN" in capsys.readouterr().err) == (response != "clean")
