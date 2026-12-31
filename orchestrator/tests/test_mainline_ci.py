"""mainline-ci.py tests each new main tree once and traces a red one to its merge.

The cases live in configs/scripts/merge_then_test_cases.py, so this suite and the
script's own --self-test (which test_self_tests_can_fire.py mutates) run one table.
Each case drives the script's CLI as a subprocess against a bare origin, a fake gh
and a fake gate, and asserts on what it returns and leaves behind.
"""

from __future__ import annotations

import importlib.util
import itertools
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "configs" / "scripts" / "mainline-ci.py"
_spec = importlib.util.spec_from_file_location("merge_then_test_cases", SCRIPT.with_name("merge_then_test_cases.py"))
assert _spec is not None and _spec.loader is not None
cases = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cases)


@pytest.mark.parametrize("name,case", cases.MAINLINE_CASES, ids=[name for name, _ in cases.MAINLINE_CASES])
def test_case(name, case, tmp_path):
    case(tmp_path, SCRIPT)


def test_the_table_is_not_empty():
    assert len(cases.MAINLINE_CASES) >= 8


def test_the_real_gates_flaky_step_is_named(tmp_path):
    """ci-local.py itself behind the tick, not its JSON typed by hand: one lane it cannot prove here, one step red first."""
    w = cases.World(tmp_path)
    runner = w.clone("runner")
    failed = tmp_path / "failed-once"
    here = "macos-latest" if sys.platform == "darwin" else "ubuntu-latest"
    (w.work / ".github" / "workflows").mkdir(parents=True)
    w.merge_pr(1, {".github/workflows/ci.yml": (
        "name: CI\non: [push]\njobs:\n"
        f"  unit:\n    name: Unit\n    runs-on: {here}\n    steps:\n"
        f"      - name: bot tests\n        run: test -e {failed} || {{ touch {failed}; exit 1; }}\n"
        f"  other:\n    name: Other\n    runs-on: {here}\n    services:\n      db:\n        image: postgres:16\n    steps:\n      - run: 'true'\n")})
    out = w.run(SCRIPT, "tick", "--repo", str(runner), "--branch", "main", "--state-dir", str(tmp_path / "state"))
    row = cases.json.loads((tmp_path / "state" / "latest.json").read_text())
    report = cases.json.loads(Path(row["log"]).read_text().split("\n--- stderr ---\n")[0])
    assert (report["verdict"], len(report["flaky"])) == ("partial", 1), report
    assert (out.returncode, row["status"], row["flaky"]) == (3, "flaky", ["Unit > bot tests (ci.yml)"]), out.stdout + out.stderr


def test_the_real_gates_time_limit_is_not_proven(tmp_path):
    """ci-local.py itself behind the tick: a suite that needs longer than its limit, with no failed test in its dots."""
    w = cases.World(tmp_path)
    runner = w.clone("runner")
    here = "macos-latest" if sys.platform == "darwin" else "ubuntu-latest"
    (w.work / ".github" / "workflows").mkdir(parents=True)
    w.merge_pr(1, {".github/workflows/ci.yml": (
        "name: CI\non: [push]\njobs:\n"
        f"  unit:\n    name: Unit\n    runs-on: {here}\n    steps:\n"
        "      - name: calls\n        run: |\n          echo '......... [ 85%]'\n          exec sleep 60\n")})
    gate = f"{sys.executable} {SCRIPT.with_name('ci-local.py')} --json --timeout 2"
    out = w.run(SCRIPT, "tick", "--repo", str(runner), "--branch", "main", "--state-dir", str(tmp_path / "state"), "--gate", gate)
    row = cases.json.loads((tmp_path / "state" / "latest.json").read_text())
    assert (out.returncode, row["status"], row["timed_out"]) == (5, "unproven", ["Unit > calls (ci.yml)"]), out.stdout + out.stderr
    assert "rerun" not in row and not (tmp_path / "state" / "red").exists(), row


# ─── Every small history ─────────────────────────────────────────────────────

def test_no_history_of_three_merges_blames_an_innocent_one(tmp_path, monkeypatch):
    """Three merges after a green commit, two steps, each step passing, flaky or red at each commit: 1,620 red
    histories, run through bisect() with the gate replaced by the table. A named merge must have a step that is
    red there and at the head and passed at the commit before. A break of one step that stays, beside
    a step that only passes or flakes, must be named."""
    spec = importlib.util.spec_from_file_location("mainline_ci", SCRIPT)
    ci = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ci)
    commits, steps = ["m1", "m2", "m3"], ("build", "lint")
    monkeypatch.setattr(ci, "git", lambda repo, *args, **_: " ".join(commits) if args[0] == "rev-list" else "")
    monkeypatch.setattr(ci, "subprocess", SimpleNamespace(run=lambda *_, **__: SimpleNamespace(returncode=0)))
    monkeypatch.setattr(ci, "write_atomic", lambda *_: None)
    state: dict[str, tuple[str, str]] = {}

    def gate(_repo, _state, sha, *_):
        failed, flaky = ([s for s, now in zip(steps, state[sha]) if now == mark] for mark in ("red", "flaky"))
        return {"sha": sha, "status": "red" if failed else "flaky" if flaky else "green", "failed": failed, "flaky": flaky,
                "exit": int(bool(failed)), "seconds": 0, "log": ""}

    monkeypatch.setattr(ci, "run_gate", gate)
    args = SimpleNamespace(gate="", timeout=1, max_probes=8)
    marks = list(itertools.product(("ok", "flaky", "red"), repeat=2))
    red = named = 0
    for history in itertools.product([m for m in marks if "red" not in m], marks, marks, [m for m in marks if "red" in m]):
        state.update(zip(["good", *commits], history))
        red += 1
        found = ci.bisect(tmp_path, tmp_path, {**gate(0, 0, "m3"), "head": "m3", "tree": "t"}, {"head": "good"}, args)["culprit"]
        if found:
            named += 1
            at = commits.index(found["sha"]) + 1
            assert any((history[at - 1][s], history[at][s], history[3][s]) == ("ok", "red", "red") for s in (0, 1)), (history, found)
        for s in (0, 1):
            mine, other = [h[s] for h in history], [h[1 - s] for h in history]
            first = mine.index("red") if "red" in mine else 0
            if first and mine == ["ok"] * first + ["red"] * (4 - first) and "red" not in other:
                assert found and found["sha"] == commits[first - 1], (history, found)
    assert red == 1620 and named > 400, (red, named)
