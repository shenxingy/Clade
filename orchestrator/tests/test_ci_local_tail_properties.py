"""Property-based must-not tests for the failure lines ci-local adds to a
failed step's record (configs/scripts/ci_local_runner.py, step_tail).

tests/lib/ci-local-failure-lines.sh says what should happen to outputs somebody
wrote. This file says what must NOT happen, for outputs generated from labelled
pieces: the generator knows which lines are failures, so the expectation comes
from it and not from the patterns under test.

1. The kept lines are never changed. Whatever follows them, the record starts
   with exactly what it was before failure lines were added: the note, then the
   last `lines` lines of the output.
2. The block lists the failure lines above the kept lines and nothing else, in
   order: no passing line, no line from the kept window, and no `→` detail line
   unless it follows a listed line. It counts every one, shows at most
   FAILURE_LINES_SHOWN, cuts each to FAILURE_LINE_CHARS and carries no colour
   code.

What the consumer receives. ci-local.py stores step_tail's return as a failed
step's `output_tail`, and fast-run quotes the end of that in a worker's next
brief, so both properties read step_tail's return. The JSON record itself is
read end to end by the shell suite.

The last section keeps the mutations in the file: a copy of ci_local_runner.py
with one guard undone must make the search find a counterexample, and the same
search over the shipped module must find none.
"""

from __future__ import annotations

import importlib.util
import sys
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

import pytest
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


RUNNER = _load("clade_ci_local_tail_properties")


# ─── Labelled output ──────────────────────────────────────────────────────────
# Lower-case text cannot spell a failure shape: each shape needs an upper-case
# word (FAIL, AssertionError, Traceback), a mark (✗ ✕ ✖ × ✘) or `not ok` / `--- FAIL`
# at the start of the line, and the text is never placed there.
ALPHABET = "abcdefghijklmnopqrstuvwxyz0123456789 _-./:=()'中文"
SHORT = st.text(alphabet=ALPHABET, max_size=40)
LONG = st.text(alphabet=ALPHABET, min_size=150, max_size=300)
TEXT = st.one_of(SHORT, SHORT, SHORT, LONG)

FAILURES = {
    "shell": lambda i, t: f"  ✗ {i} {t}",
    "jest": lambda i, t: f"  ✕ {i} {t}",
    "node": lambda i, t: f"  ✖ {i} {t}",
    "vitest": lambda i, t: f"   × {i} {t}",
    "playwright": lambda i, t: f"  ✘  {i} {t}",
    "fail": lambda i, t: f"FAIL: {i} {t}",
    "failed": lambda i, t: f"FAILED {i} {t}",
    "tap": lambda i, t: f"not ok {i} - {t}",
    "go": lambda i, t: f"--- FAIL: {i} {t}",
    "assertion": lambda i, t: f"  {i} {t} AssertionError: {t}",
    "traceback": lambda i, t: f"Traceback (most recent call last): {i}",
}
OTHERS = {
    "pass": lambda i, t: f"  ✓ {i} {t}",
    "passed, named after a failure": lambda i, t: f"tests/a.py::t{i}[AssertionError {t}] PASSED [ 15%]",
    "log": lambda i, t: f"log {i} {t}",
    "detail": lambda i, t: f"    → {i} {t}",
}
RED, OFF = "\x1b[0;31m", "\x1b[0m"


@dataclass(frozen=True)
class Line:
    raw: str        # as the step printed it, colour codes included
    plain: str      # as a reader sees it
    failure: bool
    detail: bool


def _line(i: int, kind: str, text: str, colour: int) -> Line:
    plain = (FAILURES.get(kind) or OTHERS[kind])(i, text)
    if colour == 1:     # the whole line, as some runners print it
        raw = f"{RED}{plain}{OFF}"
    elif colour == 2:   # only the mark, as the shell suites here print it
        lead = len(plain) - len(plain.lstrip())
        raw = f"{plain[:lead]}{RED}{plain[lead]}{OFF}{plain[lead + 1:]}"
    else:
        raw = plain
    return Line(raw, plain, kind in FAILURES, kind == "detail")


KIND = st.one_of(st.sampled_from(sorted(OTHERS)), st.sampled_from(sorted(FAILURES)))


@st.composite
def outputs(draw) -> tuple[str, list[Line], int]:
    # The length is drawn first: a plain st.lists averages about five elements,
    # and a search over those almost never holds more failures above the kept
    # lines than the cap, so the cap went unchecked.
    count = draw(st.integers(0, 80))
    specs = draw(st.lists(st.tuples(KIND, TEXT, st.integers(0, 2)), min_size=count, max_size=count))
    keep = draw(st.integers(1, 50))
    note = draw(st.sampled_from(["", 'ci-local: step "x" ran without the npm prefix']))
    return note, [_line(i, *spec) for i, spec in enumerate(specs)], keep


def _expected(above: list[Line]) -> list[str]:
    """The lines the block must list: each failure, and each detail line under one."""
    listed: list[str] = []
    previous_listed = False
    for line in above:
        previous_listed = line.failure or (line.detail and previous_listed)
        if previous_listed:
            listed.append(line.plain.rstrip()[:160])
    return listed


# ─── Properties ───────────────────────────────────────────────────────────────

