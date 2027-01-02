"""The way in without a proxy: a key for one person, a code that is good once, and nothing for anybody else."""
from __future__ import annotations

import json
import os
import pwd
import re
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread

import httpx
import pytest
from fastapi.testclient import TestClient

from board import config, door
from board.app import create_app
from board.config import Config, SettingsError
from .conftest import headers, make_card, request_id

ROOT = Path(__file__).resolve().parents[2]
HERE = "http://127.0.0.1:8750"


@pytest.fixture
def alone(own_folders, monkeypatch) -> Config:
    """No setting but the folder, and no list of sessions: what somebody has who has just started the board."""
    for name in [n for n in os.environ if n.startswith("BOARD_") and n not in ("BOARD_DATA", "BOARD_PATROL")]:
        monkeypatch.delenv(name)
    return Config()


@pytest.fixture
def page(alone):
    with TestClient(create_app(alone), base_url=HERE) as client:
        yield client


def hand_in(client, code: object, origin: str = HERE):
    return client.post("/api/open", json={"code": code}, headers={"Origin": origin})


def with_key(client) -> dict[str, str]:
    return {"X-Board-Key": hand_in(client, door.new_code(client.app.state.cfg)).json()["key"], "Origin": HERE}


def test_no_test_reads_the_sessions_of_whoever_runs_it(alone, own_folders, tmp_path):
    """With Clade installed the default names a real list, and that list can ask other machines."""
    assert alone.patrol == tmp_path / "board-home/no-list.py" and not alone.patrol.exists()
    assert config.HOME == Path.home() == tmp_path / "board-home"


# ─── The key ─────────────────────────────────────────────────────────


def test_a_code_brings_the_key_and_the_key_opens_an_empty_board(page, alone):
    assert page.get("/api/state").status_code == 403
    mine = with_key(page)
    assert mine["X-Board-Key"] == (alone.data_dir / "key").read_text().strip()
    body = page.get("/api/state", headers=mine).json()
    assert (body["me"], body["cards"], body["decided"], body["notes"]["items"]) == ({"login": "owner", "can_answer": True}, [], [], [])


def test_the_owner_answers_with_the_key_and_the_board_makes_its_own_log(page, alone):
    page.app.state.store.put_card(make_card())
    say = {"card": "q1", "request_id": request_id(), "choice": "yes", "seen": 0, "rev": 1}
    assert page.post("/api/say", json=say, headers={"Origin": HERE}).status_code == 403
    assert page.post("/api/say", json=say, headers=with_key(page)).status_code == 200
    assert re.fullmatch(r"\d\d-\d\d \d\d:\d\d, board: ANSWERED q1: .*\n", alone.log_path.read_text())
    assert alone.log_path.stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("given", [[], [""], ["x" * 43], ["KEY", "KEY"], [" KEY x"], ["KEYx"]])
def test_without_the_very_key_nothing_that_was_filed_is_told(page, alone, given):
    page.app.state.store.put_card(make_card(title="a private matter"))
    key = door.key(alone)
    sent = [("X-Board-Key", x.replace("KEY", key)) for x in given]
    for path in ("/api/state", "/api/card/q1", "/api/anything", "/nothing"):
        r = page.get(path, headers=sent)
        assert r.status_code == 403 and "a private matter" not in r.text and key not in r.text, path


def test_a_header_that_names_a_person_counts_for_nothing(page):
    for name in ("X-Board-Login", "X-Board-Proxy-Proof", "X-Forwarded-User"):
        assert page.get("/api/state", headers={name: "owner"}).status_code == 403


@pytest.mark.parametrize("host", ["localhost:8750", "127.0.0.1", "127.0.0.1:8751", "elsewhere.example:8750", "127.0.0.1:8750.elsewhere.example", ""])
def test_another_name_for_this_machine_opens_nothing(page, host):
    """A page of another site can lead its own name here, and its scripts then count as ours."""
    mine = with_key(page)
    for path in ("/", "/text.js", "/api/state"):
        assert page.get(path, headers={**mine, "Host": host}).status_code == 403, path
    assert page.post("/api/open", json={"code": door.new_code(page.app.state.cfg)}, headers={"Origin": HERE, "Host": host}).status_code == 403


