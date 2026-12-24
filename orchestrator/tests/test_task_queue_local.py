"""`/tasks` on a local queue: configs/skills/tasks/scripts/tasks.py after `bind --local`.

Every test runs the real command in a scratch clone, as the sessions would: a
session is an environment (its ID, and the process it runs in), and a session
that dies is a process that ends. Nothing is imported from the code under test
except in the one test about fast-run.

With CLADE_TASKS_SCRIPT set, that file is run instead:
test_task_queue_local_can_fire.py points it at a mutated copy.
"""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[2]
_SCRIPT = os.environ.get("CLADE_TASKS_SCRIPT") or str(_REPO / "configs" / "skills" / "tasks" / "scripts" / "tasks.py")
_OWN = ("CLAUDE_CODE_SESSION_ID", "CLAUDE_PID", "CLAUDE_CONFIG_DIR", "CODEX_THREAD_ID")


def started(pid: int) -> str:
    """When a process started, in the words of the system."""
    stat = Path(f"/proc/{pid}/stat")
    if stat.exists():
        return stat.read_text().rpartition(")")[2].split()[19]
    return subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True, check=True,
                          env={**os.environ, "LC_ALL": "C"}).stdout.strip()


class Session:
    """One agent session: a name, and a process that can end."""

    def __init__(self, queue: "Queue", name: str, runtime: str = "claude"):
        self.queue, self.name, self.runtime = queue, name, runtime
        self.id = f"{runtime}-{name}"
        self.process: subprocess.Popen | None = None
        if runtime == "claude":
            self.start()

    def start(self) -> None:
        self.process = subprocess.Popen(["sleep", "300"])
        self.queue.started.append(self.process)

    def dies(self) -> None:
        assert self.process
        self.process.kill()
        self.process.wait()

    def env(self) -> dict[str, str]:
        if self.runtime == "codex":
            return {"CODEX_THREAD_ID": self.name}
        assert self.process
        return {"CLAUDE_CODE_SESSION_ID": self.name, "CLAUDE_PID": str(self.process.pid),
                "CLAUDE_CONFIG_DIR": str(self.queue.claude)}

    def is_in_the_window(self, **changes: object) -> None:
        """Claude Code writes down which session its process runs now, as it does after /clear and /resume."""
        assert self.process
        pid = self.process.pid
        entry = {"pid": pid, "procStart": started(pid), "sessionId": self.name, **changes}
        (self.queue.claude / "sessions").mkdir(parents=True, exist_ok=True)
        (self.queue.claude / "sessions" / f"{pid}.json").write_text(json.dumps(entry), encoding="utf-8")

    def run(self, *arguments: str) -> subprocess.CompletedProcess:
        return self.queue.run(*arguments, env=self.env())

    def does(self, *arguments: str):
        done = self.run(*arguments)
        assert done.returncode == 0, done.stderr
        return done.stdout if arguments[0] == "board" else json.loads(done.stdout)

    def refused(self, *arguments: str) -> str:
        done = self.run(*arguments)
        assert (done.returncode, done.stdout) == (2, ""), (done.returncode, done.stdout)
        return json.loads(done.stderr)["error"]

    def takes(self, *arguments: str) -> str | None:
        """The title of the task `next` hands out, or None."""
        task = self.does("next", *arguments)["task"]
        return task and task["title"]

    def hands_in(self, title: str, head: str = "none") -> None:
        self.does("submit", self.queue.id(title), "--head", head, "--verification", "ran it", "--result", "it works")


