"""mainline-ci.py tests each new main tree once and traces a red one to its merge.

The cases live in configs/scripts/merge_then_test_cases.py, so this suite and the
script's own --self-test (which test_self_tests_can_fire.py mutates) run one table.
Each case drives the script's CLI as a subprocess against a bare origin, a fake gh
and a fake gate, and asserts on what it returns and leaves behind.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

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
    assert (out.returncode, row["status"], row["flaky"]) == (3, "flaky", ["Unit > bot tests"]), out.stdout + out.stderr
