"""One task per note, even on a retry, handoff or change of window."""
from datetime import datetime, timezone
import json
from pathlib import Path

from board.app import state
from board.notes import Notes

from .conftest import click, headers, make_card, request_id
from .test_notes import add, clock, press, reply, us  # noqa: F401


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
    assert row()["card"] == "bill"
    answer = click(client, "bill").json()["standing"]["id"]
    assert row()["stage"] == "answered"
    store.follow_up("bill", "taken", "Checking: sizes", "reed", answer)
    assert row()["step"] is None and row()["detail"] == "Checking: sizes"
    message(**{"from": "reed", "step": "checking"})
    assert row()["step"] == "checking"
    assert row()["stage"] == "doing" and row()["who"] == "reed"
    store.follow_up("bill", "done", "Ready for download", "reed", answer)
    assert row()["stage"] == "reported" and row()["detail"] == "Ready for download" and row()["step"] is None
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


def message(**fields):
    file = Path.home() / ".local/state/clade/orchestration/messages.jsonl"
    file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    row = {"type": "agent_message", "from": "pine", "to": "lead", "project": "board", "task": "note-1",
           "message_id": request_id(), "kind": "result", "kind_source": "declared", "private": False,
           "text": "inbox only", "timestamp": datetime.now(timezone.utc).isoformat(), **fields}
    with file.open("a") as out:
        file.chmod(0o600)
        print(json.dumps(row), file=out)
    return file


def test_step_only_from_the_current_report_on_that_task(app, client, anybody):
    store = app.state.store
    store.put_snapshot("lanes", {"lanes": [{"name": "pine", "state": "working", "doing": "已上线：another task"}]})
    add(client, "已上线：a question", "Another item")
    def row():
        response = client.get("/api/state")
        assert "inbox only" not in response.text
        return next(t for t in response.json()["work"] if t["note"] == 1)
    message(step="live")
    us(app, "doing", lane="pine", text="在检查：订单列表")
    us(app, "doing", number=2, lane="pine", text="已上线：another task")
    reader = headers("lee")
    before = anybody.get("/api/state", headers=reader)
    message(task="note-2", step="editing")
    message(project="other", step="live")
    message(step="live", **{"from": "other"})
    message(step="checking", kind_source="inferred")
    assert row()["step"] is None and row()["detail"] == "在检查：订单列表"
    for step in ("editing", "checking", "on_dev", "live"):
        message(step=step)
        assert row()["step"] == step
    after = anybody.get("/api/state", headers=reader)
    assert "work" not in after.json() and after.headers["etag"] == before.headers["etag"]
    for missing in ({}, {"step": "staging"}, {"step": "live", "private": True}):
        message(step="checking")
        message(**missing)
        assert row()["step"] is None
    message(step="editing")
    us(app, "doing", lane="ash")
    assert row()["step"] is None
    us(app, "done", lane="pine", text="Ready")
    assert row()["stage"] == "done" and row()["step"] is None
    message(step="live")
    assert row()["step"] == "live"
    assert reply(client, "Live: an owner's reply").status_code == 200
    assert row()["step"] is None


def test_damaged_or_unsafe_inbox_keeps_work_without_steps(app, client):
    add(client, "Export")
    us(app, "doing", lane="pine")
    def step():
        return client.get("/api/state").json()["work"][0]["step"]
    file = message(step="checking")
    assert step() == "checking"
    file.parent.chmod(0o755)
    assert step() is None
    file.parent.chmod(0o700)
    file.chmod(0o644)
    assert step() is None
    file.chmod(0o600)
    saved = file.rename(file.with_suffix(".saved"))
    file.symlink_to(saved)
    assert step() is None
    saved.replace(file)
    assert step() == "checking"
    with file.open("a") as out:
        out.write('{"step":')
    assert step() is None


def test_receipt_first_reply_and_current_assignment(app, client, clock):
    app.state.store.put_snapshot("lanes", {"lanes": [{"name": "pine"}, {"name": "ash"}]})
    start = clock.now
    add(client, "核对账单。还有一句。", "Check example.org for v1.2. More here.")
    def rows():
        return {t["note"]: t for t in client.get("/api/state").json()["work"]}
    assert [r["title"] for r in rows().values()] == ["核对账单。", "Check example.org for v1.2."]
    clock.go(29)
    reply(client)
    us(app, "seen", number=2, text=None)
    assert rows()[1]["reply_due"] == start + 1800
    clock.go(1)
    assert rows()[1]["reply_due"] == clock.now and rows()[1]["since"] == start and rows()[2]["reply_due"] is None
    us(app, "doing", lane="pine")
    assert rows()[1]["reply_due"] is None
    began = clock.go(5)
    us(app, "doing", lane="ash")
    clock.go(1)
    us(app, "doing", lane="ash", text="Progress")
    assert (rows()[1]["who"], rows()[1]["since"]) == ("ash", began)


def test_only_the_work_list_forgets_results_after_a_day(app, client, clock):
    add(client, "One", "Two")
    us(app, "done")
    us(app, "kept", number=2)
    clock.go(1439)
    before = client.get("/api/state")
    assert [t["group"] for t in before.json()["work"]] == ["finished", "finished"]
    clock.go(1)
    after = client.get("/api/state", headers={"If-None-Match": before.headers["etag"]})
    assert after.status_code == 304
    after = client.get("/api/state")
    assert all(t["until"] == clock.now for t in after.json()["work"])
    assert {n["text"] for n in after.json()["notes"]["items"]} == {"One", "Two"}
