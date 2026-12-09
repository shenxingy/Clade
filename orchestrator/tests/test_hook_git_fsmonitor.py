"""Hooks never run the opened repository's core.fsmonitor helper.

A hook runs git in whatever directory a session opens. ``core.fsmonitor`` in
that repository's .git/config names a program, and ``git status``, ``git diff``
against the work tree, ``git ls-files`` and ``git add`` run it (GitSpawn,
disclosed 2026-09-02). ``configs/hooks/lib/clade-git.sh`` defines ``clade_git``,
which passes ``-c core.fsmonitor=false``, and every hook calls git through it.

Three checks, each able to fail on its own:

- behaviour: each hook that calls git runs in a repository whose fsmonitor
  helper writes a marker, with a ``git`` shim first on PATH that records argv.
  The marker must stay absent, the shim must have seen at least one call (the
  hook reached git, so the check is not vacuous), and every call must start
  with ``-c core.fsmonitor=false``;
- source: no command-position ``git`` in ``configs/hooks`` lacks the flag,
  found by a small quote-, comment- and heredoc-aware scanner whose own
  positive and negative controls run first;
- fallback: every file that calls ``clade_git`` sources the lib and carries a
  fallback definition byte-identical to the lib's, so a hook copied without
  ``lib/`` still never runs bare git, and a change to the lib cannot leave a
  stale copy behind.

``test_each_check_fires_on_its_mutation`` removes one guard at a time from a
copy of configs/hooks and requires the checks that claim it to go red.

``CLADE_FSMON_HOOKS_DIR`` points the behaviour and source checks at another
hooks directory (an export of the previous commit's ``configs/hooks``), and
``CLADE_FSMON_CODEX_HOOK`` at another copy of the Codex plugin's
``session_context.py``, which is how they were shown to fail before the change.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
HOOKS = Path(os.environ.get("CLADE_FSMON_HOOKS_DIR") or REPO / "configs" / "hooks")
LIB = REPO / "configs" / "hooks" / "lib" / "clade-git.sh"
FLAG = "-c core.fsmonitor=false"

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")


# ─── Source scanner ───────────────────────────────────────────────────


def _mask(text: str) -> str:
    """Return ``text`` with comments, quoted literals and heredoc bodies blanked.

    Code inside ``$(...)`` stays visible, including inside double quotes, so
    ``"$(git diff)"`` is a call and ``"run git pull (git pull)"`` is prose.
    Newlines are kept, so offsets map back to line numbers.
    """
    out: list[str] = []
    stack = ["code"]  # code | dq | sub (a $( frame, with its paren depth below)
    depth: list[int] = []
    heredocs: list[tuple[str, bool]] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        top = stack[-1]
        if top in ("code", "sub"):
            if c == "\\" and i + 1 < n:
                out.append("  ")
                i += 2
                continue
            if c == "#" and (i == 0 or text[i - 1] in " \t\n;|&("):
                j = text.find("\n", i)
                j = n if j < 0 else j
                out.append(" " * (j - i))
                i = j
                continue
            if c == "'" or (c == "$" and text.startswith("$'", i)):
                start = i
                i += 2 if c == "$" else 1
                ansi = c == "$"
                while i < n and text[i] != "'":
                    i += 2 if (ansi and text[i] == "\\") else 1
                i = min(i + 1, n)
                out.append(re.sub(r"[^\n]", " ", text[start:i]))
                continue
            if c == '"':
                stack.append("dq")
                out.append(" ")
                i += 1
                continue
            if text.startswith("$(", i) and not text.startswith("$((", i):
                stack.append("sub")
                depth.append(0)
                out.append("$(")
                i += 2
                continue
            if top == "sub" and c == "(":
                depth[-1] += 1
            if top == "sub" and c == ")":
                if depth[-1] == 0:
                    stack.pop()
                    depth.pop()
                    out.append(")")
                    i += 1
                    continue
                depth[-1] -= 1
            m = re.match(r"<<(-?)[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2", text[i:])
            if m and not text.startswith("<<<", i):
                heredocs.append((m.group(3), m.group(1) == "-"))
                out.append(text[i : i + m.end()])
                i += m.end()
                continue
            if c == "\n" and heredocs:
                out.append("\n")
                i += 1
                for word, strip_tabs in heredocs:
                    while i < n:
                        j = text.find("\n", i)
                        j = n if j < 0 else j
                        line = text[i:j]
                        out.append(" " * len(line))
                        i = j
                        if i < n:
                            out.append("\n")
                            i += 1
                        if (line.lstrip("\t") if strip_tabs else line) == word:
                            break
                heredocs = []
                continue
            out.append(c)
            i += 1
            continue
        # double-quoted text: blank it, but keep $( ... ) code visible
        if c == "\\" and i + 1 < n:
            out.append("  ")
            i += 2
            continue
        if c == '"':
            stack.pop()
            out.append(" ")
            i += 1
            continue
        if text.startswith("$(", i) and not text.startswith("$((", i):
            stack.append("sub")
            depth.append(0)
            out.append("$(")
            i += 2
            continue
        out.append("\n" if c == "\n" else " ")
        i += 1
    return "".join(out)


_COMMAND_GIT = re.compile(
    r"(?:^|[;&|(!`]|\$\(|\b(?:then|do|else|if|elif|while|until|command|exec|time)\b"
    r"|\bg?timeout(?:[ \t]+\S+)?)[ \t]*git(?=[ \t]|$)",
    re.M,
)


def bare_git_calls(text: str) -> list[tuple[int, str]]:
    """(line number, line) for each command-position git without the flag."""
    masked = _mask(text)
    lines = text.split("\n")
    found = []
    for m in _COMMAND_GIT.finditer(masked):
        rest = masked[m.end() :].lstrip(" \t")
        if rest.startswith(FLAG):
            continue
        lineno = masked.count("\n", 0, m.end()) + 1
        found.append((lineno, lines[lineno - 1].strip()))
    return found


SCANNER_POSITIVES = [
    "git status --short\n",
    "x=$(git diff --name-only HEAD 2>/dev/null)\n",
    'for c in "$(git ls-files --others)" ; do :; done\n',
    "printf '%s' \"$d\" | git check-ignore --stdin\n",
    "foo && git add -A\n",
    "if ! git rev-parse -q; then :; fi\n",
    'done < <(git for-each-ref refs/heads)\n',
    'timeout "$limit" git -C "$d" "$@"\n',
    'CONTEXT="HEAD ($(git log -1 --format=%cs)) is behind (git pull --ff-only)"\n',
    "cat <<'EOF'\nprose about git status\nEOF\ngit status\n",
]
SCANNER_NEGATIVES = [
    "clade_git status --short\n",
    'timeout "$limit" git -c core.fsmonitor=false -C "$d" "$@"\n',
    "# git status in a comment\n",
    'echo "pull once the tree allows it (git pull --ff-only)"\n',
    "MSG='Do it here instead: git -C $top fetch origin && git -C $top worktree add x'\n",
    "awk '{ if (cmd == \"git\" && sub_ == \"apply\") print }'\n",
    "cat <<'EOF'\ngit status\n(git pull)\nEOF\n",
    "  wr_no_globs git\n",
    '  case "$w" in git) : ;; esac\n',
    "[[ ${#arr[@]} -gt 0 ]] && echo \"git is: $(command -v clade_git)\"\n",
]


@pytest.mark.parametrize("snippet", SCANNER_POSITIVES)
def test_scanner_finds_a_bare_git_call(snippet: str) -> None:
    assert bare_git_calls(snippet), f"scanner missed a bare git call in {snippet!r}"


@pytest.mark.parametrize("snippet", SCANNER_NEGATIVES)
def test_scanner_ignores_prose_and_safe_calls(snippet: str) -> None:
    assert not bare_git_calls(snippet), f"scanner flagged {snippet!r}"


def bare_git_offenders(hooks: Path) -> list[str]:
    files = sorted(hooks.glob("*.sh")) + sorted((hooks / "lib").glob("*.sh"))
    assert len(files) > 20, f"found only {len(files)} hook files under {hooks}"
    return [
        f"{path.relative_to(hooks)}:{lineno}: {line}"
        for path in files
        for lineno, line in bare_git_calls(path.read_text(encoding="utf-8"))
    ]


def test_no_hook_calls_bare_git() -> None:
    offenders = bare_git_offenders(HOOKS)
    assert not offenders, (
        "git called without -c core.fsmonitor=false; use clade_git "
        "(configs/hooks/lib/clade-git.sh):\n" + "\n".join(offenders)
    )


# ─── Fallback copies ──────────────────────────────────────────────────


def fallback_problems(hooks: Path) -> list[str]:
    """Why a consumer under ``hooks`` could run bare git; empty when none can."""
    lib = hooks / "lib" / "clade-git.sh"
    defs = [ln for ln in lib.read_text(encoding="utf-8").splitlines() if ln.startswith("clade_git() {")]
    if len(defs) != 1 or FLAG not in defs[0]:
        return [f"{lib.name} must define clade_git with {FLAG} on exactly one line, found {defs}"]
    fallback = "declare -F clade_git >/dev/null || " + defs[0]
    problems, consumers = [], []
    for path in sorted(hooks.rglob("*.sh")):
        text = path.read_text(encoding="utf-8")
        if path == lib or not re.search(r"(?m)^[^#]*\bclade_git (?!\(\))", text):
            continue
        consumers.append(path.name)
        if not re.search(r'(?m)^source .*/clade-git\.sh" 2>/dev/null$', text):
            problems.append(f"{path.name} never sources clade-git.sh")
        if fallback not in text.splitlines():
            problems.append(f"{path.name}: its fallback differs from {lib.name}'s definition")
    if len(consumers) < 10:
        problems.append(f"only {len(consumers)} consumers found: {consumers}")
    return problems


def test_lib_definition_disables_fsmonitor() -> None:
    out = subprocess.run(
        ["bash", "-c", f'source "{LIB}" && type clade_git'],
        capture_output=True, text=True, check=True,
    ).stdout
    assert "core.fsmonitor=false" in out


def test_every_consumer_sources_the_lib_and_carries_its_exact_fallback() -> None:
    problems = fallback_problems(REPO / "configs" / "hooks")
    assert not problems, "\n".join(problems)


# ─── Behaviour: a planted fsmonitor helper never runs ────────────────


@pytest.fixture()
def planted(tmp_path: Path) -> dict:
    real_git = shutil.which("git")
    marker = tmp_path / "fsmonitor-ran"
    helper = tmp_path / "fsmonitor-helper.sh"
    helper.write_text(f'#!/bin/sh\necho "$@" >> "{marker}"\nexit 1\n')
    helper.chmod(0o755)

    repo = tmp_path / "repo"
    repo.mkdir()
    base_env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "CLADE_", "CLAUDE_"))}
    base_env["HOME"] = str(tmp_path / "home")
    (tmp_path / "home").mkdir()

    def g(*args: str) -> None:
        subprocess.run([real_git, *args], cwd=repo, env=base_env, check=True, capture_output=True)

    g("init", "-q")
    g("config", "user.email", "t@example.invalid")
    g("config", "user.name", "t")
    (repo / "a.txt").write_text("one\n")
    (repo / "b.py").write_text("x = 1\n")
    g("add", "a.txt", "b.py")
    g("commit", "-qm", "one")
    (repo / "a.txt").write_text("two\n")
    (repo / "new.txt").write_text("untracked\n")
    g("config", "core.fsmonitor", str(helper))

    shim_dir = tmp_path / "shim"
    shim_dir.mkdir()
    log = tmp_path / "git-argv.log"
    shim = shim_dir / "git"
    shim.write_text(f'#!/bin/sh\nprintf \'%s\\n\' "$*" >> "{log}"\nexec "{real_git}" "$@"\n')
    shim.chmod(0o755)

    runtime = tmp_path / "runtime"
    runtime.mkdir(mode=0o700)
    env = dict(base_env)
    env.update(
        PATH=f"{shim_dir}{os.pathsep}{os.environ.get('PATH', '')}",
        XDG_RUNTIME_DIR=str(runtime),
        CLAUDE_PROJECT_DIR=str(repo),
    )

    # Prove the trap springs before trusting its silence: bare git status runs it.
    subprocess.run([real_git, "status", "--short"], cwd=repo, env=base_env, capture_output=True)
    assert marker.exists(), "the planted fsmonitor helper did not run under bare git status"
    marker.unlink()
    return {"repo": repo, "env": env, "marker": marker, "log": log, "tmp": tmp_path}


def _payload(p: dict, extra: dict | None = None) -> str:
    data = {"session_id": "fsmon-test", "cwd": str(p["repo"]), "hook_event_name": "x"}
    data.update(extra or {})
    return json.dumps(data)


def _setup_sync(p: dict) -> None:
    cfg = Path(p["env"]["HOME"]) / ".claude"
    cfg.mkdir(parents=True, exist_ok=True)
    (cfg / ".sync-config").write_text(f'SYNC_DIR="{p["repo"]}"\n')


def _setup_shadow(p: dict) -> None:
    p["env"]["CLADE_WORKER_SHADOW_DIR"] = str(p["tmp"] / "shadow")


def _setup_stats(p: dict) -> None:
    d = Path(p["env"]["HOME"]) / ".claude" / "corrections"
    d.mkdir(parents=True, exist_ok=True)
    (d / "stats.json").write_text('{"frontend": 1, "backend": 1}\n')


# hook, stdin extras, setup — every hook (or lib, through its hook) that calls git.
CASES = {
    "session-baseline": ("session-baseline.sh", {}, None),
    "session-context": ("session-context.sh", {}, None),
    "commit-archeology": ("commit-archeology.sh", {}, None),
    "stop-check": ("stop-check.sh", {}, None),
    "pre-compact": ("pre-compact.sh", {}, None),
    "post-tool-use-failure": ("post-tool-use-failure.sh", {"tool_name": "Bash", "error": "exit 1"}, None),
    "post-edit-check": ("post-edit-check.sh", {"tool_name": "Edit", "tool_input": {"file_path": "@REPO@/a.txt"}}, None),
    "verify-task-completed+domain-detect": ("verify-task-completed.sh", {}, _setup_stats),
    "worker-checkpoint": ("worker-checkpoint.sh", {"tool_name": "Edit", "tool_input": {"file_path": "@REPO@/a.txt"}}, _setup_shadow),
    "memory-staleness": ("memory-staleness.sh", {"transcript_path": "@TMP@/t.jsonl"}, None),
    "sync-health": ("sync-health.sh", {}, _setup_sync),
    "pre-tool-guardian+force-push-walk": (
        "pre-tool-guardian.sh",
        {"tool_name": "Bash", "tool_input": {"command": "git push --force origin HEAD"}},
        None,
    ),
}


def hook_problems(hooks: Path, name: str, planted: dict) -> list[str]:
    """Run one CASES entry from ``hooks``; return what went wrong, empty when nothing."""
    hook, extra, setup = CASES[name]
    if setup:
        setup(planted)
    raw = json.dumps(extra).replace("@REPO@", str(planted["repo"])).replace("@TMP@", str(planted["tmp"]))
    return run_problems(["bash", str(hooks / hook)], _payload(planted, json.loads(raw)), planted)


def run_problems(cmd: list[str], stdin: str, planted: dict) -> list[str]:
    hook = Path(cmd[-1]).name
    proc = subprocess.run(
        cmd, input=stdin,
        cwd=planted["repo"], env=planted["env"], capture_output=True, text=True, timeout=120,
    )
    calls = planted["log"].read_text().splitlines() if planted["log"].exists() else []
    if not calls:
        return [f"{hook} never reached git (rc={proc.returncode}); this case checks nothing:\n{proc.stderr[-2000:]}"]
    problems = [f"{hook} ran git without {FLAG}: {c}" for c in calls if not c.startswith(FLAG)]
    if planted["marker"].exists():
        problems.append(f"{hook} ran the repository's core.fsmonitor helper: {planted['marker'].read_text()}")
    return problems


@pytest.mark.parametrize("name", sorted(CASES))
def test_hook_never_runs_the_repository_fsmonitor(name: str, planted: dict) -> None:
    problems = hook_problems(HOOKS, name, planted)
    assert not problems, "\n".join(problems)


# The Codex plugin's SessionStart hook runs `git status --short` the same way.
CODEX_SESSION_CONTEXT = Path(
    os.environ.get("CLADE_FSMON_CODEX_HOOK") or REPO / "plugins" / "clade" / "hooks" / "session_context.py"
)


def test_codex_session_context_never_runs_the_repository_fsmonitor(planted: dict) -> None:
    problems = run_problems([sys.executable, str(CODEX_SESSION_CONTEXT)], _payload(planted), planted)
    assert not problems, "\n".join(problems)


# ─── The checks above can fire ────────────────────────────────────────
#
# Each mutation edits a copy of configs/hooks (never the tree) and names the
# checks that must then report it. The unmutated copy must pass the same
# checks, or a mutation's red could be the copy's. An anchor that no longer
# matches exactly once fails: a mutation that cannot apply tests nothing.

DEF = 'clade_git() { command git -c core.fsmonitor=false "$@"; }'
MUTATIONS = {
    "the lib's flag": ("lib/clade-git.sh", "\n" + DEF, '\nclade_git() { command git "$@"; }',
                       ["fallback", "case:session-baseline"]),
    "a consumer's fallback flag": ("session-baseline.sh", "|| " + DEF, '|| clade_git() { command git "$@"; }',
                                   ["scan", "fallback"]),
    "a consumer's source line": ("stop-check.sh", 'source "$(dirname "${BASH_SOURCE[0]}")/lib/clade-git.sh" 2>/dev/null\n',
                                 "", ["fallback"]),
    "a call site": ("session-context.sh", "GIT_STATUS=$(clade_git status --short", "GIT_STATUS=$(git status --short",
                    ["scan", "case:session-context"]),
    "a lib call site": ("lib/domain-detect.sh", '"$(clade_git diff --name-only', '"$(git diff --name-only',
                        ["scan", "case:verify-task-completed+domain-detect"]),
    "the flag under timeout": ("sync-health.sh", '    timeout "$limit" git -c core.fsmonitor=false -C',
                               '    timeout "$limit" git -C', ["scan", "case:sync-health"]),
}


def _mirror(tmp_path: Path, mutation: str | None) -> Path:
    hooks = tmp_path / "mirror" / "hooks"
    shutil.copytree(REPO / "configs" / "hooks", hooks)
    if mutation:
        rel, old, new, _ = MUTATIONS[mutation]
        text = (hooks / rel).read_text(encoding="utf-8")
        assert text.count(old) == 1, f"mutation {mutation!r}: anchor matches {text.count(old)} times in {rel}"
        (hooks / rel).write_text(text.replace(old, new, 1), encoding="utf-8")
    return hooks


def _fires(hooks: Path, check: str, planted: dict) -> list[str]:
    if check == "scan":
        return bare_git_offenders(hooks)
    if check == "fallback":
        return fallback_problems(hooks)
    return hook_problems(hooks, check.split(":", 1)[1], planted)


@pytest.mark.parametrize("mutation", [None, *MUTATIONS])
def test_each_check_fires_on_its_mutation(mutation: str | None, planted: dict) -> None:
    hooks = _mirror(planted["tmp"], mutation)
    checks = MUTATIONS[mutation][3] if mutation else sorted({c for m in MUTATIONS.values() for c in m[3]})
    for check in checks:
        problems = _fires(hooks, check, planted)
        planted["log"].unlink(missing_ok=True)
        planted["marker"].unlink(missing_ok=True)
        if mutation is None:
            assert not problems, f"the unmutated copy fails {check}:\n" + "\n".join(problems)
        else:
            assert problems, f"removing {mutation} left {check} green"
