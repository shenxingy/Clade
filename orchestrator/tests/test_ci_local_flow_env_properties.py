"""Property-based must-not test for the env ci-local reads from one line,
`env: { NAME: value }` (configs/scripts/ci_local_runner.py, read_flow_env).

What must NOT happen: read_flow_env says it read the line, and the env it hands
over differs from the one YAML reads there. Until 2026-12-23 a step's one-line
env was dropped whole; the step then declared no secret and was planned to run
on the login of the machine ci-local runs on. Refusing a line is safe, because
ci-local.py reports that job unproven, so the property is one-sided and a second
test holds the reader to the lines it must read.

The oracle is PyYAML's BaseLoader, which returns every scalar as its text.
tests/lib/ci-local-flow-env.sh reads the same thing end to end, through workflow
files and a run. The last test undoes one rule at a time in a copy of the module
and requires the same search to find a counterexample.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest
import yaml
from hypothesis import HealthCheck, Phase, given, settings
from hypothesis import strategies as st

RUNNER_PATH = Path(__file__).resolve().parents[2] / "configs" / "scripts" / "ci_local_runner.py"


def _load(name: str, source: str | None = None) -> ModuleType:
    """Load ci_local_runner.py, or a mutated copy of its source, as its own module."""
    spec = importlib.util.spec_from_loader(name, loader=None)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    mod.__file__ = str(RUNNER_PATH)
    sys.modules[name] = mod            # @dataclass resolves the module by name
    code = source if source is not None else RUNNER_PATH.read_text(encoding="utf-8")
    exec(compile(code, str(RUNNER_PATH), "exec"), mod.__dict__)
    return mod


RUNNER = _load("clade_ci_local_flow_env_properties")

# A name, then pieces of a value in any order: the search meets braces in quotes,
# quotes that never close, comments, missing commas and text after the brace.
NAME = st.sampled_from(["A: ", "B: ", "C : ", "'A': ", '"B": ', '"B":', "A:", "A", "- A: ", ""])
PIECE = st.sampled_from([
    "a", "x y", "1.0", "null", "http://h/p", "${{ github.token }}", "'x, y'", '"{z}"', '"a\\tb"',
    "a #b", "x y #b", "a:", "x y:", "a: b",
    "''", "'", '"', '\\"', "\\", " ", " #", "#", ":", ": ", ", ", ",", "{", "}", "[", "]",
    "-", "~", "&", "*", "!", "|", "@", "%", "=", "$", "?",
])
ENTRY = st.tuples(NAME, st.lists(PIECE, max_size=3)).map(lambda e: e[0] + "".join(e[1]))
MESSY = st.tuples(st.lists(ENTRY, max_size=3), st.sampled_from(["}", " }", ",}", "} # n", "} x", "}#", ""])
                  ).map(lambda t: "{" + ", ".join(t[0]) + t[1])


def yaml_env(text: str) -> object:
    """What YAML reads as the value of `env: <text>`, or None if it refuses."""
    try:
        return yaml.load(f"env: {text}\n", Loader=yaml.BaseLoader)["env"]
    except yaml.YAMLError:
        return None


def disagreement(runner: ModuleType, text: str) -> str:
    env: dict[str, str] = {}
    if not runner.read_flow_env(text, env):
        return "" if not env else f"refused {text!r} but left {env!r}"
    wanted = yaml_env(text)
    return "" if env == wanted else f"{text!r}: read {env!r}, YAML reads {wanted!r}"


def search(runner: ModuleType, examples: int) -> None:
    @settings(max_examples=examples, deadline=None, database=None, derandomize=True,
              phases=(Phase.explicit, Phase.generate),
              suppress_health_check=list(HealthCheck))
    @given(MESSY)
    def agrees(text: str) -> None:
        assert not disagreement(runner, text), disagreement(runner, text)
    agrees()


def test_what_it_reads_is_what_yaml_reads() -> None:
    search(RUNNER, 6000)


# ─── The lines it must read ───────────────────────────────────────────────────
VALUE = st.text(alphabet="abz019 ,:{}[]#'\"\\/&*!|>%@`$-", max_size=14)


@settings(max_examples=400, deadline=None, database=None, derandomize=True)
@given(st.dictionaries(st.sampled_from(["A", "B_C", "_d", "E9"]), VALUE, max_size=4), st.booleans())
def test_any_quoted_value_is_read(env: dict[str, str], single: bool) -> None:
    def quoted(v: str) -> str:
        if single:
            return "'" + v.replace("'", "''") + "'"
        return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'
    text = "{ " + ", ".join(f"{k}: {quoted(v)}" for k, v in env.items()) + " }  # note"
    got: dict[str, str] = {}
    assert RUNNER.read_flow_env(text, got), text
    assert got == env == yaml_env(text)


# ─── Mutations ────────────────────────────────────────────────────────────────
MUTATIONS = {
    "a plain value stopping at a comment": (r"| +(?=[\w./+$=~@%-])", r"| +#?(?=[\w./+$=~@%-])"),
    "a colon that ends a word being a key's": (r"|:(?=[\w/])", r"|:"),
    "only escapes it decodes": (r"""\\["\\/]""", r"""\\["\\/t]"""),
    "nothing after the closing brace": ("while not _FLOW_END.fullmatch(text, at):",
                                        "while not _FLOW_END.match(text, at):"),
}


@pytest.mark.parametrize("name", MUTATIONS)
def test_without_the_rule_the_search_fails(name: str) -> None:
    source = RUNNER_PATH.read_text(encoding="utf-8")
    anchor, replacement = MUTATIONS[name]
    assert source.count(anchor) == 1, f"anchor of {name!r} matches {source.count(anchor)} times"
    slug = "".join(c if c.isalnum() else "_" for c in name)
    mutant = _load(f"clade_ci_local_flow_env_{slug}", source.replace(anchor, replacement))
    with pytest.raises(AssertionError):
        search(mutant, 6000)
