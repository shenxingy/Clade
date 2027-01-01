"""configs/scripts/agent-patrol.py — what every agent session is doing, read from outside.

Every test runs the real command on a temporary HOME, with stand-ins for
`claude`, `gh`, `ssh`, `tmux` and `ps` first on PATH, and asserts on what the
command prints. Record shapes are those of Claude Code 2.1.357 and Codex
transcripts by key and type; ids, names and text are invented.

With CLADE_PATROL_SCRIPT set, that file is run instead:
test_agent_patrol_can_fire.py points it at a mutated copy.
"""

from __future__ import annotations

import datetime
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[2]
_SCRIPT = os.environ.get("CLADE_PATROL_SCRIPT") or str(_REPO / "configs" / "scripts" / "agent-patrol.py")

# ─── Fixture builders ───────────────────────────────────────────────────────


def stamp(minutes_ago: float) -> str:
    at = datetime.datetime.fromtimestamp(time.time() - minutes_ago * 60, datetime.timezone.utc)
    return at.strftime("%Y-%m-%dT%H:%M:%S.") + f"{at.microsecond // 1000:03d}Z"


def said(ago: float, text: str, stop: str | None = "end_turn", **extra) -> dict:
    return {"type": "assistant", "timestamp": stamp(ago), "isSidechain": False,
            "message": {"role": "assistant", "stop_reason": stop, "content": [{"type": "text", "text": text}]}, **extra}


def called(ago: float, call: str, tool: str, **payload) -> dict:
    return {"type": "assistant", "timestamp": stamp(ago), "isSidechain": False,
            "message": {"role": "assistant", "stop_reason": "tool_use",
                        "content": [{"type": "tool_use", "id": call, "name": tool, "input": payload}]}}


def returned(ago: float, call: str, result: object = None, text: str = "ok") -> dict:
    return {"type": "user", "timestamp": stamp(ago), "isSidechain": False, "toolUseResult": result or {"stdout": text},
            "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": call, "content": text}]}}


def asked(ago: float, text: str, **extra) -> dict:
    return {"type": "user", "timestamp": stamp(ago), "isSidechain": False,
            "message": {"role": "user", "content": text}, **extra}


def turn_over(ago: float) -> dict:
    return {"type": "system", "subtype": "turn_duration", "timestamp": stamp(ago), "isSidechain": False}


def notice(task: str, status: str = "completed") -> str:
    return f"<task-notification>\n<task-id>{task}</task-id>\n<status>{status}</status>\n</task-notification>"


def in_background(ago: float, call: str, task: str, what: str) -> list[dict]:
    return [called(ago, call, "Bash", command="x", description=what, run_in_background=True),
            returned(ago, call, {"backgroundTaskId": task})]


def executable(path: Path, body: str) -> None:
    path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
    path.chmod(0o755)