class Queue:
    """A clone with a local queue."""

    def __init__(self, root: Path):
        self.repo, self.claude = root / "clone", root / "claude"
        self.repo.mkdir()
        self.started: list[subprocess.Popen] = []
        self.git("init", "-q", "-b", "main")
        self.commit("first")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
        self.lead = Session(self, "lead")
        self.lead.does("bind", "--local")

    def git(self, *arguments: str) -> str:
        return subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                               *arguments], check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, message: str) -> str:
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def run(self, *arguments: str, env: dict[str, str] | None = None, repo: Path | None = None) -> subprocess.CompletedProcess:
        clean = {k: v for k, v in os.environ.items() if k not in _OWN}
        clean.update(env or {}, PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run([sys.executable, _SCRIPT, "--repo", str(repo or self.repo), *arguments], env=clean,
                              capture_output=True, text=True, timeout=60)

    def add(self, title: str, *arguments: str) -> str:
        return self.lead.does("add", title, "--acceptance", "it is true", *arguments)["task_id"]

    def tasks(self) -> dict[str, dict]:
        return {t["title"]: t for t in self.lead.does("snapshot")["tasks"]}

    def id(self, title: str) -> str:
        return self.tasks()[title]["task_id"]

    @contextlib.contextmanager
    def the_claim(self):
        """The claim on the only task, open to be changed by hand."""
        store = self.repo / ".git" / "clade" / "tasks" / "queue.json"
        data = json.loads(store.read_text(encoding="utf-8"))
        yield next(iter(data["tasks"].values()))["metadata"]["clade_claim"]
        store.write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def queue(tmp_path):
    made = Queue(tmp_path)
    yield made
    for process in made.started:
        process.kill()
        process.wait()


# ─── One queue for a clone ──────────────────────────────────────────────────


def test_a_clone_without_a_queue_says_how_to_start_one(queue):
    (queue.repo / ".git" / "clade" / "tasks" / "binding.json").unlink()
    assert "`bind --local`" in queue.lead.refused("next")


def test_every_worktree_shares_the_queue(queue):
    queue.git("worktree", "add", "-q", "-b", "other", str(queue.repo.parent / "other"))
    queue.add("one")
    done = queue.run("next", env=Session(queue, "a").env(), repo=queue.repo.parent / "other")
    assert json.loads(done.stdout)["task"]["title"] == "one"
    assert queue.tasks()["one"]["state"] == "in_progress"


def test_a_clone_is_bound_once(queue):
    assert queue.lead.does("bind", "--local")["bound"] is True
    assert "already bound" in queue.lead.refused("bind", "--local", "--lands-on", "origin/main")
    assert "one queue" in queue.lead.refused("bind", "--local", "--workspace", ".", "--project-id", "p")


def test_a_place_to_land_that_does_not_exist_is_refused(queue):
    (queue.repo / ".git" / "clade" / "tasks" / "binding.json").unlink()
    queue.lead.refused("bind", "--local", "--lands-on", "origin/typo")
    assert "`bind --local`" in queue.lead.refused("next"), "the refused binding was written all the same"


def test_a_clone_bound_to_beads_does_not_get_a_second_queue(queue):
    binding = {"schema_version": "clade.tasks/v1", "project_id": "p", "database": "d", "workspace": "/w", "bd": "bd"}
    (queue.repo / ".git" / "clade" / "tasks" / "binding.json").write_text(json.dumps(binding), encoding="utf-8")
    assert "bound to Beads" in queue.lead.refused("next")


def test_a_damaged_queue_is_refused_and_left_as_it_is(queue):
    queue.add("one")
    store = queue.repo / ".git" / "clade" / "tasks" / "queue.json"
    for damage in ("", '{"tasks": {'):
        store.write_text(damage, encoding="utf-8")
        assert "is not JSON" in queue.lead.refused("next")
        assert store.read_text(encoding="utf-8") == damage


# ─── Who asks ───────────────────────────────────────────────────────────────


def test_a_session_is_known_by_itself_and_can_have_a_name(queue):
    queue.add("one")
    codex = Session(queue, "c1", "codex")
    codex.does("session", "--name", "reader")
    assert codex.does("next")["task"]["assignee"] == "codex-c1"
    assert "[reader]" in queue.lead.does("board")


def test_two_identities_at_once_are_refused(queue):
    queue.add("one")
    both = {**Session(queue, "a").env(), "CODEX_THREAD_ID": "c"}
    done = queue.run("next", env=both)
    assert done.returncode == 2 and "pass --session" in done.stderr
    for looks in (["snapshot"], ["board"], ["ready"], ["limits"], ["show", queue.id("one")], ["history", queue.id("one")]):
        assert queue.run(*looks, env=both).returncode == 0, f"{looks} asks for no identity"


def test_two_identities_named_apart_can_work(queue):
    """A Codex worker started from a Claude Code session, or a subagent: --session says which one it is."""
    queue.add("one")
    env = {**Session(queue, "a").env(), "CODEX_THREAD_ID": "c"}
    made = json.loads(queue.run("session", "--runtime", "human", env=env).stdout)["session_id"]
    assert json.loads(queue.run("next", "--session", made, env=env).stdout)["task"]["assignee"] == made


def test_without_an_identity_nothing_is_claimed(queue):
    queue.add("one")
    assert "--session is required" in queue.run("next").stderr
    assert "different project" in queue.run("next", "--session", "claude-nobody").stderr


# ─── The next task ──────────────────────────────────────────────────────────


def test_tasks_go_out_by_priority_then_in_order(queue):
    for title, priority in (("third", "2"), ("fourth", "2"), ("first", "0"), ("second", "1")):
        queue.add(title, "--priority", priority)
    assert [Session(queue, f"s{i}").takes() for i in range(5)] == ["first", "second", "third", "fourth", None]


def test_tasks_of_one_priority_go_out_in_the_order_they_were_planned(queue):
    titles = [f"t{i}" for i in range(8)]
    file = queue.repo.parent / "plan.json"
    file.write_text(json.dumps({"plan_id": "p", "tasks": [
        {"key": t, "title": t, "description": "d", "acceptance": "x"} for t in titles]}), encoding="utf-8")
    ids = queue.lead.does("plan", "--file", str(file))["ids"]
    assert sorted(titles, key=ids.get) != titles, "the IDs happen to sort in plan order, so this test would prove nothing"
    assert [t["title"] for t in queue.lead.does("ready")["tasks"]] == titles
    assert [Session(queue, f"s{i}").takes() for i in range(3)] == titles[:3]


def test_a_session_gets_its_own_unfinished_task_first(queue):
    queue.add("one")
    queue.add("two", "--priority", "0")
    a = Session(queue, "a")
    assert a.does("claim", queue.id("one"))["task"]["state"] == "in_progress"
    again = a.does("next")
    assert (again["task"]["title"], again["yours_already"]) == ("one", True)


def test_many_who_ask_at_once_get_one_task_each(queue):
    for i in range(6):
        queue.add(f"t{i}")
    sessions = [Session(queue, f"s{i}") for i in range(10)]
    with ThreadPoolExecutor(max_workers=10) as pool:
        got = list(pool.map(lambda s: s.takes(), sessions))
    assert sorted(t for t in got if t) == [f"t{i}" for i in range(6)]


def test_a_task_in_work_or_not_ready_cannot_be_claimed_by_its_id(queue):
    one = queue.add("one")
    later = queue.add("later", "--after", one)
    Session(queue, "a").takes()
    b = Session(queue, "b")
    assert "another session holds it" in b.refused("claim", one)
    assert "not ready" in b.refused("claim", later)


def test_a_task_waits_until_the_one_before_it_is_accepted(queue):
    first = queue.add("first")
    queue.add("second", "--after", first)
    a, b = Session(queue, "a"), Session(queue, "b")
    assert (a.takes(), b.takes()) == ("first", None)
    a.hands_in("first")
    assert b.takes() is None
    b.does("claim", first)
    b.does("accept", first, "--holder", a.id, "--head", "none", "--review", "read")
    assert b.takes() == "second"


def test_a_task_whose_files_are_in_work_is_not_handed_out(queue):
    queue.add("holds", "--owns", "src/api")
    queue.add("collides", "--owns", "src/api/users.py")
    a, b = Session(queue, "a"), Session(queue, "b")
    assert a.takes() == "holds"
    answer = b.does("next")
    assert answer["task"] is None and "hold their files" in answer["why"]
    a.hands_in("holds")
    assert b.takes() is None, "a finished task still holds its files while it is read"
    queue.add("free", "--owns", "src/web")
    assert b.takes() == "free"


def test_a_task_claimed_by_its_id_follows_the_same_rules(queue):
    holds, collides = queue.add("holds", "--owns", "src/api"), queue.add("collides", "--owns", "src/api/users.py")
    a, b = Session(queue, "a"), Session(queue, "b")
    a.does("claim", holds)
    assert f"held by {holds}" in b.refused("claim", collides)
    queue.lead.does("limits", "--doing", "0")
    other = queue.add("other")
    assert "the limit is 0" in b.refused("claim", other)
    a.dies()
    assert b.does("claim", holds)["task"]["assignee"] == b.id, "unfinished work is no new work"


def test_an_empty_queue_says_what_stands_where(queue):
    queue.add("one")
    a, b = Session(queue, "a"), Session(queue, "b")
    a.takes()
    assert b.does("next")["why"] == ("nothing is ready: 1 in work, 0 finished and waiting for a reader, "
                                     "0 accepted and not landed")


@pytest.mark.parametrize("wrong", [["--owns", "../x"], ["--owns", "/etc"], ["--priority", "9"], ["--after", "local-none"]])
def test_a_task_that_cannot_be_followed_is_not_added(queue, wrong):
    queue.lead.refused("add", "one", "--acceptance", "x", *wrong)
    assert queue.tasks() == {}


# ─── Claims that end ────────────────────────────────────────────────────────


def test_a_task_whose_holder_died_goes_to_the_next_who_asks(queue):
    queue.add("one")
    a, b = Session(queue, "a"), Session(queue, "b")
    assert a.takes() == "one"
    assert b.takes() is None
    a.dies()
    assert "HOLDER GONE" in queue.lead.does("board")
    task = b.does("next")["task"]
    assert (task["assignee"], task["had_before"]["session"]) == (b.id, a.id)


def test_who_lost_a_task_cannot_go_on_with_it(queue):
    queue.add("one")
    a, b = Session(queue, "a"), Session(queue, "b")
    a.takes()
    a.dies()
    b.takes()
    a.start()                           # resumed, and unaware of it
    assert "stop working on it" in a.refused("heartbeat", queue.id("one"))
    assert "rejected" in a.refused("submit", queue.id("one"), "--head", "none", "--verification", "v", "--result", "r")
    assert queue.tasks()["one"]["assignee"] == b.id


def test_a_long_silence_does_not_end_the_claim_of_a_session_that_runs(queue):
    queue.add("one")
    a, b = Session(queue, "a"), Session(queue, "b")
    a.takes("--lease-min", "0.001")
    time.sleep(0.2)
    assert b.takes() is None
    assert queue.tasks()["one"]["claim"] == "late"
    assert "still runs" in queue.lead.does("board")


def test_without_a_known_process_the_lease_decides(queue):
    queue.add("one")
    codex, b = Session(queue, "c", "codex"), Session(queue, "b")
    codex.takes("--lease-min", "0.05")
    assert b.takes() is None
    time.sleep(3.2)
    assert b.does("next")["task"]["had_before"]["session"] == codex.id


def test_each_change_the_holder_makes_renews_its_lease_and_looking_does_not(queue):
    queue.add("one")
    codex = Session(queue, "c", "codex")
    codex.takes("--lease-min", "0.1")
    before = queue.tasks()["one"]["lease_expires_at"]
    queue.add("two")
    codex.does("show", queue.id("one"))
    assert queue.tasks()["one"]["lease_expires_at"] == before
    codex.does("claim", queue.id("two"))
    assert queue.tasks()["one"]["lease_expires_at"] > before


def test_a_session_resumed_in_a_new_process_keeps_its_task(queue):
    queue.add("one")
    a, b = Session(queue, "a"), Session(queue, "b")
    a.takes()
    a.dies()
    a.start()
    assert a.does("next")["yours_already"] is True
    assert b.takes() is None


def test_a_number_given_to_another_process_is_not_the_holder(queue):
    queue.add("one")
    a = Session(queue, "a")
    a.takes()
    with queue.the_claim() as claim:
        claim["mark"] = "started at another time"
    assert Session(queue, "b").takes() == "one"


@pytest.mark.parametrize("where", [{"host": "elsewhere.invalid"}, {"space": "pid:[1]"}])
def test_a_holder_that_cannot_be_seen_from_here_is_judged_by_its_lease(queue, where):
    """Another machine, or a sandbox with process numbers of its own, where every other process looks gone."""
    queue.add("one")
    a, b = Session(queue, "a"), Session(queue, "b")
    a.takes()
    with queue.the_claim() as claim:
        assert set(where) <= set(claim)
        claim.update(where)
    a.dies()
    assert b.takes() is None
    with queue.the_claim() as claim:
        claim["expires_at"] = claim["since"]
    assert b.takes() == "one"


def test_a_new_session_in_the_same_window_takes_over_from_the_one_before(queue):
    """After /clear the process is the same and the session is another."""
    queue.add("one")
    queue.add("two")
    a, b = Session(queue, "a"), Session(queue, "b")
    a.takes()
    b.takes()
    task = follows(a, "after-clear").does("next")["task"]
    assert (task["title"], task["had_before"]["session"]) == ("one", a.id)
    assert "nothing was changed" in a.refused("heartbeat", queue.id("one"))
    assert queue.tasks()["two"]["claim"] == "held", "b runs in a process of its own"


def follows(before: Session, name: str) -> Session:
    """Another session in the window of this one."""
    after = Session(before.queue, name)
    after.process = before.process
    return after


@pytest.mark.parametrize("claude_code_says_so", (True, False))
def test_what_a_cleared_session_left_running_takes_nothing(queue, claude_code_says_so):
    """`next --wait` runs on after /clear, under the name of the session that is no longer there."""
    a = Session(queue, "a")
    waiting = waits(a, "40")
    time.sleep(1.5)
    after = follows(a, "after-clear")
    if claude_code_says_so:
        after.is_in_the_window()
    else:
        assert after.takes() is None
    one = queue.add("one")
    assert after.takes() == "one"
    out, error = waiting.communicate(timeout=30)
    assert out == "" and f"{after.id} runs in this window now" in error
    assert after.does("heartbeat", one)["task"]["claim"] == "held"


def test_a_waiting_command_ends_though_the_new_session_never_used_the_queue(queue):
    a = Session(queue, "a")
    a.is_in_the_window()
    waiting = waits(a, "40")
    time.sleep(1.5)
    follows(a, "after-clear").is_in_the_window()
    queue.add("one")
    assert "runs in this window now" in waiting.communicate(timeout=30)[1]
    assert queue.tasks()["one"]["state"] == "open"


def test_a_late_command_of_the_session_before_changes_nothing(queue):
    one = queue.add("one")
    a = Session(queue, "a")
    a.takes()
    after = follows(a, "after-clear")
    assert after.takes() == "one"
    for late in (("heartbeat", one), ("next",), ("claim", one), ("release", one, "--reason", "done")):
        assert f"nothing was changed for {a.id}" in a.refused(*late)
    for _ in range(3):
        assert after.does("heartbeat", one)["task"]["assignee"] == after.id


def test_a_session_that_comes_back_into_its_window_goes_on(queue):
    """/clear, then /resume: Claude Code names the session that is there."""
    one = queue.add("one")
    a = Session(queue, "a")
    a.takes()
    after = follows(a, "after-clear")
    after.is_in_the_window()
    after.takes()
    a.is_in_the_window()
    assert a.takes() == "one"
    assert "runs in this window now" in after.refused("heartbeat", one)
    after.is_in_the_window()
    assert after.takes() == "one", "and back once more"


def test_without_claude_codes_word_a_session_that_comes_back_names_itself(queue):
    one = queue.add("one")
    a = Session(queue, "a")
    a.takes()
    after = follows(a, "after-clear")
    after.takes()
    assert f"--session {a.id}" in a.refused("next")
    assert json.loads(queue.run("release", one, "--session", a.id, "--holder", after.id, "--reason", "I am back").stdout)
    assert json.loads(queue.run("next", "--session", a.id).stdout)["task"]["title"] == "one"


@pytest.mark.parametrize("entry", ({"procStart": "1"}, {"procStart": None}, {"sessionId": None}, {"sessionId": 7}))
def test_a_note_about_another_process_says_nothing(queue, entry):
    queue.add("one")
    a = Session(queue, "a")
    Session.is_in_the_window(a, **{"sessionId": "somebody", **entry})
    assert a.takes() == "one"


@pytest.mark.parametrize("text", ("", "{", "[]", "7"))
def test_an_unreadable_note_says_nothing(queue, text):
    queue.add("one")
    a = Session(queue, "a")
    a.is_in_the_window()
    assert a.process
    (queue.claude / "sessions" / f"{a.process.pid}.json").write_text(text, encoding="utf-8")
    assert a.takes() == "one"


def test_a_session_named_by_hand_is_not_judged_by_its_old_process(queue):
    one = queue.add("one")
    a, b = Session(queue, "a"), Session(queue, "b")
    a.takes()
    a.dies()
    for _ in range(2):          # the second time there is no old process left to drop
        assert json.loads(queue.run("heartbeat", one, "--session", a.id).stdout)["task"]["claim"] == "held"
    assert b.takes() is None


def test_a_process_that_still_runs_stays_known(queue):
    one = queue.add("one")
    a = Session(queue, "a")
    a.takes()
    queue.run("heartbeat", one, "--session", a.id)
    a.dies()
    assert Session(queue, "b").takes() == "one"


def test_giving_a_task_back_and_taking_it_away(queue):
    one = queue.add("one")
    a, b = Session(queue, "a"), Session(queue, "b")
    a.takes()
    assert "rejected" in b.refused("release", one, "--reason", "mine now")
    assert "say why" in a.refused("release", one, "--reason", " ")
    a.does("release", one, "--reason", "needs a login")
    assert "stop working on it" in a.refused("heartbeat", one)
    assert b.does("next")["task"]["had_before"]["reason"] == "needs a login"
    queue.lead.does("release", one, "--holder", b.id, "--reason", "b is needed elsewhere")
    assert a.takes() == "one"


def test_a_task_handed_to_a_session_is_that_sessions(queue):
    one = queue.add("one")
    a, b, c = (Session(queue, n) for n in "abc")
    a.takes()
    given = ["handoff", one, "--expected-status", "in_progress", "--context", "half done, see the branch", "--to-session"]
    assert "fresh destination" in a.refused(*given, a.id)
    a.does(*given, b.id)
    a.dies()
    assert c.takes() is None, "the new holder's claim still named the old holder's process"
    task = b.does("next")["task"]
    assert (task["title"], task["handoff"]["context"]) == ("one", "half done, see the branch")


def test_a_plan_is_imported_once_and_never_changed_in_place(queue):
    plan = {"plan_id": "p", "tasks": [
        {"key": "a", "title": "first", "description": "d", "acceptance": "x"},
        {"key": "b", "title": "second", "description": "d", "acceptance": "x", "depends_on": ["a"]}]}
    file = queue.repo.parent / "plan.json"
    file.write_text(json.dumps(plan), encoding="utf-8")
    assert queue.lead.does("plan", "--file", str(file), "--dry-run")["dry_run"] is True
    assert queue.tasks() == {}
    ids = queue.lead.does("plan", "--file", str(file))["ids"]
    assert queue.lead.does("plan", "--file", str(file)) == {"ids": ids, "already_imported": True}
    assert [t["title"] for t in queue.lead.does("ready")["tasks"]] == ["first"]
    plan["tasks"][0]["title"] = "changed"
    file.write_text(json.dumps(plan), encoding="utf-8")
    assert "different content" in queue.lead.refused("plan", "--file", str(file))


def test_a_task_nobody_needs_is_dropped_only_when_nobody_works_on_it(queue):
    one = queue.add("one")
    a = Session(queue, "a")
    a.takes()
    assert "rejected" in queue.lead.refused("drop", one, "--reason", "not needed")
    a.does("release", one, "--reason", "asked to")
    queue.lead.does("drop", one, "--reason", "not needed")
    assert a.takes() is None


def test_nothing_is_left_waiting_for_a_dropped_task(queue):
    one = queue.add("one")
    later = queue.add("later", "--after", one)
    assert f"  later  waits for {one}" in queue.lead.does("board")
    assert later in queue.lead.refused("drop", one, "--reason", "not needed")
    queue.lead.does("drop", later, "--reason", "not needed")
    queue.lead.does("drop", one, "--reason", "not needed")
    assert f"{one} was dropped" in queue.lead.refused("add", "too late", "--acceptance", "x", "--after", one)


# ─── Reading ────────────────────────────────────────────────────────────────


@pytest.fixture
def finished(queue):
    """One finished task of session a, waiting for a reader."""
    queue.add("one")
    queue.a, queue.b, queue.c = (Session(queue, n) for n in "abc")
    queue.a.takes()
    queue.a.hands_in("one")
    return queue


def verdict(queue: Queue, command: str) -> list[str]:
    return [command, queue.id("one"), "--holder", queue.a.id, "--head", "none", "--review", "read it"]


def test_a_finished_task_has_one_reader_and_never_its_author(finished):
    q = finished
    assert q.a.takes("--review") is None
    assert q.b.takes("--review") == "one"
    assert q.c.takes("--review") is None
    assert q.b.does("next", "--review")["yours_already"] is True
    assert q.b.id in q.c.refused(*verdict(q, "accept"))
    assert q.b.does(*verdict(q, "accept"))["task"]["state"] == "accepted"


def test_a_finished_task_can_be_taken_by_its_id_to_read(finished):
    q = finished
    assert "its own work" in q.a.refused("claim", q.id("one"))
    task = q.b.does("claim", q.id("one"))["task"]
    assert (task["state"], task["reviewer"]["session"]) == ("submitted", q.b.id)
    assert q.b.does("claim", q.id("one"))["yours_already"] is True
    assert "has been reading this" in q.c.refused("claim", q.id("one"))


def test_an_answer_is_about_what_was_read(finished):
    """Without a commit nothing names it, so an answer that comes late must not meet what was handed in since."""
    q = finished
    assert "take it first" in q.b.refused(*verdict(q, "accept"))
    q.b.takes("--review")
    q.b.dies()
    q.c.takes("--review")
    q.c.does(*verdict(q, "request-changes"))
    q.a.hands_in("one")
    q.b.start()
    assert "take it first" in q.b.refused(*verdict(q, "accept"))


def test_a_commit_names_what_was_read(queue):
    queue.add("one")
    a = Session(queue, "a")
    a.takes()
    head = queue.git("rev-parse", "HEAD")
    a.hands_in("one", head)
    assert queue.lead.does("accept", queue.id("one"), "--holder", a.id, "--head", head, "--review", "read")


def test_a_reading_can_be_given_back_and_taken_away(finished):
    q = finished
    one = q.id("one")
    since = q.tasks()["one"]["since"]
    q.b.takes("--review")
    assert q.tasks()["one"]["since"] > since
    q.add("two")
    assert q.b.does("next")["still_reading"] == [one]
    assert "still_reading" not in q.c.does("next")
    assert "rejected" in q.c.refused("release", one, "--reason", "mine now")
    q.b.does("release", one, "--reason", "not my field")
    assert q.tasks()["one"]["since"] == since, "it has waited for a reader since it was handed in"
    q.c.takes("--review")
    q.lead.does("release", one, "--holder", q.c.id, "--reason", "it stands still")
    assert q.lead.does("next", "--review")["task"]["title"] == "one"
    assert "still_reading" not in q.c.does("next")


def test_nobody_accepts_their_own_work_or_another_commit_than_the_submitted(finished):
    q = finished
    assert "separate reviewing session" in q.a.refused(*verdict(q, "accept"))
    other = [part if part != "none" else "a" * 40 for part in verdict(q, "accept")]
    assert "exact submitted head" in q.b.refused(*other)


def test_a_reader_who_died_does_not_hold_the_reading(finished):
    q = finished
    since = q.tasks()["one"]["since"]
    q.b.takes("--review")
    assert "READER GONE" not in q.lead.does("board")
    q.b.dies()
    assert "read by claude-b  READER GONE" in q.lead.does("board")
    assert q.tasks()["one"]["since"] == since
    assert q.c.takes("--review") == "one"


def test_requested_changes_go_back_to_the_author_with_a_new_lease(finished):
    q = finished
    q.b.takes("--review")
    q.b.does(*verdict(q, "request-changes"))
    again = q.a.does("next")
    assert (again["task"]["title"], again["task"]["review"]["review"]) == ("one", "read it")
    assert q.c.takes() is None
    q.a.hands_in("one")
    assert q.c.takes("--review") == "one", "the first reader still held it"


def test_changes_requested_from_an_author_who_is_gone_go_to_somebody_else(finished):
    q = finished
    q.a.dies()
    q.b.takes("--review")
    q.b.does(*verdict(q, "request-changes"))
    assert q.c.takes() == "one"


# ─── Limits and landing ─────────────────────────────────────────────────────


def test_a_full_stage_stops_new_work_and_says_which(finished):
    q = finished
    q.add("two")
    assert q.lead.does("limits", "--to-review", "1")["limits"] == {"to_review": 1}
    assert q.c.does("next")["why"] == "no new work: 1 tasks are finished and waiting for a reader, the limit is 1"
    assert "No new work" in q.lead.does("board")
    assert q.c.takes("--review") == "one"
    q.c.does(*verdict(q, "accept"))
    assert q.c.takes() == "two"
    q.lead.does("limits", "--doing", "1")
    q.add("three")
    assert "are in work, the limit is 1" in q.b.does("next")["why"]
    q.lead.does("limits", "--doing", "none", "--to-review", "none")
    assert q.b.takes() == "three"


def test_a_limit_does_not_leave_work_lying_whose_holder_died(queue):
    queue.add("one")
    a = Session(queue, "a")
    a.takes()
    queue.lead.does("limits", "--doing", "0")
    a.dies()
    assert Session(queue, "b").takes() == "one"


@pytest.mark.parametrize("wrong", ["-1", "many", "1.5"])
def test_a_limit_is_a_whole_number(queue, wrong):
    done = queue.lead.run("limits", f"--doing={wrong}")
    assert done.returncode == 2 and "a whole number" in done.stderr


def test_accepted_work_is_stock_until_it_has_landed(queue):
    a, b = Session(queue, "a"), Session(queue, "b")
    for title in ("one", "two"):
        queue.add(title)
        a.takes()
        head = queue.commit(title)
        a.hands_in(title, head)
        b.does("accept", queue.id(title), "--holder", a.id, "--head", head, "--review", "read")
    queue.lead.does("limits", "--to-land", "1")
    queue.add("three")
    assert "2 tasks are accepted and not landed" in b.does("next")["why"]
    queue.git("update-ref", "refs/remotes/origin/main", "HEAD~1")
    assert queue.lead.does("snapshot")["counts"]["to_land"] == 1
    assert queue.tasks()["one"]["landed"] and not queue.tasks()["two"]["landed"]
    # A squash leaves no trace of the head, so whoever lands it says so.
    queue.lead.does("landed", queue.id("two"), "--head", "a" * 40)
    assert b.takes() == "three"


def test_only_accepted_work_can_land(finished):
    assert "only an accepted task" in finished.lead.refused("landed", finished.id("one"), "--head", "a" * 40)


def test_a_task_without_a_commit_is_never_waiting_to_land(finished):
    q = finished
    q.b.takes("--review")
    q.b.does(*verdict(q, "accept"))
    assert q.lead.does("snapshot")["counts"] == {"doing": 0, "to_review": 0, "to_land": 0}


def test_what_is_handed_in_is_the_committed_checkout(queue):
    queue.add("one")
    a = Session(queue, "a")
    a.takes()
    given = ["submit", queue.id("one"), "--verification", "v", "--result", "r", "--head"]
    assert "must match" in a.refused(*given, "f" * 40)
    (queue.repo / "left-over").write_text("x", encoding="utf-8")
    assert "must be clean" in a.refused(*given, queue.git("rev-parse", "HEAD"))
    assert "full Git commit SHA" in a.refused(*given, "main")


# ─── Waiting for work ───────────────────────────────────────────────────────


def waits(session: Session, seconds: str) -> subprocess.Popen:
    env = {k: v for k, v in os.environ.items() if k not in _OWN}
    return subprocess.Popen([sys.executable, _SCRIPT, "--repo", str(session.queue.repo), "next", "--wait", seconds],
                            env={**env, **session.env()}, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def test_a_session_that_waits_gets_the_task_when_it_comes(queue):
    waiting = waits(Session(queue, "a"), "40")
    time.sleep(1.5)
    assert waiting.poll() is None
    queue.add("one")
    assert json.loads(waiting.communicate(timeout=30)[0])["task"]["title"] == "one"


def test_waiting_ends_with_a_reason(queue):
    began = time.monotonic()
    assert "nothing is ready" in Session(queue, "a").does("next", "--wait", "1")["why"]
    assert time.monotonic() - began >= 1


def test_what_waits_for_a_dead_session_claims_nothing(queue):
    a = Session(queue, "a")
    waiting = waits(a, "40")
    time.sleep(1.5)
    a.dies()
    out, error = waiting.communicate(timeout=30)
    assert out == "" and "is gone" in error
    queue.add("one")
    assert queue.tasks()["one"]["state"] == "open"


# ─── What is left behind ────────────────────────────────────────────────────


def test_every_step_is_kept_with_its_time_and_session(finished):
    q = finished
    q.b.takes("--review")
    q.b.does(*verdict(q, "accept"))
    steps = q.lead.does("history", q.id("one"))
    assert [(s["event"], s["session"]) for s in steps] == [
        ("added", q.lead.id), ("claimed", q.a.id), ("submitted", q.a.id), ("reading", q.b.id),
        ("accepted", q.b.id)]
    assert steps == sorted(steps, key=lambda s: s["at"])


def test_the_board_shows_each_stage(queue):
    queue.add("in work")
    a, b = Session(queue, "a"), Session(queue, "b")
    a.takes()
    queue.add("to read")
    b.takes()
    b.hands_in("to read")
    queue.add("waits", "--after", queue.id("in work"))
    queue.add("ready", "--priority", "1")
    text = queue.lead.does("board")
    assert text.splitlines()[0] == ("QUEUE local-clone: 1 ready, 1 in work, 1 wait for a reader, "
                                    "0 accepted and not on origin/HEAD")
    order = ["IN WORK", "  in work  [claude-a]", "WAITS FOR A READER", "  to read  no reader", "READY",
             "  ready  priority 1", "WAITS FOR ANOTHER TASK", "  waits"]
    places = [text.index(part) for part in order]
    assert places == sorted(places)


def test_looking_does_not_write(queue):
    queue.add("one")
    store = queue.repo / ".git" / "clade" / "tasks" / "queue.json"
    before = store.stat().st_mtime_ns
    queue.lead.does("snapshot")
    queue.lead.does("board")
    assert store.stat().st_mtime_ns == before


def test_a_local_queue_has_no_service_to_look_after(queue):
    """`/status` and `/pipeline` ask maintenance.py about whatever this clone is bound to."""
    script = _REPO / "configs" / "skills" / "tasks" / "scripts" / "maintenance.py"
    asked = [subprocess.run([sys.executable, str(script), "--repo", str(queue.repo), action], capture_output=True, text=True)
             for action in ("status", "backup")]
    assert json.loads(asked[0].stdout) == {"status": "NONE", "concerns": [], "backend": "local"}
    assert asked[1].returncode == 2 and "no service to maintain" in asked[1].stderr


# ─── fast-run keeps its own ledger ──────────────────────────────────────────


def test_fast_run_leaves_the_shared_queue_alone(tmp_path):
    sys.path.insert(0, str(_REPO / "configs" / "scripts"))
    import fast_run_ledger as ledgers

    binding = tmp_path / "clade" / "tasks" / "binding.json"
    assert ledgers.beads_bound(tmp_path) is False
    binding.parent.mkdir(parents=True)
    for content, bound in (('{"backend": "local"}', False), ('{"workspace": "/w"}', True), ("broken", True)):
        binding.write_text(content, encoding="utf-8")
        assert ledgers.beads_bound(tmp_path) is bound, content
