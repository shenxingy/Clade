"""Tests for configs/scripts/render-matrix.py — the render matrix the
frontend-design and verify skills run before a UI may be called verified.

Three lanes:

* Pure functions and input handling — no browser.
* A FAKE `playwright` package written into a temp dir and put first on
  PYTHONPATH. CI installs no Playwright, so without this lane nothing that
  matters (the emulation each context is created with, <details> opened before
  the shot, the latency route, exit codes for a missing engine) would run in
  CI at all. The fake reports what the page "observes" from the context
  arguments it was really given, so dropping `reduced_motion` or the scheme
  from the script turns these red.
* A REAL browser lane over a local static file and a local HTTP server. It
  skips when Playwright or its browsers are absent, and asserts on what the
  page itself reported (matchMedia, open <details>, scroll width) and on the
  PNGs written.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "configs" / "scripts" / "render-matrix.py"
_spec = importlib.util.spec_from_file_location("clade_render_matrix", _SCRIPT)
assert _spec and _spec.loader
rm = importlib.util.module_from_spec(_spec)
sys.modules["clade_render_matrix"] = rm
_spec.loader.exec_module(rm)

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

FIXTURE_HTML = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>fixture</title>
<style>body{margin:0;background:#fff;color:#111}
@media (prefers-color-scheme: dark){body{background:#111;color:#eee}}
.wide{width:600px;height:40px;background:#c33}</style></head>
<body><h1>Fixture</h1>
<details><summary>More</summary><p>Hidden one</p></details>
<details><summary>Again</summary><p>Hidden two</p></details>
<div class="wide">600px</div></body></html>
"""


# ─── Pure functions ─────────────────────────────────────────────────────────


def test_full_matrix_is_every_width_scheme_engine_combination():
    cells = rm.build_matrix(quick=False)
    assert len(cells) == 16
    assert {(c.engine, c.width, c.scheme) for c in cells} == {
        (e, w, s)
        for e in ("chromium", "webkit")
        for w in (390, 768, 1280, 1440)
        for s in ("light", "dark")
    }


def test_quick_is_webkit_phone_and_chromium_desktop_light_only():
    cells = rm.build_matrix(quick=True)
    assert [(c.engine, c.width, c.scheme) for c in cells] == [
        ("webkit", 390, "light"),
        ("chromium", 1280, "light"),
    ]


def test_declared_widths_replace_the_default_set():
    cells = rm.build_matrix(quick=False, widths=(375, 1024))
    assert sorted({c.width for c in cells}) == [375, 1024]
    assert len(cells) == 8
    quick = rm.build_matrix(quick=True, widths=(1024, 375))
    assert [(c.engine, c.width) for c in quick] == [("webkit", 375), ("chromium", 1024)]


def test_percent_encoded_file_url_resolves_to_the_file(tmp_path):
    page = tmp_path / "a b" / "index.html"
    page.parent.mkdir()
    page.write_text("<p>x</p>")
    assert rm.normalize_target(page.as_uri()) == page.as_uri()  # %20 in the URI


def test_local_path_becomes_file_uri(tmp_path):
    page = tmp_path / "index.html"
    page.write_text("<p>x</p>")
    assert rm.normalize_target(str(page)) == page.resolve().as_uri()
    assert rm.normalize_target("https://example.com/a") == "https://example.com/a"


@pytest.mark.parametrize(
    "url,kind,dev",
    [
        ("http://localhost:3000/", "loopback", True),
        ("http://127.0.0.1:8123/x", "loopback", True),
        ("http://app.localhost/", "loopback", True),
        ("http://[::1]:9999/", "loopback", True),
        ("https://example.com:5173/", "remote", True),
        ("https://example.com/", "remote", False),
        ("http://10.1.2.3/", "private", False),
    ],
)
def test_url_classification_flags_dev_servers(url, kind, dev):
    cls = rm.classify_url(url)
    assert (cls["kind"], cls["looks_like_dev_server"]) == (kind, dev)
    assert bool(cls["note"]) == dev


