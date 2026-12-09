"""tests/lib/with-timeout.sh — the shell suites' command timeout, on a host
with no timeout(1).

macOS ships neither GNU `timeout` nor Homebrew's `gtimeout`, so a suite that
calls a bare `timeout` fails there before it tests anything: stock
tests/test-worktree-env.sh failed 16 of its 41 cases on macOS 26 that way.
The suites now call `with_timeout`, which falls back to perl. These tests run
it through the entry point on a PATH that holds neither timeout nor gtimeout,
so they exercise the fallback on any host, and pin the GNU contract a suite
reads from it: exit 124 on expiry (a suite tells a hung mutant from a red one
by it), --kill-after, -s, and the process-group kill that lets a `$(...)`
return when the command left a child holding its stdout.

The last test is the regression gate: no suite under tests/ may call a bare
timeout outside the listed exceptions, each pinned to its exact count so a
fixed one must leave the list.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HELPER = REPO_ROOT / "tests" / "lib" / "with-timeout.sh"
TOOLS = ("bash", "sh", "perl", "sleep", "cat", "echo", "true", "kill")

pytestmark = pytest.mark.skipif(
    shutil.which("perl") is None, reason="perl is the fallback under test"
)


@pytest.fixture
def bare_path(tmp_path: Path) -> str:
    """A PATH holding the tools the cases need and no timeout or gtimeout."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for tool in TOOLS:
        found = shutil.which(tool)
        if found:
            (bindir / tool).symlink_to(found)
    return str(bindir)


def run(bare_path: str, script: str, limit: float = 30) -> tuple[int, str, float]:
    """Run `script` in bash after sourcing the helper; return rc, output, seconds."""
    env = {"PATH": bare_path, "HOME": os.environ.get("HOME", "/tmp")}
    start = time.monotonic()
    proc = subprocess.run(
        [shutil.which("bash") or "/bin/bash", "-c", f'. "$1"\n{script}', "x", str(HELPER)],
        env=env,
        capture_output=True,
        text=True,
        timeout=limit,
    )
    return proc.returncode, proc.stdout + proc.stderr, time.monotonic() - start


def test_the_fixture_path_really_lacks_timeout(bare_path: str) -> None:
    rc, out, _ = run(bare_path, "command -v timeout gtimeout; echo none")
    assert out.strip() == "none", out


def test_expiry_exits_124_and_is_bounded(bare_path: str) -> None:
    rc, out, took = run(bare_path, "with_timeout 1 sleep 20")
    assert rc == 124, (rc, out)
    assert took < 8, took


def test_fractional_and_suffixed_durations(bare_path: str) -> None:
    rc, _, took = run(bare_path, "with_timeout 0.5s sleep 20")
    assert rc == 124 and took < 8
    rc, out, _ = run(bare_path, "with_timeout 1m sh -c 'exit 7'")
    assert rc == 7, (rc, out)


def test_command_exit_and_output_pass_through(bare_path: str) -> None:
    rc, out, _ = run(bare_path, "echo hi | with_timeout 5 cat; echo rc=$?")
    assert out.split() == ["hi", "rc=0"], out


def test_kill_after_escalates_to_kill(bare_path: str) -> None:
    script = "with_timeout --kill-after=1s 1 sh -c 'trap \"\" TERM; sleep 20'"
    rc, out, took = run(bare_path, script)
    assert rc == 137, (rc, out)
    assert took < 8, took


def test_signal_option(bare_path: str) -> None:
    rc, out, took = run(bare_path, "with_timeout -s KILL 1 sleep 20")
    assert rc == 137 and took < 8, (rc, out, took)


def test_preserve_status(bare_path: str) -> None:
    rc, out, _ = run(bare_path, "with_timeout --preserve-status --signal=HUP 1 sleep 20")
    assert rc == 129, (rc, out)


def test_a_child_holding_stdout_does_not_hang_the_substitution(bare_path: str) -> None:
    # A runner that starts a worker and hangs: the worker keeps the pipe open,
    # so `$(...)` returns only once the whole group is gone.
    script = "X=$(with_timeout 1 bash -c 'sleep 20 & sleep 20'); echo rc=$?"
    rc, out, took = run(bare_path, script)
    assert "rc=124" in out, out
    assert took < 8, took


def test_unrunnable_command_and_bad_usage(bare_path: str) -> None:
    rc, _, _ = run(bare_path, "with_timeout 5 no-such-command-here")
    assert rc == 127
    rc, out, _ = run(bare_path, "with_timeout 5x sleep 1")
    assert rc == 125 and "invalid duration" in out, (rc, out)
    rc, out, _ = run(bare_path, "with_timeout --bogus 5 sleep 1")
    assert rc == 125 and "unsupported option" in out, (rc, out)