def assert_record_holds(mod: ModuleType, case: tuple[str, list[Line], int]) -> None:
    note, lines, keep = case
    output = "".join(line.raw + "\n" for line in lines)
    record = mod.step_tail(note, output, keep)

    # 1. What the record was before this change, character for character, comes first.
    before = "\n".join(filter(None, [note, "\n".join(output.splitlines()[-keep:])]))
    assert record.startswith(before), f"the kept lines changed:\n  before: {before!r}\n  now:    {record!r}"
    block = record[len(before):]
    if block and before:
        assert block.startswith("\n"), f"the block is glued to the kept lines: {record!r}"
        block = block[1:]

    # 2. The block is exactly the failure lines above the kept ones.
    want = _expected(lines[:max(0, len(lines) - keep)])
    if not want:
        assert block == "", f"lines added with no failure above the kept {keep}: {block!r}"
        return
    got = block.split("\n")
    shown = want[:mod.FAILURE_LINES_SHOWN]
    assert got[0].startswith("ci-local: ") and f" {len(want)} line(s) " in got[0], (
        f"the block's first line does not count {len(want)}: {got[0]!r}")
    assert got[1:1 + len(shown)] == shown, f"the block lists the wrong lines:\n  want: {shown!r}\n  got:  {got[1:]!r}"
    rest = got[1 + len(shown):]
    if len(want) > len(shown):
        assert len(rest) == 1 and f" {len(want) - len(shown)} more " in rest[0], f"the rest is not counted: {rest!r}"
    else:
        assert rest == [], f"lines after the listed ones: {rest!r}"
    assert "\x1b" not in block, f"a colour code reached the record: {block!r}"


PROPERTY_SETTINGS = settings(
    max_examples=300,
    deadline=None,          # a loaded shared host is not a performance regression
    database=None,          # no .hypothesis/ directory in the tree
    print_blob=True,        # a failure prints the @reproduce_failure line to pin
    suppress_health_check=[HealthCheck.too_slow],
)


@PROPERTY_SETTINGS
@given(outputs())
def test_a_record_keeps_its_lines_and_lists_only_the_failures_above_them(case) -> None:
    assert_record_holds(RUNNER, case)


def test_the_generator_reaches_every_branch() -> None:
    """A property over outputs that never hold a failure above the kept lines,
    or never more than the cap, says nothing about the block."""
    seen = {"none": 0, "some": 0, "over_cap": 0, "detail": 0}

    @settings(max_examples=300, phases=[Phase.generate], derandomize=True, database=None,
              deadline=None, suppress_health_check=list(HealthCheck))
    @given(outputs())
    def survey(case) -> None:
        _, lines, keep = case
        want = _expected(lines[:max(0, len(lines) - keep)])
        seen["none"] += not want
        seen["some"] += 0 < len(want) <= RUNNER.FAILURE_LINES_SHOWN
        seen["over_cap"] += len(want) > RUNNER.FAILURE_LINES_SHOWN
        seen["detail"] += any(line.detail for line in lines)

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
    @given(outputs())
    def search(case) -> None:
        assert_record_holds(mod, case)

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
    ("the block dropped",
     'return "\\n".join(filter(None, [note, "\\n".join(kept), "\\n".join(footer)]))',
     'return "\\n".join(filter(None, [note, "\\n".join(kept)]))'),
    ("the block put before the kept lines",
     'return "\\n".join(filter(None, [note, "\\n".join(kept), "\\n".join(footer)]))',
     'return "\\n".join(filter(None, [note, "\\n".join(footer), "\\n".join(kept)]))'),
    ("colour codes left in", 'line = _ANSI.sub("", raw).rstrip()', 'line = raw.rstrip()'),
    ("the detail line under a failure ignored",
     "if failed or (after_failure and FAILURE_DETAIL.match(line)):", "if failed:"),
    ("a passed test's name read as a failure", " and not PASSED_TEST.search(line)\n", "\n"),
    ("a detail line under a passing line listed",
     "        else:\n            after_failure = False", "        else:\n            pass"),
    ("the kept lines searched too",
     "found = failure_lines(every[:len(every) - len(kept)])", "found = failure_lines(every)"),
    ("no cut of a long line", "found.append(line[:FAILURE_LINE_CHARS])", "found.append(line)"),
    ("no cap on the lines shown", "footer.extend(found[:FAILURE_LINES_SHOWN])", "footer.extend(found)"),
    ("Jest's ✕ not a failure", "[✗✕✖]", "[✗✖]"),
    ("node's ✖ not a failure", "[✗✕✖]", "[✗✕]"),
    ("a bare FAIL not a failure", "|FAIL(?:ED)?\\b|", "|FAILED\\b|"),
    ("TAP's not ok not a failure", "|not ok\\b|", "|"),
    ("go's --- FAIL not a failure", '|--- FAIL\\b)"', ')"'),
    ("AssertionError not a failure", "|AssertionError|Traceback", "|Traceback"),
    ("a traceback not a failure", '|Traceback \\(most recent call last\\)")', '")'),
]


@pytest.mark.parametrize("anchor, replacement", [(a, r) for _, a, r in MUTATIONS],
                         ids=[name for name, _, _ in MUTATIONS])
def test_undoing_a_guard_turns_the_property_red(anchor: str, replacement: str) -> None:
    source = RUNNER_PATH.read_text(encoding="utf-8")
    assert source.count(anchor) == 1, f"the anchor no longer matches exactly once: {anchor!r}"
    mod = _load(f"clade_ci_local_tail_mutant_{abs(hash(anchor))}", source.replace(anchor, replacement))
    assert _finds_counterexample(mod), "the property still holds with this guard undone"