def test_file_url_is_classified_as_a_fixture(tmp_path):
    page = tmp_path / "p.html"
    page.write_text("x")
    cls = rm.classify_url(page.as_uri())
    assert cls["kind"] == "file" and cls["looks_like_dev_server"] is False
    assert "not the deployed page" in cls["note"]


def test_contact_sheet_orders_light_before_dark_and_shows_findings():
    records = [
        {"engine": "webkit", "width": 390, "scheme": "dark", "file": "webkit-390-dark.png",
         "status": "ok", "observed": {"horizontal_overflow": True, "scroll_width": 600,
                                      "viewport_width": 390}},
        {"engine": "chromium", "width": 390, "scheme": "dark", "file": None,
         "status": "failed", "error": "TimeoutError: boom"},
        {"engine": "chromium", "width": 390, "scheme": "light", "file": "chromium-390-light.png",
         "status": "ok", "observed": {}, "console_errors": ["x"]},
    ]
    sheet = rm.contact_sheet_html(records, "https://example.com/?a=<b>")
    order = [sheet.index(label) for label in
             ("chromium · 390 · light", "chromium · 390 · dark", "webkit · 390 · dark")]
    assert order == sorted(order)
    assert "horizontal overflow: 600px &gt; 390px" in sheet
    assert "FAILED: TimeoutError: boom" in sheet
    assert "1 console error(s)" in sheet
    assert "&lt;b&gt;" in sheet  # the URL is escaped


# ─── Running the script ─────────────────────────────────────────────────────


def _run(args, *, env_extra=None, cwd=None, pythonpath=None, timeout=240):
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    if pythonpath:
        env["PYTHONPATH"] = str(pythonpath)
    env.update(env_extra or {})
    return subprocess.run(
        [sys.executable, str(_SCRIPT), *args],
        capture_output=True, text=True, env=env, cwd=cwd, timeout=timeout,
    )


@pytest.fixture
def page(tmp_path):
    p = tmp_path / "site" / "index.html"
    p.parent.mkdir()
    p.write_text(FIXTURE_HTML)
    return p


@pytest.mark.parametrize(
    "extra",
    [
        ["--widths", "abc"],
        ["--widths", "50"],
        ["--storage-state", "/nonexistent/state.json"],
        ["--no-such-flag"],
        ["--latency", "-5"],
    ],
)
def test_bad_input_exits_3_not_the_not_run_code(page, extra):
    res = _run([str(page), *extra])
    assert res.returncode == 3, res.stdout + res.stderr


def test_missing_target_file_exits_3(tmp_path):
    res = _run([str(tmp_path / "nope.html")])
    assert res.returncode == 3
    assert "no such file" in res.stderr


def test_unimportable_playwright_is_not_run_with_install_command(page, tmp_path):
    shim = tmp_path / "shim"
    (shim / "playwright").mkdir(parents=True)
    (shim / "playwright" / "__init__.py").write_text(
        "raise ImportError('No module named playwright (test shim)')\n"
    )
    out = tmp_path / "out"
    res = _run([str(page), "--out", str(out)], pythonpath=shim)
    assert res.returncode == 2, res.stdout + res.stderr
    assert "NOT RUN" in res.stdout
    assert "-m pip install playwright" in res.stdout
    assert "playwright install chromium webkit" in res.stdout
    assert not out.exists()  # nothing written, so nothing can be mistaken for a render


# ─── Fake Playwright lane (runs in CI) ──────────────────────────────────────

