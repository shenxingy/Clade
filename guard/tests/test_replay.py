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
    def replay(self, examples):
        with tempfile.TemporaryDirectory() as d:
            file = Path(d) / "cases.json"
            file.write_text(json.dumps(examples))
            file.chmod(0o600)
            argv = [sys.executable, "-I", str(Path(__file__).resolve().parents[1] / "replay.py"),
                    os.environ["CLADE_TEST_GUARD"], str(file), "--jobs", "2"]
            report = json.loads(subprocess.check_output(argv, timeout=30))
            self.assertTrue(report["network_blocked"])
            self.assertEqual(report["errors"], 0)
            self.assertEqual(report["total"], len(examples))
            return report

    def check_consumers(self, active, inert):
        # Both clients must retain every legacy denial on executable inputs.
        # Legacy rules also reject some text that is only being displayed.
        blocked = self.replay(active)
        displayed = self.replay(inert)
        for engine in ("old_claude", "old_codex", "go_claude", "go_codex"):
            with self.subTest(engine=engine):
                self.assertEqual(blocked["counts"][engine], {"deny": len(active)},
                                 blocked["differences"])
                if engine.startswith("go_"):
                    self.assertEqual(displayed["counts"][engine], {"pass": len(inert)},
                                     displayed["differences"])

    def test_sql_consumers(self):
        sql = "DROP TABLE IF EXISTS demo_books"
        batch = f"cat > batch.sql <<'SQL'\n{sql};\nSQL\n"
        script = f"psql -c '{sql}'"
        upload = f"cat > run.sh <<'SH'\n{script}\nSH\nrsync run.sh demo.invalid:jobs/\n"
        editor = ("python3 - <<'PY'\nfrom pathlib import Path\n"
                  f'Path("run.sh").write_text("{script}")\nPY\n')
        py = f"cursor.execute('{sql}')"
        js = f"db.exec('{sql}')"
        run = f"python3 - <<'PY'\nfrom subprocess import run\nrun(['psql', '-c', '{sql}'])\nPY"
        test = f"cat > test_db.py <<'PY'\ndef test_db():\n    {py}\nPY\n"
        module = f"cat > task.js <<'JS'\n{js}\nJS\n"
        search = f"/books/.exec('{sql}')"
        self.check_consumers([
            f'docker exec db psql -c "{sql}"', batch + "docker exec -i db psql < batch.sql",
            'query() { psql "$@"; }\n' + f"query -c '{sql}'", editor + "sh run.sh",
            upload + "ssh demo.invalid 'cd jobs && bash run.sh'", run,
            f'python3 -c "{py}"', test + "python3 -m pytest test_db.py",
            module + "node task.js", f"node <<'JS'\n{js}\nJS",
            f"node <<'JS'\n{search}; {js}\nJS",
            f"node <<'JS'\ntotal / count /{js}\nJS",
            f"node <<'JS'\ntotal / count /gi.exec('{sql}')\nJS",
            f"node <<'JS'\n/books/.exec({js})\nJS",
        ], [
            batch + "cat batch.sql", editor + "cat run.sh", upload,
            'query() { echo "$@"; }\n' + f"query -c '{sql}'",
            run.replace("run([", "print(["), f'python3 -c "print({sql!r})"',
            test.replace("cursor.execute", "print") + "python3 -m pytest test_db.py",
            module + "cat task.js", f"node <<'JS'\nconsole.log('{sql}')\nJS",
            f"node <<'JS'\n{search}\nJS",
            f"node <<'JS'\nconst match = /a\\/b[/]c/gi .exec('{sql}')\nJS",
            f"node <<'JS'\nfunction find() {{ return /demo/i.exec('{sql}') }}\nJS",
        ])

    def test_migration_launchers(self):
        job = "npx prisma migrate deploy"
        files = f"echo 'set -e' > start; echo '{job}' > task; "
        bundle = files + "cat start task > run.sh; "
        body = f"dir=jobs; echo '{job}' > \"$dir/job.sh\"; "
        self.check_consumers([
            bundle + "sh run.sh", files + 'sh -c "$(cat task)"',
            body + 'timeout 4 bash "$dir/job.sh"',
            body + 'launch() { sh "$1"; }; launch "$dir/job.sh" & wait',
            files + "cat start task | bash",
        ], [
            bundle + "cat run.sh", files + 'printf %s "$(cat task)"',
            body + 'cat "$dir/job.sh"', body + 'show() { cat "$1"; }; show "$dir/job.sh"',
            files + "cat start task | head",
        ])

    def test_cleanup_launchers(self):
        copy = 'cat > clean.sh <<\'EOF\'\nrm -rf "$HOME"\nEOF\nscp clean.sh demo.invalid:bin/\n'
        script = 'out=jobs; cat > "$out/task.sh" <<\'EOF\'\nrm -rf "$(choose_book)"\nEOF\n'
        helper = 'out=jobs; cat > "$out/task.sh" <<\'EOF\'\nclean() { rm -rf ~/.books/db; }\nclean\nEOF\n'
        fragment = "cat > fragment <<'EOF'\ncd books && rm -rf *\nEOF\n"
        write = """python3 - <<'PY'
from pathlib import Path
Path("clean.sh").write_text('rm -rf "$HOME"')
PY
"""
        cloud = "gcloud compute ssh demo --command "
        staged = "cat > clean.sh <<'EOF'\nrm -rf ~/books\nEOF\n"
        self.check_consumers([
            copy + "ssh demo.invalid 'cd bin && sh clean.sh'", write + "sh clean.sh",
            script + 'bash "$out/task.sh"', fragment + 'sh -c "$(cat fragment)"',
            helper + 'bash "$out/task.sh"', cloud + "'rm -rf ~/books'",
            cloud.rstrip() + "='rm -rf ~/books'",
            "./runner.sh bash -c 'rm -rf ~/books'",
        ], [
            copy, write + "cat clean.sh", script + 'cat "$out/task.sh"',
            fragment + 'printf %s "$(cat fragment)"', helper + 'cat "$out/task.sh"',
            cloud + "'printf %s ~/books'",
            cloud + """'echo "rm -rf ~/books"'""",
            staged + "echo 'echo ok' > clean.sh; ./runner.sh sh clean.sh",
            staged + "grep books clean.sh",
        ])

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