def test_a_request_from_another_site_opens_nothing(page):
    code = door.new_code(page.app.state.cfg)
    for origin in ("https://elsewhere.example", "null", "http://localhost:8750"):
        assert hand_in(page, code, origin).status_code == 403
    assert page.post("/api/open", json={"code": code}).status_code == 403
    assert hand_in(page, code).status_code == 200, "and none of them used the code up"


def test_what_opens_without_the_key_holds_nothing_of_the_owner(page, alone):
    page.app.state.store.put_card(make_card(title="a private matter"))
    for path in ("/", "/notes", "/notes/10", "/notes/new", "/app.js", "/notes.js", "/text.js", "/manifest.webmanifest"):
        r = page.get(path)
        assert r.status_code == 200 and "a private matter" not in r.text and door.key(alone) not in r.text, path


def test_a_failure_does_not_tell_the_key(page, monkeypatch, caplog):
    mine = with_key(page)
    monkeypatch.setattr(page.app.state.store, "cards", lambda: 1 / 0)
    assert page.get("/api/state", headers=mine).status_code == 500
    assert "/api/state failed" in caplog.text and mine["X-Board-Key"] not in caplog.text


# ─── The code ────────────────────────────────────────────────────────


def test_a_code_is_good_once(page, alone):
    code = door.new_code(alone)
    assert hand_in(page, code).status_code == 200
    again = hand_in(page, code)
    assert again.status_code == 403 and "board open" in again.json()["detail"] and "key" not in again.json()


def test_of_many_who_bring_one_code_one_gets_in(alone):
    code = door.new_code(alone)
    with ThreadPoolExecutor(12) as pool:
        assert sum(pool.map(lambda _: door.use_code(alone, code), range(60))) == 1


@pytest.mark.parametrize("age, good", [(590, True), (610, False), (-60, False)])
def test_a_code_is_good_for_ten_minutes(alone, age, good):
    code = door.new_code(alone)
    [place] = (alone.data_dir / "codes").iterdir()
    os.utime(place, (time.time() - age,) * 2)
    assert door.use_code(alone, code) is good


@contextmanager
def somebody_else(monkeypatch, answer):
    """Another program at the board's address. `answer(path)` is its body; the list gets everything it is sent."""
    sent = []

    class Theirs(BaseHTTPRequestHandler):
        def do_GET(self):
            sent.append(f"{self.requestline}\n{self.headers}")
            self.send_response(200)
            self.end_headers()
            self.wfile.write(answer(self.path))

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Theirs) as server:
        monkeypatch.setenv("BOARD_PORT", str(server.server_port))
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield sent
        finally:
            server.shutdown()


def no_code_was_made(cfg) -> bool:
    return not (cfg.data_dir / "codes").exists()


def test_without_a_running_board_no_address_is_printed(run, alone, monkeypatch):
    monkeypatch.setenv("BOARD_PORT", str(free_port()))
    code, out, err = run("open")
    assert (code, out) == (1, "") and "no board is running" in err and "board serve" in err and no_code_was_made(alone)


ANSWERS = {
    "a page": lambda path: b"<title>board</title>",
    "nothing": lambda path: b"",
    "another sign": lambda path: json.dumps({"sign": "0" * 64}).encode(),
    "no text": lambda path: b'{"sign": true}',
    "a broken character": lambda path: b'{"sign": "\\ud800"}',
    "a list": lambda path: b"[1]",
    "the question": lambda path: json.dumps({"sign": path.split("=")[1]}).encode(),
}


