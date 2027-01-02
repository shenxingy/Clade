"""A receipt belongs to the latest saved words, not to the card forever."""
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


@pytest.mark.parametrize("kind", ["taken", "done"])
def test_new_words_prevent_pickup_until_a_fresh_choice(store, kind):
    store.put_card(make_card())
    args = dict(card="q1", actor="owner", rev=1)
    first = store.say(**args, choice="yes", request_id=request_id())["event"]
    store.say(**args, text="Hold on", request_id=request_id())
    with pytest.raises(Refused, match="comment"):
        store.follow_up("q1", kind, "Checked", "spruce", first["id"])
    new = store.say(**args, choice="yes", seen=first["id"], request_id=request_id())["event"]
    assert store.follow_up("q1", kind, "Checked", "spruce", new["id"])["kind"] == kind
