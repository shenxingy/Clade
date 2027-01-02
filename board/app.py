"""The board's web service: on 127.0.0.1 only, no login page of its own.

Without a proxy it is for one person on this machine, and a key lets them in, see
door.py. No header can name another person then.

Behind a proxy who is asking comes from the proxy alone. It overwrites the login
header on each request with the person it knows, and adds a proof that only it can
read. A request without the proof is refused, whatever it claims.
"""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import html
import json
import logging
import re
import sqlite3
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response

from . import door, extra
from .config import Config, setting, time_zone
from .language import say, table
from .notes import PRESS, Notes, by_card, event_for_page, for_page, results_to_read
from .notify import deliver, words
from .readers import collect
from .store import MAIL_RE, Refused, Store, owner_only
from .work import work

log = logging.getLogger("board")
STATIC = Path(__file__).parent / "static"
MAX_BODY = 64 * 1024
READ_EVERY = 120  # seconds between two looks at the sessions
STATUS = {"no_card": 404, "bad_choice": 422, "bad_request": 400, "too_long": 413, "empty": 422,
          "no_note": 404, "too_many": 413, "taken": 409, "changed": 409, "closed": 409, "reworded": 409}
HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex, nofollow",
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
                               "font-src 'self'; connect-src 'self'; manifest-src 'self'; base-uri 'none'; "
                               "form-action 'none'; frame-ancestors 'none'",
}
REFUSED_PAGE = """<!doctype html><html lang="{{language}}"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{{refused_title}}</title>
<body><h1>{{refused_heading}}</h1><p>{{why}}</p></body></html>"""


def filled(page: str, **more: str) -> str:
    """The page with each {{key}} replaced by that text of the language, or of `more`."""
    return re.sub(r"\{\{(\w+)\}\}", lambda m: html.escape(more.get(m[1]) or say(m[1])), page)


def mask(value: Any) -> Any:
    """No mail address leaves the service, wherever it came from."""
    if isinstance(value, str):
        return MAIL_RE.sub(say("mail_mask"), value)
    if isinstance(value, list):
        return [mask(v) for v in value]
    if isinstance(value, dict):
        return {mask(k): mask(v) for k, v in value.items()}
    return value


# ─── Who is asking ───────────────────────────────────────────────────


def right_name(request: Request, cfg: Config) -> bool:
    """The request is for the address that `board open` prints. A page of another site can lead a name of its own to this
    machine, and would then count as the same place as the board."""
    return request.headers.getlist("host") == [cfg.origin.removeprefix("http://")]


def who(request: Request, cfg: Config, secret: str) -> tuple[str | None, str]:
    """(login, '') for a person who may read, else (None, why). `secret` is the proof of the proxy, or the key."""
    if cfg.proof_file is None:
        if not right_name(request, cfg):
            return None, say("refused_host", address=cfg.origin)
        return (cfg.owner, "") if secret and door.has_key(request.headers.getlist("x-board-key"), secret) else (None, say("refused_key"))
    given = request.headers.getlist("x-board-proxy-proof")
    if not secret or len(given) != 1 or not hmac.compare_digest(given[0].encode(), secret.encode()):
        return None, say("refused_address")
    logins = request.headers.getlist(cfg.login_header)
    if len(logins) != 1 or logins[0] not in cfg.people:
        return None, say("refused_person")
    return logins[0], ""


def may_write(request: Request, cfg: Config, login: str) -> str | None:
    """Why this write is refused, or None. The page's own script passes all of it."""
    if login != cfg.owner:
        return "only_owner"
    if request.headers.getlist("origin") != [cfg.origin]:
        return "foreign_origin"
    if request.headers.get("sec-fetch-site", "same-origin") != "same-origin":
        return "foreign_origin"
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        return "not_json"
    return None


# ─── The page's data ─────────────────────────────────────────────────


def public_event(e: dict | None) -> dict | None:
    if e is None:
        return None
    out = {k: e[k] for k in ("id", "kind", "choice", "label", "text", "actor", "at", "source", "request_id")}
    # Typed by an assistant in his browser: what was done, not what he decided.
    out["by_assistant"] = bool(re.search(say("typed_for_him"), e["text"] or ""))
    return out


