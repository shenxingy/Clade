"""Replay invented traffic through the CLI, including rows from the real relay hook."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "configs/scripts/task-messages.py"
HOOK = ROOT / "configs/hooks/correction-detector.sh"


class Messages(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.cwd = self.home
        self.env = {"HOME": tmp.name, "PATH": os.environ["PATH"], "CODEX_THREAD_ID": "trial"}
        self.file = self.home / ".local/state/clade/orchestration/messages.jsonl"
        self.log = self.home / "notes.log"
        self.log.write_text("Earlier work")
        self.log.chmod(0o600)
        self.env["CLADE_MESSAGE_LOG"] = str(self.log)

    def cli(self, *args, body="", error=False, script=CLI):
        result = subprocess.run([sys.executable, str(script), *args], cwd=self.cwd, env=self.env,
                                input=body, capture_output=True, text=True, timeout=10)
        if error:
            assert result.returncode == 2 and not result.stdout, result
            return result.stderr
        assert result.returncode == 0, result
        return json.loads(result.stdout)

    def send(self, kind, name, *args, body="Which format?", sender="fern", to="reed", task="t1", error=False):
        return self.cli("send", "--from", sender, "--to", to, "--task", task, "--kind", kind,
                        "--id", name, *args, body=body, error=error)

    def open_ids(self, *args):
        return [row["message_id"] for row in self.cli("read", "--mine", "reed", "--unanswered", *args)]

    def test_only_a_matching_explicit_answer_closes_one_question(self):
        assert self.open_ids() == [] and not self.file.exists()
        self.send("question", "blank", body="  ", error=True)
        self.send("question", "long", body="a" * 4097, error=True)
        assert not self.file.exists()
        self.send("question", "first")
        self.send("question", "other")
        self.send("question", "outgoing", sender="reed", to="fern")
        assert self.open_ids("--sent") == ["outgoing"]
        for kind in ("result", "refusal", "order", "correction"):
            self.send(kind, kind, sender="reed", to="fern", body="Done")
        for options in (dict(sender="fir", to="fern"), dict(sender="reed", to="elm"),
                        dict(sender="reed", to="fern", task="t2")):
            self.send("answer", "bad", "--reply-to", "first", error=True, **options)
        self.send("answer", "wrong", "--reply-to", "first", "--project", "another",
                  sender="reed", to="fern", error=True)
        assert self.open_ids() == ["first", "other"]
        self.send("answer", "ok", "--reply-to", "first", sender="reed", to="fern", body="Use CSV")
        assert self.open_ids() == ["other"]
        original = self.log.read_bytes()
        self.log.write_bytes(original[:-1])
        self.send("answer", "ok", "--reply-to", "first", sender="reed", to="fern", body="Use CSV")
        assert self.log.read_bytes() == original
        assert self.open_ids() == ["other"]
        assert self.cli("read", "--mine", "fern")[-1]["text"] == "Use CSV"
        self.send("answer", "late", "--reply-to", "first", sender="reed", to="fern", error=True)
        assert self.open_ids("--task", "t2") == []
        plugin = ROOT / "plugins/clade/skills/tasks/scripts/task-messages.py"
        row, = self.cli("read", "--mine", "reed", "--unanswered", script=plugin)
        assert row["message_id"] == "other"

    def test_close_check_requires_observed_clearance_and_never_changes_the_inbox(self):
        clear = dict(lane="reed", pane="%91", session_id="s1", managed=True, idle=True, accepted=True,
                     dialog=False, jobs=0, questions=0, unpushed=0, unread=0, duties=[])
        def look(row, protected=None, **options):
            body = json.dumps(dict(protected_panes=protected or [], lanes=[row]))
            return self.cli("close-check", body=body, **options)[0]
        assert look(clear)["reasons"] == ["typed inbox missing"] and not self.file.exists()
        body = json.dumps(dict(protected_panes=[], lanes=[clear]))
        assert self.cli("close-check", "--inbox-unused", body=body)[0]["decision"] == "review"
        assert not self.file.exists()
        self.file.parent.mkdir(mode=0o700, parents=True)
        self.file.touch(mode=0o600)
        assert look(clear)["decision"] == "review"
        for key in ("lane", "session_id"):
            secret = "sk-" + "a" * 48
            bad = json.dumps(dict(protected_panes=[], lanes=[dict(clear, **{key: secret})]))
            assert secret not in self.cli("close-check", body=bad, error=True)
        assert look(clear, ["%91"])["reasons"] == ["protected"]
        for key in clear.keys() - {"lane", "pane"}:
            assert look({k: v for k, v in clear.items() if k != key})["decision"] == "hold", key
        for key, value in (("managed", False), ("jobs", 1), ("idle", False), ("dialog", True),
                           ("accepted", False), ("questions", 1), ("unpushed", 2), ("unread", 1),
                           ("jobs", False), ("questions", -1), ("dialog", 0)):
            assert look(dict(clear, **{key: value}))["decision"] == "hold", key
        for duty in (None, {}, {"successor": "reed", "accepted": True}, {"successor": "fern"}):
            assert look(dict(clear, duties=[duty]))["decision"] == "hold"
        assert look(dict(clear, duties=[{"successor": "fern", "accepted": True}]))["decision"] == "review"
        pair = [dict(clear, duties=[{"successor": "fern", "accepted": True}]),
                dict(clear, lane="fern", pane="%92", session_id="s2")]
        decisions = self.cli("close-check", body=json.dumps(dict(protected_panes=[], lanes=pair)))
        assert [row["decision"] for row in decisions] == ["review", "hold"]
        for rows in ([dict(clear, pane="91")], [clear, clear], [clear, dict(clear, lane="fern", pane="%92")]):
            self.cli("close-check", body=json.dumps(dict(protected_panes=[], lanes=rows)), error=True)
        self.cli("close-check", body=json.dumps(dict(lanes=[clear])), error=True)
        self.send("question", "format", body="not for the report")
        old = self.file.read_bytes()
        assert self.cli("close-check", "--inbox-unused", body=body)[0]["decision"] == "hold"
        for lane in ("fern", "reed"):
            row = look(dict(clear, lane=lane))
            assert row["reasons"] == ["unanswered typed question"] and "not for the report" not in str(row)
        assert self.file.read_bytes() == old
        self.send("answer", "csv", "--reply-to", "format", sender="reed", to="fern")
        assert look(clear)["decision"] == "review"

    def test_step_is_optional_exact_and_part_of_the_retry(self):
        self.send("result", "bad", "--step", "staging", error=True)
        assert not self.file.exists()
        for step in ("editing", "checking", "on_dev", "live"):
            self.send("result", step, "--step", step)
            assert self.send("result", step, "--step", step)["duplicate"]
            self.send("result", step, error=True)
            assert f" step={step} | " in self.log.read_text()
        self.send("result", "plain", body="Live: example")
        self.send("result", "plain", "--step", "live", body="Live: example", error=True)
        rows = self.cli("read", "--mine", "reed")
        assert [r.get("step") for r in rows] == ["editing", "checking", "on_dev", "live", None]
        assert "step" not in rows[-1]
        self.file.write_text(self.file.read_text().replace('"step": "live"', '"step": "soon"'))
        self.cli("read", "--mine", "reed", error=True)

    def test_real_hook_replay_keeps_inferred_and_legacy_questions(self):
        state = self.home / ".local/state/clade"
        state.mkdir(parents=True)
        patterns = state / "relay-patterns"
        patterns.write_text("sprout:\n")
        patterns.chmod(0o600)
        for prompt in ("[relay] from=fern to=reed kind=question private=0 task=t1\nWhich day?",
                       "[relay] from=reed to=fern kind=answer private=0 task=t1\nYes",
                       "sprout: hidden words?"):
            result = subprocess.run(["bash", str(HOOK)], cwd=self.home,
                                    env=dict(self.env, CLADE_RELAY_TO="reed"),
                                    input=json.dumps(dict(prompt=prompt, session_id="trial")),
                                    text=True, capture_output=True, timeout=10)
            assert result.returncode == 0, result
        first, second = self.open_ids()
        assert "hidden words" not in self.file.read_text()
        self.send("answer", "linked", "--reply-to", first, sender="reed", to="fern", body="Tuesday")
        remaining, = self.cli("read", "--mine", "reed", "--unanswered")
        assert remaining["message_id"] == second and remaining["kind_source"] == "inferred"
        assert remaining["private"] and remaining["text"] is None and remaining["task"] is None
        self.cli("send", "--from", "reed", "--to", "sprout", "--kind", "answer",
                 "--reply-to", second, body="hidden reply")
        assert self.open_ids() == []
        assert "hidden reply" not in self.file.read_text() + self.log.read_text()

    def test_retry_after_mirror_loss_concurrency_and_privacy(self):
        key = "sk-" + "a" * 48
        def retry(_):
            return self.send("question", "same", body="第一行\nsecond " + key)
        with ThreadPoolExecutor(max_workers=3) as pool:
            assert len({r["message_id"] for r in pool.map(retry, range(3))}) == 1
        assert self.open_ids() == ["same"]
        assert self.log.read_text().splitlines()[0] == "Earlier work"
        assert len(self.log.read_text().splitlines()) == 2
        assert key not in self.file.read_text() + self.log.read_text()
        self.send("question", "same", body="different", error=True)
        self.log.write_text("Earlier work\n")
        self.env["CODEX_THREAD_ID"] = "replacement"
        retry(None)
        assert len(self.log.read_text().splitlines()) == 2
        assert json.loads(self.file.read_text())["session_id"] == "trial"
        self.send("question", "secret", "--private", body="private body")
        (self.home / ".claude").mkdir(exist_ok=True)
        (self.home / ".claude/conversation-mode").touch()
        self.send("order", "marked", body="private body")
        assert "private body" not in self.file.read_text() + self.log.read_text()
        assert self.file.stat().st_mode & 0o777 == 0o600
        assert self.file.parent.stat().st_mode & 0o777 == 0o700

    def test_privacy_from_parent_profile_list_and_config(self):
        project = self.home / "book"
        self.cwd = project / "part"
        self.cwd.mkdir(parents=True)
        self.env["CLAUDE_PROJECT_DIR"] = str(self.home / "elsewhere")
        profile = self.home / ".claude-profiles/second"
        config = self.home / "config"
        for name, marker, content in [
                ("parent", project / ".claude/conversation-mode", ""),
                ("session", profile / "private-sessions/trial", ""),
                ("listed", profile / "private-projects", str(project)),
                ("custom", config / "private-sessions/trial", "")]:
            with self.subTest(marker=name):
                self.env["CLAUDE_CONFIG_DIR"] = str(config)
                marker.parent.mkdir(parents=True, exist_ok=True)
                marker.write_text(content)
                result = self.send("order", name, body="withheld " + name)
                marker.unlink()
                assert result["private"]
                assert "withheld" not in self.file.read_text() + self.log.read_text()
        assert not self.send("order", "clear", body="visible")["private"]
        listing = config / "private-projects"
        listing.symlink_to(config / "missing")
        assert self.send("question", "broken", body="withheld")["private"]
        listing.unlink()
        listing.mkdir()
        assert self.send("question", "directory", body="withheld")["private"]
        assert "withheld" not in self.file.read_text() + self.log.read_text()

    def test_unsafe_or_torn_log_never_looks_like_an_empty_inbox(self):
        self.log.chmod(0o644)
        self.send("order", "bad", error=True)
        self.log.chmod(0o600)
        self.send("order", "ok")
        self.send("question", "same-file", "--log", str(self.file), error=True)
        self.file.chmod(0o644)
        self.cli("read", "--mine", "reed", error=True)
        self.file.chmod(0o600)
        with self.file.open("ab") as f:
            f.write(b'{"text":"unfinished')
        self.cli("read", "--mine", "reed", "--unanswered", error=True)
        self.send("question", "next", error=True)
        self.file.rename(self.home / "saved")
        self.file.symlink_to(self.log)
        self.send("question", "next", error=True)
        assert "unfinished" not in self.log.read_text()


if __name__ == "__main__":
    import unittest
    unittest.main()
