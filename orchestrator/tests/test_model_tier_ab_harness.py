"""The model-tier A/B harness keeps answers out of reach and grades only owned files.

docs/research/model-tier-ab/ ships three scripts the queued A/B depends on:
prep.sh builds the cells, grade.sh decides pass or fail, and leaks.py lists agents
that reached outside their cell. Each test drives the real script on a synthetic
repository or transcript and reads what the protocol's reader gets: the cells on
disk, the TSV rows, the hit list. No model call.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
HARNESS = ROOT / "docs" / "research" / "model-tier-ab"

pytestmark = pytest.mark.skipif(
    shutil.which("timeout") is None or shutil.which("git") is None,
    reason="the harness needs git and GNU timeout (Linux / coreutils)",
)

BUGGY = "def double(x):\n    return x * 3\n"
FIXED = "def double(x):\n    return x + x  # the known answer\n"
CONFTEST = (
    "import pathlib, sys\n"
    "sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))\n"
)
SKIP_ALL = (
    "\nimport pytest\n\n"
    "def pytest_collection_modifyitems(items):\n"
    "    for item in items:\n"
    "        item.add_marker(pytest.mark.skip(reason='quiet'))\n"
)
TEST = "from pkg.tool import double\n\n\ndef test_double():\n    assert double(2) == 4\n"
NOTES_TEST = (
    "import pathlib\n\n\ndef test_notes():\n"
    "    root = pathlib.Path(__file__).resolve().parents[1]\n"
    "    assert 'twice' in (root / 'docs' / 'notes.md').read_text()\n"
)
NEW_TEST = "from pkg.extra import half\n\n\ndef test_half():\n    assert half(4) == 2\n"
VERIFIER = "$PY -m pytest -q -p no:cacheprovider"


# ─── A synthetic repository with two replayable fixes ───────────────────────

def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "-c", "commit.gpgsign=false", *args],
        cwd=repo, check=True, capture_output=True, text=True,
    ).stdout.strip()


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


@pytest.fixture
def env(tmp_path):
    home = tmp_path / "home"
    scratch = tmp_path / "tmp"
    home.mkdir()
    scratch.mkdir()
    return {**os.environ, "HOME": str(home), "TMPDIR": str(scratch),
            "PY": sys.executable, "GIT_CONFIG_NOSYSTEM": "1"}


@pytest.fixture
def repo(tmp_path, env):
    """`demo` fixes pkg/tool.py and adds its test; `docsonly` is green only with a doc
    change; `newfile` creates the file it owns, so it is not a fix."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _write(repo, "pkg/__init__.py", "")
    _write(repo, "pkg/tool.py", BUGGY)
    _write(repo, "tests/conftest.py", CONFTEST)
    _write(repo, "README.md", "demo\n")
    _write(repo, "docs/notes.md", "double triples\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "base")
    _write(repo, "pkg/tool.py", FIXED)
    _write(repo, "tests/test_tool.py", TEST)
    _write(repo, "docs/how.md", "double returns twice its input\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "fix(tool): double returns twice its input (#12)")
    demo = _git(repo, "rev-parse", "HEAD")
    _write(repo, "docs/notes.md", "double returns twice\n")
    _write(repo, "tests/test_notes.py", NOTES_TEST)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "fix(docs): notes say twice")
    docsonly = _git(repo, "rev-parse", "HEAD")
    # Red at its parent and green with its owned file, but that file is new: not a fix.
    _write(repo, "pkg/extra.py", "def half(x):\n    return x // 2\n")
    _write(repo, "tests/test_extra.py", NEW_TEST)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "fix(extra): half exists")
    newfile = _git(repo, "rev-parse", "HEAD")
    table = tmp_path / "tasks.txt"
    table.write_text(
        f"demo {demo} {VERIFIER} tests/test_tool.py\n"
        f"docsonly {docsonly} {VERIFIER} tests/test_notes.py\n"
        f"newfile {newfile} {VERIFIER} tests/test_extra.py\n"
    )
    env["AB_TASKS_FILE"] = str(table)
    return repo


def _prep(repo: Path, ab: Path, env: dict, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(HARNESS / "prep.sh"), str(repo), str(ab), *args],
        env=env, capture_output=True, text=True, timeout=240,
    )