def test_env_assignments_reach_the_command(bare_path: str) -> None:
    rc, out, _ = run(bare_path, "FOO=bar with_timeout 5 sh -c 'echo $FOO'")
    assert rc == 0 and out.strip() == "bar", (rc, out)


def test_a_timeout_on_path_is_preferred(bare_path: str, tmp_path: Path) -> None:
    fake = Path(bare_path) / "timeout"
    fake.write_text('#!/bin/sh\necho "real timeout $*"\n')
    fake.chmod(0o755)
    rc, out, _ = run(bare_path, "with_timeout 5 true")
    assert out.strip() == "real timeout 5 true", out


# ─── Regression gate: no suite calls a bare timeout ─────────────────────────

# A `timeout`/`gtimeout` in command position: at the start of a line, or after
# `$(`, `(`, `;`, `&&`, `||`, `|`, `if`, `then`, `do` or `!`, behind any
# VAR=value prefixes. Quoted test inputs (`'timeout 590 bash -c …'`) are not in
# command position and do not match.
BARE = re.compile(
    r"""(?:^\s*|\$\(\s*|\(\s*|;\s*|&&\s*|\|\|\s*|\|\s*|\bif\s+|\bthen\s+|\bdo\s+|!\s+)"""
    r"""(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)*g?timeout\s+(?:-|\d|\$|")"""
)

# Suites this change could not reach, each with its exact count of bare calls.
# A count that falls means the suite was fixed: drop its entry.
#   test-loop.sh       — owned by another branch at the time; fails on a Mac.
#   test-ci-local.sh   — owned by another branch at the time; its one call sits
#                        behind `command -v timeout`, so a Mac runs it unbounded.
#   test-pre-tool-guardian.sh, lib/guardian-trap-cases.sh — each match is a
#                        quoted guardian input (`'x=$(timeout 600 tail …)'`),
#                        never executed.
KNOWN = {
    "test-loop.sh": 16,
    "test-ci-local.sh": 1,
    "test-pre-tool-guardian.sh": 1,
    "lib/guardian-trap-cases.sh": 1,
}


def bare_timeout_calls() -> dict[str, int]:
    found: dict[str, int] = {}
    for path in sorted((REPO_ROOT / "tests").rglob("*.sh")):
        if path == HELPER:
            continue
        n = sum(
            1
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines()
            if not line.lstrip().startswith("#") and BARE.search(line)
        )
        if n:
            found[str(path.relative_to(REPO_ROOT / "tests"))] = n
    return found


def test_the_pattern_matches_the_shapes_it_names() -> None:
    hits = [
        "timeout 60 bash x",
        '  OUT=$(cd "$W" && timeout 60 bash "$R")',
        'PATH="$B:$PATH" MOCK=1 timeout --kill-after=5s 60s \\',
        "if timeout 45 python3 f; then",
        "  X=1 gtimeout 9 true",
    ]
    misses = [
        "with_timeout 60 bash x",
        "  assert_wait 'x' 'timeout 590 bash -c \"sleep 1\"' WARN",
        "if command -v timeout >/dev/null 2>&1; then",
        "    '    timeout \"$limit\" git -C x' '    git' has_timeout",
        "# timeout 5 in a comment",
    ]
    assert all(BARE.search(line) for line in hits), [h for h in hits if not BARE.search(h)]
    assert not any(BARE.search(line) for line in misses), [m for m in misses if BARE.search(m)]


def test_no_suite_calls_a_bare_timeout() -> None:
    assert bare_timeout_calls() == KNOWN


# `env VAR=x with_timeout …` asks env(1) to exec a shell function, which does
# not exist as a program: the command never runs (127). Put with_timeout first
# (`with_timeout N env VAR=x cmd`) or drop env (`VAR=x with_timeout N cmd`).
ENV_FUNC = re.compile(r"\benv(?:\s+-\S+)*(?:\s+[A-Za-z_][A-Za-z0-9_]*=\S*)*\s+with_timeout\b")


def env_wrapped_calls() -> list[str]:
    found = []
    for path in sorted((REPO_ROOT / "tests").rglob("*.sh")):
        text = path.read_text(encoding="utf-8", errors="replace")
        joined = re.sub(r"\\\n\s*", " ", text)  # fold backslash continuations
        for line in joined.splitlines():
            if not line.lstrip().startswith("#") and ENV_FUNC.search(line):
                found.append(f"{path.relative_to(REPO_ROOT)}: {line.strip()}")
    return found


def test_env_wrapped_pattern() -> None:
    assert ENV_FUNC.search('env PATH="$B:$PATH" X=1 with_timeout 9 bash r')
    assert not ENV_FUNC.search('with_timeout 9 env PATH="$B:$PATH" bash r')


def test_env_does_not_wrap_with_timeout(bare_path: str) -> None:
    rc, _, _ = run(bare_path, "env FOO=1 with_timeout 5 true")
    assert rc == 127  # the shape the gate below refuses really fails
    assert env_wrapped_calls() == []