@pytest.mark.parametrize("answer", ANSWERS)
def test_somebody_else_at_the_address_gets_no_code(run, alone, monkeypatch, answer):
    mine = door.key(alone)
    with somebody_else(monkeypatch, ANSWERS[answer]) as sent:
        code, out, err = run("open")
    assert (code, out) == (1, "") and "is not this board" in err and no_code_was_made(alone)
    assert len(sent) == 1 and mine not in sent[0] + err


def test_an_answer_fetched_from_the_board_at_another_port_is_a_wrong_one(run, alone, page, monkeypatch):
    """Somebody who has taken the address asks the real board, which runs elsewhere with the same key."""
    with somebody_else(monkeypatch, lambda path: page.get(path).content) as sent:
        code, out, err = run("open")
    assert (code, out) == (1, "") and len(sent) == 1 and no_code_was_made(alone)


def test_the_sign_is_for_this_key_this_address_and_this_question(page, alone):
    question = "q" * 43
    got = page.get("/api/whose", params={"question": question})
    assert got.status_code == 200 and got.json() == {"sign": door.sign(door.key(alone), HERE, question)}
    assert door.key(alone) not in got.text
    others = [door.sign("k" * 43, HERE, question), door.sign(door.key(alone), HERE + "0", question), door.sign(door.key(alone), HERE, "r" * 43)]
    assert got.json()["sign"] not in others and len(set(others)) == 3
    for bad in ("", "short", "q" * 44, "q" * 42 + "\n"):
        assert page.get("/api/whose", params={"question": bad}).status_code == 400
    assert page.get("/api/whose", params={"question": question}, headers={"Host": "elsewhere.example:8750"}).status_code == 403


def test_the_sign_is_for_this_machine(alone, monkeypatch):
    """The same data folder on two machines: a question passed on from one is answered wrongly by the other."""
    signs = []
    for name in ("one", "two"):
        monkeypatch.setattr(socket, "gethostname", lambda name=name: name)
        signs.append(door.sign(door.key(alone), HERE, "q" * 43))
    assert signs[0] != signs[1]


@pytest.mark.parametrize("part, pause", [(b"x", 0.05), (b"HTTP/1.1 100 Continue\r\n\r\n", 0.05), (b"x" * 4096, 0)], ids=["drop by drop", "continue for ever", "without an end"])
def test_who_never_stops_answering_does_not_hold_the_command(run, alone, monkeypatch, part, pause):
    monkeypatch.setattr(door, "ANSWER_IN", 0.5)
    over, end = Event(), time.monotonic() + 8  # it stops by itself, so a command that waits for it is red and does not hang

    def talk(server, sent):
        line, _ = server.accept()
        with line, suppress(OSError):
            while not over.is_set() and time.monotonic() < end:
                sent.append(line.send(part))
                time.sleep(pause)

    with socket.create_server(("127.0.0.1", 0)) as server:
        monkeypatch.setenv("BOARD_PORT", str(server.getsockname()[1]))
        sent = []
        theirs = Thread(target=talk, args=(server, sent), daemon=True)
        theirs.start()
        began = time.monotonic()
        code, out, err = run("open")
        took = time.monotonic() - began
        over.set()
        theirs.join(5)
    assert (code, out) == (1, "") and "is not this board" in err and no_code_was_made(alone)
    assert sent and took < 3


def test_a_proxy_of_the_environment_is_not_asked(run, alone, monkeypatch):
    with somebody_else(monkeypatch, ANSWERS["a page"]) as sent:
        monkeypatch.setenv("http_proxy", f"http://127.0.0.1:{os.environ['BOARD_PORT']}")
        monkeypatch.setenv("BOARD_PORT", str(free_port()))
        assert run("open")[0] == 1
    assert sent == []


def test_old_codes_do_not_pile_up(alone):
    for _ in range(3):
        door.new_code(alone)
    for f in (alone.data_dir / "codes").iterdir():
        os.utime(f, (1, 1))
    door.new_code(alone)
    assert len(list((alone.data_dir / "codes").iterdir())) == 1


