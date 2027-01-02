"""`board`: how lanes add questions, read answers and say what came of them.

  board card add FILE.json [--position N]   add a question, or change one nobody answered yet
  board card close ID --why "..."           take a question back
  board card list [--all]                   the questions, with their state
  board card example                        a file to start from
  board answers [--since 2h|2026-12-24T09:00] [--json]
  board take ID --answer N --lane NAME [--read EVENT]    name the newest words on this answer
  board done ID --answer N --lane NAME [--read EVENT] "what happened"   one plain sentence, shown on the page
  board direction add FILE.json | close ID  the new directions the lead is choosing
  board note list [--all] [--json]          what the owner dropped under Notes, in work order
  board note show N [--json]                one note: its words, the thread, and the number to read by
  board note say N --read EVENT [--answer ID] --state seen|doing|asking|done|kept --lane NAME
                 ["one or two plain sentences"] [--link URL --label TEXT] [--card ID] [--title TEXT]
  board note split N FILE --read EVENT [--answer ID] --lane NAME   one note that is several: {"items": [pieces of its own words]}
  board note stale                          notes without news from us for too long; exit 1 when there are any
  board collect NAME...                     read again what the sessions are doing ("lanes")
  board backup [--also DIR] | --check FILE  copy the database and count what is in the copy
  board serve                               the web service, on this machine only
  board open                                print an address that opens the board in a browser once, within ten minutes
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
import time
from datetime import datetime

from . import backup, door, extra
from .config import Config, SettingsError, time_zone
from .language import example
from .notes import OVER, SAYS, Notes, for_lane, one_title, stale, to_read
from .notify import one_line, stamp as when
from .store import ID_RE, Refused, Store, read_json

GONE = {"withdrawn": "it was dropped", "closed": "it is over"}  # why nobody needs its question any more


def since(text: str | None) -> float:
    if not text:
        return 0.0
    m = re.fullmatch(r"(\d+)([mhd])", text)
    if m:
        return time.time() - int(m[1]) * {"m": 60, "h": 3600, "d": 86400}[m[2]]
    t = datetime.fromisoformat(text)
    return (t if t.tzinfo else t.replace(tzinfo=time_zone())).timestamp()


# ─── Directions: a small list, kept as one snapshot ──────────────────


DIRECTION_STATES = ("choosing", "started", "finished", "dropped")


def change_directions(store: Store, add: dict | None = None, close: str | None = None) -> str:
    new: dict = {}
    if add is not None:
        for name in ("id", "title", "why"):
            if not isinstance(add.get(name), str) or not add[name].strip():
                raise Refused("bad_direction", f"{name}: required")
        if not ID_RE.match(add["id"]):
            raise Refused("bad_direction", "id: small letters, digits, dot, dash or underscore")
        if add.get("state", "choosing") not in DIRECTION_STATES:
            raise Refused("bad_direction", f"state: one of {', '.join(DIRECTION_STATES)}")
        new = {"state": "choosing", **{k: add[k] for k in ("id", "title", "why", "state", "lane", "result")
                                       if k in add}, "at": time.time()}

    def change(body: dict | None) -> dict:
        items = list((body or {}).get("items", []))
        if new:
            if any(i["id"] == new["id"] for i in items):
                items = [new if i["id"] == new["id"] else i for i in items]
            else:
                items.append(new)
        if close is not None:
            if not any(i["id"] == close for i in items):
                raise Refused("no_direction", f"no direction {close}")
            items = [i for i in items if i["id"] != close]
        return {"items": items}

    return f"{len(store.change_snapshot('directions', change)['items'])} directions"


# ─── Notes: what he drops there ─────────────────────────────────


def numbers(i: dict) -> str:
    return to_read(i).replace("--", "")


def note_head(i: dict) -> str:
    return " ".join([f"{i['state']} #{i['id']} {numbers(i)}", *([f"place {i['place']}"] if i["place"] else []),
                     when(i["since"]), *(["unread"] if i["unread"] else []), *([one_line(i["lane"])] if i["lane"] else [])])


def note_text(i: dict) -> str:
    """One note in full. A second line of a text is indented, so that it can not pass for an event."""
    out = [note_head(i), *([f"split off from #{i['from']}"] if i["from"] else []), "", i["text"], ""]
    for e in sorted([*i["thread"], *i["picks"]], key=lambda e: e["at"]):
        if "title" in e:
            out.append(f"answer {e['id']} {when(e['at'])} chosen on card {e['card']}: {one_line(e['label'])}")
            continue
        said = " ".join([str(e["id"]), when(e["at"]), one_line(e["actor"]), e["kind"],
                         *([e["text"].replace("\n", "\n    ")] if e["text"] else [])])
        out += [said, *([f"    {e['link']['label']}: {e['link']['url']}"] if e["link"] else []),
                *([f"    card {e['card']}"] if e["card"] else [])]
    return "\n".join([*out, numbers(i)])


def run_note(args: argparse.Namespace, store: Store, cfg: Config) -> int:
    notes = Notes(store)
    if args.sub == "list":
        items = [i for i in notes.items() if args.all or i["state"] not in OVER]
        if args.json:
            print(json.dumps([for_lane(i) for i in items], ensure_ascii=False))
        for i in [] if args.json else items:
            answered = [f"card {i['picks'][-1]['card']} answered"] if i["answer"] else []
            print(note_head(i), *answered, i.get("title") or one_title(i["text"]))
    elif args.sub == "show":
        item = notes.item(args.note)
        print(json.dumps(for_lane(item), ensure_ascii=False) if args.json else note_text(item))
    elif args.sub == "say":
        event = notes.say(args.note, read=args.read, answer=args.answer, state=args.state, lane=args.lane, owner=cfg.owner, text=args.text,
                          url=args.link, label=args.label, card=args.card, title=args.title)
        print(f"{args.state} #{args.note}, event {event}")
        if args.state == "asking":  # saved all the same: he may have raised it himself
            for line in extra.load().after_question(store, args.text):
                print(line, file=sys.stderr)
    elif args.sub == "split":
        new, left = notes.split(args.note, read=args.read, answer=args.answer, lane=args.lane, owner=cfg.owner,
                                pieces=read_json(args.file).get("items"))
        print(f"#{args.note} -> {' '.join(f'#{n}' for n in new)}")
        for line in left:
            print(f"board: left in #{args.note}: {line}", file=sys.stderr)
    else:
        items = notes.items()
        late = stale(items, time.time())
        for why, minutes, i in late:
            print(f"{why} {minutes} min #{i['id']} {one_title(i['text'])}"
                  + (f" ({GONE.get(i['state'], 'it was answered in words')}; {'; '.join(f'board card close {c} --why WHY' for c in i['open_cards'])})" if why == "card" else ""))
        cards = sum(why == "card" for why, _, _ in late)
        print(f"{len(late) - cards} of {sum(i['state'] not in OVER for i in items)} open notes wait for news from us"
              + (f"; {cards} with a question left open" if cards else ""))
        return 1 if late else 0
    return 0


# ─── The command ─────────────────────────────────────────────────────


def parser() -> argparse.ArgumentParser:
    more = extra.load()
    p = argparse.ArgumentParser(prog="board", description=__doc__ + more.HELP,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    card = sub.add_parser("card").add_subparsers(dest="sub", required=True)
    a = card.add_parser("add")
    a.add_argument("file")
    a.add_argument("--position", type=int)
    c = card.add_parser("close")
    c.add_argument("id")
    c.add_argument("--why", required=True)
    card.add_parser("list").add_argument("--all", action="store_true")
    card.add_parser("example")
    an = sub.add_parser("answers")
    an.add_argument("--since")
    an.add_argument("--json", action="store_true")
    t = sub.add_parser("take")
    t.add_argument("id")
    t.add_argument("--answer", type=int, required=True, help="the number `board answers` shows")
    t.add_argument("--lane", required=True)
    t.add_argument("text", nargs="?")
    d = sub.add_parser("done")
    d.add_argument("id")
    d.add_argument("--answer", type=int, required=True)
    d.add_argument("--lane", required=True)
    d.add_argument("text")
    for command in (t, d):
        command.add_argument("--read", type=int, help="the newest event with words on this answer")
    di = sub.add_parser("direction").add_subparsers(dest="sub", required=True)
    di.add_parser("add").add_argument("file")
    di.add_parser("close").add_argument("id")
    no = sub.add_parser("note").add_subparsers(dest="sub", required=True)
    n = no.add_parser("list")
    n.add_argument("--all", action="store_true", help="those that are over too")
    n.add_argument("--json", action="store_true")
    n = no.add_parser("show")
    n.add_argument("note", type=int)
    n.add_argument("--json", action="store_true")
    n = no.add_parser("say")
    n.add_argument("note", type=int)
    n.add_argument("--read", type=int, required=True, help="the newest event you have read, `board note show` names it")
    n.add_argument("--answer", type=int, default=0, help="the newest answer on a card of this note, when `show` names one")
    n.add_argument("--state", choices=SAYS, required=True)
    n.add_argument("--lane", required=True)
    n.add_argument("text", nargs="?", help="what the owner reads; only seen can do without")
    n.add_argument("--link")
    n.add_argument("--label", help="the words of the link")
    n.add_argument("--title", help="short subject for this note, aim for 12 to 18 characters")
    n.add_argument("--card", help="with asking: the open card to choose on")
    n = no.add_parser("split")
    n.add_argument("note", type=int)
    n.add_argument("file")
    n.add_argument("--read", type=int, required=True)
    n.add_argument("--answer", type=int, default=0)
    n.add_argument("--lane", required=True)
    no.add_parser("stale")
    co = sub.add_parser("collect")
    co.add_argument("names", nargs="+", choices=more.READERS)
    b = sub.add_parser("backup")
    backup.options(b)
    b.set_defaults(run=backup.run)
    sub.add_parser("serve")
    sub.add_parser("open")
    more.add_commands(sub)
    return p


def parse(argv: list[str] | None) -> argparse.Namespace:
    """A sentence that may be left out can stand behind the options too; argparse in Python 3.12.3 does not take it there."""
    p = parser()
    args, rest = p.parse_known_args(argv)
    if args.cmd == "take" and args.text is None and len(rest) == 2 and rest[0] == "--":
        # With options after the card id, argparse leaves both the separator and the sentence.
        args.text = rest[1]
        rest.clear()
    if len(rest) == 1 and not rest[0].startswith("-") and getattr(args, "text", "") is None:
        args.text = rest.pop()
    if rest:
        p.error(f"unrecognized arguments: {' '.join(rest)}")
    return args


def run(argv: list[str] | None = None) -> int:
    args = parse(argv)
    cfg = Config()
    if hasattr(args, "run"):  # a command of the package beside this one, or the copy
        return args.run(args, cfg)
    if args.cmd == "serve":
        import uvicorn

        from .app import create_app
        # One process: SQLite serializes the writes. No proxy headers: identity is
        # read as door.py and app.py say, never from X-Forwarded-*.
        uvicorn.run(create_app(cfg), host="127.0.0.1", port=cfg.port, proxy_headers=False,
                    server_header=False, access_log=False)
        return 0
    if args.cmd == "open":
        if cfg.proof_file:
            raise SettingsError(f"this board stands behind a proxy: {cfg.origin}")
        ours = door.is_ours(cfg)  # a folder or a key that can not be used is told here, not in the browser
        if ours is None:
            raise SettingsError(f"no board is running on port {cfg.port}; start it with `board serve`, then ask again")
        if not ours:
            raise SettingsError(f"what answers on port {cfg.port} is not this board, so no address is printed. It can be a program of somebody "
                                "else, or this board from before an update or with an older key. Stop it and start `board serve`; when it is not "
                                "yours, set another BOARD_PORT")
        print(f"{cfg.origin}/#code={door.new_code(cfg)}")
        return 0
    if args.cmd == "card" and args.sub == "example":
        print(json.dumps(example(), ensure_ascii=False, indent=2))
        return 0
    store = Store(cfg.db_path)
    if args.cmd == "note":
        return run_note(args, store, cfg)
    if args.cmd == "collect":
        from .readers import collect
        return collect(store, cfg, args.names)
    if args.cmd == "card" and args.sub == "add":
        card = read_json(args.file)
        print(store.put_card(card, position=args.position), card["id"])
    elif args.cmd == "card" and args.sub == "close":
        store.close_card(args.id, args.why)
        print("closed", args.id)
    elif args.cmd == "card":
        for c in store.cards():
            if args.all or c["state"] == "open":
                print(f"{c['state']:<9} {c['id']:<24} {c['title']}")
    elif args.cmd == "answers":
        rows = store.answers_since(since(args.since))
        if args.json:
            print(json.dumps(rows, ensure_ascii=False))
        for r in [] if args.json else rows:
            what = f"answer {r['id']}: {r['label']}" if r["kind"] == "answer" else "did a part" if r["choice"] else f"comment {r['id']}"
            print(f"{when(r['at'])} {r['card']} | {what} | {one_line(r['text'])}".rstrip(" |"))
    elif args.cmd in ("take", "done"):
        store.follow_up(args.id, "taken" if args.cmd == "take" else "done", args.text, args.lane, args.answer, read=args.read)
        print(args.cmd, args.id)
        if note := extra.load().after_answer(store, args.id, args.answer):
            print(note, file=sys.stderr)
    elif args.cmd == "direction":
        print(change_directions(store, read_json(args.file) if args.sub == "add" else None,
                                args.id if args.sub == "close" else None))
    return 0


def main() -> int:
    try:
        return run()
    except Refused as e:
        print(f"board: {e.detail}", file=sys.stderr)
        return 1
    except (OSError, ValueError, sqlite3.Error) as e:
        print(f"board: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
