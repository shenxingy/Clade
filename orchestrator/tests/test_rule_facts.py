"""Are the path-scoped rules' facts still registered, still stated, and still true?

configs/rules/*.md is injected into sessions as this repository's own
instruction, and each rule leans on a measured fact ("the detector saw 0 of
825", "43% of one audit round's findings"). check-asserted-numbers.py keeps a
ledger of them, RULE_FACTS: every fact beside the command that re-derives it, or
the source it was read from. These tests read what that script's CLI hands out:

- every figure its scan finds in a rule has a row, and every row's text is still
  in its rule (a reworded rule cannot leave the ledger describing a sentence
  that no longer exists);
- every derivation, re-run, reproduces the figure the rule states.

The git-history derivation needs the commit the figure was measured at. A
shallow clone does not have it, and that case is a pytest SKIP naming the
missing commit, never a pass.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "configs" / "scripts" / "check-asserted-numbers.py"


def _load():
    spec = importlib.util.spec_from_file_location("check_asserted_numbers", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True,
                          text=True, timeout=120)


def test_every_rule_fact_is_registered_and_still_stated():
    result = _cli("--json")
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    rules_dir = _load().RULES_DIR
    rule_findings = [f for f in report["findings"] if f["file"].startswith(rules_dir)]
    # Not vacuous: the rules state facts today, and the scan must see them.
    assert rule_findings, "the scan found no figure in configs/rules/: it cannot fire there"
    unregistered = [f"{f['file']}:{f['line']} {f['value']!r}"
                    for f in report["new"] if f["file"].startswith(rules_dir)]
    assert not unregistered, (
        "a rule states a figure with no RULE_FACTS row in check-asserted-numbers.py: "
        f"{unregistered}. Add the row (derive / underived + source / quoted).")
    stale = [f"{r['file']} {r['value']!r}" for r in report["stale"]]
    assert not stale, (
        f"RULE_FACTS rows name text their rule no longer states: {stale}. "
        "Correct the row, or the rule.")


def test_the_ledger_names_at_least_one_derivation_per_kind_of_input():
    """The two derivations the 2026-11-26 sweep named are wired, not only listed."""
    module = _load()
    derived = {row["derive"] for row in module.RULE_FACTS.values() if row["status"] == "derived"}
    assert derived == set(module.DERIVATIONS), (derived, sorted(module.DERIVATIONS))
    for row in module.RULE_FACTS.values():
        assert row["status"] in {"derived", "underived", "quoted"}, row
        assert row.get("derive") or row.get("source"), row


@pytest.mark.parametrize("name", sorted(_load().DERIVATIONS))
def test_a_rule_fact_derivation_reproduces_the_stated_figure(name):
    result = _cli("--derive", name, "--json")
    rows = json.loads(result.stdout) if result.stdout.strip() else []
    assert rows, f"--derive {name} ran nothing (exit {result.returncode}): {result.stderr}"
    for row in rows:
        if row["status"] == "CANNOT-DERIVE":
            pytest.skip(f"{name}: input absent here ({row['got']}); not measured, not a pass")
        assert row["status"] == "reproduced", (
            f"{row['file']} states {row['value']!r}, {name} now derives {row['got']!r}")
    assert result.returncode == 0, result.stdout
