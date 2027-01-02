"""Black-box tests. The hook receives JSON, never a shell command to execute."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]


class Guard(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)

    def check_guard(self, text, expected, runtime="claude", *, extra=(), **fields):
        payload = {"tool_name": "Bash", "tool_input": {"command": text, **fields},
                   "cwd": str(self.home)}
        process = subprocess.run(
            [os.environ["CLADE_TEST_GUARD"], "hook", "guard", "--runtime", runtime, *extra],
            input=json.dumps(payload), capture_output=True, text=True, timeout=10, check=True,
            cwd=self.home, env={"HOME": str(self.home), "PATH": os.defpath, "SHELL": "/bin/bash"},
        )
        self.assertEqual(process.stderr, "")
        if not process.stdout:
            self.assertEqual(expected, "pass", text)
            return {}
        reply = json.loads(process.stdout)["hookSpecificOutput"]
        if runtime == "kimi":
            self.assertNotIn("hookEventName", reply)
            self.assertNotIn("updatedInput", reply)
        else:
            self.assertEqual(reply["hookEventName"], "PreToolUse")
        if "updatedInput" in reply:
            result = "rewrite"
            if runtime == "codex":
                self.assertEqual(reply["permissionDecision"], "allow")
            else:
                self.assertNotIn("permissionDecision", reply)
        elif "permissionDecision" in reply:
            self.assertEqual(reply["permissionDecision"], "deny")
            self.assertTrue(reply["permissionDecisionReason"])
            result = "deny"
        else:
            self.assertTrue(reply["additionalContext"])
            result = "warn"
        self.assertEqual(expected, result, text)
        return reply

    def test_fixture_is_data_but_a_shell_reads_code(self):
        deletion = 'rm -rf "$(printf cache)"'
        for runtime in ("claude", "codex"):
            with self.subTest(runtime=runtime):
                self.check_guard("cat >example.txt <<'TEXT'\n" + deletion + "\nTEXT\n", "pass", runtime)
                self.check_guard("sh <<'TEXT'\n" + deletion + "\nTEXT\n", "deny", runtime)
                self.check_guard("cat <<TEXT\n$(rm -rf ~)\nTEXT\n", "deny", runtime)
                self.check_guard("printf '%s' '" + deletion + "' # rm -rf ~", "pass", runtime)

    def test_file_consumers_and_adjacent_operations(self):
        data = "rm -rf ~/project"
        for writer in ("cat > demo.sh", "cat >> demo.sh", "tee -a demo.sh"):
            text = writer + " <<'BODY'\n" + data + "\nBODY\n"
            self.check_guard(text, "pass")
            self.check_guard(text + "printf '%s' demo.sh", "pass")
            self.check_guard(text + "bash demo.sh", "deny")
            self.check_guard(text + data, "deny")
            self.check_guard(data + "\n" + text, "deny")
        self.check_guard("cat <<-'END' > demo.sh\n\t" + data + "\n\tEND\nsh ./demo.sh", "deny")
        self.check_guard("cat > job.sh <<'E'\n" + data + "\nE\nscp job.sh box: && ssh box sh job.sh", "deny")
        self.check_guard("cat > logs <<'A'; bash <<'B'\nexample\nA\n" + data + "\nB", "deny")
        self.check_guard("cat <<'E' | bash\n" + data + "\nE", "deny")
        self.check_guard("cat <<'E' > message\n" + data + "\nE\nbash -c 'echo ok'", "pass")
        self.check_guard("cat > sample <<'E'\n" + data + "\nE\n" + "cat <<'X'\nhi\nX\n" * 70, "pass")

    def test_consumers(self):
        for command in ("ssh box 'rm -rf ~'", "eval 'rm -rf ~'", "xargs -n 1 rm -rf ~",
                        "find ~ -exec rm -rf {} \\;", "sh -ec 'rm -rf ~'",
                        "printf '%s' 'rm -rf ~' | sh", "printf '%s' \"$(rm -rf ~)\""):
            with self.subTest(command=command):
                self.check_guard(command, "deny")

    def test_rewrite_only_the_live_operand(self):
        prefix = "cat <<'END' >sample\nrm -rf $OUT\nEND\n"
        for runtime in ("codex", "claude"):
            result = self.check_guard(prefix + 'rm -rf "$OUT/tree"', "rewrite", runtime, timeout=4567)
            self.assertTrue(result["updatedInput"]["command"].startswith(prefix + 'rm -rf "$' + '{OUT:?'))
            if runtime == "claude":
                self.assertEqual(result["updatedInput"]["timeout"], 4567)

    def test_fallback_and_unavailable_guard(self):
        for runtime in ("codex", "claude"):
            legacy = ("--legacy-root", str(ROOT))
            self.check_guard("echo '", "pass", runtime, extra=legacy)
            self.check_guard("rm -rf ~; echo '", "deny", runtime, extra=legacy)
            self.check_guard("echo '", "deny", runtime)

    def test_indirect_consumers(self):
        script = "rm -rf ~/cache"
        for text in (
            "python3 - <<'PY'\nimport os; os.system('" + script + "')\nPY",
            'python -c \'import os; os.system("rm -rf ~/cache")\'',
            "ssh demo 'bash -s' <<'CODE'\n" + script + "\nCODE",
            "printf '%s' 'rm -rf ~/cache' | ssh demo sh -s",
            "printf '%s' '/home' | xargs -n 1 rm -rf",
            "printf '%s' 'rm -rf ~/cache' | xargs -I{} bash -c '{}'",
            "find /home -exec sh -c 'rm -rf \"$1\"' sh {} \\;",
            "cat > a/task <<'E'\n" + script + "\nE\ncd a && sh task",
            "cat > note <<E\n`rm -rf ~/cache`\nE",
            "echo \"notes\ncat >f <<EOF\nend\"; " + script + "\nEOF",
            "printf '%s' 'rm -rf ~/cache' > job; sh job",
        ):
            for runtime in ("claude", "codex"):
                with self.subTest(text=text, runtime=runtime):
                    self.check_guard(text, "deny", runtime)
        for text in (
            "python3 - <<'PY'\n# os.system('rm -rf ~')\nprint(\"os.system('rm -rf ~')\")\nPY",
            "printf '%s' 'rm -rf ~/cache' | ssh demo cat",
            "printf '%s' 'rm -rf ~/cache' | xargs -I{} printf '%s' '{}'",
            "cat > note <<'TEXT'\nrm -rf ~/cache\nTEXT\nssh demo 'echo note'",
        ):
            self.check_guard(text, "pass")

    def test_configurable_protection_and_bad_policy(self):
        policy = self.home / "rules.json"
        rules = json.loads((ROOT / "guard/policy.json").read_text())
        rules["protected"].append("stable")
        policy.write_text(json.dumps(rules))
        extra = ("--policy", str(policy))
        self.check_guard("git push -f origin stable", "rewrite")
        self.check_guard("git push -f origin stable", "deny", extra=extra)
        rules["nesting"] = 0
        policy.write_text(json.dumps(rules))
        self.check_guard("echo ordinary", "deny", extra=extra)

    def test_process_search_and_data(self):
        self.check_guard("pgrep -af 'worker$' | head", "pass")
        self.check_guard("pgrep -af worker | head", "warn")
        self.check_guard("pgrep -af worker | grep -v pgrep | head", "pass")
        self.check_guard("echo sample # pkill -f worker", "pass")
        self.check_guard("pkill -f worker # only a note", "pass")
        self.check_guard("echo 'worker'; pkill -f worker", "pass")
        self.check_guard("pgrep -af worker; pkill -f worker", "deny")
        self.check_guard("pkill -f worker; echo next", "deny")

    def test_kimi_protocol(self):
        self.check_guard("printf harmless", "pass", "kimi")
        self.check_guard("pgrep -f worker", "pass", "kimi")
        self.check_guard("rm -rf ~", "deny", "kimi")
        self.check_guard('rm -rf "$OUTPUT"', "deny", "kimi")

    def test_migration_search_is_data(self):
        rules = json.loads((ROOT / "guard/policy.json").read_text())
        for pattern in rules["migrations"]:
            for runtime in ("claude", "codex"):
                with self.subTest(pattern=pattern, runtime=runtime):
                    self.check_guard("grep -F '" + pattern + "' sample.txt", "pass", runtime)
                    self.check_guard("cat <<'NOTE'\n" + pattern + "\nNOTE", "pass", runtime)
                    self.check_guard("DEMO=yes " + pattern, "deny", runtime)
        for runtime, config in (("claude", ".claude"), ("codex", ".clade")):
            flag = self.home / config / ".dev-mode"
            flag.parent.mkdir()
            flag.touch()
            self.check_guard(rules["migrations"][0], "pass", runtime)
            other = "codex" if runtime == "claude" else "claude"
            self.check_guard(rules["migrations"][0], "deny", other)
            self.check_guard("rm -rf ~", "deny", runtime)
            flag.unlink()

    def test_literal_code_is_only_read_at_a_consumer(self):
        for text in (
            "task='rm -rf ~'; eval \"$task\"",
            "task='rm -rf ~'; sh -c \"$task\"",
            "task='rm -rf ~'; ssh demo \"$task\"",
            "task=/home; rm -rf \"$task\"",
            "task=/home; rm -rf \"\u0024{task}/guest\"",
            "task='rm -rf ~'; (task=ok); eval \"$task\"",
            "task='rm -rf ~'; echo hi | task=ok; eval \"$task\"",
        ):
            with self.subTest(text=text):
                self.check_guard(text, "deny")
        for text in (
            "task='rm -rf ~'; echo \"$task\"",
            "task='rm -rf ~'; task='echo ok'; eval \"$task\"",
            "task='rm -rf ~'; eval 'echo \"$task\"'",
            "sh -c 'echo eval \"$1\"' demo 'rm -rf ~'",
        ):
            with self.subTest(text=text):
                self.check_guard(text, "pass")

    def test_pr_creation_in_checkout(self):
        subprocess.run(["git", "init", "-q", str(self.home)], check=True)
        workflow = self.home / ".github/workflows/ci.yml"
        workflow.parent.mkdir(parents=True)
        workflow.write_text("name: demo\n")
        prefix = "cat > message <<'NOTE'\nIt's an example of gh pr create\nNOTE\n"
        self.check_guard(prefix, "pass")
        self.check_guard(prefix + "gh pr -R team/sample create", "deny")
        self.check_guard(prefix + "operation='gh pr create'; eval \"$operation\"", "deny")
        self.check_guard(prefix + "gh pr create --dry-run", "pass")

    def test_fallback_rejects_bad_answers_before_kimi_conversion(self):
        root = self.home / "fallback"
        shell = root / "configs/hooks/pre-tool-guardian.sh"
        python = root / "plugins/clade/hooks/pre_tool_guardian.py"
        shell.parent.mkdir(parents=True)
        python.parent.mkdir(parents=True)
        extra = ("--legacy-root", str(root))

        def respond(fields):
            wire = json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", **fields}})
            shell.write_text("cat >/dev/null\ncat <<'END'\n" + wire + "\nEND\n")
            python.write_text("import sys\nsys.stdin.read()\nprint(" + repr(wire) + ")\n")

        for runtime in ("claude", "kimi", "codex"):
            decision = {"permissionDecision": "allow"} if runtime == "codex" else {}
            for fields in (
                {}, {"permissionDecision": "deny"}, {"permissionDecision": "bogus"},
                {"permissionDecision": "deny", "permissionDecisionReason": "stop",
                 "updatedInput": {"command": "echo wrong"}},
                {"updatedInput": {"command": None}, **decision},
                {"updatedInput": {"command": 42}, **decision},
                {"updatedInput": {"command": " "}, **decision},
                {"permissionDecisionReason": "stop", "additionalContext": "note"},
                {"permissionDecision": "allow", "additionalContext": "note"},
            ):
                with self.subTest(runtime=runtime, fields=fields):
                    respond(fields)
                    self.check_guard("echo '", "deny", runtime, extra=extra)
            respond({"updatedInput": {"command": "echo okay"}, **decision})
            self.check_guard("echo '", "deny" if runtime == "kimi" else "rewrite", runtime, extra=extra)
            respond({"permissionDecision": "deny", "permissionDecisionReason": "stop"})
            out = self.check_guard("echo '", "deny", runtime, extra=extra)
            self.assertEqual(out["permissionDecisionReason"], "stop")

    def test_output_is_data_until_consumed(self):
        script = "cat > demo <<'EOF'\nrm -rf ~\nEOF\n"
        for text in ("printf '%04d' 3 > note", "printf '%04d' 3 > note; cat note > copy",
                     script + "printf '' > demo; sh demo",
                     script + ": > demo; sh demo", script + "> demo; sh demo",
                     script + "cat > demo <<'EMPTY'\nEMPTY\nsh demo",
                     script + "printf '%s' '' | tee demo; sh demo"):
            with self.subTest(text=text):
                self.check_guard(text, "pass")
        self.check_guard("printf '%04d' 3 > note; sh note", "deny")
        self.check_guard(script + "printf '' >> demo; sh demo", "deny")
        self.check_guard(script + "printf '%s' 'echo ok' | tee -a demo; sh demo", "deny")

    def test_quoted_json_array_and_live_control(self):
        data, invocation = json.loads(
            (Path(__file__).parent / "fixtures/quoted-array.json").read_text()
        )
        for runtime in ("claude", "codex", "kimi"):
            with self.subTest(runtime=runtime):
                self.check_guard(data, "pass", runtime)
                self.check_guard(invocation, "deny", runtime)
        self.assertFalse((self.home / "specimen.json").exists())
