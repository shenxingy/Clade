#!/usr/bin/env python3
"""artifact_lint_contrast — `artifact-lint.py --contrast`, from design-lint's own pairs.

The /artifact skill's lint step used to say: run artifact-lint for structure,
then `design-lint.py html` a second time for the contrast pairs. design-lint's
html lane already computes them twice over: the pairs a rule declares together
(`html.contrast`) and inherited text against the backdrop it actually lands on,
in both themes (`html.contrast.inherited`). This module runs that lane on the
same page and hands back only those two checks as artifact-lint findings, so
one command answers both. It reimplements no colour maths: a second copy of
the cascade would drift from the first.

Levels map onto artifact-lint's: FAIL stays FAIL (text below the 3:1 large-
text floor), WARN stays WARN (below 4.5:1), PASS is INFO (the worst pair, a
measurement), and SKIP is WARN, because a pair design-lint could not resolve
was never checked, and asking for the check means wanting to know that.
design-lint.py missing from beside this file, or crashing, is a FAIL: the
flag was asked for and nothing was measured.

The check is opt-in (`--contrast`, page paths only). artifact-lint.py imports
this from beside itself; it also runs alone:

    python3 artifact_lint_contrast.py --self-test

Stdlib only; design-lint.py's html lane is stdlib only too.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Callable

sys.dont_write_bytecode = True

Finding = tuple[str, str, str]   # (id, level, message), as artifact-lint.py

# design-lint check -> artifact-lint finding id. Only these two: the rest of
# the html lane (motion, focus, alt, headings, type size) is not this flag's.
CHECKS = {"html.contrast": "contrast", "html.contrast.inherited": "contrast-inherited"}
LEVELS = {"FAIL": "FAIL", "WARN": "WARN", "PASS": "INFO", "SKIP": "WARN"}
_HERE = Path(__file__).resolve().parent


def _load(lint_dir: Path):
    """design-lint.py from lint_dir, or None. Registered before exec: its @dataclass needs the module."""
    path = lint_dir / "design-lint.py"
    if not path.is_file():
        return None
    name = f"_artifact_lint_design_lint_{abs(hash(str(path)))}"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def findings(path: str, lint_dir: Path = _HERE) -> list[Finding]:
    """The page's contrast findings, from design-lint's html lane on the same file."""
    try:
        lint = _load(lint_dir)
        if lint is None:
            return [("contrast", "FAIL", f"--contrast asked for, but design-lint.py is not in {lint_dir}; "
                     "no colour pair was measured")]
        report = lint.Report(lane="html")
        lint.lint_html(Path(path), report, os.path.basename(path))
    except Exception as exc:  # a crashed check must be visible, never silent
        return [("contrast", "FAIL", f"design-lint's html lane crashed: {type(exc).__name__}: {exc}")]
    out: list[Finding] = []
    for f in report.findings:
        fid = CHECKS.get(f.check)
        if fid is None:
            continue
        prefix = "not verified: " if f.severity == "SKIP" else ""
        out.append((fid, LEVELS.get(f.severity, "WARN"), prefix + f.detail))
    if not out:
        out.append(("contrast", "WARN", "design-lint's html lane returned no contrast result; "
                    "contrast not verified"))
    return out


# ─── Self-test ───────────────────────────────────────────────────────────────

def _page(css: str, body: str = "<p>Body text.</p>") -> str:
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>t</title><style>{css}</style></head>"
            f"<body><h1>The parser is fixed.</h1>{body}</body></html>")


_LOW = _page("body { color: #aaaaaa; background-color: #bbbbbb; }")        # ~1.2:1
_NEAR = _page("body { color: #777777; background-color: #ffffff; }")       # 4.48:1
_OK = _page("body { color: #111111; background-color: #ffffff; }")         # ~18.9:1
_UNRESOLVED = _page(".card { color: var(--ink); background-color: #ffffff; }"
                    "body { color: #111111; background-color: #ffffff; }", '<p class="card">x</p>')


def _write(tmp: str, name: str, html: str) -> str:
    path = os.path.join(tmp, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html)
    return path


def wiring_failures(main: Callable[[list[str]], int]) -> list[str]:
    """Drive artifact-lint's main() (passed in, so nothing here imports it) with and without --contrast."""
    failures: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        low = _write(tmp, "low.html", _LOW)
        runs = {}
        for args in ([low, "--json"], [low, "--json", "--contrast"]):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = main(args)
            got = {f["id"]: (f["level"], f["message"]) for f in json.loads(buf.getvalue())[0]["findings"]}
            runs["--contrast" in args] = (code, got)
        code, got = runs[True]
        # the ratio, not only the level: a design-lint.py missing beside the lint is a FAIL too
        level, message = got.get("contrast", (None, ""))
        if level != "FAIL" or "= 1.21:1" not in message or code != 1:
            failures.append(f"--contrast on a 1.21:1 page reports that pair as a FAIL and exits 1, got {level} {message!r} exit {code}")
        if {"contrast", "contrast-inherited"} & set(runs[False][1]):
            failures.append("contrast is opt-in: a run without --contrast measures no colour pair")
    return failures


