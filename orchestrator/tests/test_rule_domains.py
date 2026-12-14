"""A free-form topic must not double as evidence of a rule's effectiveness."""
import json
import os
from pathlib import Path
import re
import subprocess

import pytest

CONFIG = Path(__file__).resolve().parents[2] / "configs"
LIB = CONFIG / "hooks/lib"


@pytest.fixture
def fixture(tmp_path):
    project = tmp_path / "work"
    home = tmp_path / "home"
    store = home / ".claude/corrections"
    store.mkdir(parents=True)
    project.mkdir()
    env = {**os.environ, "HOME": str(home), "CLAUDE_CONFIG_DIR": str(home / ".claude"),
           "CLAUDE_PROJECT_DIR": str(project), "XDG_RUNTIME_DIR": str(home)}
    for key in ("GIT_DIR", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"):
        env.pop(key, None)
    subprocess.run(["git", "init", "-q"], cwd=project, env=env, check=True)
    (project / "deploy.sh").touch()

    def run(*argv, text=""):
        return subprocess.run(["bash", *argv], input=text, env=env, cwd=project, capture_output=True,
                              text=True, timeout=20, check=True).stdout

    return run, project, store


def test_only_one_miss_for_matching_domain_and_topic(fixture):
    run, _, store = fixture
    prompt = "No, that is wrong, the packaging symlinks broke the build again"
    hook = CONFIG / "hooks/correction-detector.sh"
    (store / "rules.md").write_text(
        "- [2026-01-02] backend__packaging (edge-case): packaging symlinks broke the build again\n"
        "- [2026-01-02] cli__packaging (edge-case): check packaging symlinks\n"
        "- [2026-01-02] cli__other (edge-case): never discard metadata\n")
    context = run(hook, text=json.dumps({"prompt": prompt, "session_id": "trial-1"}))
    assert json.loads((store / "history.jsonl").read_text().splitlines()[-1])["domain"] == "cli"
    assert "cli__" in context
    expected = run("-c", 'source "$1/rule-utils.sh"; rule_hash "check packaging symlinks"', "test", LIB).strip()
    counts = json.loads((store / "rule-effectiveness.json").read_text())
    assert list(counts) == [expected]
    assert counts[expected]["misses"] == 1 and counts[expected]["hits"] == 0


def test_legacy_topics_and_classifier_agree(fixture):
    run, _, store = fixture
    categories = sorted(set(re.findall('DOMAIN="([a-z]+)"', (LIB / "domain-detect.sh").read_text())))
    fields = [v + "__file-layout" for v in categories] + ["backend", "windows-probe", "notreal__cli"]
    path = store / "rules.md"
    path.write_text("".join(f"- [2026-01-02] {f} (edge-case): rule text\n" for f in fields))
    script = '''source "$1/rule-utils.sh"; parse_rules "$2"
for i in "${!RULE_CATEGORIES[@]}"; do
    echo "${RULE_CATEGORIES[i]}|${RULE_TOPICS[i]}|${RULE_TEXTS[i]}"
done'''
    result = run("-c", script, "test", LIB, path).splitlines()
    assert result == [c + "|file-layout|rule text" for c in categories] + [
        "backend|backend|rule text", "unknown|windows-probe|rule text", "unknown|notreal__cli|rule text"]


def test_silence_is_not_a_hit(fixture):
    run, _, store = fixture
    (store / "rules.md").write_text("- [2026-01-02] frontend__render (edge-case): check the render\n")
    run(CONFIG / "scripts/session-scorecard.sh")
    counts = store / "rule-effectiveness.json"
    assert not counts.exists() or not json.loads(counts.read_text())


def test_learning_uses_explicit_metadata_or_unknown(fixture):
    run, project, _ = fixture
    directory = project / ".claude"
    directory.mkdir()
    (directory / "learnings.jsonl").write_text("".join(json.dumps(
        dict(content="Verify all package dependencies in " + key, confidence=92, type="tool", domain=key)
    ) + "\n" for key in ["backend", "not-a-domain"]))
    path = run("-c", '''source "$1/learning-to-rule.sh"; run_learning_promotion "$PWD"
clade_project_rules "$PWD"''', "test", CONFIG / "hooks").strip()
    source = Path(path).read_text()
    assert "backend__tooling (learning)" in source and "unknown__tooling (learning)" in source


@pytest.mark.parametrize(("text", "expected"), [
    ("不对，你看错了", False),
    ("不对，版本号校验还是失败了", True),
])
def test_unicode_requires_real_overlap(fixture, text, expected):
    run, _, store = fixture
    (store / "rules.md").write_text("- [2026-01-02] cli__version (edge-case): 核实版本号校验流程\n")
    run(CONFIG / "hooks/correction-detector.sh", text=json.dumps({"prompt": text, "session_id": "zh"}))
    evidence = store / "rule-effectiveness.json"
    assert bool(evidence.exists() and json.loads(evidence.read_text())) == expected


def test_contradictions_keep_exact_topics_separate(fixture):
    run, _, store = fixture
    rules = store / "rules.md"
    rules.write_text(
        "- [2026-01-01] legacy-a (edge-case): always rotate logs\n"
        "- [2026-01-02] legacy-b (edge-case): never rotate logs\n"
        "- [2026-01-03] cli__install (edge-case): always check paths\n"
        "- [2026-01-04] cli__export (edge-case): never check paths\n"
        "- [2026-01-05] cli__install (edge-case): never check paths\n")
    script = '''source "$1/contradiction-detect.sh"; detect_contradictions "$2"
printf '%s\\n' "${CONTRADICTIONS[@]}"'''
    assert run("-c", script, "test", LIB, rules).splitlines() == [
        "cli__install: [2026-01-03] vs [2026-01-05]"]