FAKE_ASYNC_API = r'''
"""A stand-in for playwright.async_api that logs every call it receives."""
import asyncio, base64, json, os, time

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)
LOG = os.environ["FAKE_PW_LOG"]
MISSING = set(filter(None, os.environ.get("FAKE_PW_MISSING", "").split(",")))
BADCTX = set(filter(None, os.environ.get("FAKE_PW_BADCTX", "").split(",")))
STATUS = int(os.environ.get("FAKE_PW_STATUS", "200"))
SCROLL = int(os.environ.get("FAKE_PW_SCROLL", "0"))
DETAILS = 2


def log(**event):
    with open(LOG, "a") as fh:
        fh.write(json.dumps(event) + "\n")


class TimeoutError(Exception):
    pass


class _Response:
    def __init__(self, status):
        self.status = status


class _Route:
    def __init__(self, ctx_id):
        self.ctx_id = ctx_id

    async def continue_(self):
        log(ev="route_continue", ctx=self.ctx_id)


class _Page:
    def __init__(self, ctx):
        self.ctx = ctx
        self.url = "about:blank"
        self.opened = 0

    def on(self, event, cb):
        pass

    async def goto(self, url, wait_until=None, timeout=None):
        for handler in self.ctx.routes:
            await handler(_Route(self.ctx.id))
        self.url = url
        log(ev="goto", ctx=self.ctx.id, url=url)
        return _Response(STATUS)

    async def wait_for_load_state(self, state, timeout=None):
        log(ev="wait_for_load_state", ctx=self.ctx.id, state=state, timeout=timeout)

    async def wait_for_timeout(self, ms):
        pass

    async def evaluate(self, js):
        if "d.open = true" in js:
            opened, self.opened = DETAILS - self.opened, DETAILS
            log(ev="open_details", ctx=self.ctx.id)
            return opened
        if "matchMedia" in js:
            kw = self.ctx.kwargs
            width = kw["viewport"]["width"]
            return {
                "title": "fake",
                "dark": kw.get("color_scheme") == "dark",
                "reduced_motion": kw.get("reduced_motion") == "reduce",
                "details_total": DETAILS,
                "details_closed": DETAILS - self.opened,
                "scroll_width": max(width, SCROLL),
                # Chromium's phone emulation zooms out to fit wide content,
                # so innerWidth grows with it (seen on a real render).
                "inner_width": (max(width, SCROLL) if self.ctx.engine == "chromium"
                                and kw.get("is_mobile") else width),
            }
        raise AssertionError("unexpected evaluate: " + js[:60])

    async def screenshot(self, path, full_page=False, animations=None):
        log(ev="screenshot", ctx=self.ctx.id, path=os.path.basename(path),
            full_page=full_page, animations=animations, details_open=self.opened)
        with open(path, "wb") as fh:
            fh.write(PNG)


class _Context:
    n = 0

    def __init__(self, engine, kwargs):
        _Context.n += 1
        self.id = _Context.n
        self.engine = engine
        self.kwargs = kwargs
        self.routes = []
        log(ev="context", ctx=self.id, engine=engine, kwargs=kwargs)

    async def route(self, pattern, handler):
        self.routes.append(handler)
        log(ev="route", ctx=self.id, pattern=pattern)

    async def new_page(self):
        return _Page(self)

    async def close(self):
        pass


class _Browser:
    def __init__(self, engine):
        self.engine = engine

    async def new_context(self, **kwargs):
        if self.engine in BADCTX and "reduced_motion" in kwargs:
            raise Exception("Browser.new_context: storageState: expected object")
        return _Context(self.engine, kwargs)

    async def close(self):
        pass


class _Type:
    def __init__(self, engine):
        self.engine = engine

    async def launch(self, **kw):
        if self.engine in MISSING:
            raise Exception("BrowserType.launch: Executable doesn't exist at /fake/" + self.engine)
        return _Browser(self.engine)


class _PW:
    async def __aenter__(self):
        self.chromium, self.webkit = _Type("chromium"), _Type("webkit")
        return self

    async def __aexit__(self, *a):
        return False


def async_playwright():
    return _PW()
'''


