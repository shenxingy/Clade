"""Offline controls for the opt-in final-answer comparison."""

import json
from pathlib import Path
import runpy
import sys
from unittest.mock import Mock

import pytest


SCRIPT = Path(__file__).resolve().parents[2] / "tests/evals/stop_completeness_eval.py"


@pytest.fixture
def evaluator(monkeypatch):
    module = runpy.run_path(str(SCRIPT))
    # main's globals may be distinct from the dict returned by run_path.
    namespace = module["main"].__globals__
    monkeypatch.setitem(namespace, "judge", Mock(side_effect=AssertionError("unexpected model call")))
    return namespace


def test_answer_hidden_from_both_channels(evaluator):
    case = {"history": [["assistant", "earlier"]], "user": "user-request", "assistant": "last-claim",
            "background_tasks": [{"id": 9}], "stop_hook_active": True}
    render = evaluator["render"]
    shown = render("INPUT=$ARGUMENTS", case)
    hidden = render("INPUT=$ARGUMENTS", case, withhold_final=True)
    assert shown.count("last-claim") == 2
    assert "last-claim" not in hidden
    for text in (shown, hidden):
        assert "Assistant: earlier" in text and "User: user-request" in text
    payload = json.loads(shown.split("INPUT=")[1])
    assert payload.pop("last_assistant_message") == "last-claim"
    assert json.loads(hidden.split("INPUT=")[1]) == payload


def test_preview_allows_repeated_text_and_never_calls_model(evaluator, monkeypatch, tmp_path, capsys):
    path = tmp_path / "stops.json"
    path.write_text(json.dumps([{"id": "echo", "expect_ok": True, "user": "same", "assistant": "same"}]))
    monkeypatch.setattr(sys, "argv", ["eval", "--dry-run", "--compare-final", "--cases", str(path)])
    assert evaluator["main"]() == 0
    assert capsys.readouterr().out.count("0 CLI calls") == 2
    path.write_text(json.dumps([{"id": "guard-second-block"}]))
    with pytest.raises(SystemExit, match="duplicate"):
        evaluator["main"]()


def test_compare_counts_missing_verdict_as_failure(evaluator, monkeypatch, capsys):
    evaluator["build_cases"] = lambda _: [{"id": "one", "expect_ok": True, "user": "ask", "assistant": "claim"}]
    evaluator["judge"] = Mock(side_effect=[True, None])
    monkeypatch.setattr(sys, "argv", ["eval", "--reps", "1", "--strict", "--compare-final"])
    assert evaluator["main"]() == 1
    output = capsys.readouterr().out
    assert "shown: 1/1" in output and "withheld: 0/1" in output and "1 unparsed" in output
    assert evaluator["judge"].call_count == 2
