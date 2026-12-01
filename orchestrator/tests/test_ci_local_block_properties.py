"""Property-based must-not test for the script ci-local runs from a `run: |` or
`run: >` block (configs/scripts/ci_local_runner.py, block_text).

What must NOT happen: the script a step runs differs from the value YAML reads
from the same lines. Until 2026-11-30 ci-local.py read `run: >-` as the plain
value `>-` and ran it; to bash that is a redirect into a file named `-`, which
exits 0, so every folded step passed without running. A private repository's
Android gate, red on every hosted run since 2026-09-16, read green in 1.3 s.

The oracle is PyYAML, the YAML 1.1 parser this repository's tests already pin
(requirements-dev.txt). Its folding of a block scalar is the YAML spec's, which
GitHub's parser follows: a break between two lines that start without a space
becomes one space, a break before blank lines is dropped and each blank line
stays a newline, and a more-indented line keeps the breaks on both sides.

What the consumer receives. ci-local.py stores block_text's return as the
step's `run` and hands it to bash. tests/lib/ci-local-folded.sh reads the same
thing end to end, through a workflow file and a run.

The last section keeps the mutations in the file: a copy of ci_local_runner.py
with one rule undone must make the search find a counterexample, and the same
search over the shipped module must find none.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest
import yaml
from hypothesis import HealthCheck, Phase, given, settings
from hypothesis import strategies as st

RUNNER_PATH = Path(__file__).resolve().parents[2] / "configs" / "scripts" / "ci_local_runner.py"


# ─── Loading ──────────────────────────────────────────────────────────────────

def _load(name: str, source: str | None = None) -> ModuleType:
    """Load ci_local_runner.py, or a mutated copy of its source, as its own module.

    Registered in sys.modules before exec because @dataclass resolves the
    module by cls.__module__.
    """
    spec = importlib.util.spec_from_loader(name, loader=None)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    mod.__file__ = str(RUNNER_PATH)
    sys.modules[name] = mod
    code = source if source is not None else RUNNER_PATH.read_text(encoding="utf-8")
    exec(compile(code, str(RUNNER_PATH), "exec"), mod.__dict__)
    return mod


RUNNER = _load("clade_ci_local_block_properties")


# ─── Generated blocks ─────────────────────────────────────────────────────────
# A line is blank (only spaces, up to the block's indent), normal (text at the
# block's indent) or more-indented (one to three spaces deeper). The first
# non-blank line is normal: YAML takes the block's indent from it. A line never
# holds only spaces past the indent, which YAML keeps as content and
# block_text, like the dedent before it, reads as blank; no script relies on it.
WORD = st.text(alphabet="abcxyz019 -_'\"#:|>${}()=/.", min_size=1, max_size=12).filter(
    lambda s: not s[0].isspace() and not s[-1].isspace())
KIND = st.sampled_from(["blank", "normal", "normal", "more"])
INDICATORS = [">", ">-", ">+", "|", "|-", "|+"]


@st.composite
def blocks(draw):
    indent = draw(st.integers(min_value=2, max_value=12))
    first = " " * indent + draw(WORD)
    lines = [first]
    for kind in draw(st.lists(KIND, max_size=9)):
        if kind == "blank":
            lines.append(" " * draw(st.integers(min_value=0, max_value=indent)))
        elif kind == "normal":
            lines.append(" " * indent + draw(WORD))
        else:
            lines.append(" " * (indent + draw(st.integers(min_value=1, max_value=3))) + draw(WORD))
    leading = [""] * draw(st.integers(min_value=0, max_value=2))
    return draw(st.sampled_from(INDICATORS)), leading + lines


def yaml_value(indicator: str, lines: list[str]) -> str:
    """What a YAML parser reads for `run:` written with these lines under it."""
    doc = "run: " + indicator + "\n" + "\n".join(lines) + "\n"
    return yaml.safe_load(doc)["run"]


def assert_block_holds(mod: ModuleType, case) -> None:
    indicator, lines = case
    want = yaml_value(indicator, lines).strip("\n")
    got = mod.block_text(lines, indicator.startswith(">"))
    assert got == want, f"run: {indicator} over {lines!r}\n  YAML: {want!r}\n  ran:  {got!r}"


PROPERTY_SETTINGS = settings(
    max_examples=400,
    deadline=None,          # a loaded shared host is not a performance regression
    database=None,          # no .hypothesis/ directory in the tree
    print_blob=True,        # a failure prints the @reproduce_failure line to pin
    suppress_health_check=[HealthCheck.too_slow],
)


@PROPERTY_SETTINGS
@given(blocks())
def test_a_run_block_runs_what_yaml_reads(case) -> None:
    assert_block_holds(RUNNER, case)


def test_the_generator_reaches_every_branch() -> None:
    """A property over blocks that never fold two lines, never hold a blank or
    more-indented line between them, or are never literal, says nothing."""
    seen = {"folded": 0, "literal": 0, "joined": 0, "blank_between": 0, "more_between": 0}

    @settings(max_examples=300, phases=[Phase.generate], derandomize=True, database=None,
              deadline=None, suppress_health_check=list(HealthCheck))
    @given(blocks())
    def survey(case) -> None:
        indicator, lines = case
        folded = indicator.startswith(">")
        seen["folded" if folded else "literal"] += 1
        pad = min(len(ln) - len(ln.lstrip()) for ln in lines if ln.strip())
        # One letter a line: b(lank), n(ormal), m(ore-indented).
        body = "".join("b" if not ln.strip() else "m" if len(ln) - len(ln.lstrip()) > pad else "n"
                       for ln in lines).strip("b")
        seen["joined"] += folded and "nn" in body
        seen["blank_between"] += folded and re.search(r"nb+n", body) is not None
        seen["more_between"] += folded and ("nm" in body or "mn" in body)

    survey()
    # Each branch in at least a tenth of the examples, not merely once.
    assert all(n >= 30 for n in seen.values()), seen


# ─── Mutations: the property must be able to go red ──────────────────────────
# A search that stops at the first counterexample, generate phase only and
# derandomized, so a mutation run is the same run every time: a mutation test
# must not itself be flaky.
SEARCH_BUDGET = 600


def _finds_counterexample(mod: ModuleType) -> bool:
    @settings(max_examples=SEARCH_BUDGET, phases=[Phase.generate], derandomize=True, database=None,
              deadline=None, suppress_health_check=list(HealthCheck))
    @given(blocks())
    def search(case) -> None:
        assert_block_holds(mod, case)

    try:
        search()
    except AssertionError:
        return True
    return False


def test_the_search_reports_nothing_on_the_shipped_module() -> None:
    """The negative control: without it every mutation below could pass because
    the search fires on anything."""
    assert not _finds_counterexample(RUNNER)


MUTATIONS = [
    ("no fold at all", "    if not folded:\n        return text", "    if True:\n        return text"),
    ("a fold of every break, the more-indented ones too",
     "plain = not last[:1].isspace() and not line[:1].isspace()", "plain = True"),
    ("a more-indented line folded into the line after it",
     "plain = not last[:1].isspace() and not line[:1].isspace()", "plain = not line[:1].isspace()"),
    ("a more-indented line folded into the line before it",
     "plain = not last[:1].isspace() and not line[:1].isspace()", "plain = not last[:1].isspace()"),
    ("a blank line read as a space",
     'out += (gap or " ") if plain else "\\n" + gap', 'out += " " if plain else "\\n" + gap'),
    ("blank lines collapsed into one", 'gap += "\\n"', 'gap = "\\n"'),
    ("the break kept before blank lines",
     'out += (gap or " ") if plain else "\\n" + gap', 'out += ("\\n" + gap if gap else " ") if plain else "\\n" + gap'),
    ("no dedent", "text = \"\\n\".join(ln[pad:] if ln.strip() else \"\" for ln in lines).strip(\"\\n\")",
     "text = \"\\n\".join(ln if ln.strip() else \"\" for ln in lines).strip(\"\\n\")"),
]


@pytest.mark.parametrize("anchor, replacement", [(a, r) for _, a, r in MUTATIONS],
                         ids=[name for name, _, _ in MUTATIONS])
def test_undoing_a_rule_turns_the_property_red(anchor: str, replacement: str) -> None:
    source = RUNNER_PATH.read_text(encoding="utf-8")
    assert source.count(anchor) == 1, f"the anchor no longer matches exactly once: {anchor!r}"
    mod = _load(f"clade_ci_local_block_mutant_{abs(hash(anchor))}", source.replace(anchor, replacement))
    assert _finds_counterexample(mod), "the property still holds with this rule undone"
