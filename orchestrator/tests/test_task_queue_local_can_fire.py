"""The local queue's guards must be able to go red in test_task_queue_local.py.

The question test_agent_patrol_can_fire.py asks of the patrol, asked of the
queue: remove one guard, and the test that claims it must fail. tasks.py and
task_ledger.py are copied side by side, as a plugin ships them, one of the two
is mutated in the COPY, and the suite runs it through CLADE_TASKS_SCRIPT. Each
case names the test it must turn red: a mutation caught only by some other test
means the named one does not check what its name says.

Not mutated, on purpose: the lock itself. Without it `many_who_ask_at_once` can
still pass by luck, so a case for it would be a timing test; that the hand-out
and the claim are one step is mutated instead. Nor the fsync, which only a power
cut can show, nor what happens where Linux does not name its process space.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SOURCES = {"queue": REPO / "configs" / "scripts" / "task_ledger.py",
           "command": REPO / "configs" / "skills" / "tasks" / "scripts" / "tasks.py"}
SUITE = "tests/test_task_queue_local.py"

# (what the mutation removes, file, exact source before, exact source after, the test that must go red)
MUTATIONS: list[tuple[str, str, str, str, str]] = [
    # ─── Is the holder still there ───
    ("a process that ended is gone", "queue", '            return ""\n        except (OSError', "            return None\n        except (OSError",
     "whose_holder_died"),
    ("a number given out again is another process", "queue", 'return None if mark is None else mark == holder["mark"]',
     'return None if mark is None else mark != ""', "number_given_to_another"),
    ("another machine's process is not looked up here", "queue", ' or holder.get("host") != platform.node()', "",
     "cannot_be_seen_from_here"),
    ("a sandbox's missing process is not gone", "queue", ' or holder.get("space") != process_space()', "",
     "cannot_be_seen_from_here"),
    ("a dead holder's claim is over", "queue", '    if there is False:\n        return "over"\n', "", "whose_holder_died"),
    ("a holder that runs keeps its task", "queue", 'return "late" if there else "over"', 'return "over"', "long_silence"),
    ("a lease that ran out is over", "queue", '    if _utc() < datetime.fromisoformat(claim["expires_at"]):\n        return "held"\n',
     '    if there is None:\n        return "held"\n', "the_lease_decides"),
    ("a directory holds the files in it", "queue", "x == y or x in y.parents or y in x.parents", "x == y", "files_are_in_work"),
    # ─── The file ───
    ("a damaged queue is not a new one", "queue", "data = {} if text is None else json.loads(text)",
     "data = {} if not text else json.loads(text)", "damaged_queue"),
    ("a queue that did not change is not written", "queue", "            if changed != text:\n", "            if True:\n",
     "looking_does_not_write"),
    # ─── Who writes ───
    ("a session this queue never saw writes nothing", "queue", '        if session not in data["sessions"]:\n',
     "        if False:\n", "without_an_identity"),
    ("each change renews the lease", "queue",
     '                    claim["expires_at"] = (_utc() + timedelta(minutes=claim["minutes"])).isoformat()\n                elif',
     "                elif", "renews_its_lease"),
    ("a resumed session holds in its new process", "queue",
     "                        record_process(claim, self.holder)\n", "                        pass\n", "resumed_in_a_new_process"),
    ("a session named by hand drops its old process", "queue", "if self.holder or not runs(claim):", "if self.holder:",
     "named_by_hand"),
    ("a process that runs is not forgotten", "queue", "if self.holder or not runs(claim):", "if True:", "stays_known"),
    ("a process has one session at a time", "queue", "                elif self.holder and self.holder.items() <= claim.items():\n",
     "                elif False:\n", "same_window"),
    ("another process is another window", "queue", "self.holder.items() <= claim.items()", "True", "same_window"),
    ("a command left behind is refused, in Claude Code's words", "queue", "        if here not in (None, session):\n",
     "        if False:\n", "never_used_the_queue"),
    ("a command left behind is refused, by who came last", "queue", "        if here is None and session in came[:-1]:\n",
     "        if False:\n", "cleared_session_left_running"),
    ("Claude Code's word goes before who came last", "queue", "if here is None and session in came[:-1]:",
     "if session in came[:-1]:", "comes_back_into_its_window"),
    ("the last that came is kept as the last", "queue",
     "came[:] = [other for other in came if other != session] + [session]", "came.append(session)", "late_command_of_the_session_before"),
    ("each command says who speaks", "queue", "            self._speaks(data, session)\n", "            pass\n",
     "late_command_of_the_session_before"),
    ("a note about an earlier process is not used", "queue", ' or note.get("procStart") != holder["mark"]', "",
     "note_about_another_process"),
    ("a note that names nobody is not used", "queue", ' if isinstance(named, str) and named else None', "",
     "note_about_another_process"),
    ("a damaged note is not used", "queue", "    except (OSError, ValueError):\n        return None\n    if not isinstance(note",
     "    except OSError:\n        return None\n    if not isinstance(note", "unreadable_note"),
    ("a note of another shape is not used", "queue", "not isinstance(note, dict) or ", "", "unreadable_note"),
    # ─── The next task ───
    ("only a ready or abandoned task can be claimed", "queue",
     '                if not self._ready(task, data["tasks"]):\n', "                if False:\n", "not_ready_cannot_be_claimed"),
    ("a limit holds for a claim by ID", "queue", "if lease_min and self._full(data):", "if False:", "follows_the_same_rules"),
    ("held files hold for a claim by ID", "queue", "if lease_min and self._in_the_way(data, task):", "if False:",
     "follows_the_same_rules"),
    ("abandoned work is not new work", "queue", "            if not self._over(task):\n", "            if True:\n",
     "follows_the_same_rules"),
    ("a dependency must be accepted", "queue", "\n                and all(tasks[d][\"status\"] == \"closed\" for d in task[\"depends_on\"])",
     "", "before_it_is_accepted"),
    ("priority comes first", "queue", 'return task.get("priority", 2), task.get("seq", 0)', 'return 2, task.get("seq", 0)',
     "by_priority"),
    ("then the order they were added in", "queue", 'return task.get("priority", 2), task.get("seq", 0)',
     'return task.get("priority", 2), 0', "order_they_were_planned"),
    ("one's own unfinished task comes first", "queue",
     '            if task["status"] == "in_progress" and task["assignee"] == actor:\n                return {**', "            if False:\n                return {**",
     "own_unfinished"),
    ("a task handed out is claimed in the same step", "queue",
     "            if not self._in_the_way(data, task):\n                return self._take(data, task, actor, lease_min)",
     '            if not self._in_the_way(data, task):\n                return {"task": self._project(task, data["tasks"])}', "one_task_each"),
    ("files in work or in review are not handed out", "queue", "            if not self._in_the_way(data, task):\n",
     "            if True:\n", "files_are_in_work"),
    ("a finished task still holds its files", "queue", 'if other["status"] in ("in_progress", "blocked") and',
     'if other["status"] == "in_progress" and', "files_are_in_work"),
    ("a takeover names who had it", "queue", "        if before and before != actor:\n", "        if False:\n", "whose_holder_died"),
    # ─── Limits and landing ───
    ("a full stage stops new work", "queue", "        if full := self._full(data):\n", "        if full := '':\n", "full_stage"),
    ("a full stage does not strand what a dead session left", "queue", "            if self._over(task):        #",
     "            if self._over(task) and not self._full(data):        #", "does_not_leave_work_lying"),
    ("a limit is reached at its number", "queue", "counts[stage] >= limit", "counts[stage] > limit", "full_stage"),
    ("a limit can be taken away", "queue", '                    data["limits"].pop(stage, None)\n', "                    pass\n",
     "full_stage"),
    ("a task without a commit is not waiting to land", "queue", "not in (None, NO_COMMIT)", "not in (None,)", "without_a_commit"),
    ("what has landed is no stock", "queue", 't["status"] == "closed" and not t["metadata"].get("clade_landed")\n                               and',
     't["status"] == "closed" and', "stock_until_it_has_landed"),
    ("only what has landed is marked", "queue", "for task_id, head in heads.items() if has_landed(head)}", "for task_id in heads}",
     "stock_until_it_has_landed"),
    ("only accepted work lands", "queue", '            if task["status"] != "closed":\n', "            if False:\n",
     "only_accepted_work"),
    ("git's answer decides what has landed", "command", "return done.returncode == 0 ", "return True ", "stock_until_it_has_landed"),
    # ─── Working and giving back ───
    ("who lost a task learns it at the next heartbeat", "queue", "            if actor not in holders:\n",
     "            if False:\n", "who_lost_a_task"),
    ("who had to give a task back learns it too", "queue", 'holders = [task["assignee"]] if task["status"] == "in_progress" else [',
     'holders = [task["assignee"] or actor] if task["status"] in ("in_progress", "open") else [', "giving_a_task_back"),
    ("only its holder changes a task", "queue", '        if task["assignee"] != holder or task["status"] != status:\n',
     '        if task["status"] != status:\n', "who_lost_a_task"),
    ("a release says why", "queue", "            if not reason.strip():\n                raise LedgerError(\"say why, for",
     "            if False:\n                raise LedgerError(\"say why, for", "giving_a_task_back"),
    ("taking a task away names its holder", "queue", "self._guarded(task, holder or actor, \"in_progress\")",
     "self._guarded(task, task[\"assignee\"], \"in_progress\")", "giving_a_task_back"),
    ("a task in work is not dropped", "queue", '            self._guarded(task, None, "open")\n', "", "nobody_needs"),
    ("nothing waits for a dropped task", "queue", "            if waiting:\n", "            if False:\n", "left_waiting"),
    ("nothing new waits for a dropped task", "queue", "            if dropped:\n", "            if False:\n", "left_waiting"),
    ("a handed-over task is not tied to the old process", "queue", 'self._claim(to_session, claim["minutes"], {})',
     'self._claim(to_session, claim["minutes"], self.holder)', "handed_to_a_session"),
    ("a handover needs another session", "queue", "            if to_session == actor:\n", "            if False:\n",
     "handed_to_a_session"),
    ("work is committed before it is handed in", "queue", "if status.returncode or status.stdout.strip():", "if False:",
     "committed_checkout"),
    ("the commit handed in is the one checked out", "queue", "if current.stdout.strip() != head:", "if False:",
     "committed_checkout"),
    # ─── Reading ───
    ("a session is not handed its own work to read", "queue",
     'if not self._reader(t) and t["metadata"]["clade_submission"]["session_id"] != actor]', "if not self._reader(t)]", "one_reader"),
    ("a session does not take its own work to read", "queue",
     '        if task["metadata"]["clade_submission"]["session_id"] == actor:\n', "        if False:\n", "taken_by_its_id_to_read"),
    ("a task that is read is not handed out again", "queue",
     'if not self._reader(t) and t["metadata"]["clade_submission"]["session_id"] != actor]',
     'if t["metadata"]["clade_submission"]["session_id"] != actor]', "one_reader"),
    ("a task that is read is not taken again", "queue", "        if reader:\n            raise", "        if False:\n            raise",
     "taken_by_its_id_to_read"),
    ("a reader gets back what it reads", "queue", '        if reader and reader["session"] == actor:\n', "        if False:\n",
     "one_reader"),
    ("a finished task is claimed to read it", "queue", "            if lease_min and self._finished(task):\n", "            if False:\n",
     "taken_by_its_id_to_read"),
    ("a verdict comes from the reader", "queue", '            if reader and reader["session"] != actor:\n',
     "            if False:\n", "one_reader"),
    ("a verdict without a commit comes from who read it", "queue", "            if head == NO_COMMIT and not reader:\n",
     "            if False:\n", "about_what_was_read"),
    ("a commit is enough to say what was read", "queue", "            if head == NO_COMMIT and not reader:\n",
     "            if not reader:\n", "commit_names_what_was_read"),
    ("a dead reader holds nothing", "queue", 'return claim if claim and claim_state(claim) != "over" else None',
     "return claim", "reader_who_died"),
    ("the board says when a reader is gone", "command", '{"over": "  READER GONE, next reader gets it", "late": late}', "{}",
     "reader_who_died"),
    ("a task whose reader is gone waits since it was handed in", "queue", '(not reader or reader["state"] == "over")', "not reader",
     "reader_who_died"),
    ("a reading is given back by its reader, or by naming the reader", "queue",
     '                if (task["metadata"].get("clade_reviewer") or {}).get("session") != (holder or actor):\n',
     "                if False:\n", "given_back_and_taken_away"),
    ("who asks for work hears what it still reads", "queue", '**({"still_reading": reads} if reads else {})', "**{}",
     "given_back_and_taken_away"),
    ("a verdict ends the reading", "queue", '            task["metadata"]["clade_reviewer"] = None\n            if accept:\n',
     "            if accept:\n", "go_back_to_the_author"),
    ("nobody accepts their own work", "queue", "            if actor == holder:\n", "            if False:\n", "own_work"),
    ("a verdict names the submitted commit", "queue", ' or submission.get("head_sha") != head', "", "own_work"),
    # ─── Plans ───
    ("a plan is not changed in place", "queue", '                if known["digest"] != digest:\n', "                if False:\n",
     "never_changed_in_place"),
    ("a dry run adds nothing", "queue", "            if dry_run:\n", "            if False:\n", "never_changed_in_place"),
    # ─── The command ───
    ("a clone has one kind of queue", "command", "    if args.command in LOCAL_ONLY:\n", "    if False:\n", "second_queue"),
    ("--local and --workspace exclude each other", "command", "    if args.workspace or args.project_id:\n", "    if False:\n",
     "bound_once"),
    ("the place to land exists", "command",
     '    git(args.repo, "rev-parse", "--verify", "--quiet", f"{lands_on}^{{commit}}")\n', "", "place_to_land"),
    ("looking asks for no identity", "command", " and args.command not in LOOKING", "", "two_identities_at_once"),
    ("two identities are not guessed between", "command", "    if claude and codex:\n", "    if False:\n", "two_identities"),
    ("--session wins over the environment", "command", '    named = getattr(args, "session", None) or', "    named =",
     "two_identities_named"),
    ("a queue takes only a plan that can be followed", "command",
     '            "acceptance": args.acceptance, "owns": args.owns, "priority": args.priority}]}\n        compile_plan(plan, "local")\n',
     '            "acceptance": args.acceptance, "owns": args.owns, "priority": args.priority}]}\n', "cannot_be_followed"),
    ("a limit is a whole number", "command", "    if not text.isdigit():\n", "    if False:\n", "limit_is_a_whole_number"),
    ("waiting looks again", "command", '        if answer["task"] or left <= 0:\n', "        if True:\n", "when_it_comes"),
    ("waiting ends", "command", '        if answer["task"] or left <= 0:\n', '        if answer["task"]:\n', "ends_with_a_reason"),
    ("waiting for a dead session ends", "command", "        if module.runs(ledger.holder) is False:\n", "        if False:\n",
     "dead_session_claims_nothing"),
    ("a word is not a commit", "command", 'not SHA.fullmatch(args.head) and (args.head != "none"', 'False and (args.head != "none"',
     "committed_checkout"),
]


def _run(script: Path, only: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "CLADE_TASKS_SCRIPT": str(script), "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        return subprocess.run([sys.executable, "-m", "pytest", SUITE, "-x", "-q", "-p", "no:cacheprovider", "-k", only],
                              cwd=REPO / "orchestrator", env=env, capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired as hung:       # a wait that no longer ends is red as well
        return subprocess.CompletedProcess(hung.cmd, 1, "timed out", "")


def _copy(tmp: Path, name: str, **mutated: str) -> Path:
    directory = tmp / name
    directory.mkdir()
    for which, source in SOURCES.items():
        (directory / source.name).write_text(mutated.get(which) or source.read_text(encoding="utf-8"), encoding="utf-8")
    return directory / SOURCES["command"].name


def test_an_unmutated_copy_passes_through_the_override(tmp_path):
    """The control. If the copy could not run, every mutation below would turn
    the suite red and prove nothing."""

    result = _run(_copy(tmp_path, "control"), "test_")
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-1000:]


PARTS = 4      # side by side under pytest -n


@pytest.mark.parametrize("part", range(PARTS))
def test_removing_a_queue_guard_turns_the_test_that_claims_it_red(part):
    texts = {which: source.read_text(encoding="utf-8") for which, source in SOURCES.items()}
    unanchored = [name for name, which, old, _, _ in MUTATIONS if texts[which].count(old) != 1]
    assert not unanchored, (
        f"these mutation anchors do not occur exactly once in their file: {unanchored}. The code moved; "
        f"update the anchor, do not delete the case — an unanchored mutation silently stops testing.")

    with tempfile.TemporaryDirectory() as tmp:
        def one(item: tuple[int, tuple[str, str, str, str, str]]) -> tuple[str, subprocess.CompletedProcess]:
            i, (name, which, old, new, only) = item
            return name, _run(_copy(Path(tmp), f"m{i}", **{which: texts[which].replace(old, new, 1)}), only)

        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(one, enumerate(MUTATIONS[part::PARTS])))

    # 1 is "a test failed"; 5 is "no test has that name", which must not pass for red.
    nothing_ran = [name for name, result in results if result.returncode not in (0, 1)]
    assert not nothing_ran, f"no test ran for: {nothing_ran}"
    stayed_green = [name for name, result in results if result.returncode == 0]
    assert not stayed_green, (
        f"{SUITE} still PASSES with these removed: {stayed_green}.\n"
        f"Those properties are claimed and not checked.")
