"""Exercise the correction replay as a CLI without touching a real profile."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

CLI = Path(__file__).resolve().parents[2] / "tests/evals/correction_eval.py"


def run(root, rows, expected=0):
    corpus = root / "sample.jsonl"
    corpus.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))
    history = root / ".claude/corrections"
    history.mkdir(parents=True)
    marker = history / "history.jsonl"
    marker.write_text("unchanged\n")
    env = dict(os.environ, HOME=str(root), CLAUDE_PROJECT_DIR=str(root),
               CLADE_WORKER_TASK_ID="parent", CP_SHADOW_DIR=str(root / "shadows"))
    before = set(root.rglob("*"))
    proc = subprocess.run([sys.executable, "-I", str(CLI), str(corpus)], cwd=root,
                          env=env, capture_output=True, text=True, timeout=30)
    assert proc.returncode == expected, proc.stderr
    assert marker.read_text() == "unchanged\n" and set(root.rglob("*")) == before
    assert "private-sample" not in proc.stdout + proc.stderr
    assert str(root) not in proc.stdout + proc.stderr
    return json.loads(proc.stdout)


def test_replay_real_hook_in_a_disposable_profile(tmp_path):
    # Deliberately include a missed complaint and a false fire in a new task.
    rows = [
        {"prompt": "你理解错了，private-sample 应该保留。", "correction": True},
        {"prompt": "Wrong, put back the private-sample filter.", "correction": True},
        {"prompt": "新项目不要用这个字体。", "correction": False},
        {"prompt": "界面上的按钮应该留在原来的位置。", "correction": True},
        {"prompt": "这个做法对不对？", "correction": False},
    ]
    result = run(tmp_path, rows)
    assert result["counts"] == {"tp": 2, "fp": 1, "fn": 1, "tn": 1}
    assert result["precision"] == result["recall"] == pytest.approx(2 / 3)


def test_unknown_denominator_is_not_zero(tmp_path):
    result = run(tmp_path, [{"prompt": "Please continue", "correction": False}])
    assert result["counts"]["tn"] == 1
    assert result["precision"] is None and result["recall"] is None


@pytest.mark.parametrize("rows", [
    [], [None], [{"prompt": "private-sample", "correction": 1}],
    [{"prompt": "", "correction": True}],
    [{"prompt": "private-sample\u0000", "correction": False}],
    [{"prompt": "private-sample", "correction": False}] * 2,
    [{"prompt": "private-sample", "correction": True},
     {"prompt": "private-sample", "correction": False}],
])
def test_bad_labels_cannot_change_the_denominator(tmp_path, rows):
    assert run(tmp_path, rows, expected=2)["status"] == "invalid"


@pytest.mark.parametrize("contents", [
    '{"prompt":"private-sample","correction":true,"correction":false}',
    '{"prompt":"private-sample","correction":',
])
def test_malformed_json_never_echoed(tmp_path, contents):
    corpus = tmp_path / "private-sample.jsonl"
    corpus.write_text(contents)
    proc = subprocess.run([sys.executable, "-I", str(CLI), str(corpus)],
                          capture_output=True, text=True, timeout=10)
    assert proc.returncode == 2
    assert proc.stderr == "" and json.loads(proc.stdout) == {"status": "invalid"}


def test_missing_dependency_is_not_a_true_negative(tmp_path):
    corpus = tmp_path / "private-sample.jsonl"
    corpus.write_text('{"prompt":"private-sample","correction":false}')
    proc = subprocess.run([sys.executable, "-I", str(CLI), str(corpus)],
                          env=dict(os.environ, PATH=str(tmp_path)),
                          capture_output=True, text=True, timeout=10)
    assert proc.returncode == 1
    assert proc.stderr == "" and json.loads(proc.stdout) == {"status": "detector_error"}