@pytest.fixture
def fake(tmp_path, page):
    """Run the script against the fake package, from inside a git repository."""
    shim = tmp_path / "fakepw"
    (shim / "playwright").mkdir(parents=True)
    (shim / "playwright" / "__init__.py").write_text("")
    (shim / "playwright" / "async_api.py").write_text(FAKE_ASYNC_API)
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.email=t@example.invalid", "-c", "user.name=t",
                    "commit", "-q", "--allow-empty", "-m", "init"], cwd=repo, check=True)
    log = tmp_path / "fake-log.jsonl"

    def go(*args, target=None, **env):
        out = tmp_path / f"out-{len(list(tmp_path.glob('out-*')))}"
        env_extra = {"FAKE_PW_LOG": str(log)}
        env_extra.update({k: str(v) for k, v in env.items()})
        if log.exists():
            log.unlink()
        res = _run([str(target or page), "--out", str(out), *args],
                   pythonpath=shim, cwd=repo, env_extra=env_extra)
        events = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
        manifest = json.loads((out / "manifest.json").read_text()) if (out / "manifest.json").exists() else None
        return res, out, events, manifest

    go.repo = repo
    return go


def _cell_contexts(events):
    """Contexts created for cells (the contact sheet's own context excluded)."""
    return [e for e in events if e["ev"] == "context" and "reduced_motion" in e["kwargs"]]


def test_fake_full_matrix_writes_every_png_sheet_and_manifest(fake):
    res, out, events, manifest = fake()
    assert res.returncode == 0, res.stdout + res.stderr
    assert manifest["verdict"] == "complete" and manifest["mode"] == "full"
    assert len(manifest["cells"]) == 16
    for cell in manifest["cells"]:
        assert cell["status"] == "ok"
        assert (out / cell["file"]).read_bytes().startswith(PNG_MAGIC)
    assert manifest["contact_sheet"] == "contact-sheet.png"
    assert (out / "contact-sheet.png").read_bytes().startswith(PNG_MAGIC)
    assert (out / "contact-sheet.html").exists()
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=fake.repo,
                          capture_output=True, text=True, check=True).stdout.strip()
    assert manifest["git"] == {"head": head, "dirty": False}
    assert "open " + str(out / "contact-sheet.png") in res.stdout


def test_fake_every_cell_context_carries_its_emulation(fake):
    res, _out, events, manifest = fake()
    assert res.returncode == 0
    contexts = _cell_contexts(events)
    assert len(contexts) == 16
    seen = set()
    for ctx in contexts:
        kw = ctx["kwargs"]
        assert kw["reduced_motion"] == "reduce"
        phone = kw["viewport"]["width"] <= 480
        assert kw["is_mobile"] is phone and kw["has_touch"] is phone
        assert "storage_state" not in kw
        seen.add((ctx["engine"], kw["viewport"]["width"], kw["color_scheme"]))
    assert len(seen) == 16
    for cell in manifest["cells"]:
        assert cell["observed"]["dark"] is (cell["scheme"] == "dark")
        assert cell["observed"]["reduced_motion"] is True
    assert manifest["signed_in"] is False
    assert "signed-out" in res.stdout


def test_fake_details_are_open_when_the_shot_is_taken(fake):
    res, _out, events, manifest = fake("--quick")
    assert res.returncode == 0
    shots = [e for e in events if e["ev"] == "screenshot" and e["path"] != "contact-sheet.png"]
    assert len(shots) == 2
    for shot in shots:
        assert shot["details_open"] == 2
        assert shot["full_page"] is True and shot["animations"] == "disabled"
    for cell in manifest["cells"]:
        assert cell["observed"]["details_closed"] == 0
        assert cell["observed"]["details_opened"] == 2


def test_fake_quick_renders_two_cells(fake):
    res, _out, _events, manifest = fake("--quick")
    assert res.returncode == 0
    assert manifest["mode"] == "quick"
    assert [(c["engine"], c["width"], c["scheme"]) for c in manifest["cells"]] == [
        ("webkit", 390, "light"), ("chromium", 1280, "light")]