def public_card(c: dict) -> dict:
    out = dict(c)
    for k in ("answer", "taken", "done"):
        out[k] = public_event(c[k])
    for k in ("changed_from", "comments"):
        out[k] = [public_event(e) for e in c[k]]
    out["can_change"] = c["state"] in ("open", "answered") and c["source"] == "board"
    return out


def by_urgency(cards: list[dict]) -> list[dict]:
    """The questions with each group in one piece; inside a group the one due first, then as the lanes put them."""
    names = list(dict.fromkeys(c.get("group") or "" for c in cards))
    urgency = say("urgency").split("|")  # how the names of the groups begin, most urgent first

    def rank(name: str) -> tuple[int, int]:
        known = next((i for i, u in enumerate(urgency) if name.startswith(u)), len(urgency))
        return known, names.index(name)

    return sorted(cards, key=lambda c: (rank(c.get("group") or ""), c.get("due") or "9999"))


def page_version(static: Path, more: list[Path], texts: str) -> str:
    """Changes when a file of the page does, so that a page left open knows it is an old one."""
    files = [*sorted(p for p in static.rglob("*") if p.is_file()), *more]
    return hashlib.sha256(b"".join(hashlib.sha256(p.read_bytes()).digest() for p in files) + texts.encode()).hexdigest()[:16]


BEFORE = '<script src="/app.js" defer></script>\n'


def index(page: str, names: tuple[str, ...]) -> str:
    """The page with the files of the package beside the board, which have to be loaded before app.js."""
    if page.count(BEFORE) != 1 or not all(re.fullmatch(r"[a-z]+\.(css|js)", n) for n in names):
        raise SystemExit(f"board: {', '.join(names)} can not be put into the page")
    tags = "".join(f'<link rel="stylesheet" href="/{n}">\n' if n.endswith(".css") else f'<script src="/{n}" data-part defer></script>\n' for n in names)
    return page.replace(BEFORE, tags + BEFORE)


def state(store: Store, cfg: Config, login: str) -> dict:
    # Keep message approvals and their answers out of all other readers' views,
    # including any answers attached to the issue list below.
    cards = [public_card(c) for c in store.cards()
             if login == cfg.owner or not owner_only(c["id"])]
    snaps = store.snapshots()
    # A question that was taken back stays in sight when he had written something under it.
    decided = [c for c in cards if c["state"] in ("answered", "taken", "done")
               or (c["state"] == "closed" and c["source"] == "board" and any(e["actor"] == cfg.owner for e in c["comments"]))]
    decided.sort(key=lambda c: (c["answer"] or c["comments"][-1])["at"], reverse=True)
    try:
        extra.load().before_page(snaps, cards)
    except (KeyError, TypeError, AttributeError):  # an odd reading must never hide the questions
        log.exception("the readings are shown as they were filed")
    for_him, notes = {}, []
    if login == cfg.owner:  # nobody else learns that there are notes, not by a key, a count or a changed tag
        notes = Notes(store).items()
        for_him["notes"] = {"count": results_to_read(notes), "items": [for_page(i) for i in notes]}
        for_him["work"] = work(notes, cards, (snaps.get("lanes") or {}).get("body"))
        asked = by_card(notes)
        for c in cards:
            c["from_notes"] = asked.get(c["id"], [])
    if lanes := (snaps.get("lanes") or {}).get("body"):
        try:
            snaps["lanes"]["body"] = with_his(lanes, cards, notes, login == cfg.owner)
        except (KeyError, TypeError, AttributeError):
            log.exception("the lanes are shown as the reader filed them, and to the owner alone")
            snaps["lanes"] = snaps["lanes"] if login == cfg.owner else None
    return mask({
        **{name: snaps.get(name) for name in ("lanes", "directions", *extra.load().SNAPSHOTS)},  # first: no reading takes the place of what follows
        "now": time.time(),
        "me": {"login": login, "can_answer": login == cfg.owner},
        "cards": by_urgency([c for c in cards if c["state"] == "open"]),
        "decided": decided,
        **for_him,
    })