@pytest.mark.parametrize("code", [None, 1, "", "../key", "x" * 43, "é" * 43, ["a"], {"a": 1}, "x" * 5000])
def test_what_is_no_code_opens_nothing(page, code):
    assert hand_in(page, code).status_code == 403


@pytest.mark.parametrize("raw", [b"", b"[]", b"{}", b"\xff", b'"code"', b"[" * 60000])
def test_a_request_without_a_code_is_told_so(page, raw):
    r = page.post("/api/open", content=raw, headers={"Origin": HERE, "Content-Type": "application/json"})
    assert r.status_code == 400


# ─── The files ───────────────────────────────────────────────────────


def test_only_this_account_can_read_what_the_board_keeps(page, alone):
    door.new_code(alone)
    page.app.state.store.put_card(make_card())
    assert alone.data_dir.stat().st_mode & 0o777 == 0o700
    kept = [f for f in alone.data_dir.rglob("*") if f.is_file()]
    assert {"key", "board.db"} <= {f.name for f in kept}
    assert [f.name for f in kept if f.stat().st_mode & 0o077 and f.name not in ("board.db-wal", "board.db-shm", "tell.lock")] == []  # nobody else gets into the folder


def test_the_code_itself_is_nowhere_on_the_disk(alone):
    code = door.new_code(alone)
    assert not [f for f in alone.data_dir.rglob("*") if code in f.name or f.is_file() and code.encode() in f.read_bytes()]


def test_the_key_stays_the_same_and_two_first_starts_agree(alone, monkeypatch):
    """The second start comes at the worst moment: the first has written its key and not put it in its place yet."""
    other, real = [], os.fsync

    def meanwhile(fd):
        real(fd)
        monkeypatch.setattr(os, "fsync", real)
        other.append(door.key(alone))

    monkeypatch.setattr(os, "fsync", meanwhile)
    assert [door.key(alone)] == other
    with ThreadPoolExecutor(8) as pool:
        assert len(set(pool.map(lambda _: door.key(alone), range(40)))) == 1
    assert [f.name for f in alone.data_dir.iterdir()] == ["key"]


@pytest.mark.parametrize("harm", ["others can read it", "a link", "empty", "short", "a folder"])
def test_a_key_that_is_no_key_stops_the_program(alone, harm):
    path = alone.data_dir / "key"
    door.key(alone)
    if harm == "others can read it":
        path.chmod(0o640)
    elif harm == "a link":
        path.rename(alone.data_dir / "other")
        path.symlink_to(alone.data_dir / "other")
    elif harm == "a folder":
        path.unlink()
        path.mkdir(mode=0o700)  # nobody else can read it, and it is still no key
    else:
        path.write_text("" if harm == "empty" else "abc\n")
    with pytest.raises(SettingsError, match="key"):
        create_app(alone)


# ─── The settings of the two ways in ─────────────────────────────────


@pytest.mark.parametrize("name, value", [("BOARD_ORIGIN", "https://board.example"), ("BOARD_READERS", "ann")])
def test_the_settings_of_a_proxy_without_its_proof_stop_the_program(alone, monkeypatch, name, value):
    """Somebody who names readers wants a proxy; the board must not open to one person instead without a word."""
    monkeypatch.setenv(name, value)
    with pytest.raises(SystemExit, match="BOARD_PROXY_PROOF_FILE"):
        create_app(Config())


def test_behind_a_proxy_no_key_and_no_code_counts(cfg):
    client = TestClient(create_app(cfg), base_url=cfg.origin)
    assert client.get("/api/state", headers={"X-Board-Key": door.key(cfg)}).status_code == 403
    assert hand_in(client, door.new_code(cfg), cfg.origin).status_code == 403
    assert client.get("/api/whose", params={"question": "q" * 43}, headers=headers(cfg.owner)).status_code == 404
    for login in (cfg.owner, *cfg.readers):  # the proxy knows them; a code must not get them what only the proxy has
        got = client.post("/api/open", json={"code": door.new_code(cfg)}, headers=headers(login))
        assert got.status_code == 404 and cfg.proof() not in got.text


