"""Exercise the offline comparator on invented input only."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


@unittest.skipUnless(sys.platform == "linux", "the replay sandbox needs Linux")
class Replay(unittest.TestCase):
    def test_offline_and_masked(self):
        with tempfile.TemporaryDirectory() as d:
            file = Path(d) / "examples.json"
            sentinel = Path(d) / "never-created"
            file.write_text(json.dumps([
                "printf '%s' 'rm -rf ~' # unusual-canary",
                "cat <<'TEXT'\nunusual-canary\nrm -rf ~\nTEXT\n",
                f"touch {sentinel}", "rm -rf ~", "git push -f origin topic",
            ]))
            argv = [sys.executable, "-I", str(Path(__file__).resolve().parents[1] / "replay.py"),
                    os.environ["CLADE_TEST_GUARD"], str(file)]
            file.chmod(0o644)
            invalid = subprocess.run(argv, capture_output=True, text=True, timeout=15)
            self.assertNotEqual(invalid.returncode, 0)
            self.assertNotIn("unusual-canary", invalid.stdout + invalid.stderr)
            file.chmod(0o600)
            result = subprocess.run(argv, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(sentinel.exists())
            for private in ("unusual-canary", "rm -rf", "origin topic", str(sentinel)):
                self.assertNotIn(private, result.stdout + result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["total"], 5)
            self.assertEqual(report["errors"], 0)
            self.assertTrue(report["network_blocked"])
            row = next(r for r in report["differences"] if r["row"] == 2)
            self.assertEqual(row["legacy"], ["deny", "deny"])
            self.assertEqual(row["candidate"], ["pass", "pass"])
            self.assertIn("heredoc", row["features"])