class Fleet:
    """A HOME with sessions, and a PATH whose commands answer from files in it."""

    def __init__(self, root: Path):
        self.home, self.bin = root / "home", root / "bin"
        self.home.mkdir()
        self.bin.mkdir()
        self.listed: dict[str, list[dict]] = {}
        self.account("one")
        executable(self.bin / "claude", '[ "$1 $2" = "agents --json" ] && cat "$CLAUDE_CONFIG_DIR/listed"\n')
        for absent in ("gh", "ssh", "tmux"):
            executable(self.bin / absent, "echo 'no answer here' >&2; exit 1\n")

    def account(self, name: str) -> Path:
        config = self.home / ".claude-profiles" / name
        (config / "projects" / "-work").mkdir(parents=True, exist_ok=True)
        self.listed.setdefault(name, [])
        (config / "listed").write_text(json.dumps(self.listed[name]), encoding="utf-8")
        return config

    def session(self, name: str, status: str, records: list[dict] | None, account: str = "one", **entry) -> None:
        self.account(account)
        self.listed[account].append({"pid": 4000 + len(self.listed[account]), "kind": "interactive", "name": name,
                                     "sessionId": f"id-{name}", "status": status, **entry})
        config = self.account(account)
        if records is not None:
            lines = "".join(json.dumps(r) + "\n" for r in records)
            (config / "projects" / "-work" / f"id-{name}.jsonl").write_text(lines, encoding="utf-8")

    def left(self, name: str, records: list[dict], account: str = "one") -> Path:
        """A transcript whose session is no longer in the list of live ones."""

        path = self.account(account) / "projects" / "-work" / f"id-{name}.jsonl"
        path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
        last = datetime.datetime.fromisoformat(records[-1]["timestamp"].replace("Z", "+00:00")).timestamp()
        os.utime(path, (last, last))
        return path

    def thread(self, name: str, events: list[tuple[float, str, dict]], by: str | None = "user", **meta) -> Path:
        home = self.home / ".codex"
        day = home / "sessions" / "2026" / "12" / "24"
        day.mkdir(parents=True, exist_ok=True)
        records = [{"timestamp": stamp(90), "type": "session_meta", "payload": {"id": f"id-{name}", "thread_source": by, "source": "vscode", **meta}}]
        records += [{"timestamp": stamp(ago), "type": "event_msg", "payload": {"type": kind, **more}} for ago, kind, more in events]
        path = day / f"rollout-{name}.jsonl"
        path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
        with open(home / "session_index.jsonl", "a", encoding="utf-8") as index:
            index.write(json.dumps({"id": f"id-{name}", "thread_name": name}) + "\n")
        return path

    def config(self, **settings) -> None:
        (self.home / ".clade").mkdir(exist_ok=True)
        (self.home / ".clade" / "patrol.json").write_text(json.dumps(settings), encoding="utf-8")

    def run(self, *arguments: str) -> subprocess.CompletedProcess:
        env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CONFIG_DIR", "CODEX_HOME")}
        env.update(HOME=str(self.home), PATH=f"{self.bin}{os.pathsep}{env['PATH']}", PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run([sys.executable, _SCRIPT, *arguments], env=env, capture_output=True, text=True, timeout=60)

    def text(self, *arguments: str) -> str:
        done = self.run(*arguments)
        assert done.returncode == 0, done.stderr
        return done.stdout

    def facts(self, *arguments: str) -> dict:
        return json.loads(self.text("--json", *arguments))

    def one(self, name: str, *arguments: str) -> dict:
        rows = [s for s in self.facts(*arguments)["sessions"] if s["name"] == name]
        assert len(rows) == 1, rows
        rows[0]["minutes"] = None if rows[0]["since"] is None else round((time.time() - rows[0]["since"]) / 60)
        return rows[0]


@pytest.fixture
def fleet(tmp_path):
    return Fleet(tmp_path)


# ─── What a session is doing ────────────────────────────────────────────────


def test_a_session_whose_turn_is_over_is_free_since_then(fleet):
    fleet.session("lane", "idle", [asked(50, "go"), said(41, "**Done.** It is merged.\nMore."), turn_over(40)])
    row = fleet.one("lane")
    assert (row["state"], row["minutes"], row["last_words"]) == ("free", 41, "Done. It is merged.")
    assert 'one/lane  41 min    said last: "Done. It is merged."' in fleet.text()


def test_a_free_session_is_listed_only_after_idle_min(fleet):
    fleet.session("lane", "idle", [said(7, "Done.")])
    assert "FREE" not in fleet.text()
    assert "1 free" in fleet.text()
    assert "one/lane" in fleet.text("--idle-min", "5")


def test_a_running_shell_job_is_not_idleness(fleet):
    fleet.session("lane", "busy", [*in_background(60, "c1", "b1", "Run the long suite"), said(30, "I wait."), turn_over(30)])
    row = fleet.one("lane")
    assert (row["state"], row["minutes"], row["detail"]) == ("own-job", 30, "Run the long suite")


@pytest.mark.parametrize("launch, label", [
    ({"taskType": "local_workflow", "taskId": "w1", "workflowName": "audit"}, "workflow: audit"),
    ({"isAsync": True, "agentId": "a1", "description": "read the docs"}, "agent: read the docs"),
    ({"resumedAgentId": "a1"}, "agent, resumed"),
    ({"taskId": "m1", "timeoutMs": 1000}, "monitor: Watch the build"),
])
def test_each_kind_of_own_job_is_named(fleet, launch, label):
    fleet.session("lane", "busy", [called(60, "c1", "Any", description="Watch the build"), returned(60, "c1", launch), said(30, "I wait.")])
    assert fleet.one("lane")["detail"] == label


def test_an_ended_job_is_not_named(fleet):
    ended = {"type": "queue-operation", "timestamp": stamp(40), "content": notice("b2", "failed")}
    fleet.session("lane", "busy", [*in_background(61, "c1", "b1", "first"), *in_background(60, "c2", "b2", "second"),
                                   ended, said(30, "I wait.")])
    assert fleet.one("lane")["detail"] == "first"


def test_a_notice_that_stands_before_its_launch_still_ends_the_job(fleet):
    fleet.session("lane", "busy", [*in_background(61, "c1", "b1", "first"), asked(60, notice("b2")),
                                   *in_background(60, "c2", "b2", "second"), said(30, "I wait.")])
    assert fleet.one("lane")["detail"] == "first"


def test_a_job_the_session_stopped_is_not_named(fleet):
    fleet.session("lane", "busy", [*in_background(61, "c1", "b1", "first"), *in_background(60, "c2", "b2", "second"),
                                   returned(50, "c3", {"task_id": "b2", "task_type": "local_bash"}), said(30, "I wait.")])
    assert fleet.one("lane")["detail"] == "first"


@pytest.mark.parametrize("quoted", [
    returned(40, "c9", text=notice("b1")),
    asked(40, notice("b1", "running")),
])
def test_text_that_only_looks_like_an_end_ends_nothing(fleet, quoted):
    fleet.session("lane", "busy", [*in_background(60, "c1", "b1", "first"), quoted, said(30, "I wait.")])
    assert fleet.one("lane")["detail"] == "first"


def test_a_job_from_before_the_part_read_is_said_to_be_so(fleet):
    fleet.session("lane", "busy", [said(30, "I wait.")])
    row = fleet.one("lane")
    assert (row["state"], row["detail"]) == ("own-job", "started before the part that was read")


def test_waiting_for_an_own_job_inside_the_turn_is_waiting_too(fleet):
    fleet.session("lane", "busy", [*in_background(60, "c1", "b1", "the suite"), called(50, "c2", "TaskOutput", task_id="b1")])
    row = fleet.one("lane")
    assert (row["state"], row["minutes"], row["detail"]) == ("own-job", 50, "the suite")


def test_a_session_that_ended_at_work_needs_the_leader(fleet):
    fleet.left("lead", [asked(50, "go"), called(41, "c1", "Bash", description="Open the next one"), returned(40, "c1")])
    fleet.session("lane", "busy", [asked(1, "go")])
    row = fleet.one("id-lead")
    assert (row["state"], row["minutes"], row["account"]) == ("ended", 40, "one")
    text = fleet.text()
    assert "2 sessions. 1 need you" in text
    assert "one/id-lead  40 min  ended: no process, in the middle of a turn; claude --resume id-lead" in text


def test_a_session_that_ended_is_shown_by_its_own_name(fleet):
    titled = {"type": "agent-name", "agentName": "lead", "sessionId": "id-x"}
    fleet.left("x", [titled, asked(40, "go")])
    assert fleet.one("lead")["id"] == "id-x"


@pytest.mark.parametrize("why, records", [
    ("its turn was over", [asked(50, "go"), said(40, "Done.")]),
    ("a person stopped it", [asked(50, "go"), asked(40, "[Request interrupted by user]")]),
    ("a script ran it", [asked(40, "go", entrypoint="sdk-cli")]),
    ("it is long ago", [asked(13 * 60, "go")]),
    ("it holds no turn", [turn_over(40)]),
    ("it began after the list was read", [asked(-1, "go")]),
])
def test_a_session_closed_on_purpose_is_not_reported(fleet, why, records):
    fleet.left("lane", records)
    assert fleet.facts()["sessions"] == [], why


def test_how_long_an_ended_session_stays_listed_can_be_set(fleet):
    fleet.left("lane", [asked(13 * 60, "go")])
    assert fleet.one("id-lane", "--ended-hours", "14")["state"] == "ended"


def test_a_session_alive_under_another_account_has_not_ended(fleet):
    fleet.left("lane", [asked(40, "go")])
    fleet.session("lane", "busy", [asked(1, "go")], account="two")
    assert [(row["account"], row["state"]) for row in fleet.facts()["sessions"]] == [("two", "working")]


def test_without_the_full_list_of_live_sessions_none_is_called_ended(fleet):
    fleet.left("lane", [asked(40, "go")])
    (fleet.account("two") / "listed").unlink()
    facts = fleet.facts()
    assert facts["sessions"] == []
    assert any(line.startswith("sessions that ended at work: ") for line in facts["not_measured"])


def test_an_open_dialog_needs_the_leader(fleet):
    fleet.session("lane", "waiting", [said(600, "Pushed.")], waitingFor="permission prompt")
    row = fleet.one("lane")
    assert (row["state"], row["detail"], row["minutes"]) == ("asks", "permission prompt", 600)
    text = fleet.text()
    assert text.index("NEEDS YOU") < text.index("one/lane  10.0 h  asks: permission prompt")


def test_an_answer_cut_off_by_an_api_error_is_not_free(fleet):
    fleet.session("lane", "idle", [asked(50, "go"), said(40, "API Error: No response", "stop_sequence", isApiErrorMessage=True)])
    row = fleet.one("lane")
    assert (row["state"], row["minutes"], row["detail"]) == ("cut-off", 40, "API Error: No response")


def test_a_usage_limit_is_named_as_one(fleet):
    fleet.session("lane", "idle", [said(40, "You've hit your weekly limit · resets 8am", "stop_sequence", isApiErrorMessage=True)])
    assert fleet.one("lane")["state"] == "usage-limit"


def test_an_api_error_that_was_answered_is_over(fleet):
    fleet.session("lane", "idle", [said(40, "API Error", "stop_sequence", isApiErrorMessage=True), asked(30, "go on"), said(20, "Done.")])
    assert fleet.one("lane")["state"] == "free"


def test_a_long_tool_call_is_silent_with_its_name(fleet):
    records = [called(41, "c0", "Read"), returned(41, "c0"), called(40, "c1", "Bash", description="Run the suite")]
    fleet.session("lane", "busy", records)
    row = fleet.one("lane")
    assert (row["state"], row["minutes"], row["detail"]) == ("silent", 40, "in one tool call, Bash: Run the suite")
    assert fleet.one("lane", "--quiet-min", "60")["state"] == "working"


def test_a_call_that_came_back_is_not_what_the_session_waits_for(fleet):
    fleet.session("lane", "busy", [called(31, "c1", "Bash", description="done"), returned(30, "c1")])
    assert fleet.one("lane")["detail"] == "waits for the model"


def test_a_line_to_the_model_that_fails_is_told_from_a_long_thought(fleet):
    tries = [{"type": "api-request", "timestamp": stamp(30 - n)} for n in range(4)]
    fleet.session("cut", "busy", [asked(31, "go"), *tries])
    fleet.session("thinks", "busy", [asked(31, "go"), tries[0]])
    fleet.session("recovered", "busy", [asked(33, "go"), *tries, said(20, "I look.", "tool_use")])
    assert fleet.one("cut")["detail"] == "no answer from the model, try 4"
    assert fleet.one("thinks")["detail"] == "waits for the model"
    assert fleet.one("recovered")["detail"] == "waits for the model"


def test_a_compaction_summary_is_not_an_event(fleet):
    fleet.session("lane", "idle", [said(60, "Done."), asked(5, "This session is being continued", isCompactSummary=True)])
    assert fleet.one("lane")["minutes"] == 60


def test_a_record_with_an_older_stamp_does_not_turn_the_clock_back(fleet):
    fleet.session("lane", "busy", [asked(2, "go"), asked(200, "an attachment stamped when it was made")])
    assert fleet.one("lane")["state"] == "working"


def test_a_hook_that_sends_the_session_back_reopens_the_turn(fleet):
    fleet.session("lane", "busy", [said(50, "Done."), asked(50, "Stop hook feedback", isMeta=True), called(40, "c1", "Bash", description="Commit")])
    assert fleet.one("lane")["detail"] == "in one tool call, Bash: Commit"


def test_a_call_cut_off_in_an_earlier_turn_is_not_pending(fleet):
    fleet.session("lane", "busy", [called(90, "c1", "Bash", description="old"), turn_over(80), asked(30, "go")])
    assert fleet.one("lane")["detail"] == "waits for the model"


def test_a_sidechain_record_is_not_the_session(fleet):
    fleet.session("lane", "idle", [said(60, "Done."), {**said(5, "I am an agent."), "isSidechain": True}])
    assert (fleet.one("lane")["minutes"], fleet.one("lane")["last_words"]) == (60, "Done.")


def test_a_blocked_background_session_needs_the_leader(fleet):
    fleet.session("stuck", "", [said(300, "Which one?")], kind="background", state="blocked")
    fleet.session("runs", "", [said(3, "I work.")], kind="background", state="working")
    assert (fleet.one("stuck")["state"], fleet.one("runs")["state"]) == ("blocked", "working")
    assert "1 need you" in fleet.text()


def test_a_background_session_without_a_record_says_when_it_started(fleet):
    began = {"kind": "background", "state": "blocked", "startedAt": int((time.time() - 3 * 86400) * 1000)}
    fleet.session("old", "", None, **began)
    fleet.session("known", "", [said(300, "Which one?")], **began)
    fleet.session("undated", "", None, **{**began, "startedAt": "?"})
    old, known, undated = (fleet.one(name) for name in ("old", "known", "undated"))
    assert (old["state"], old["minutes"], known["minutes"], undated["minutes"]) == ("blocked", 3 * 1440, 300, None)
    assert ["since its start" in row["detail"] for row in (old, known, undated)] == [True, False, False]


def test_a_session_that_calls_itself_finished_is_listed_apart(fleet):
    fleet.config(finished="ready to close")
    fleet.session("done", "idle", [said(2, "Finished: Ready to close.")])
    fleet.session("free", "idle", [said(60, "Merged.")])
    assert (fleet.one("done")["state"], fleet.one("free")["state"]) == ("finished", "free")
    assert "FINISHED by its own word" in fleet.text()


def test_the_whole_last_message_is_searched_line_by_line(fleet):
    fleet.config(finished="^finished: ready to close$")
    fleet.session("done", "idle", [said(20, "Merged as 1a2b.\n\n**FINISHED: ready to close**")])
    fleet.session("not", "idle", [said(20, "Not finished: ready to close only when the tests are green.")])
    assert (fleet.one("done")["state"], fleet.one("not")["state"]) == ("finished", "free")


def finished_before() -> list[dict]:
    """Made when a test asks for it. Made once, at the import, its times grow old while the tests before it run."""

    return [asked(90, "go"), said(80, "Ready to close."), turn_over(80)]


@pytest.mark.parametrize("state, what, later", [
    ("free", "stopped by hand", [asked(40, "now this"), asked(30, "[Request interrupted by user]")]),
    ("free", "ended without a word", [asked(40, "now this"), called(35, "c1", "Bash"), returned(30, "c1"), turn_over(30)]),
    ("unknown", "only just begun", [asked(0, "now this")]),
    ("unknown", "said so, then went on", [asked(40, "now this"), said(35, "Ready to close.", stop=None)]),
])
def test_an_older_turn_does_not_make_a_session_finished(fleet, state, what, later):
    fleet.config(finished="ready to close")
    fleet.session("lane", "idle", [*finished_before(), *later])
    assert fleet.one("lane")["state"] == state, what


def test_a_turn_stopped_by_hand_is_free_and_said_to_be_stopped(fleet):
    fleet.session("lane", "idle", [asked(50, "go"), called(45, "c1", "Bash"), asked(40, "[Request interrupted by user]")])
    fleet.session("went-on", "idle", [asked(50, "go"), asked(40, "[Request interrupted by user]"), asked(39, "on"),
                                      said(38, "Done.")])
    row = fleet.one("lane")
    assert (row["state"], row["minutes"], row["detail"]) == ("free", 40, "stopped in the middle of its turn")
    assert "one/lane  40 min  stopped in the middle of its turn" in fleet.text()
    assert fleet.one("went-on")["detail"] == ""


def test_an_idle_session_whose_transcript_disagrees_is_unknown_not_free(fleet):
    """The list is read first: a session can have been given work before its transcript is read."""

    fleet.session("open", "idle", [asked(50, "go"), called(40, "c1", "Bash")])
    fleet.session("job", "idle", [*in_background(60, "c1", "b1", "Run the long suite"), said(30, "I wait."), turn_over(30)])
    says = "Claude Code says idle, its transcript shows "
    assert (fleet.one("open")["state"], fleet.one("open")["detail"]) == ("unknown", says + "a turn without an end")
    assert (fleet.one("job")["state"], fleet.one("job")["detail"]) == ("unknown", says + "a job without an end: Run the long suite")
    assert "FREE" not in fleet.text()


# A record cut off while it was written, another kind of value, and bytes that are no text.
DAMAGE = [b'{"type": "user", "timest', b'"user"', b"\xff\xfe\x00"]


def damage(path: Path, *lines: bytes) -> None:
    before = path.stat().st_mtime
    with open(path, "ab") as transcript:
        transcript.write(b"".join(line + b"\n" for line in lines))
    os.utime(path, (before, before))


@pytest.mark.parametrize("lost", DAMAGE)
@pytest.mark.parametrize("status", ["idle", "busy"])
def test_a_transcript_that_cannot_be_read_to_its_end_gives_no_answer(fleet, status, lost):
    fleet.config(finished="ready to close")
    fleet.session("lane", status, finished_before())
    transcript = fleet.home / ".claude-profiles" / "one" / "projects" / "-work" / "id-lane.jsonl"
    damage(transcript, lost)
    row = fleet.one("lane")
    assert (row["state"], row["minutes"]) == ("unknown", 80), row
    assert row["detail"] == f"Claude Code says {status}; a line of its transcript cannot be read"


@pytest.mark.parametrize("after", [[turn_over(10)], [asked(20, "go"), said(10, "Ready to close."), turn_over(10)]])
def test_nothing_that_comes_later_makes_up_for_a_line_that_is_lost(fleet, after):
    """It can have been the next input, so that the answer before it is an old one, or the start of a job."""

    fleet.config(finished="ready to close")
    fleet.session("lane", "idle", finished_before())
    damage(fleet.home / ".claude-profiles" / "one" / "projects" / "-work" / "id-lane.jsonl", DAMAGE[0],
           *(json.dumps(record).encode() for record in after))
    assert fleet.one("lane")["state"] == "unknown"


def test_a_last_line_longer_than_the_part_read_is_not_an_empty_transcript(fleet):
    fleet.session("lane", "idle", [said(50, "Done."), asked(40, "x" * 100_000)])
    assert fleet.one("lane", "--tail-mb", "0.05")["state"] == "unknown"


def test_an_ended_session_whose_transcript_is_damaged_is_not_said_to_have_been_at_work(fleet):
    damage(fleet.left("lane", [asked(50, "go"), said(40, "Done.")]), DAMAGE[0])
    row = fleet.one("id-lane")
    assert (row["state"], row["minutes"]) == ("unknown", 40)
    assert row["detail"].startswith("no process, a line of its transcript cannot be read")


def planned(ago: float, wakes_in: float) -> list[dict]:
    """Record shapes of ScheduleWakeup, by key and type."""

    return [called(ago, "w1", "ScheduleWakeup", delaySeconds=1800, reason="r", prompt="p"),
            returned(ago, "w1", {"scheduledFor": int((time.time() + wakes_in * 60) * 1000), "clampedDelaySeconds": 1800,
                                 "wasClamped": False})]


def test_a_session_that_wakes_by_itself_later_is_not_free(fleet):
    fleet.config(finished="ready to close")
    called_off = [called(25, "w2", "ScheduleWakeup", stop=True), returned(25, "w2")]
    fleet.session("sleeps", "idle", [asked(50, "go"), *planned(40, 20), said(40, "Ready to close.")])
    fleet.session("awake", "idle", [asked(50, "go"), *planned(40, -10), said(40, "Done.")])
    fleet.session("called-off", "idle", [asked(50, "go"), *planned(40, 20), *called_off, said(24, "Done.")])
    at = datetime.datetime.fromtimestamp(time.time() + 20 * 60).strftime("%H:")
    row = fleet.one("sleeps")
    assert row["state"] == "own-job" and row["detail"].startswith("wakes by itself at " + at), row
    assert (fleet.one("awake")["state"], fleet.one("called-off")["state"]) == ("free", "free")


def test_a_session_without_a_transcript_is_unknown_not_free(fleet):
    fleet.session("new", "idle", None)
    assert fleet.one("new")["state"] == "unknown"
    assert "UNKNOWN" in fleet.text()


def test_only_the_end_of_a_long_transcript_is_read(fleet):
    filler = [asked(200, "x" * 1000) for _ in range(300)]
    fleet.session("lane", "busy", [*in_background(300, "c1", "b1", "too old to see"), *filler, said(30, "I wait.")])
    assert fleet.one("lane", "--tail-mb", "0.05")["detail"] == "started before the part that was read"
    assert fleet.one("lane")["detail"] == "too old to see"


def test_the_tmux_window_is_shown_when_the_name_does_not_say_it(fleet):
    executable(fleet.bin / "tmux", "echo '900 work:blue'\n")
    executable(fleet.bin / "ps", "printf '900 1\\n950 900\\n4000 950\\n4001 1\\n'\n")
    fleet.session("in-tmux", "idle", [said(60, "Done.")])
    fleet.session("elsewhere", "idle", [said(60, "Done.")])
    assert (fleet.one("in-tmux")["where"], fleet.one("elsewhere")["where"]) == ("work:blue", "")
    assert "one/in-tmux [work:blue]  60 min" in fleet.text()


# ─── Accounts and Codex ─────────────────────────────────────────────────────


def test_an_account_that_cannot_be_listed_is_named_and_hides_no_other(fleet):
    fleet.session("lane", "idle", [said(60, "Done.")])
    (fleet.account("two") / "listed").unlink()
    text = fleet.text()
    assert "one/lane" in text
    assert "Claude Code sessions of two: cat:" in text.split("NOT MEASURED")[1]


def test_lines_a_wrapper_prints_before_the_list_are_skipped(fleet):
    executable(fleet.bin / "claude", "echo 'using [account] one'; cat \"$CLAUDE_CONFIG_DIR/listed\"\n")
    fleet.session("lane", "idle", [said(60, "Done.")])
    assert fleet.one("lane")["state"] == "free"


def test_output_that_is_no_list_is_not_an_empty_fleet(fleet):
    executable(fleet.bin / "claude", "echo 'please log in'\n")
    assert "sessions of one: claude agents --json printed no JSON array" in fleet.text()


@pytest.mark.parametrize("strange", [None, "id-lane", {"pid": 7}, {"sessionId": " "}, {"sessionId": 7},
                                     {"sessionId": " id-lane"}])
def test_an_entry_that_names_no_session_makes_the_list_incomplete(fleet, strange):
    fleet.left("lane", [asked(40, "go")])
    fleet.session("other", "idle", [said(60, "Done.")])
    fleet.listed["one"].append(strange)
    fleet.account("one")
    facts = fleet.facts()
    assert [(s["name"], s["state"]) for s in facts["sessions"]] == [("other", "free")]
    assert facts["not_measured"][0] == "Claude Code sessions of one: 1 of 2 entries name no session"
    assert "sessions that ended at work: the list of live sessions is not complete" in facts["not_measured"]


def test_one_account_reached_by_two_paths_is_counted_once(fleet):
    fleet.session("lane", "idle", [said(60, "Done.")])
    (fleet.home / ".claude").symlink_to(fleet.home / ".claude-profiles" / "one")
    assert len(fleet.facts()["sessions"]) == 1


def test_codex_threads(fleet):
    fleet.config(finished="ready to close")
    fleet.thread("works", [(5, "task_started", {})])
    fleet.thread("done", [(40, "task_started", {}), (30, "task_complete", {"last_agent_message": "OK for 1a2b."})])
    fleet.thread("over", [(40, "task_started", {}), (30, "task_complete", {"last_agent_message": "Read.\nReady to close."})])
    fleet.thread("stopped", [(50, "task_complete", {"last_agent_message": "Ready to close."}), (40, "task_started", {}),
                             (20, "turn_aborted", {})])
    fleet.thread("quiet", [(80, "task_started", {}), (70, "agent_message", {})])
    fleet.thread("child", [(5, "task_started", {})], by="subagent")
    fleet.thread("script", [(5, "task_complete", {})], source="exec")
    found = fleet.facts()
    rows = {s["name"]: s for s in found["sessions"]}
    assert {name: row["state"] for name, row in rows.items()} == {
        "works": "working", "done": "free", "over": "finished", "stopped": "free", "quiet": "silent"}
    assert rows["done"]["last_words"] == "OK for 1a2b."
    assert round((time.time() - rows["done"]["since"]) / 60) == 30
    assert rows["stopped"]["detail"].startswith("stopped in the middle of its turn")
    assert "stopped" not in rows["done"]["detail"]
    assert not [line for line in found["not_measured"] if "Codex" in line]


@pytest.mark.parametrize("lost", DAMAGE)
def test_a_codex_thread_that_cannot_be_read_to_its_end_gives_no_answer(fleet, lost):
    fleet.config(finished="ready to close")
    path = fleet.thread("lane", [(40, "task_started", {}), (30, "task_complete", {"last_agent_message": "Ready to close."})])
    assert fleet.one("lane")["state"] == "finished"
    said_after = {"timestamp": stamp(20), "type": "event_msg", "payload": {"type": "agent_message"}}
    damage(path, lost, json.dumps(said_after).encode())
    row = fleet.one("lane")
    assert (row["state"], row["detail"]) == ("unknown", "a line of its transcript cannot be read")
    damage(path, *(json.dumps({**said_after, "payload": {"type": kind}}).encode() for kind in ("task_started", "task_complete")))
    assert fleet.one("lane")["state"] == "unknown"


def test_codex_threads_that_cannot_be_read_are_counted_and_hide_no_other(fleet):
    fleet.thread("fine", [(30, "task_complete", {})])
    fleet.thread("broken", []).write_text("no json\n", encoding="utf-8")
    fleet.thread("shapeless", []).write_text("[]\n", encoding="utf-8")
    fleet.thread("nameless", [(30, "task_complete", {})], by=None)
    found = fleet.facts()
    assert [s["name"] for s in found["sessions"]] == ["fine"]
    assert "Codex threads of .codex: 2 cannot be read, who started it is not recorded for 1" in found["not_measured"]


def test_a_codex_thread_nobody_touched_for_hours_is_left_out(fleet):
    fleet.thread("old", [(5, "task_complete", {})])
    path = next((fleet.home / ".codex").glob("sessions/*/*/*/*.jsonl"))
    os.utime(path, (time.time() - 7 * 3600,) * 2)
    assert fleet.facts()["sessions"] == []
    assert len(fleet.facts("--codex-hours", "8")["sessions"]) == 1


def test_usage_comes_with_the_age_of_its_reading(fleet):
    cache = fleet.account("one") / "usage-watch-cache.json"
    cache.write_text(json.dumps({"five_hour": None, "seven_day": {"utilization": 91.0, "resets_at": stamp(-2880)}}), encoding="utf-8")
    os.utime(cache, (time.time() - 1800,) * 2)
    fleet.account("two")
    text = fleet.text()
    assert "one  5 hours not reported, week 91%, resets in 2.0 days  (read 30 min ago)  NEAR ITS LIMIT" in text
    assert "usage of two: no usage reading is cached" in text


# ─── Branches, pull requests, machines ──────────────────────────────────────


def git(where: Path, *arguments: str, ago_hours: float = 0) -> None:
    at = f"{int(time.time() - ago_hours * 3600)} +0000"
    env = {**os.environ, "GIT_AUTHOR_DATE": at, "GIT_COMMITTER_DATE": at, "GIT_CONFIG_GLOBAL": os.devnull}
    subprocess.run(["git", "-C", str(where), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *arguments],
                   check=True, capture_output=True, env=env)


@pytest.fixture
def repo(tmp_path):
    origin, work = tmp_path / "origin.git", tmp_path / "app"
    work.mkdir()
    subprocess.run(["git", "init", "-q", "--bare", str(origin)], check=True)
    git(work, "init", "-q", "-b", "main")
    git(work, "remote", "add", "origin", str(origin))
    git(work, "commit", "-q", "--allow-empty", "-m", "first", ago_hours=100)
    git(work, "push", "-q", "origin", "main")
    return work


def test_a_branch_whose_work_is_on_no_remote_is_listed(fleet, repo):
    for name, hours in (("only-here", 3), ("long-ago", 90), ("pushed", 2)):
        git(repo, "checkout", "-q", "-b", name, "main")
        git(repo, "commit", "-q", "--allow-empty", "-m", name, ago_hours=hours)
    git(repo, "push", "-q", "origin", "pushed")
    git(repo, "branch", "nothing-new", "main")
    block = fleet.text("--repo", str(repo)).split("ONLY ON THIS MACHINE")[1]
    assert "app  only-here  3.0 h" in block
    assert "and 1 older" in block
    assert "pushed" not in block.split("\n\n")[0].partition("\n")[2] and "nothing-new" not in block


def test_the_local_task_queue_of_a_repository_is_counted(fleet, repo):
    """The queue is made by `/tasks` itself, so the two cannot drift apart."""
    tasks = str(_REPO / "configs" / "skills" / "tasks" / "scripts" / "tasks.py")
    own = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CODE_SESSION_ID", "CLAUDE_PID", "CODEX_THREAD_ID")}

    def does(name: str, process: str, *arguments: str) -> dict:
        done = subprocess.run([sys.executable, tasks, "--repo", str(repo), *arguments], capture_output=True, text=True,
                              env={**own, "CLAUDE_CODE_SESSION_ID": name, "CLAUDE_PID": process}, check=True)
        return json.loads(done.stdout)

    assert "TASK QUEUES" not in fleet.text("--repo", str(repo))
    does("lead", "1", "bind", "--local", "--lands-on", "origin/main")
    assert "TASK QUEUES" not in fleet.text("--repo", str(repo)), "a queue nobody has used yet"
    ids = [does("lead", "1", "add", f"t{i}", "--acceptance", "x")["task_id"] for i in range(5)]
    ended = subprocess.Popen(["sleep", "60"])
    does("gone", str(ended.pid), "next")
    ended.kill()
    ended.wait()
    done = ("--head", "none", "--verification", "v", "--result", "r")
    for name in ("a", "b"):
        does(name, "1", "claim", ids[1 if name == "a" else 2])
        does(name, "1", "submit", ids[1 if name == "a" else 2], *done)
    reader = subprocess.Popen(["sleep", "60"])
    for finished in ids[1:3]:
        does("reader", str(reader.pid), "claim", finished)
    assert "without a reader" not in fleet.text("--repo", str(repo))
    reader.kill()
    reader.wait()
    does("lead", "1", "limits", "--to-review", "2")
    block = fleet.text("--repo", str(repo)).split("TASK QUEUES")[1].split("\n\n")[0]
    assert ("app  2 ready, 1 in work (1 of a session that is gone), 2 finished and not accepted (the oldest without a "
            "reader for 0 min), 0 accepted and not seen landed  FULL: no new work: 2 tasks are finished") in block
    (repo / ".git" / "clade" / "tasks" / "queue.json").write_text("{", encoding="utf-8")
    assert "task queue of app: LedgerError" in fleet.text("--repo", str(repo)).split("NOT MEASURED")[1]
    (repo / ".git" / "clade" / "tasks" / "binding.json").write_text('{"workspace": "/w"}', encoding="utf-8")
    assert "task queue" not in fleet.text("--repo", str(repo)).lower(), "a queue in Beads is not read here"


def test_pull_requests_say_how_long_they_stand_in_their_state(fleet, repo):
    git(repo, "remote", "set-url", "origin", "git@github.com:someone/app.git")

    def check(conclusion: str, ended: float, started: float = 500) -> dict:
        return {"conclusion": conclusion, "completedAt": stamp(ended), "startedAt": stamp(started)}

    def pull(number: int, checks: list[dict], **more) -> dict:
        return {"number": number, "title": f"t{number}", "createdAt": stamp(600), "isDraft": False, "mergeable": "MERGEABLE",
                "statusCheckRollup": checks, **more}

    listed = [pull(1, [check("SUCCESS", 90), check("SKIPPED", 60)]),
              pull(2, [check("SUCCESS", 200), check("", 0, started=20), check("FAILURE", 45)]),
              pull(3, [check("SUCCESS", 90), check("", 0, started=20)]),
              pull(4, [check("SUCCESS", 90)], mergeable="CONFLICTING"), pull(5, [], isDraft=True), pull(6, [])]
    (fleet.home / "pulls").write_text(json.dumps(listed), encoding="utf-8")
    executable(fleet.bin / "gh", 'case "$*" in *"-R someone/app"*) cat "$HOME/pulls";; *) exit 1;; esac\n')
    block = fleet.text("--repo", str(repo)).split("PULL REQUESTS")[1]
    for line in ("app #1  green for 60 min, open 10.0 h  t1", "app #2  red for 45 min", "app #3  running for 20 min",
                 "app #4  conflict for ?", "app #6  no checks for 10.0 h"):
        assert line in block
    assert "#5" not in block


LINUX = """8
 01:27:17 up 24 days,  2:11, 40 users,  load average: 4.00, 5.00, 6.00
/dev/disk1 1000 940 60 94% /
MemTotal:       100000 kB
MemAvailable:    50000 kB
"""
MAC = """8
 1:27  up 24 days, 2:11, 4 users, load averages: 16.00 5.00 6.00
/dev/disk3s5 1000 400 600 40% /System/Volumes/Data
"""


def test_machines_over_a_limit_are_marked(fleet):
    (fleet.home / "linux").write_text(LINUX, encoding="utf-8")
    (fleet.home / "mac").write_text(MAC, encoding="utf-8")
    (fleet.home / "full").write_text(LINUX.replace("94%", "50%").replace("  50000", "   5000"), encoding="utf-8")
    executable(fleet.bin / "ssh", 'for a; do [ -f "$HOME/$a" ] && exec cat "$HOME/$a"; done; echo "no route" >&2; exit 255\n')
    text = fleet.text(*(part for name in ("linux", "mac", "full", "gone") for part in ("--host", name)))
    assert "linux  load 0.5 per core, memory 50% free, disk 94% full  OVER: disk\n" in text
    assert "mac  load 2.0 per core, memory unknown, disk 40% full  OVER: load\n" in text
    assert "full  load 0.5 per core, memory 5% free, disk 50% full  OVER: memory\n" in text
    assert "machine gone: no route" in text.split("NOT MEASURED")[1]


def test_a_machine_that_answers_nonsense_is_not_healthy(fleet):
    executable(fleet.bin / "ssh", "echo Welcome\n")
    assert "machine box: the answer had no load, core count or disk line" in fleet.text("--host", "box")


# ─── Config ─────────────────────────────────────────────────────────────────


def test_the_config_names_repositories_and_machines(fleet, repo):
    executable(fleet.bin / "ssh", "echo Welcome\n")
    config = fleet.home / ".clade"
    config.mkdir()
    (config / "patrol.json").write_text(json.dumps({"repos": [str(repo)], "hosts": ["box"], "idle_min": 5}), encoding="utf-8")
    fleet.session("lane", "idle", [said(7, "Done.")])
    text = fleet.text()
    assert "machine box" in text and "pull requests of app" in text and "one/lane" in text


@pytest.mark.parametrize("content, reason", [
    ('{"repo": []}', "unknown key 'repo'"), ('{"hosts": "box"}', "hosts has the wrong type"),
    ('{"idle_min": true}', "idle_min has the wrong type"), ('[]', "must hold a JSON object"),
    ('{', "not readable JSON"), ('{"finished": "("}', "unterminated subpattern"),
])
def test_a_config_that_cannot_be_followed_is_refused(fleet, tmp_path, content, reason):
    path = tmp_path / "patrol.json"
    path.write_text(content, encoding="utf-8")
    done = fleet.run("--config", str(path))
    assert done.returncode == 2 and reason in done.stderr


def test_a_named_config_that_is_missing_is_refused(fleet, tmp_path):
    assert fleet.run("--config", str(tmp_path / "none.json")).returncode == 2
