"""One task per note, even on a retry, handoff or change of window."""
from board.app import state
from board.notes import Notes

from .conftest import click, headers, make_card, request_id
from .test_notes import add, press, reply, us


def test_work_is_private_and_survives_retries_handoff_and_reopening(app, cfg, client, anybody):
    store = app.state.store
    store.put_snapshot("lanes", {"lanes": [{"name": name, "state": "working"} for name in ("fern", "pine", "ash")]})
    reader = headers("lee")
    before = anybody.get("/api/state", headers=reader)
    sent = dict(do="add", request_id=request_id(), items=["First", "Second"])
    for _ in range(2):
        assert client.post("/api/note", json=sent).status_code == 200
    def work():
        return client.get("/api/state").json()["work"]
    assert [(t["note"], t["stage"]) for t in work()] == [(1, "new"), (2, "new")]
    us(app, "doing", lane="pine", title="Export")
    us(app, "asking", number=2, lane="pine", text="Which month?")
    assert [(t["note"], t["who"]) for t in work()] == [(2, "pine"), (1, "pine")]
    us(app, "doing", lane="fern")
    assert work()[1]["title"] == "Export" and work()[1]["who"] == "fern"
    us(app, "done", lane="fern")
    assert work()[1]["stage"] == "done"
    assert press(client, "ok").status_code == 200
    assert [t["note"] for t in work()] == [2]
    assert reply(client).status_code == 200
    assert work()[1]["stage"] == "seen"
    assert press(client, "drop").status_code == 200
    assert [t["note"] for t in state(store, cfg, cfg.owner)["work"]] == [2]
    after = anybody.get("/api/state", headers=reader)
    assert "work" not in after.json() and after.headers["etag"] == before.headers["etag"]


def test_work_follows_only_the_linked_choice_and_its_take_and_result(app, client):
    store = app.state.store
    for name in ("bill", "other"):
        store.put_card(make_card(name, lane="pine"))
    add(client, "Export")
    us(app, "asking", lane="private-name", card="bill", text="Which format?")
    def row():
        r = client.get("/api/state")
        assert "private-name" not in r.text
        return r.json()["work"][0]
    click(client, "other")
    assert row()["stage"] == "asking" and row()["detail"] == "title of bill"
    answer = click(client, "bill").json()["standing"]["id"]
    assert row()["stage"] == "answered"
    store.follow_up("bill", "taken", None, "reed", answer)
    assert row()["stage"] == "doing" and row()["who"] == "reed"
    store.follow_up("bill", "done", "Ready for download", "reed", answer)
    assert row()["stage"] == "reported" and row()["detail"] == "Ready for download"
    reply(client, "Also include March")
    assert row()["stage"] == "seen"
    assert Notes(store).item(1)["state"] == "seen"


def test_bad_or_missing_session_reading_preserves_the_tasks(app, client):
    add(client, "The parcel")
    us(app, "doing", lane="not-public")
    expected = client.get("/api/state").json()["work"]
    assert len(expected) == 1 and expected[0]["who"] is None
    for body in ([1], {"lanes": None}, {"lanes": [None]}, {"lanes": 42}):
        app.state.store.put_snapshot("lanes", body)
        assert client.get("/api/state").json()["work"] == expected


def test_first_stays_first_while_an_answer_waits_for_pickup(app, client):
    app.state.store.put_card(make_card("size", lane="pine"))
    add(client, "Check sizes", "Send receipt")
    us(app, "asking", card="size", text="Which size?")
    assert click(client, "size").status_code == 200
    assert press(client, "first", number=2).status_code == 200
    rows = client.get("/api/state").json()["work"]
    assert [(t["note"], t["stage"]) for t in rows] == [(2, "new"), (1, "answered")]
    assert [t["group"] for t in rows] == ["idle", "idle"]