def test_fake_storage_state_and_latency_reach_every_context(fake, tmp_path):
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"cookies": [], "origins": []}))
    res, _out, events, manifest = fake("--quick", "--storage-state", str(state), "--latency", "5")
    assert res.returncode == 0, res.stdout + res.stderr
    contexts = _cell_contexts(events)
    assert all(c["kwargs"]["storage_state"] == str(state.resolve()) for c in contexts)
    routed = {e["ctx"] for e in events if e["ev"] == "route"}
    continued = {e["ctx"] for e in events if e["ev"] == "route_continue"}
    assert routed == continued == {c["ctx"] for c in contexts}
    assert manifest["signed_in"] is True and manifest["latency_ms"] == 5
    assert "signed-out" not in res.stdout


def test_fake_no_latency_installs_no_route(fake):
    _res, _out, events, _m = fake("--quick")
    assert not [e for e in events if e["ev"] == "route"]


def test_fake_missing_engine_is_partial_exit_2_naming_the_install(fake):
    res, out, _events, manifest = fake("--quick", FAKE_PW_MISSING="webkit")
    assert res.returncode == 2, res.stdout
    assert manifest["verdict"] == "partial"
    by_engine = {c["engine"]: c for c in manifest["cells"]}
    assert by_engine["webkit"]["status"] == "not-run"
    assert by_engine["chromium"]["status"] == "ok"
    assert "playwright install webkit" in res.stdout
    assert (out / "contact-sheet.png").exists()  # chromium still drew it


def test_fake_no_engine_at_all_is_not_run_without_a_sheet(fake):
    res, out, _events, manifest = fake("--quick", FAKE_PW_MISSING="webkit,chromium")
    assert res.returncode == 2
    assert manifest["verdict"] == "not-run"
    assert manifest["contact_sheet"] is None
    assert not (out / "contact-sheet.png").exists()
    assert "nothing is verified" in res.stdout


def test_fake_http_error_fails_the_run(fake):
    res, _out, _events, manifest = fake("--quick", FAKE_PW_STATUS=404)
    assert res.returncode == 1
    assert manifest["verdict"] == "failed"
    assert all(c["error"] == "HTTP 404" for c in manifest["cells"])


def test_fake_overflow_is_judged_against_the_requested_width(fake):
    # The fake widens innerWidth to the content for a Chromium phone, as the
    # real engine does, so comparing against innerWidth would miss it there.
    res, _out, _events, manifest = fake("--widths", "390,768", FAKE_PW_SCROLL=600)
    assert res.returncode == 0
    for cell in manifest["cells"]:
        assert cell["observed"]["horizontal_overflow"] is (cell["width"] == 390)
    assert "OVERFLOW 600>390" in res.stdout


def test_fake_dev_server_url_is_flagged_in_manifest_and_output(fake):
    res, _out, _events, manifest = fake("--quick", target="http://localhost:3000/")
    assert res.returncode == 0
    assert manifest["looks_like_dev_server"] is True
    assert "looks like a dev server" in res.stdout


# ─── Real browser lane (skips without Playwright and its browsers) ──────────


def _real_playwright_or_skip():
    if importlib.util.find_spec("playwright") is None:
        pytest.skip("playwright is not installed (python3 -m pip install playwright)")


def _real_run(args):
    res = _run(args, timeout=300)
    out_dir = Path(args[args.index("--out") + 1])
    manifest_path = out_dir / "manifest.json"
    if res.returncode == 2 and manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        if manifest["verdict"] == "not-run":
            pytest.skip("no Playwright browser launches here: " + res.stdout[-300:])
    assert manifest_path.exists(), res.stdout + res.stderr
    return res, json.loads(manifest_path.read_text())


