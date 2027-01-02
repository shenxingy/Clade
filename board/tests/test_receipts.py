"""A receipt belongs to the latest saved words, not to the card forever."""
import shlex
import time

import pytest

from board.notify import deliver
from board.store import Refused, Store

from .conftest import FIRST_LINE, click, make_card, request_id


def test_log_receipt_survives_restart_and_is_not_pickup(app, cfg, client):
    store = app.state.store
    store.put_card(make_card(lane="spruce"))
    before = time.time()
    key = request_id()
    for _ in range(2):
        response = click(client, request_id=key)
        assert response.status_code == 200
    card = client.get("/api/state").json()["decided"][0]
    assert card["taken"] is None
    receipt = card["receipt"]
    assert response.json()["receipt"] == receipt
    assert receipt["via"] == "log" and receipt["to"] == "lead"
    assert before <= receipt["at"] <= time.time()
    assert Store(cfg.db_path).cards()[0]["receipt"] == receipt
    assert len(cfg.log_path.read_text().splitlines()) == 2


def test_pending_comment_hides_previous_receipt_until_the_log_is_back(app, client, cfg):
    store = app.state.store
    store.put_card(make_card())
    assert click(client, choice=None, text="First").status_code == 200

    def current():
        return client.get("/api/state").json()["cards"][0]

    assert current()["receipt"]["via"] == "log"
    old = cfg.log_path.rename(cfg.data_dir / "previous")
    waiting = click(client, choice=None, text="Second")
    assert waiting.status_code == 200 and waiting.json()["receipt"] is None
    assert current()["unsent"] and not current().get("receipt")
    old.rename(cfg.log_path)
    assert deliver(store, cfg) == 1
    assert current()["receipt"]["at"] >= current()["comments"][-1]["at"]
    assert cfg.log_path.read_text().startswith(FIRST_LINE)


def test_only_a_current_event_can_be_reserved_and_only_once(store):
    store.put_card(make_card())
    args = dict(card="q1", actor="owner", rev=1)
    old = store.say(**args, request_id=request_id(), text="First")["event"]
    store.put_card(make_card(title="A different question"))
    assert not store.begin_wake(old["id"])
    new = store.say(**args, request_id=request_id(), text="Latest")["event"]
    assert store.begin_wake(new["id"])
    assert not Store(store.path).begin_wake(new["id"])
    assert not store.cards()[0]["receipt"]


def test_replaying_a_superseded_save_does_not_claim_a_delivery_for_the_new_answer(app, client):
    app.state.store.put_card(make_card())
    first = request_id()
    event = click(client, request_id=first).json()["saved"]
    latest = click(client, "q1", "no", seen=event["id"]).json()
    assert latest["receipt"]["to"] == "lead"
    assert click(client, request_id=first).json()["receipt"] is None


@pytest.mark.parametrize("cmd", ["take", "done"])
def test_pickup_requires_the_latest_words_without_another_click(store, run, cmd):
    store.put_card(make_card())
    args = dict(card="q1", actor="owner", rev=1)
    first = store.say(**args, choice="yes", text="First condition", request_id=request_id())["event"]["id"]
    words = ["Checked the owner's draft"]
    base = [cmd, "q1", "--answer", str(first), "--lane", "spruce"]
    code, _, err = run(*base, *words)
    retry = [*base, "--read", str(first), *words]
    assert code and "First condition" in err and shlex.join(["board", *retry]) in err
    last = store.say(**args, text="One more condition", request_id=request_id())["event"]["id"]
    code, _, err = run(*retry)
    retry = [*base, "--read", str(last), *words]
    assert code and "First condition" in err and "One more condition" in err
    assert shlex.join(["board", *retry]) in err
    assert run(*retry)[0] == 0
    if cmd == "take":
        store.say(**args, text="Thanks", request_id=request_id())
        assert run("done", *base[1:], *words)[0] == 0


def test_a_new_choice_replaces_the_previous_words(store):
    store.put_card(make_card())
    args = dict(card="q1", actor="owner", rev=1)
    first = store.say(**args, choice="yes", request_id=request_id())["event"]["id"]
    last = store.say(**args, text="Hold on", request_id=request_id())["event"]["id"]
    with pytest.raises(Refused, match=f"--read {last}"):
        store.follow_up("q1", "taken", "", "spruce", first)
    new = store.say(**args, choice="no", seen=first, request_id=request_id())["event"]["id"]
    with pytest.raises(Refused, match="does not stand"):
        store.follow_up("q1", "taken", "", "spruce", first, read=last)
    assert store.follow_up("q1", "taken", "", "spruce", new)["kind"] == "taken"


@pytest.mark.parametrize("cmd", ["take", "done"])
def test_pickup_retry_accepts_a_sentence_starting_with_a_dash(store, run, cmd):
    store.put_card(make_card())
    answer = store.say(card="q1", actor="owner", rev=1, choice="yes",
                       text="Check first", request_id=request_id())["event"]["id"]
    code, _, err = run(cmd, "--answer", str(answer), "--lane", "spruce", "q1", "--", "- revised")
    assert code == 1 and "Check first" in err
    retry = shlex.split(err.strip().splitlines()[-1])
    assert retry == ["board", cmd, "q1", "--answer", str(answer), "--lane", "spruce",
                     "--read", str(answer), "--", "- revised"]
    assert run(*retry[1:])[0] == 0
    assert store.cards()[0]["done" if cmd == "done" else "taken"]["text"] == "- revised"
