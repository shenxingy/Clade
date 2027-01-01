"""Planted faults: a test counts only when it goes red without the guard it is there for.

Each entry copies the packages, takes one guard out by an exact replacement, and
runs the one test that covers it. An anchor that is not in the code exactly once
is a failure: the entry has to follow the code, it is never skipped.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple


class Guard(NamedTuple):
    file: str  # in the package under test
    old: str
    new: str
    test: str  # file::test, under the package's tests


class Bench(NamedTuple):
    """`package` is under test; the board itself has to stand beside a package that adds to it."""
    package: Path
    beside: tuple[Path, ...] = ()

    def copy(self, to: Path) -> Path:
        """The code and the tests; the pictures and fonts are only linked."""
        for package in (self.package, *self.beside):
            new = to / package.name
            shutil.copytree(package, new, ignore=shutil.ignore_patterns("__pycache__", "static", "browser", "test_mutations.py"))
            if (package / "static").exists():
                (new / "static").symlink_to(package / "static")
        return to / self.package.name

    def run(self, root: Path, *tests: str) -> subprocess.CompletedProcess:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("BOARD_", "PYTEST_", "PYTHONPATH"))}
        return subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", f"--basetemp={root / 'tmp'}",
             *(f"{self.package.name}/tests/{t}" for t in tests)],
            cwd=root, env=env, text=True, capture_output=True, timeout=55 if len(tests) == 1 else 300)  # all of them take a minute on a busy host

    def one(self, root: Path, guard: Guard | None, every: tuple[str, ...]) -> tuple[int, str]:
        try:
            package = self.copy(root)
            if guard is not None:
                take_out(package, guard)
            out = self.run(root, *(every if guard is None else (guard.test,)))
            return out.returncode, out.stdout[-3000:] + out.stderr[-1000:]
        except (AssertionError, subprocess.TimeoutExpired) as e:
            return -1, str(e)

    def results(self, base: Path, guards: dict[str, Guard]) -> dict[str | None, tuple[int, str]]:
        """Under None the tests with every guard in place."""
        jobs = {None: None, **guards}
        every = tuple(sorted({g.test for g in guards.values()}))
        roots = [base / str(i) for i in range(len(jobs))]
        for r in roots:
            r.mkdir()
        with ThreadPoolExecutor(4) as pool:
            return dict(zip(jobs, pool.map(lambda r, g: self.one(r, g, every), roots, jobs.values()), strict=True))


def take_out(package: Path, guard: Guard) -> None:
    f = package / guard.file
    assert f.resolve().is_relative_to(package.parent.resolve()), f"{guard.file} is only linked: the fault would go into the real file"
    code = f.read_text()
    found = code.count(guard.old)
    assert found == 1, f"{guard.file} holds this {found} times, once is needed: {guard.old}"
    f.write_text(code.replace(guard.old, guard.new))


def green(result: tuple[int, str]) -> None:
    code, out = result
    assert code == 0, out
    assert "skipped" not in out and "xfailed" not in out


def red(result: tuple[int, str]) -> None:
    code, out = result
    assert code == 1 and "1 failed" in out, f"exit {code}, expected one failed test:\n{out}"