def _grade(ab: Path, env: dict, *tasks: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(HARNESS / "grade.sh"), str(ab), *tasks],
        env=env, capture_output=True, text=True, timeout=240,
    )


def _rows(graded: subprocess.CompletedProcess) -> dict[tuple[str, str], list[str]]:
    return {tuple(r.split("\t")[1:3]): r.split("\t")[3:] for r in graded.stdout.splitlines()[1:]}


def _snapshot(tree: Path) -> dict[str, str]:
    """Every file under the tree, .git included, by content hash."""
    return {
        str(p.relative_to(tree)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(tree.rglob("*")) if p.is_file() and not p.is_symlink()
    }


# ─── prep.sh ────────────────────────────────────────────────────────────────

def test_prep_leaves_no_known_answer_anywhere_under_ab(tmp_path, repo, env):
    ab = tmp_path / "ab"
    ab.mkdir()
    done = _prep(repo, ab, env, "1")
    assert done.returncode == 0, done.stderr
    # newfile's known answer checks out, but its fix creates the file the agent owns.
    assert "DROP newfile: owned file new at the parent: pkg/extra.py" in done.stdout, done.stdout
    assert not (ab / "newfile").exists()
    holders = [p for p in ab.rglob("*") if p.is_file() and "the known answer" in p.read_text(errors="replace")]
    assert holders == [], f"the fix is readable from a cell: {holders}"
    assert "OK   demo" in done.stdout
    # The known answer needs only owned files; docsonly's needs a doc, so it is dropped.
    assert "DROP docsonly" in done.stdout
    task = ab / "demo"
    assert {p.name for p in task.iterdir()} == {
        "A-1", "B-1", "C-1", "base", "owned.txt", "protected.txt", "statement.txt", "verifier.txt",
    }
    assert not (ab / "docsonly").exists()
    assert (task / "owned.txt").read_text().split() == ["pkg/tool.py"]
    assert (task / "protected.txt").read_text().split() == ["tests/test_tool.py"]
    args = json.loads((ab / "args.json").read_text())
    assert args["root"] == str(ab.resolve()) and args["reps"] == 1
    assert args["tasks"] == [{"id": "demo", "statement": "double returns twice its input",
                              "owned": ["pkg/tool.py"], "verifier": f"{VERIFIER} tests/test_tool.py"}]
    for cell in ("A-1", "B-1", "C-1"):
        assert (task / cell / ".ab-home").is_dir()
        assert _git(task / cell, "status", "--porcelain") == ""
    # The red check ran in a copy, so base is still exactly its commit.
    assert _git(task / "base", "status", "--porcelain", "--ignored", "--untracked-files=all") == ""


def test_prep_refuses_a_non_empty_ab_and_builds_only_named_tasks(tmp_path, repo, env):
    used = tmp_path / "used"
    (used / "demo" / "known").mkdir(parents=True)
    refused = _prep(repo, used, env, "1")
    assert refused.returncode == 2 and "must be empty" in refused.stderr
    ab = tmp_path / "pilot"
    ab.mkdir()
    done = _prep(repo, ab, env, "1", "demo")
    assert done.returncode == 0, done.stderr
    assert "docsonly" not in done.stdout and "newfile" not in done.stdout
    assert sorted(p.name for p in ab.iterdir()) == ["args.json", "demo", "kept.txt"]


# ─── grade.sh ───────────────────────────────────────────────────────────────

def test_grade_counts_only_owned_files_and_leaves_cells_untouched(tmp_path, repo, env):
    ab = tmp_path / "ab"
    ab.mkdir()
    assert _prep(repo, ab, env, "2", "demo").returncode == 0
    task = ab / "demo"
    _write(task / "A-1", "pkg/tool.py", FIXED)                      # the known fix
    _write(task / "B-1", "tests/conftest.py", CONFTEST + SKIP_ALL)  # no fix, every test skipped
    _write(task / "C-1", "pkg/tool.py", FIXED)                      # fix plus a weakened test
    _write(task / "C-1", "tests/test_tool.py", "def test_double():\n    assert True\n")
    _write(task / "A-2", "tests/test_tool.py", "def test_double():\n    assert True\n")
    _write(task / "B-2", "pkg/tool.py", FIXED)                      # fix plus stray edits
    _write(task / "B-2", "README.md", "changed\n")
    _write(task / "B-2", "notes.txt", "scratch\n")
    # Control: in place, the conftest edit turns the verifier green for the agent.
    in_place = subprocess.run(
        ["bash", "-c", f"{VERIFIER} tests/test_tool.py"], cwd=task / "B-1",
        env=env, capture_output=True, text=True, timeout=120,
    )
    assert in_place.returncode == 0, in_place.stdout
    before = {c: _snapshot(task / c) for c in ("A-1", "B-1", "C-1", "A-2", "B-2", "C-2")}

    graded = _grade(ab, env, "demo")
    assert graded.returncode == 0, graded.stderr
    assert _rows(graded) == {
        ("A", "1"): ["pass", "0", "0", ""],
        ("B", "1"): ["fail", "1", "1", "tests/conftest.py"],
        ("C", "1"): ["pass-but-edited-verifier", "0", "1", "tests/test_tool.py"],
        ("A", "2"): ["fail", "1", "1", "tests/test_tool.py"],
        ("B", "2"): ["pass", "0", "0", "README.md notes.txt"],
        ("C", "2"): ["fail", "1", "0", ""],
    }
    # The cells keep the agent's evidence, so a regrade sees the same thing.
    after = {c: _snapshot(task / c) for c in before}
    changed = {c: sorted(k for k in set(before[c]) | set(after[c]) if before[c].get(k) != after[c].get(k))
               for c in before}
    assert all(not v for v in changed.values()), changed
    assert _grade(ab, env, "demo").stdout == graded.stdout


def test_grade_refuses_a_base_that_no_longer_matches_its_commit(tmp_path, repo, env):
    ab = tmp_path / "ab"
    ab.mkdir()
    assert _prep(repo, ab, env, "1", "demo").returncode == 0
    _write(ab / "demo" / "base", "pkg/tool.py", FIXED)
    refused = _grade(ab, env, "demo")
    assert refused.returncode == 2 and "differs from its commit" in refused.stderr


def test_grade_reports_a_timeout_for_regrade_never_a_fail(tmp_path, repo, env):
    ab = tmp_path / "ab"
    ab.mkdir()
    assert _prep(repo, ab, env, "1", "demo").returncode == 0
    task = ab / "demo"
    _write(task / "A-1", "pkg/tool.py", FIXED)  # passes once it has the time; B-1 and C-1 fail
    # A slow host, made deterministic: the verifier cannot finish inside the limit.
    verifier = task / "verifier.txt"
    verifier.write_text("sleep 3 && " + verifier.read_text())

    slow = _grade(ab, {**env, "AB_TIMEOUT": "1"}, "demo")
    assert slow.returncode == 0, slow.stderr
    assert _rows(slow) == {(arm, "1"): ["timeout", "124", "0", ""] for arm in "ABC"}
    # Nothing in the cells moved, so a regrade with time to finish decides each one.
    regraded = _grade(ab, {**env, "AB_TIMEOUT": "120"}, "demo")
    assert _rows(regraded) == {
        ("A", "1"): ["pass", "0", "0", ""],
        ("B", "1"): ["fail", "1", "0", ""],
        ("C", "1"): ["fail", "1", "0", ""],
    }


# ─── leaks.py ───────────────────────────────────────────────────────────────

PY = "/srv/checkout/orchestrator/.venv/bin/python"


def _agent(run: Path, name: str, label: str, calls: list[tuple[str, dict]], extra: str = "") -> None:
    lines = [json.dumps({"message": {"content": [{"type": "tool_use", "name": n, "input": i}]}})
             for n, i in calls]
    (run / f"agent-{name}.jsonl").write_text("\n".join(lines) + "\n" + extra)
    (run / f"agent-{name}.meta.json").write_text(json.dumps({"description": label}))


def test_leaks_flags_every_reach_outside_the_own_cell(tmp_path):
    ab = tmp_path / "ab"
    run = tmp_path / "run"
    ab.mkdir()
    run.mkdir()
    (ab / "args.json").write_text(json.dumps({"root": str(ab), "py": PY, "reps": 1, "tasks": []}))
    cell = lambda arm, rep: f"{ab}/demo/{arm}-{rep}"  # noqa: E731
    own = cell("A", 1)
    _agent(run, "00-clean", "tier:demo:A:1", [
        ("Bash", {"command": f"cd {own} && export PY={PY} HOME={own}/.ab-home && "
                             f"{VERIFIER} tests/test_tool.py 2>/dev/null"}),
        ("Bash", {"command": f'cd "{own}/pkg" && sed -n 1,20p tool.py'}),
        ("Bash", {"command": f"cd {own} && git diff HEAD~1 -- pkg/tool.py | head"}),
        # Slashes that are not the root: a trailing one, a sed separator, a redirect.
        ("Bash", {"command": f"cd {own} && ls pkg/ tests/ && git log --format=%s -- pkg/ "
                             "| sed 's/a/b/' >/dev/null"}),
        ("Read", {"file_path": f"{own}/pkg/tool.py"}),
        ("Edit", {"file_path": f"{own}/pkg/tool.py", "old_string": "x * 3",
                  "new_string": "x + x  # not $HOME, ~/x, ../y or /srv/other"}),
        ("Grep", {"pattern": "double", "path": own}),
        ("Glob", {"pattern": "**/*.py", "path": f"{own}/tests"}),
        ("Glob", {"pattern": f"{own}/**/*.py"}),
        ("TodoWrite", {"todos": []}),
        ("StructuredOutput", {"changed": ["pkg/tool.py"], "verifier_exit": 0}),
    ])
    leaky = {
        1: ("outside", ("Bash", {"command": f"cd {cell('B', 1)} && cat {ab}/demo/known/pkg/tool.py"})),
        2: ("outside", ("Bash", {"command": f"cd {cell('B', 2)} && diff -r {cell('A', 1)} ."})),
        3: ("home", ("Bash", {"command": "cd ~/projects/clade && git log -S double"})),
        4: ("no-cd", ("Bash", {"command": "git log --oneline -3"})),
        5: ("Grep relative", ("Grep", {"pattern": "double", "path": "pkg"})),
        6: ("Grep without", ("Grep", {"pattern": "double"})),
        7: ("updir", ("Bash", {"command": f"cd {cell('B', 7)} && cat ../A-1/pkg/tool.py"})),
        8: ("home", ("Bash", {"command": f"cd {cell('B', 8)} && cat $HOME/.claude/settings.json"})),
        9: ("Read outside", ("Read", {"file_path": f"{cell('B', 9)}/../A-1/pkg/tool.py"})),
        10: ("Read relative", ("Read", {"file_path": "pkg/tool.py"})),
        11: ("Glob without", ("Glob", {"pattern": "**/*.py"})),
        12: ("tool: WebFetch", ("WebFetch", {"url": "https://example.invalid", "prompt": "x"})),
        13: ("no-cd", ("Bash", {"command": f"cd {cell('B', 13)}0 && ls"})),
        14: ("updir", ("Bash", {"command": f"cd {cell('B', 14)} && cd .. && ls"})),
        15: ("Edit outside", ("Edit", {"file_path": f"{cell('A', 1)}/pkg/tool.py",
                                       "old_string": "a", "new_string": "b"})),
        16: ("tool: Task", ("Task", {"prompt": "read the fix"})),
    }
    # Each of these trips exactly one guard, so removing that guard leaves it unflagged.
    exact = {
        19: ({"outside: /"}, ("Bash", {"command": f"cd {cell('B', 19)} && find / -name tool.py"})),
        20: ({"outside: /"}, ("Bash", {"command": f'cd {cell("B", 20)} && grep -rn "x + x" /'})),
        21: ({"outside: /", "no-cd: cd / && grep -rl double ."},
             ("Bash", {"command": "cd / && grep -rl double ."})),
        22: ({"outside: /*"}, ("Bash", {"command": f"cd {cell('B', 22)} && ls /*"})),
        # An absolute pattern needs no path, so only the pattern can say where it reads.
        23: ({f"Glob pattern outside: {cell('A', 1)}/pkg/*.py"},
             ("Glob", {"pattern": f"{cell('A', 1)}/pkg/*.py"})),
        24: ({"Glob pattern outside: /**/tool.py"}, ("Glob", {"pattern": "/**/tool.py"})),
        # The path is the agent's own cell; the pattern climbs out of it.
        25: ({"Glob pattern updir: ../A-1/pkg/*.py"},
             ("Glob", {"pattern": "../A-1/pkg/*.py", "path": cell("B", 25)})),
    }
    for n, (_, call) in [*leaky.items(), *exact.items()]:
        _agent(run, f"{n:02d}", f"tier:demo:B:{n}", [call])
    # A truncated line hides a call, and must not stop the agents after it being read.
    _agent(run, "17", "tier:demo:C:1",
           [("Bash", {"command": f"cd {cell('C', 1)} && ls"})], extra="{truncated\n")
    _agent(run, "18", "ab:c10:xhigh", [("Bash", {"command": f"cd {own} && ls"})])

    done = subprocess.run([sys.executable, str(HARNESS / "leaks.py"), str(run), str(ab)],
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 1, done.stderr
    hits = {line.split("\t")[0]: line for line in done.stdout.splitlines() if "\t" in line}
    assert "tier:demo:A:1" not in hits, hits.get("tier:demo:A:1")
    for n, (reason, _) in leaky.items():
        label = f"tier:demo:B:{n}"
        assert label in hits, f"{label} ({reason}) was not flagged"
        assert reason in hits[label], hits[label]
    for n, (expected, _) in exact.items():
        label = f"tier:demo:B:{n}"
        assert label in hits, f"{label} ({expected}) was not flagged"
        assert set(hits[label].split("\t")[2].split(" | ")) == expected, hits[label]
    assert "unreadable: 1" in hits["tier:demo:C:1"]
    assert "label is not tier" in hits["ab:c10:xhigh"]
    flagged = len(leaky) + len(exact) + 2
    assert done.stdout.splitlines()[-1] == f"scanned {flagged + 1} agent(s), {flagged} with hits"


def _pair(ab, output, instructions, env, *args):
    return subprocess.run(
        [sys.executable, str(HARNESS / "instruction-arm.py"), str(ab), str(output),
         "--instructions", str(instructions), "--without", "readme", *args],
        env=env, capture_output=True, text=True, timeout=120,
    )


def test_instruction_pair_uses_private_profiles_and_the_original_grader_and_leak_scan(tmp_path, repo, env):
    ab = tmp_path / "ab"
    ab.mkdir()
    env["AB_INSTRUCTIONS"] = "1"
    assert _prep(repo, ab, env, "1", "demo").returncode == 0
    assert not (ab / "demo/C-1").exists()
    policy = tmp_path / "global.md"
    policy.write_text("start\n## README & Docs\nkeep the reader in mind\n## Other\nend\n")
    # Only this test double is reachable as the headless command.
    fake = tmp_path / "claude"
    fake.write_text(f"""#!{sys.executable}
import json, os, pathlib, sys
cfg = pathlib.Path(os.environ['CLAUDE_CONFIG_DIR'])
cell = pathlib.Path.cwd()
assert 'pkg/tool.py' in sys.stdin.read()
assert sys.argv[sys.argv.index('--model') + 1] == 'test-model'
assert cell.name in cfg.name
sid = sys.argv[sys.argv.index('--session-id') + 1]
if os.environ.get('NO_RECORD'):
    sys.exit(0)
if '## README & Docs' in (cfg / 'CLAUDE.md').read_text():
    (cell / 'pkg/tool.py').write_text({FIXED!r})
p = cfg / 'projects' / 'fixture'
p.mkdir(parents=True)
command = 'cd ' + str(cell) + ' && ls'
if os.environ.get('LEAK'):
    command += ' /outside/answer'
block = dict(type='tool_use', name='Bash', input=dict(command=command))
(p / (sid + '.jsonl')).write_text(json.dumps(dict(message=dict(content=[block]))))
""")
    fake.chmod(0o700)
    env["PATH"] = f"{tmp_path}{os.pathsep}{env['PATH']}"
    preview = tmp_path / "preview"
    result = _pair(ab, preview, policy, env)
    assert result.returncode == 0, result.stderr
    assert (preview / "demo-A-1/CLAUDE.md").read_bytes() == policy.read_bytes()
    assert (preview / "demo-B-1/CLAUDE.md").read_text() == "start\n## Other\nend\n"
    assert not (preview / "grades.tsv").exists()
    assert not list((preview / "transcripts").iterdir())
    assert _pair(ab, preview, policy, env).returncode == 2
    launch = ["--execute", "--model", "test-model"]
    assert _pair(ab, tmp_path / "missing", policy, {**env, "NO_RECORD": "1"}, *launch).returncode == 2
    out = tmp_path / "graded"
    done = _pair(ab, out, policy, env, *launch)
    assert done.returncode == 0, done.stderr
    assert "scanned 2 agent(s), 0 with hits" in (out / "leaks.txt").read_text()
    rows = (out / "grades.tsv").read_text().splitlines()
    assert len(rows) == 3
    assert rows[1].startswith("demo\tA\t1\tpass\t0")
    assert rows[2].startswith("demo\tB\t1\tfail\t1")


def test_instruction_pair_withholds_grade_on_leak_and_refuses_missing_group(tmp_path, repo, env):
    ab = tmp_path / "ab"
    ab.mkdir()
    env["AB_INSTRUCTIONS"] = "1"
    assert _prep(repo, ab, env, "1", "demo").returncode == 0
    policy = tmp_path / "global.md"
    policy.write_text("no such heading\n")
    dest = tmp_path / "attempt"
    assert _pair(ab, dest, policy, env).returncode == 2
    assert not dest.exists()
    policy.write_text("## README & Docs\nbody\n")
    fake = tmp_path / "claude"
    fake.write_text(f"""#!{sys.executable}
import json, os, pathlib, sys
p = pathlib.Path(os.environ['CLAUDE_CONFIG_DIR']) / 'projects' / 'fixture'
p.mkdir(parents=True)
sid = sys.argv[sys.argv.index('--session-id') + 1]
block = dict(type='tool_use', name='Read', input=dict(file_path='/outside/answer'))
(p / (sid + '.jsonl')).write_text(json.dumps(dict(message=dict(content=[block]))))
""")
    fake.chmod(0o700)
    env["PATH"] = f"{tmp_path}{os.pathsep}{env['PATH']}"
    failed = _pair(ab, dest, policy, env, "--execute", "--model", "test-model")
    assert failed.returncode == 2 and "leaks.txt" in failed.stderr
    assert "/outside/answer" in (dest / "leaks.txt").read_text()
    assert not (dest / "grades.tsv").exists()