def with_his(lanes: dict, cards: list[dict], notes: list[dict], owner: bool) -> dict:
    """The lanes, each with the question of its own that waits for him: the card, or the note, it asks him with.

    Nothing else on the page says that a lane waits for him. The text of a screen is for him alone: a key in it
    should have been looked for before, but no list of keys is complete.
    """
    card = {c["lane"]: {"card": c["id"], "title": c["title"]} for c in reversed(cards)
            if c["state"] == "open" and c.get("lane") and not owner_only(c["id"])}
    note = {n["lane"]: {"note": n["id"], "title": None} for n in notes if n["state"] == "asking" and n["lane"]}
    return {**lanes, "lanes": [{**x, "his": card.get(x["name"]) or note.get(x["name"]),
                                "asks_source": x.get("asks_source") if owner else None} for x in lanes["lanes"]]}


def note_args(body: Any) -> dict:
    """What `Notes.press` takes, from the JSON of one press. ValueError or KeyError for a wrong shape."""
    do = body["do"]
    args = {"do": do, "request_id": body["request_id"]}
    texts = [args["request_id"]]
    if do in ("add", "reply"):
        args["after"] = body.get("after", [])
        texts += args["after"] if isinstance(args["after"], list) else [None]
    if do == "add":
        args["items"] = body["items"]
        texts += args["items"] if isinstance(args["items"], list) else [None]
    else:
        args["note"] = body["note"]
        if do == "reply":
            args["text"] = body["text"]
            texts.append(args["text"])
        elif do in PRESS:
            args["seen"] = body["seen"]
        else:
            raise ValueError("unknown do")
    if not all(isinstance(t, str) for t in texts) or not all(type(args.get(k, 0)) is int for k in ("note", "seen")):
        raise ValueError("wrong type")
    return args


# ─── The service ─────────────────────────────────────────────────────