def _self_test() -> int:
    failures: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        def levels(html: str, lint_dir: Path = _HERE) -> dict[str, str]:
            return {f: lvl for f, lvl, _ in findings(_write(tmp, "p.html", html), lint_dir)}

        for html, want, what in (
                (_LOW, {"contrast": "FAIL", "contrast-inherited": "FAIL"}, "a 1.2:1 pair is below the 3:1 floor"),
                (_NEAR, {"contrast": "WARN", "contrast-inherited": "WARN"}, "4.48:1 clears 3:1, not 4.5:1"),
                (_OK, {"contrast": "INFO", "contrast-inherited": "INFO"}, "a passing page reports its worst pair as INFO"),
                (_UNRESOLVED, {"contrast": "WARN"}, "an unresolvable pair is not verified, and says so")):
            got = levels(html)
            for fid, lvl in want.items():
                if got.get(fid) != lvl:
                    failures.append(f"{what}: want {fid}={lvl}, got {got}")
            if set(got) - set(CHECKS.values()):
                failures.append(f"only the two contrast checks are handed back, got {sorted(got)}")
        unresolved = findings(_write(tmp, "p.html", _UNRESOLVED))
        if not any(f == "contrast" and m.startswith("not verified: ") for f, _, m in unresolved):
            failures.append(f"a skipped pair is labelled as not verified, got {unresolved}")

        empty = Path(tmp) / "empty"
        empty.mkdir()
        missing = findings(_write(tmp, "p.html", _OK), empty)
        if not (len(missing) == 1 and missing[0][:2] == ("contrast", "FAIL") and "design-lint.py is not in" in missing[0][2]):
            failures.append(f"design-lint.py missing is a FAIL that says so, got {missing}")
        broken = Path(tmp) / "broken"
        broken.mkdir()
        (broken / "design-lint.py").write_text(
            "class Report:\n    def __init__(self, lane): self.findings = []\n"
            "def lint_html(path, report, label):\n    raise ValueError('boom')\n", encoding="utf-8")
        crashed = findings(_write(tmp, "p.html", _OK), broken)
        if not (len(crashed) == 1 and crashed[0][:2] == ("contrast", "FAIL") and "boom" in crashed[0][2]):
            failures.append(f"a crashed html lane is a FAIL naming the error, got {crashed}")
        silent = Path(tmp) / "silent"
        silent.mkdir()
        (silent / "design-lint.py").write_text(
            "class Report:\n    def __init__(self, lane): self.findings = []\n"
            "def lint_html(path, report, label):\n    pass\n", encoding="utf-8")
        if levels(_OK, silent) != {"contrast": "WARN"}:
            failures.append(f"no contrast result at all is a WARN, never a clean page, got {levels(_OK, silent)}")
    if failures:
        print("artifact_lint_contrast --self-test: FAIL")
        for f in failures:
            print("  -", f)
        return 1
    print("artifact_lint_contrast --self-test: PASSED (FAIL/WARN/INFO mapped, skipped pairs flagged, missing or crashed design-lint is a FAIL)")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        sys.exit(_self_test())
    print("usage: artifact_lint_contrast.py --self-test   (the check runs as artifact-lint.py --contrast)", file=sys.stderr)
    sys.exit(2)