def _png_width(path: Path) -> int:
    data = path.read_bytes()
    assert data.startswith(PNG_MAGIC)
    return int.from_bytes(data[16:20], "big")


def test_real_matrix_reports_what_the_page_saw(page, tmp_path):
    _real_playwright_or_skip()
    out = tmp_path / "real"
    res, manifest = _real_run([str(page), "--out", str(out), "--widths", "390,1280"])
    assert res.returncode in (0, 2), res.stdout + res.stderr  # 2: one engine missing
    ran = [c for c in manifest["cells"] if c["status"] == "ok"]
    assert ran, res.stdout
    for cell in ran:
        obs = cell["observed"]
        assert obs["dark"] is (cell["scheme"] == "dark"), cell
        assert obs["reduced_motion"] is True, cell
        assert obs["details_total"] == 2 and obs["details_closed"] == 0, cell
        assert obs["horizontal_overflow"] is (cell["width"] == 390), cell
        png = out / cell["file"]
        if cell["width"] == 1280:
            assert _png_width(png) == 1280
        else:
            assert _png_width(png) >= 390
    assert _png_width(out / "contact-sheet.png") > 0
    assert manifest["url_class"]["kind"] == "file"


def test_real_latency_delays_http_loads(page, tmp_path):
    _real_playwright_or_skip()
    handler = partial(SimpleHTTPRequestHandler, directory=str(page.parent))
    handler.log_message = lambda *a, **k: None  # type: ignore[assignment]
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}/index.html"
        _res, slow = _real_run([url, "--out", str(tmp_path / "slow"), "--quick",
                                "--latency", "600"])
    finally:
        server.shutdown()
    ran = [c for c in slow["cells"] if c["status"] == "ok"]
    assert ran
    assert all(c["load_ms"] >= 600 for c in ran), [c["load_ms"] for c in ran]
    assert slow["looks_like_dev_server"] is True


def test_fake_network_idle_wait_is_bounded_apart_from_the_load_timeout(fake):
    # A page that polls never goes idle; waiting the 45 s load timeout per cell
    # turned one such 16-cell run into 186 s.
    res, _out, events, manifest = fake("--quick")
    assert res.returncode == 0
    waits = [e for e in events if e["ev"] == "wait_for_load_state"]
    assert len(waits) == 2
    assert all(e["state"] == "networkidle" and e["timeout"] == 5000 for e in waits)
    res, _out, events, manifest = fake("--quick", "--idle-timeout", "0")
    assert res.returncode == 0
    assert not [e for e in events if e["ev"] == "wait_for_load_state"]  # 0 = skip, not "no limit"
    assert all(c["network_idle"] is None for c in manifest["cells"])


def test_fake_reused_out_dir_never_keeps_a_stale_contact_sheet(fake, tmp_path):
    out = tmp_path / "reused"
    out.mkdir()
    for name in ("contact-sheet.png", "contact-sheet.html", "manifest.json",
                 "webkit-390-light.png", "chromium-1440-dark.png"):
        (out / name).write_bytes(PNG_MAGIC + b"stale")
    (out / "notes.txt").write_text("keep me")
    res, _o, _e, _m = fake("--quick", "--out", str(out), FAKE_PW_MISSING="webkit,chromium")
    assert res.returncode == 2
    assert sorted(p.name for p in out.iterdir()) == ["manifest.json", "notes.txt"]
    assert json.loads((out / "manifest.json").read_text())["contact_sheet"] is None


def test_fake_bad_context_fails_its_cell_and_keeps_the_others(fake):
    res, _out, _events, manifest = fake("--quick", FAKE_PW_BADCTX="webkit")
    assert res.returncode == 1, res.stdout + res.stderr
    by_engine = {c["engine"]: c for c in manifest["cells"]}
    assert by_engine["webkit"]["status"] == "failed"
    assert "storageState" in by_engine["webkit"]["error"]
    assert by_engine["chromium"]["status"] == "ok"
