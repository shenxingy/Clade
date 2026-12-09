"""fast-run's contracts with the programs it drives, and its plan rules as properties.

The dispatcher's behaviour is proved by its own self-test
(configs/scripts/fast_run_selftest.py, mutated by test_self_tests_can_fire.py),
which replaces land-pr.py, ci-local.py, gh and the agent CLIs with fakes. A fake
accepts whatever it is handed, so this file asks the real programs: does each one
accept the command line the dispatcher builds? land-pr.py and ci-local.py are
parsed in-process with their own argparse; gh and the agent CLIs are asked for
their --help and the test is skipped where one is not installed (the hosted
runner has gh, and none of the agent CLIs).
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import subprocess
import tempfile
import sys
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

REPO = Path(__file__).resolve().parents[2]
SCRIPTS = REPO / "configs" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import fast_run_agents as agents  # noqa: E402
import fast_run_engine as engines  # noqa: E402
import fast_run_plan as plans  # noqa: E402


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module   # a dataclass under `from __future__ import annotations` looks itself up here
    spec.loader.exec_module(module)
    return module


class Parsed(Exception):
    """Raised from inside parse_args so a script's main() stops before it acts."""


def parsed_by(monkeypatch, run) -> argparse.Namespace:
    original = argparse.ArgumentParser.parse_args

    def capture(self, args=None, namespace=None):
        raise Parsed(original(self, args, namespace))

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", capture)
    with pytest.raises(Parsed) as got:
        run()
    return got.value.args[0]


# ─── The programs the dispatcher hands work to ────────────────────────

@pytest.mark.parametrize("allow_partial", [False, True])
def test_land_pr_accepts_the_dispatchers_command_line(monkeypatch, tmp_path, allow_partial):
    prefix = [sys.executable, str(SCRIPTS / "land-pr.py")]
    argv = engines.land_command(prefix, 42, tmp_path / "gate.json", tmp_path / "wt", "origin", allow_partial)
    assert argv[:2] == prefix
    land = load(SCRIPTS / "land-pr.py", "fast_run_land_pr")
    ns = parsed_by(monkeypatch, lambda: land.main(argv[2:]))
    assert (ns.pr, ns.record, ns.repo, ns.remote) == ("42", str(tmp_path / "gate.json"), str(tmp_path / "wt"), "origin")
    assert ns.allow_partial is allow_partial
    assert ns.method == "auto" and not ns.dry_run


def test_ci_local_accepts_the_dispatchers_command_line(monkeypatch):
    prefix = [sys.executable, str(SCRIPTS / "ci-local.py")]
    argv = engines.gate_command(prefix)
    assert argv[:2] == prefix
    ci = load(SCRIPTS / "ci-local.py", "fast_run_ci_local")
    monkeypatch.setattr(sys, "argv", ["ci-local.py", *argv[2:]])
    ns = parsed_by(monkeypatch, ci.main)
    assert ns.json is True


def help_run(argv: list[str]) -> subprocess.CompletedProcess:
    # stdout goes to a file, not a pipe. Captured through a pipe on a loaded gate
    # host (2026-12-09), claude's help exited 0 after 8,190 of its 22,432 bytes,
    # cutting --model and --verbose; a rerun read it whole, and 60 piped runs at
    # once here never cut it. Node writes a file synchronously, so whatever ended
    # that output early, a file holds all of it.
    with tempfile.TemporaryFile("w+") as out:
        done = subprocess.run(argv, stdout=out, stderr=subprocess.PIPE, text=True, timeout=60)
        out.seek(0)
        return subprocess.CompletedProcess(argv, done.returncode, out.read(), done.stderr)


def help_text(argv: list[str]) -> str:
    out = help_run(argv)
    return out.stdout + out.stderr


@pytest.mark.skipif(shutil.which("gh") is None, reason="gh is not installed here")
@pytest.mark.parametrize("cmd,flags", [
    (["pr", "create"], ["--base", "--head", "--title", "--body-file"]),
    (["pr", "list"], ["--head", "--state", "--limit", "--json"]),
    (["pr", "view"], ["--json"]),
    # The body edit goes through the REST API (fast_run_git.edit_pr_body), not `gh pr edit`.
    (["api"], ["--method", "--field", "--silent"]),
])
def test_gh_takes_the_flags_the_dispatcher_passes(cmd, flags):
    text = help_text(["gh", *cmd, "--help"])
    missing = [f for f in flags if f not in text]
    assert not missing, f"gh {' '.join(cmd)} no longer takes {missing}"


def adapter_flags(runtime: str, tmp_path: Path) -> list[str]:
    argv, _ = agents.command(runtime, [runtime], worktree=tmp_path, prompt_file=tmp_path / "p.md",
                             prompt_text="brief", last_message=tmp_path / "last.md", effort="high",
                             model="some-model", templated=False)
    return [a for a in argv if a.startswith("-") and a != "-"]