def create_app(cfg: Config | None = None) -> FastAPI:
    cfg = cfg or Config()
    store = Store(cfg.db_path)
    alone = cfg.proof_file is None
    if alone:
        if cfg.proxy_origin or cfg.readers:
            raise SystemExit("board: BOARD_ORIGIN and BOARD_READERS are for a board behind a proxy; name its BOARD_PROXY_PROOF_FILE too; not starting")
        secret = door.key(cfg)
    else:
        secret = cfg.proof()
        if len(secret) < 32:
            raise SystemExit(f"board: no proxy proof of at least 32 characters in {cfg.proof_file}; not starting")
        if not cfg.proxy_origin:
            raise SystemExit("board: BOARD_ORIGIN has to name the address that people use behind the proxy; not starting")

    async def tell() -> None:
        """Never raises: a click is answered by its save alone, and the loop must live."""
        try:
            await asyncio.to_thread(deliver, store, cfg)
        except Exception:
            log.exception("the lead was not told yet, trying again")

    async def tell_forever() -> None:
        while True:
            await tell()
            await asyncio.sleep(15)

    async def read_forever() -> None:
        while True:
            try:
                await asyncio.to_thread(collect, store, cfg, list(extra.READERS), quiet=True)
            except Exception:
                log.exception("the sessions were not read, trying again")
            await asyncio.sleep(READ_EVERY)

    @contextlib.asynccontextmanager
    async def life(_: FastAPI):
        # A package beside the board reads by its own timers. Without Clade's list there is nothing to read.
        loops = [tell_forever(), *([read_forever()] if not extra.load().__name__ and cfg.patrol.exists() else [])]
        tasks = [asyncio.create_task(x) for x in loops]
        yield
        for task in tasks:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    words()  # a package beside this one that does not fit stops the program here, not at the first click
    beside = extra.load()
    added = {f"/{name}": Path(beside.__file__).parent / "static" / name for name in beside.PAGE}
    start = filled(index((STATIC / "index.html").read_text(encoding="utf-8"), beside.PAGE))
    manifest = {**json.loads((STATIC / "manifest.webmanifest").read_text(encoding="utf-8")),
                "name": say("view_need"), "short_name": say("view_need"), "lang": say("language")}
    zone = setting("BOARD_TIME_ZONE")
    time_zone()  # a name that is no zone stops the program here
    texts = f"window.boardText = {json.dumps(table(), ensure_ascii=False)};\nwindow.boardZone = {json.dumps(zone)};\n"
    page = page_version(STATIC, list(added.values()), texts)
    app = FastAPI(lifespan=life, docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)
    app.state.store, app.state.cfg = store, cfg

    @app.middleware("http")
    async def gate(request: Request, call_next):
        path = request.scope["path"]  # not request.url: a caller's Host header is a part of that
        if path == "/healthz":  # says only that the process answers
            return JSONResponse({"ok": True}, headers=HEADERS)
        login, why = who(request, cfg, secret)
        note_shell = request.method == "GET" and re.fullmatch(r"/notes(?:/(?:new|[0-9]+))?", path)
        if alone and login is None and right_name(request, cfg) and ((request.method, path) in opened or note_shell):
            login = cfg.owner  # nothing that anybody has filed: the files of the page, and the way to hand in a code
        if login is None:
            if path.startswith("/api/"):
                return JSONResponse({"error": "refused", "detail": why}, 403, HEADERS)
            return HTMLResponse(filled(REFUSED_PAGE, why=why), 403, HEADERS)
        request.state.login = login
        try:
            response = await call_next(request)
        except Exception:
            log.exception("%s failed", path)
            response = JSONResponse({"error": "failed"}, 500)
        for k, v in HEADERS.items():
            response.headers[k] = v
        return response

    @app.get("/api/state")
    def get_state(request: Request) -> Response:
        body = {**state(store, cfg, request.state.login), "page": page}  # last: no reading of a package takes its place
        tag_body = {k: v for k, v in body.items() if k != "now"}
        tag = '"' + hashlib.sha256(json.dumps(tag_body, sort_keys=True).encode()).hexdigest()[:32] + '"'
        # a proxy marks the tag weak when it compresses the answer
        if request.headers.get("if-none-match", "").removeprefix("W/") == tag:
            return Response(status_code=304, headers={"ETag": tag})
        return JSONResponse(body, headers={"ETag": tag})

    async def at_the_door(request: Request) -> bytes | Response:
        """The body of a write, or the refusal: the same for every way to write."""
        refused = may_write(request, cfg, request.state.login)
        if refused:
            return JSONResponse({"error": refused}, 403)
        raw = b""
        async for chunk in request.stream():
            raw += chunk
            if len(raw) > MAX_BODY:
                return JSONResponse({"error": "too_long"}, 413)
        return raw

    if alone:
        @app.get("/api/whose")
        def get_whose(question: str = "") -> Response:
            """The sign by which `board open` knows its own board. Anybody may ask; only this key gives the answer."""
            if not door.CODE.fullmatch(question):
                return JSONResponse({"error": "bad_request"}, 400)
            return JSONResponse({"sign": door.sign(secret, cfg.origin, question)})

        @app.post("/api/open")
        async def post_open(request: Request) -> Response:
            """The key, for a code that `board open` has just printed."""
            raw = await at_the_door(request)
            if isinstance(raw, Response):
                return raw
            try:
                code = json.loads(raw)["code"]
            except (ValueError, KeyError, TypeError, RecursionError):
                return JSONResponse({"error": "bad_request"}, 400)
            if not await asyncio.to_thread(door.use_code, cfg, code):
                return JSONResponse({"error": "refused", "detail": say("refused_code")}, 403)
            return JSONResponse({"key": secret})

    async def tell_soon() -> None:
        with contextlib.suppress(TimeoutError):  # it goes on by itself; the save does not depend on it
            await asyncio.wait_for(asyncio.shield(tell()), 2)

    @app.post("/api/say")
    async def post_say(request: Request) -> Response:
        """One click, one comment, or both. 200 only when it is on the disk."""
        raw = await at_the_door(request)
        if isinstance(raw, Response):
            return raw
        try:
            body = json.loads(raw)
            args = {"card": body["card"], "request_id": body["request_id"], "choice": body.get("choice"),
                    "text": body.get("text"), "seen": body.get("seen", 0), "rev": body.get("rev", 0),
                    "after": body.get("after", [])}
            if not all(isinstance(args[k], str) for k in ("card", "request_id")) or not all(
                    args[k] is None or isinstance(args[k], str) for k in ("choice", "text")) or not (
                    isinstance(args["after"], list) and all(isinstance(n, str) for n in args["after"])) or not all(
                    type(args[k]) is int for k in ("seen", "rev")):
                raise ValueError("wrong type")
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            return JSONResponse({"error": "bad_request"}, 400)
        try:
            said = await asyncio.to_thread(lambda: store.say(actor=request.state.login, **args))
        except Refused as e:
            more = {k: public_event(v) if k == "answer" else v for k, v in e.extra.items()}
            return JSONResponse(mask({"error": e.code, "detail": e.detail, **more}), STATUS.get(e.code, 400))
        await tell_soon()
        receipt = None
        with contextlib.suppress(sqlite3.Error, OSError):  # delivery must never turn a save into an error
            receipt = await asyncio.to_thread(store.current_receipt, said["event"]["id"])
        return JSONResponse(mask({"saved": public_event(said["event"]), "receipt": receipt,
                                  "standing": public_event(said["standing"]),
                                  "came": [public_event(e) for e in said["came"]]}))

    @app.post("/api/note")
    async def post_note(request: Request) -> Response:
        """A pile of notes, a reply, or a press on one of them. 200 only when it is on the disk."""
        raw = await at_the_door(request)
        if isinstance(raw, Response):
            return raw
        try:
            args = note_args(json.loads(raw))
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            return JSONResponse({"error": "bad_request"}, 400)
        try:
            out = await asyncio.to_thread(lambda: Notes(store).press(actor=request.state.login, **args))
        except Refused as e:
            now = {"item": for_page(e.extra["item"])} if "item" in e.extra else {}
            return JSONResponse(mask({"error": e.code, "detail": e.detail, **now}), STATUS.get(e.code, 400))
        await tell_soon()
        if args["do"] == "add":
            return JSONResponse(mask({"items": [for_page(i) for i in out["items"]], "already": out["already"],
                                      "came": [for_page(i) for i in out["came"]]}))
        return JSONResponse(mask({"item": for_page(out["item"]), "saved": event_for_page(out["saved"]),
                                  "came": [event_for_page(e) for e in out["came"]]}))

    @app.get("/notes/{number:int}")
    @app.get("/notes/new")
    @app.get("/notes")
    @app.get("/")
    def get_page() -> HTMLResponse:
        return HTMLResponse(start)

    @app.get("/text.js")
    def get_texts() -> Response:
        return Response(texts, media_type="text/javascript")

    @app.get("/manifest.webmanifest")
    def get_manifest() -> Response:
        return JSONResponse(manifest, media_type="application/manifest+json")

    files = {"/app.js": "app.js", "/notes.js": "notes.js", "/app.css": "app.css",
             "/icon.svg": "icon.svg",
             "/fonts/GeistPixel-Square.woff2": "fonts/GeistPixel-Square.woff2",
             "/fonts/InstrumentSans-Regular.ttf": "fonts/InstrumentSans-Regular.ttf",
             "/fonts/InstrumentSans-SemiBold.ttf": "fonts/InstrumentSans-SemiBold.ttf"}

    def serve(path: Path):
        def one_file() -> FileResponse:  # no parameter: nothing in a request can choose the path
            return FileResponse(path)
        return one_file

    if twice := set(files) & set(added):
        raise SystemExit(f"board: {', '.join(sorted(twice))} is a file of the board's own page")
    # What opens without the key, on a board without a proxy.
    opened = {("POST", "/api/open"), *(("GET", url) for url in ("/", "/api/whose", "/text.js", "/manifest.webmanifest", *files, *added))}
    for url, path in {**{url: STATIC / name for url, name in files.items()}, **added}.items():
        app.add_api_route(url, serve(path), methods=["GET"])
    beside.add_routes(app, store, cfg)  # last: the first address that fits answers, so none of the above can be taken over
    return app