def test_behind_a_proxy_the_address_has_to_be_named(cfg, monkeypatch):
    monkeypatch.delenv("BOARD_ORIGIN")
    with pytest.raises(SystemExit, match="BOARD_ORIGIN"):
        create_app(Config())


def test_behind_a_proxy_there_is_nothing_to_open(run, cfg):
    code, out, err = run("open")
    assert (code, out) == (1, "") and cfg.origin in err and not (cfg.data_dir / "key").exists()


# ─── From the first start to an answer, with real programs ───────────


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_a_first_start_and_where_the_key_is_not(tmp_path):
    """An empty home, no setting but a free port. The key and the code stand in no log, no list of processes, no error."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("BOARD_")}
    env |= {"HOME": str(tmp_path), "BOARD_PORT": str(free_port()), "PYTHONPATH": str(ROOT)}
    here = f"http://127.0.0.1:{env['BOARD_PORT']}"
    log = tmp_path / "service.log"

    def board(*words, **more):
        return subprocess.run([sys.executable, "-m", "board", *words], cwd=tmp_path, env=env, text=True, capture_output=True, timeout=30, **more)

    with log.open("wb") as out:
        service = subprocess.Popen([sys.executable, "-m", "board", "serve"], cwd=tmp_path, env=env, stdout=out, stderr=out)
    try:
        for _ in range(400):
            try:
                assert httpx.get(here + "/healthz", trust_env=False).status_code == 200
                break
            except httpx.TransportError:
                assert service.poll() is None, log.read_text()
                time.sleep(0.05)
        said = board("open")
        assert (said.returncode, said.stderr) == (0, "")
        code = re.fullmatch(re.escape(here) + r"/#code=([\w-]{43})\n", said.stdout)[1]
        key = httpx.post(here + "/api/open", json={"code": code}, headers={"Origin": here}, trust_env=False).json()["key"]
        mine = {"X-Board-Key": key, "Origin": here}
        assert httpx.get(here + "/api/state", headers=mine, trust_env=False).json()["cards"] == []
        assert board("card", "add", "-", input=board("card", "example").stdout).returncode == 0
        [card] = httpx.get(here + "/api/state", headers=mine, trust_env=False).json()["cards"]
        say = {"card": card["id"], "request_id": "first-press", "choice": card["options"][0]["id"], "seen": 0, "rev": 1}
        assert httpx.post(here + "/api/say", json=say, headers=mine, timeout=20, trust_env=False).status_code == 200
        assert card["id"] in board("answers").stdout
        httpx.get(here + "/api/state", headers={"X-Board-Key": key + "x"}, trust_env=False)
        shown = subprocess.run(["ps", "-A", "-ww", "-o", "args="], text=True, capture_output=True, check=True).stdout
        where = Path(f"/proc/{service.pid}/environ")
        around = where.read_text() if where.exists() else ""
    finally:
        service.terminate()
        service.wait(15)
    told = log.read_text() + (tmp_path / ".local/share/clade-board/events.log").read_text() + board("open").stderr
    # Names only: what runs on this machine, and its environment, must not stand in the report of a red test.
    leaks = [name for name, text in (("a log", told), ("the process list", shown), ("the environment", around)) if key in text or code in text]
    listed = "serve" in shown
    assert leaks == [] and listed
    assert "ANSWERED" in told and pwd.getpwuid(os.getuid()).pw_dir not in log.read_text()


def test_the_page_takes_the_code_out_of_the_address():
    """The browser stories open it for real (door.mjs); here only that no title and no address is built from either."""
    code = (Path(door.__file__).parent / "static/app.js").read_text()
    before, after = code.split("function enter() {")[1].split("\n}\n")[0].split("history.replaceState(null, '', '/');")
    assert "ask(" not in before and "ask('/api/open'" in after
    assert not re.search(r"(document\.title|location\.\w+|\bhref)\s*[=:][^;,}\n]*(?<![.\w])key\b", code)