HELP = {"claude": ["claude", "--help"], "codex": ["codex", "exec", "--help"], "kimi": ["kimi", "--help"]}


@pytest.mark.parametrize("runtime", sorted(HELP))
def test_each_agent_cli_takes_the_flags_its_adapter_passes(runtime, tmp_path):
    if shutil.which(runtime) is None:
        pytest.skip(f"{runtime} is not installed here")
    flags = adapter_flags(runtime, tmp_path)
    assert flags, f"the {runtime} adapter passes no flags: the comparison below would prove nothing"
    out = help_run(HELP[runtime])
    text = out.stdout + out.stderr
    missing = [f for f in flags if f not in text]
    # Say what was read, not only what was missing: this message is how the
    # truncation in help_run was found.
    assert not missing, (f"the installed {runtime} no longer documents {missing}; "
                         f"{shutil.which(runtime)} exited {out.returncode} with "
                         f"{len(out.stdout)}+{len(out.stderr)} bytes, starting: {text[:400]!r}")


# ─── Settings ─────────────────────────────────────────────────────────

def test_the_default_settings_are_valid():
    assert plans.settings_problems(plans.merge_settings(plans.SETTINGS_DEFAULTS)) == []


def test_every_range_names_a_setting_with_a_default():
    assert set(plans.NUMERIC_RANGES) <= set(plans.SETTINGS_DEFAULTS)


def test_every_setting_is_documented():
    doc = (REPO / "docs" / "reference" / "fast-run.md").read_text(encoding="utf-8")
    missing = [k for k in plans.SETTINGS_DEFAULTS if f"`{k}`" not in doc]
    assert not missing, f"docs/reference/fast-run.md does not document {missing}"


def test_the_documented_example_plan_is_valid_for_tasks_py():
    import fast_run_ledger as ledgers

    helper = ledgers.locate_helper()
    assert helper is not None, "tasks.py was not found; the example cannot be checked against its compiler"
    plan = plans.load(REPO / "docs" / "reference" / "fast-run-plan.example.json",
                      compile_plan=ledgers.load_tasks_module(helper).compile_plan)
    assert plan.levels() == [["core"], ["cli"], ["docs"]]
    assert plan.task("docs").resolved_effort is None and plan.task("docs").runtime == "kimi"


def test_the_plan_overrides_the_private_config_which_overrides_the_defaults():
    raw = {"plan_id": "p1", "tasks": [{"key": "a", "title": "feat(a): a", "description": "d", "acceptance": "x",
                                       "owns": ["a.txt"], "verify": "true"}],
           "settings": {"slots": {"claude": 1}}}
    plan = plans.validate(raw, settings_layers=({"slots": {"claude": 3, "kimi": 0}, "max_attempts": 6},))
    assert plan.settings["slots"] == {"claude": 1, "codex": plans.SETTINGS_DEFAULTS["slots"]["codex"], "kimi": 0}
    assert plan.settings["max_attempts"] == 6


# ─── Ownership as properties ──────────────────────────────────────────

segment = st.text(alphabet="abc", min_size=1, max_size=2)
relpath = st.lists(segment, min_size=1, max_size=3).map("/".join)


@settings(max_examples=300, deadline=None)
@given(relpath, relpath)
def test_in_scope_is_exactly_equal_or_inside(path, owned):
    expected = path == owned or path.startswith(owned + "/")
    assert plans.in_scope(path, [owned]) is expected


@settings(max_examples=300, deadline=None)
@given(st.lists(relpath, min_size=1, max_size=3), st.lists(relpath, min_size=1, max_size=3))
def test_overlap_is_symmetric_and_means_one_contains_the_other(a, b):
    forward, backward = plans.overlapping(a, b), plans.overlapping(b, a)
    assert bool(forward) == bool(backward)
    contains = any(plans.in_scope(x, [y]) or plans.in_scope(y, [x]) for x in a for y in b)
    assert bool(forward) == contains


def test_the_ledger_sees_only_its_own_fields():
    raw = {"plan_id": "p3", "goal": "g", "tasks": [
        {"key": "a", "title": "feat(a): a", "description": "d", "acceptance": "x", "owns": ["a.txt"],
         "verify": "pytest -q", "kind": "verify", "runtime": "codex", "timeout_minutes": 5}]}
    ledger_plan = plans.validate(raw).ledger_plan()
    assert json.loads(json.dumps(ledger_plan)) == ledger_plan
    assert set(ledger_plan) == {"plan_id", "tasks"}
    assert set(ledger_plan["tasks"][0]) == set(plans.LEDGER_FIELDS)
