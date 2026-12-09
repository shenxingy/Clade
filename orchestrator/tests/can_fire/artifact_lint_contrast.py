"""artifact_lint_contrast.py's mutations, run by test_self_tests_can_fire.py.

artifact_lint_contrast.py is artifact-lint.py's `--contrast`: it runs
design-lint.py's html lane on the page and maps its two contrast checks onto
artifact-lint's levels. Each entry removes ONE guard of that mapping, and the
module's own --self-test must go red. The flag and the call in artifact-lint.py's
main() are mutated in can_fire/artifact_lint.py.

Not a test module (no ``test_`` prefix): pytest does not collect it.
"""

from __future__ import annotations

_SCRIPT = "configs/scripts/artifact_lint_contrast.py"

MUTATIONS: dict[str, list[tuple[str, str, str]]] = {_SCRIPT: [
    ("text below the 3:1 floor stays a FAIL",
     'LEVELS = {"FAIL": "FAIL",',
     'LEVELS = {"FAIL": "WARN",'),
    ("a pair design-lint could not resolve is a WARN, not a measurement",
     '"SKIP": "WARN"}',
     '"SKIP": "INFO"}'),
    ("a passing pair is reported as INFO, a level artifact-lint has",
     '"PASS": "INFO"',
     '"PASS": "PASS"'),
    ("only the two contrast checks are handed back",
     "fid = CHECKS.get(f.check)\n",
     "fid = CHECKS.get(f.check, f.check)\n"),
    ("a skipped pair is labelled as not verified",
     'prefix = "not verified: " if f.severity == "SKIP" else ""',
     'prefix = ""'),
    ("design-lint.py missing is a FAIL that names it",
     "        if lint is None:\n            return",
     "        if False:\n            return"),
    ("a crashed html lane is a FAIL, not a traceback",
     "    except Exception as exc:  # a crashed check must be visible, never silent",
     "    except ImportError as exc:  # a crashed check must be visible, never silent"),
    ("no contrast result at all is a WARN, never a clean page",
     "    if not out:\n",
     "    if False:\n"),
]}
