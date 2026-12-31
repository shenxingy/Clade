"""agent-patrol.py's guards must be able to go red in test_agent_patrol.py.

The question test_transcripts_can_fire.py asks of the transcript reader, asked
of the patrol: remove one guard, and the test that claims it must fail. The
script is mutated in a COPY that test_agent_patrol.py runs through
CLADE_PATROL_SCRIPT, so the tree is never written. Each case names the test it
must turn red: a mutation caught only by some other test means the named one
does not check what its name says.

Not mutated, on purpose: the ``isinstance`` checks on JSON fields and the
``timeout`` values (a wrong shape or a hang raises, and the raise is what
``patrol()`` turns into a NOT MEASURED line; that line is mutated).
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SOURCE = REPO / "configs" / "scripts" / "agent-patrol.py"
SUITE = "tests/test_agent_patrol.py"

# (what the mutation removes, exact source before, exact source after, the test that must go red)
MUTATIONS: list[tuple[str, str, str, str]] = [
    # ─── The end of a transcript ───
    ("a compaction summary is skipped", ' or record.get("isCompactSummary")', "", "compaction_summary"),
    ("a sidechain record is skipped", 'if record.get("isSidechain") or ', "if ", "sidechain"),
    ("the clock never runs backwards", "tail.last_event = max(at, tail.last_event or at)", "tail.last_event = at",
     "older_stamp"),
    ("tries to reach the model are counted", "            tail.retries += 1\n", "", "line_to_the_model"),
    ("an answer ends the tries", "        tail.retries = 0\n", "", "line_to_the_model"),
    ("a call left open by an earlier turn is dropped", "            calls.clear() ", "            pass ", "earlier_turn"),
    ("a finished call is not pending", 'calls.pop(str(block.get("tool_use_id")), ("", "", None))',
     'calls.get(str(block.get("tool_use_id")), ("", "", None))', "call_that_came_back"),
    ("an answer that is not the last reopens the turn", "(False, at) if over else (True, None)",
     "(False, at) if over else (tail.turn_open, tail.turn_ended)", "hook_that_sends"),
    ("the last answer closes the turn", 'in ("end_turn", "stop_sequence")', 'in ("never",)', "turn_is_over_is_free"),
    ("an API error is not an answer", 'if record.get("isApiErrorMessage") is True:', "if False:", "cut_off_by_an_api_error"),
    ("the next input clears the API error", 'tail.api_error, tail.stopped = True, None, "", False',
     "tail.stopped = True, None, False", "was_answered"),
    ("the first cut line of the tail is dropped, the rest read", "handle.seek(max(0, size - max_bytes))", "handle.seek(0)",
     "only_the_end"),
    ("Markdown marks are taken off", 're.sub(r"\\*\\*|`", "", line)', "line", "turn_is_over_is_free"),
    # ─── Own jobs ───
    ("a notice ends its job", "            jobs.pop(job, None)\n            ended.add(job)\n", "", "ended_job_is_not_named"),
    ("a notice before the launch counts", "            ended.add(job)\n", "", "before_its_launch"),
    ("a turn stopped by hand is over", 'startswith("[Request interrupted by user")', 'startswith("never")',
     "closed_on_purpose"),
    ("a job that still runs has not ended", 'status[1] not in ("running", "pending")', "True", "only_looks_like_an_end"),
    ("a tool result ends no job", 'for b in _blocks(record) if b.get("type") == "text")\n    attachment',
     'if b.get("type") == "text" else str(b.get("content")) for b in _blocks(record))\n    attachment',
     "only_looks_like_an_end"),
    ("a stopped job is not named", '            jobs.pop(result["task_id"], None)', "            pass", "session_stopped"),
    ("a workflow is a job", 'if result.get("taskType") == "local_workflow"', "if False", "each_kind_of_own_job"),
    ("an agent is a job", 'if (result.get("isAsync") is True', "if (False", "each_kind_of_own_job"),
    ("a resumed agent is a job", 'if isinstance(result.get("resumedAgentId"), str):', "if False:", "each_kind_of_own_job"),
    ("a monitor is a job", 'if isinstance(result.get("taskId"), str) and "timeoutMs" in result:', "if False:",
     "each_kind_of_own_job"),
    # ─── The state ───
    ("busy with the turn over is an own job, not work", "    if not tail.turn_open:\n", "    if False:\n",
     "running_shell_job"),
    ("an unnamed job is said to be unnamed", 'if names else "started before the part that was read"', 'if names else ""',
     "before_the_part_read"),
    ("a waiting tool is waiting", "if tail.pending and tail.pending[0].split", "if False and tail.pending[0].split",
     "inside_the_turn"),
    ("an open dialog is not idleness", '    if status == "waiting":\n', "    if False:\n", "open_dialog"),
    ("an API error is not freedom", "        if tail.api_error:\n", "        if False:\n", "cut_off_by_an_api_error"),
    ("a usage limit is told from a broken answer", "(LIMIT if limit else CUT_OFF)", "CUT_OFF", "usage_limit"),
    ("a missing transcript is unknown", "    if tail is None:\n", "    if tail is None and status != 'idle':\n",
     "without_a_transcript"),
    ("silence has a limit", "    if silent_for < quiet_min:\n", "    if True:\n", "long_tool_call"),
    ("--quiet-min is the limit", "    if silent_for < quiet_min:\n", "    if silent_for < 15:\n", "long_tool_call"),
    ("a blocked background session is shown", 'row.state = BLOCKED if state == "blocked" else', "row.state =",
     "blocked_background"),
    ("a background session without a record has its start", "row.since = started / 1000", "pass", "without_a_record_says"),
    ("the record's time comes before the start", "if row.since is None and isinstance(started,", "if isinstance(started,",
     "without_a_record_says"),
    ("the finished pattern is used", "FINISHED if says_finished(finished, tail.closing) else", "FINISHED if False else",
     "calls_itself_finished"),
    ("the whole last message counts", "first_line(text), text\n", "first_line(text), first_line(text)\n",
     "searched_line_by_line"),
    ("the ends of a line can be matched", "re.I | re.M", "re.I", "searched_line_by_line"),
    ("marks do not hide the closing line", 'finished.search(re.sub(r"\\*\\*|`", "", message))', "finished.search(message)",
     "searched_line_by_line"),
    ("a new turn clears what the last one said", '        tail.closing = ""  ', "        pass  ", "older_turn"),
    ("a turn that has no end is not finished", "if doubt := idle_doubt(tail):", "if False:", "older_turn"),
    ("a stopped turn is said to be stopped", "        if tail.stopped:\n", "        if False:\n", "said_to_be_stopped"),
    ("the next input ends the stop", 'tail.api_error, tail.stopped = True, None, "", False', 'tail.api_error = True, None, ""',
     "said_to_be_stopped"),
    ("idle with an open turn is doubted", "    if tail.turn_open:\n        return \"Claude", "    if False:\n        return \"Claude",
     "transcript_disagrees"),
    ("idle with an open job is doubted", "    if tail.jobs:\n", "    if False:\n", "transcript_disagrees"),
    ("a line that is no record is noticed", "isinstance(record, dict) else DAMAGED", "isinstance(record, dict) else {}",
     "cannot_be_read_to_its_end or damaged"),
    ("a missing line makes the state unknown", "    if tail.damaged:\n", "    if False:\n", "transcript_that_cannot_be_read_to_its_end"),
    ("a later event does not make up for a missing line", "        tail.retries = 0\n", "        tail.retries, tail.damaged = 0, False\n",
     "makes_up_for_a_line_that_is_lost"),
    ("nor does the end of the turn", "tail.turn_open, tail.turn_ended = False, tail.turn_ended or at\n",
     "tail.turn_open, tail.turn_ended, tail.damaged = False, tail.turn_ended or at, False\n", "makes_up_for_a_line_that_is_lost"),
    ("a line longer than the part read is noticed", "    if cut and not any(lines):\n", "    if False:\n", "longer_than_the_part"),
    ("a planned wake-up is read", 'if isinstance(result.get("scheduledFor"), (int, float)):', "if False:", "wakes_by_itself"),
    ("a wake-up that is past does not count", "if tail.wakes_at and tail.wakes_at > now:", "if tail.wakes_at:", "wakes_by_itself"),
    ("a wake-up can be called off", 'if block.get("name") == "ScheduleWakeup":', "if False:", "wakes_by_itself"),
    ("--idle-min is the limit", "listed((FREE,), options.idle_min)", "listed((FREE,))", "only_after_idle_min"),
    # ─── Sessions without a process ───
    ("a session that ended needs the leader", "(ASKS, CUT_OFF, LIMIT, BLOCKED, ENDED)", "(ASKS, CUT_OFF, LIMIT, BLOCKED)",
     "ended_at_work_needs"),
    ("only an open turn ended at work", "if (tail.turn_open or tail.damaged) and not tail.scripted:", "if not tail.scripted:",
     "closed_on_purpose"),
    ("a script's session is left out", "if (tail.turn_open or tail.damaged) and not tail.scripted:", "if tail.turn_open:",
     "closed_on_purpose"),
    ("a damaged end is reported", "if (tail.turn_open or tail.damaged) and not", "if tail.turn_open and not", "not_said_to_have_been"),
    ("a damaged end is no proof of work", "(UNKNOWN, UNREADABLE) if tail.damaged else (ENDED", "(UNKNOWN, UNREADABLE) if False else (ENDED",
     "not_said_to_have_been"),
    ("a live session has not ended", "if path.stem in live or not 0", "if not 0", "alive_under_another_account"),
    ("a session younger than the list is left out", "not 0 <= now - path", "not now - path", "closed_on_purpose"),
    ("--ended-hours is the limit", "options.ended_hours * 3600", "12 * 3600", "ended_session_stays_listed"),
    ("an incomplete list accuses nobody", '        if "listed" in failed:\n', "        if False:\n", "without_the_full_list"),
    ("an ended session keeps its name", 'record.get("customTitle") or record.get("agentName") or tail.name', "tail.name",
     "shown_by_its_own_name"),
    # ─── Sources ───
    ("a failing source is printed", '            found["not_measured"].append(f"{label}: {why}")\n',
     "            pass\n", "cannot_be_listed"),
    ("a command that fails is a failure", "    if done.returncode != 0:\n", "    if False:\n", "cannot_be_listed"),
    ("lines before the list are skipped", 're.search(r"^\\[", output, re.M)', 're.match(r"\\[", output)', "wrapper_prints"),
    ("no list is not an empty list", '        raise NotMeasured("claude agents --json printed no JSON array")',
     "        return []", "no_list_is_not"),
    ("an entry without a session is counted", "    if len(named) < len(entries):\n", "    if False:\n", "names_no_session"),
    ("an entry must name its session", 'isinstance(entry, dict) and names_session(entry.get("sessionId"))', "isinstance(entry, dict)",
     "names_no_session"),
    ("a number names no session", "isinstance(session_id, str) and re.fullmatch(r\"[\\w-]+\", session_id)",
     "re.fullmatch(r\"[\\w-]+\", str(session_id))", "names_no_session"),
    ("spaces are not part of a name", "re.fullmatch(r\"[\\w-]+\", session_id) is not None", "bool(session_id.strip())",
     "names_no_session"),
    ("one config dir is asked once", "seen.setdefault(root.parent.resolve(), root.parent.resolve())",
     "seen.setdefault(root.parent, root.parent)", "two_paths"),
    ("a process is found under its pane", "            at = parents[at]\n", "            break\n", "tmux_window"),
    ("a thread another thread started is left out", 'meta.get("thread_source") != "user" or ', "", "codex_threads"),
    ("a thread a script started is left out", ' or meta.get("source") == "exec":', ":", "codex_threads"),
    ("a stopped Codex turn is said to be stopped", '(STOPPED + "; " if stopped else "")', '""', "codex_threads"),
    ("the finished pattern is used for Codex", "FINISHED if says_finished(options.finished_re, closing) else FREE", "FREE",
     "codex_threads"),
    ("a missing line makes a Codex thread unknown", "    if damaged:\n", "    if False:\n", "codex_thread_that_cannot_be_read"),
    ("a later Codex event does not make up for a missing line", "damaged = damaged or record is DAMAGED",
     "damaged = record is DAMAGED", "codex_thread_that_cannot_be_read"),
    ("a thread that cannot be read is counted", "            unread += 1\n", "", "counted_and_hide_no_other"),
    ("a thread nobody signed is counted", 'unsaid += meta.get("thread_source") is None', "pass", "counted_and_hide_no_other"),
    ("what could be read is shown all the same", "            found[key].extend(why.found)\n", "", "counted_and_hide_no_other"),
    ("a completed Codex task is over", 'elif kind in ("task_complete", "turn_aborted"):', 'elif kind == "turn_aborted":',
     "codex_threads"),
    ("an aborted Codex turn is over", 'elif kind in ("task_complete", "turn_aborted"):', 'elif kind == "task_complete":',
     "codex_threads"),
    ("--codex-hours is the limit", "options.codex_hours * 3600", "6 * 3600", "touched_for_hours"),
    ("the reading's age is the file's", "cache.stat().st_mtime", "time.time()", "age_of_its_reading"),
    ("an account near its limit is marked", "(row.week or 0) >= 90", "False", "age_of_its_reading"),
    # ─── Branches, pull requests, machines ───
    ("only commits on no remote", '"--branches", "--not", "--remotes"', '"--branches"', "whose_work_is_on_no_remote"),
    ("older branches are counted, not hidden", '([f"and {older} older"] if older else [])', "[]", "whose_work_is_on_no_remote"),
    ("a draft is left out", 'if not entry.get("isDraft")', "if True", "how_long_they_stand"),
    ("a conflict comes first", 'if entry.get("mergeable") == "CONFLICTING":', "if False:", "how_long_they_stand"),
    ("one red check makes it red", "    elif red:\n", "    elif red and not running:\n", "how_long_they_stand"),
    ("one running check keeps it from green", "    elif running:\n", "    elif running and not done:\n", "how_long_they_stand"),
    ("green counts from the last check", 'state, since = "green", max(', 'state, since = "green", min(', "how_long_they_stand"),
    ("red counts from the first red check", 'state, since = "red", min(known(red), default=None)',
     'state, since = "red", min(known(red + done), default=None)', "how_long_they_stand"),
    ("load is per core", "float(load[1]) / int(cores[1])", "float(load[1])", "over_a_limit"),
    ("low memory is marked", '        row.over.append("memory")\n', "        pass\n", "over_a_limit"),
    ("a full disk is marked", '        row.over.append("disk")\n', "        pass\n", "over_a_limit"),
    ("unknown memory is not zero", 'if len(memory) == 2 else None', "if len(memory) == 2 else 0.0", "over_a_limit"),
    ("nonsense is not health", "    if not (cores and load and disk):\n        raise NotMeasured",
     "    if not (cores and load and disk):\n        return Host(name, 0, None, 0, [])\n        raise NotMeasured",
     "answers_nonsense"),
    # ─── The task queue ───
    ("a queue in Beads is not read", 'if binding.get("backend") != "local" or not', "if not", "local_task_queue"),
    ("a task of a session that is gone is counted", 'if t["claim"] == "over"', 'if t["claim"] == "never"', "local_task_queue"),
    ("a task somebody reads is not without a reader", '(not t["reviewer"] or', "(True or", "local_task_queue"),
    ("a reader that is gone is no reader", ' or t["reviewer"]["state"] == "over"', "", "local_task_queue"),
    ("a full stage is said", "'  FULL: ' + row.full if row.full else ''", "''", "local_task_queue"),
    # ─── Config ───
    ("an unknown key is refused", "        if key not in known:\n", "        if False:\n", "cannot_be_followed"),
    ("true is not a number", "if isinstance(value, bool) or not", "if not", "cannot_be_followed"),
    ("a named config must exist", "        if required:\n", "        if False:\n", "named_config_that_is_missing"),
    ("the config's machines are asked", 'options.host or [str(h) for h in config.get("hosts", [])]', "options.host or []",
     "config_names_repositories"),
]


def _run(script: Path, only: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "CLADE_PATROL_SCRIPT": str(script), "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([sys.executable, "-m", "pytest", SUITE, "-x", "-q", "-p", "no:cacheprovider", "-k", only],
                          cwd=REPO / "orchestrator", env=env, capture_output=True, text=True, timeout=300)


def _copy(tmp: Path, name: str, text: str) -> Path:
    directory = tmp / name
    directory.mkdir()
    for beside in ("transcripts.py", "task_ledger.py"):
        (directory / beside).write_bytes((SOURCE.parent / beside).read_bytes())
    script = directory / "agent-patrol.py"
    script.write_text(text, encoding="utf-8")
    return script


def test_an_unmutated_copy_passes_through_the_override(tmp_path):
    """The control. If the copy could not run, every mutation below would turn
    the suite red and prove nothing."""

    result = _run(_copy(tmp_path, "control", SOURCE.read_text(encoding="utf-8")), "test_")
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1000:]


def test_removing_a_patrol_guard_turns_the_test_that_claims_it_red():
    source = SOURCE.read_text(encoding="utf-8")
    unanchored = [name for name, old, _, _ in MUTATIONS if source.count(old) != 1]
    assert not unanchored, (
        f"these mutation anchors do not occur exactly once in agent-patrol.py: {unanchored}. The code moved; "
        f"update the anchor, do not delete the case — an unanchored mutation silently stops testing.")

    with tempfile.TemporaryDirectory() as tmp:
        def one(item: tuple[int, tuple[str, str, str, str]]) -> tuple[str, subprocess.CompletedProcess]:
            i, (name, old, new, only) = item
            return name, _run(_copy(Path(tmp), f"m{i}", source.replace(old, new, 1)), only)

        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(one, enumerate(MUTATIONS)))

    # 1 is "a test failed"; 5 is "no test has that name", which must not pass for red.
    nothing_ran = [name for name, result in results if result.returncode not in (0, 1)]
    assert not nothing_ran, f"no test ran for: {nothing_ran}"
    stayed_green = [name for name, result in results if result.returncode == 0]
    assert not stayed_green, (
        f"{SUITE} still PASSES with these removed from agent-patrol.py: {stayed_green}.\n"
        f"Those properties are claimed and not checked.")
