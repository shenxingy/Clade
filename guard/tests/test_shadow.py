"""Exercise the shipped entry points with invented hook input in a private home."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import hmac
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[2]
KEY = bytes(range(32))
BUILD = "go build -trimpath -buildvcs=false -o demo ."
DELETE = "rm -rf ."


@unittest.skipUnless(sys.platform == "linux", "the optional hook recorder needs Linux")
class Shadow(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)
        self.env = {"HOME": home.name, "PATH": os.defpath, "SHELL": "/bin/bash"}
        shell = self.home / "pre-tool-guardian.sh"
        shutil.copyfile(ROOT / "configs/hooks" / shell.name, shell)
        shell.chmod(0o700)
        (self.home / "lib").symlink_to(ROOT / "configs/hooks/lib")
        self.hooks = {
            "claude": ["bash", shell],
            "codex": [sys.executable, "-I", ROOT / "plugins/clade/hooks/pre_tool_guardian.py"],
            "kimi": ["bash", ROOT / "configs/kimi-hooks/decision-to-kimi.sh", shell],
        }
        self.directory = self.home / ".clade-guard-shadow"
        self.directory.mkdir(mode=0o700)
        self.key = self.directory / "key"
        self.key.write_bytes(KEY)
        self.key.chmod(0o600)
        self.binary = self.directory / "clade"
        shutil.copyfile(os.environ["CLADE_TEST_GUARD"], self.binary)
        self.binary.chmod(0o700)

    def event(self, text, tool="Bash"):
        return json.dumps({"tool_name": tool, "hook_event_name": "PreToolUse",
                           "tool_input": {"command": text, "description": "secret detail",
                                          "timeout": 500000},
                           "cwd": str(self.home), "agent_id": "test-agent"}).encode()

    def hook(self, client, text, *, disabled=False, timeout=8):
        env = self.env.copy()
        if disabled:
            env["CLADE_GUARD_NO_SHADOW"] = "1"
        p = subprocess.run(self.hooks[client], input=self.event(text), env=env, cwd=self.home,
                           capture_output=True, timeout=timeout, check=True)
        self.assertEqual(p.stderr, b"")
        return p.stdout

    def record(self, payload, old="pass", client="claude"):
        p = subprocess.run([self.binary, "hook", "shadow", client, old], input=payload,
                           cwd=self.home, env=self.env, capture_output=True, timeout=5)
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""))

    def rows(self, client, count):
        path = self.directory / (client + ".jsonl")
        end = time.monotonic() + 4
        while time.monotonic() < end:
            if path.exists() and path.read_bytes().count(b"\n") >= count:
                break
            time.sleep(0.02)
        self.assertTrue(path.is_file(), client)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        rows = [json.loads(row) for row in path.read_bytes().splitlines()]
        self.assertEqual(len(rows), count)
        return rows

    def expected(self, text, old, new):
        digest = hmac.new(KEY, text.encode(), hashlib.sha256).hexdigest()
        return {"old": old, "new": new, "hash": digest}

    def test_unchanged_bytes_and_private_records(self):
        for client in self.hooks:
            rewrite = "deny" if client == "kimi" else "rewrite"
            warn = "warn" if client == "claude" else "pass"
            expected = []
            for text, old, new in [
                ("echo 'using a private value ☃'", "pass", "pass"),
                ("rm -rf ~", "deny", "deny"),
                ("git push -f origin topic", rewrite, rewrite),
                ("sleep 420", warn, warn),
                ("cat <<'TEXT'\nrm -rf ~\nTEXT\n", "deny", "pass"),
                ("echo '", "pass", "fallback"),
            ]:
                with self.subTest(client=client, text=text):
                    baseline = self.hook(client, text, disabled=True)
                    self.assertEqual(self.hook(client, text), baseline)
                    self.assertEqual(bool(baseline), old != "pass")
                    expected.append(self.expected(text, old, new))
                    self.assertCountEqual(self.rows(client, len(expected)), expected)
        self.assertEqual({f.name for f in self.directory.iterdir()},
                         {"clade", "key", "claude.jsonl", "codex.jsonl", "kimi.jsonl"})

    def test_disabled_without_executable(self):
        self.binary.rename(self.directory / "off")
        for client in self.hooks:
            self.assertIn(b'"deny"', self.hook(client, "rm -rf ~"))
            self.assertEqual(self.hook(client, "echo ok"), b"")
        self.assertEqual(list(self.directory.glob("*.jsonl")), [])

    def test_fallback_is_not_an_extra_observation(self):
        for client in self.hooks:
            p = subprocess.run([self.binary, "hook", "guard", "--runtime", client,
                                "--legacy-root", ROOT], input=self.event("echo '"),
                               cwd=self.home, env=self.env, capture_output=True, timeout=6)
            self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""))
        self.hook("claude", "echo sentinel")
        self.assertEqual(self.rows("claude", 1), [self.expected("echo sentinel", "pass", "pass")])
        self.assertFalse((self.directory / "codex.jsonl").exists())

    def test_drop_invalid_key_and_oversize_event(self):
        self.key.write_bytes(KEY[:8])
        self.record(self.event("echo ignored") + b"\0")
        self.assertFalse((self.directory / "claude.jsonl").exists())
        self.key.write_bytes(KEY)
        event = json.loads(self.event("echo oversized"))
        event["tool_input"]["description"] = "a" * (2 << 20)
        p = subprocess.run(self.hooks["codex"], input=json.dumps(event).encode(),
                           cwd=self.home, env=self.env, capture_output=True, timeout=4)
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""))
        self.hook("codex", "echo sentinel")
        self.assertEqual(self.rows("codex", 1), [self.expected("echo sentinel", "pass", "pass")])

    def test_unresponsive_or_crashing_child_cannot_answer(self):
        text = "rm -rf ~"
        for client in self.hooks:
            baseline = self.hook(client, text, disabled=True)
            for i, body in enumerate(("echo bogus; echo error >&2; exit 1", "exec /bin/sleep 8")):
                marker = self.home / f"{client}-{i}"
                self.binary.write_text(f'#!/bin/sh\necho "$@" >> "{marker}"\n' + body + "\n")
                self.assertEqual(self.hook(client, text, timeout=2), baseline)
                self.assertEqual(self.hook(client, "echo ok", timeout=2), b"")
                end = time.monotonic() + 2
                while time.monotonic() < end:
                    if marker.exists() and marker.read_text().count("\n") == 2:
                        break
                    time.sleep(0.01)
                self.assertCountEqual(marker.read_text().splitlines(),
                                      [f"hook shadow {client} deny", f"hook shadow {client} pass"])

    def test_bad_frames_and_unsafe_destinations(self):
        frame = self.event("echo ok") + b"\0"
        self.record(self.event("echo ok"))
        self.record(frame + b"x" * (2 << 20))
        self.record(self.event("echo ok", "Read") + b"\0")
        self.record(frame, "untrusted")
        self.record(frame, client="../other")
        self.record(b"{}\0")
        self.key.chmod(0o644)
        self.record(frame)
        self.key.chmod(0o600)
        self.directory.chmod(0o755)
        self.record(frame)
        self.directory.chmod(0o700)
        path = self.directory / "claude.jsonl"
        self.assertFalse(path.exists())
        target = self.home / "untouched"
        target.write_bytes(b"safe")
        target.chmod(0o600)
        path.symlink_to(target)
        self.record(frame)
        path.rename(self.directory / "link")
        os.link(target, path)
        self.record(frame)
        self.assertEqual(target.read_bytes(), b"safe")
        path.rename(self.directory / "hardlink")
        path.touch(mode=0o644)
        path.chmod(0o644)
        self.record(frame)
        self.assertEqual(path.stat().st_size, 0)
        path.rename(self.directory / "public")
        os.mkfifo(path, 0o600)
        self.record(frame)

    def test_no_execution_and_distinct_rewrite(self):
        text = "touch should-never-exist"
        self.record(self.event(text) + b"\0")
        self.assertFalse((self.home / "should-never-exist").exists())
        push = "git push -f origin topic"
        self.record(self.event(push) + b"\0different", "rewrite")
        self.assertEqual(self.rows("claude", 2),
                         [self.expected(text, "pass", "pass"),
                          self.expected(push, "rewrite", "rewrite-different")])

    def test_concurrent_appends(self):
        inputs = ["echo number-" + str(i) for i in range(24)]
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda s: self.record(self.event(s) + b"\0"), inputs))
        self.assertCountEqual(self.rows("claude", len(inputs)),
                              [self.expected(s, "pass", "pass") for s in inputs])

    def test_build_flags_and_current_directory(self):
        # Older Codex versions read r and f from unrelated options and
        # mistook the package argument for the target of a recursive delete.
        for client in self.hooks:
            self.assertEqual(self.hook(client, BUILD), b"")
            self.assertIn(b'"deny"', self.hook(client, DELETE))
            self.assertCountEqual(self.rows(client, 2), [self.expected(BUILD, "pass", "pass"),
                                                         self.expected(DELETE, "deny", "deny")])
        # The same event from a stale plugin must surface the disagreement.
        self.record(self.event(BUILD) + b"\0", old="deny", client="codex")
        self.assertEqual(self.rows("codex", 3)[-1], self.expected(BUILD, "deny", "pass"))
