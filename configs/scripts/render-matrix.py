#!/usr/bin/env python3
"""
render-matrix.py — screenshot a page the way its users meet it, and put every
capture on one contact sheet that the reviewer must open.

Why
---
UI work kept being called "verified" on evidence that never showed the page:
a clean build, a 200, a static lint pass, a test asserting a mode flag, or a
screenshot that was saved and never looked at. The defects that shipped were
the ones only a real render shows — a table that overflows at phone width, a
dark-mode surface nobody rendered, content hidden inside a collapsed
<details>, a layout that jumped once a slow request landed, a signed-in view
the agent never saw because it rendered signed-out. A worktree's dev server
can also serve markup that never hydrates, so a render of it is not a render
of the shipped page.

This script makes the capture step mechanical, so the review starts from
pictures instead of from a remembered subset:

    widths   390, 768, 1280, 1440     (--widths to use declared breakpoints)
    schemes  light, dark              (prefers-color-scheme emulated)
    engines  chromium, webkit         (Chrome's and Safari's engines)
    always   prefers-reduced-motion: reduce, CSS animations frozen for the
             shot, every <details> forced open, full-page capture
    optional --storage-state FILE     (a signed-in Playwright storage state)
             --latency MS             (delay every http(s) request)

--quick renders two cells only: WebKit at phone width and Chromium at desktop
width, light scheme. The default is the full 4 x 2 x 2 matrix.

It writes one PNG per cell, contact-sheet.png (every cell on one image),
contact-sheet.html (the same, with links to the full PNGs) and manifest.json:
the URL, the git HEAD and dirty state of the current repository, whether the
URL looks like a dev server, what each page itself reported (dark scheme
matched, reduced motion matched, <details> left closed, horizontal overflow,
console errors), and each cell's status.

It renders; it does not judge. Overflow and console errors are reported as
findings, not failures. Looking at the contact sheet is the reviewer's job, and
the skills that call this (frontend-design, verify) do not let a UI be called
verified until it has been opened.

Usage
-----
    render-matrix.py URL                     full matrix into a fresh temp dir
    render-matrix.py URL --quick             two cells
    render-matrix.py ./dist/index.html       a local file (becomes file://)
    render-matrix.py URL --out DIR --storage-state auth.json --latency 400
    render-matrix.py URL --widths 375,1024   the project's own breakpoints

Exit codes
----------
    0  every cell rendered and the contact sheet was written
    1  at least one cell failed (navigation error, timeout, HTTP >= 400)
    2  NOT RUN or PARTIAL: Playwright is not importable, or a browser engine
       could not launch. The output names the install command. Never green.
    3  bad input (missing file, unreadable storage state, bad --widths)

Requires the Python package `playwright` and its browsers:
    python3 -m pip install playwright
    python3 -m playwright install chromium webkit
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as _dt
import html
import ipaddress
import json
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
import re
from urllib.parse import unquote, urlparse

# ─── The matrix ──────────────────────────────────────────────────────────────

WIDTHS = (390, 768, 1280, 1440)
SCHEMES = ("light", "dark")
ENGINES = ("chromium", "webkit")
# Viewport height per width; the capture is full-page, so this only sets the
# first-screen fold that sticky and viewport-unit layouts are computed against.
HEIGHTS = {390: 844, 768: 1024, 1280: 800, 1440: 900}
PHONE_MAX_WIDTH = 480  # at or below this, emulate a touch phone (isMobile)

EXIT_OK, EXIT_FAILED, EXIT_NOT_RUN, EXIT_BAD_INPUT = 0, 1, 2, 3

# Ports dev servers default to (Next/CRA/Express 3000, Vite 5173, Astro 4321,
# Angular 4200, Flask 5000, Django/uvicorn 8000, generic 8080/8888).
DEV_PORTS = frozenset({3000, 3001, 4200, 4321, 5000, 5173, 5174, 8000, 8080, 8888})

THUMB_WIDTH = 360        # contact-sheet tile width, px
THUMB_MAX_HEIGHT = 900   # taller captures are cropped on the sheet (full PNG kept)


@dataclass(frozen=True)
class Cell:
    engine: str
    width: int
    scheme: str

    @property
    def name(self) -> str:
        return f"{self.engine}-{self.width}-{self.scheme}"


def build_matrix(quick: bool, widths: tuple[int, ...] | None = None) -> list[Cell]:
    """The cells to render. --quick: WebKit phone + Chromium desktop, light only."""
    if quick:
        ws = sorted(widths) if widths else [WIDTHS[0], WIDTHS[2]]
        return [Cell("webkit", ws[0], "light"), Cell("chromium", ws[-1], "light")]
    ws = list(widths) if widths else list(WIDTHS)
    return [Cell(e, w, s) for e in ENGINES for s in SCHEMES for w in ws]


def viewport_for(width: int) -> dict:
    height = HEIGHTS.get(width) or (844 if width <= PHONE_MAX_WIDTH else 900)
    return {"width": width, "height": height}


# ─── Inputs ──────────────────────────────────────────────────────────────────


class InputError(Exception):
    pass


def normalize_target(raw: str) -> str:
    """A URL is kept; a local path becomes an absolute file:// URI."""
    parsed = urlparse(raw)
    if parsed.scheme in ("http", "https"):
        if not parsed.hostname:
            raise InputError(f"URL has no host: {raw}")
        return raw
    if parsed.scheme == "file":
        path = Path(unquote(parsed.path))
        if not path.is_file():
            raise InputError(f"no such file: {path}")
        return raw
    if parsed.scheme and len(parsed.scheme) > 1:
        raise InputError(f"unsupported URL scheme {parsed.scheme!r} (http, https, file or a path)")
    path = Path(raw).expanduser()
    if not path.is_file():
        raise InputError(f"not a URL and no such file: {raw}")
    return path.resolve().as_uri()


def classify_url(url: str) -> dict:
    """Where the URL points, and whether it looks like a dev server.

    A dev server is not the page users meet: a worktree's dev server has been
    seen serving markup that never hydrated. So a loopback host, or a port a
    dev server defaults to, is flagged for the reviewer to weigh.
    """
    parsed = urlparse(url)
    if parsed.scheme == "file":
        return {
            "kind": "file",
            "looks_like_dev_server": False,
            "note": "a local file: a fixture or build output, not the deployed page",
        }
    host = (parsed.hostname or "").lower()
    port = parsed.port
    loopback = host in ("localhost", "0.0.0.0") or host.endswith(".localhost")
    private = False
    try:
        ip = ipaddress.ip_address(host)
        loopback = loopback or ip.is_loopback or ip.is_unspecified
        private = ip.is_private and not loopback
    except ValueError:
        private = host.endswith(".local") or host.endswith(".internal")
    dev = loopback or (port in DEV_PORTS)
    kind = "loopback" if loopback else ("private" if private else "remote")
    note = None
    if dev:
        note = (
            "looks like a dev server: confirm it serves what production serves "
            "(a production build, hydrated), or render the deployed URL"
        )
    return {"kind": kind, "looks_like_dev_server": dev, "note": note}


def git_state(cwd: Path) -> dict:
    """HEAD and dirty state of the repository the render was taken from."""
    def run(*args: str) -> str | None:
        try:
            out = subprocess.run(
                ["git", *args], cwd=cwd, capture_output=True, text=True, timeout=10
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        return out.stdout.strip() if out.returncode == 0 else None

    head = run("rev-parse", "HEAD")
    if head is None:
        return {"head": None, "dirty": None}
    status = run("status", "--porcelain", "--untracked-files=no")
    return {"head": head, "dirty": bool(status) if status is not None else None}


def install_hint(engines: list[str] | tuple[str, ...]) -> str:
    py = sys.executable or "python3"
    return (
        f"{py} -m playwright install {' '.join(engines)}"
        f"  (missing system libraries: {py} -m playwright install-deps {' '.join(engines)})"
    )


# ─── In-page scripts ─────────────────────────────────────────────────────────

# Returns how many <details> it opened. Run before the settle wait and again
# just before the shot, so disclosures a script inserts after load open too.
OPEN_DETAILS_JS = """() => {
  let opened = 0;
  document.querySelectorAll('details').forEach(d => { if (!d.open) { d.open = true; opened++; } });
  return opened;
}"""

# What the page itself reports, so the manifest records the emulation as the
# page saw it rather than as it was requested.
OBSERVE_JS = """() => {
  const de = document.documentElement;
  return {
    title: document.title,
    dark: matchMedia('(prefers-color-scheme: dark)').matches,
    reduced_motion: matchMedia('(prefers-reduced-motion: reduce)').matches,
    details_total: document.querySelectorAll('details').length,
    details_closed: document.querySelectorAll('details:not([open])').length,
    scroll_width: de.scrollWidth,
    inner_width: window.innerWidth,
  };
}"""


# ─── Capture ─────────────────────────────────────────────────────────────────


async def capture_cell(browser, cell: Cell, url: str, opts: argparse.Namespace,
                       out_dir: Path, timeout_error) -> dict:
    record: dict = {
        "engine": cell.engine, "width": cell.width, "scheme": cell.scheme,
        "file": f"{cell.name}.png", "status": "failed", "error": None,
    }
    phone = cell.width <= PHONE_MAX_WIDTH
    context_kwargs = {
        "viewport": viewport_for(cell.width),
        "color_scheme": cell.scheme,
        "reduced_motion": "reduce",
        "device_scale_factor": 1,
        "is_mobile": phone,
        "has_touch": phone,
    }
    if opts.storage_state:
        context_kwargs["storage_state"] = opts.storage_state
    context = None
    try:
        # Inside the try: a storage state that is valid JSON but not a valid
        # state makes new_context raise, and that must fail this cell, not
        # crash the run and lose every other cell's record.
        context = await browser.new_context(**context_kwargs)
        if opts.latency > 0:
            delay = opts.latency / 1000.0

            async def _slow(route):
                await asyncio.sleep(delay)
                await route.continue_()

            await context.route("**/*", _slow)
        page = await context.new_page()
        console_errors: list[str] = []
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: console_errors.append(f"pageerror: {e}"))

        started = time.monotonic()
        response = await page.goto(url, wait_until="load", timeout=opts.timeout * 1000)
        record["load_ms"] = int((time.monotonic() - started) * 1000)
        status = getattr(response, "status", None) if response is not None else None
        record["http_status"] = status
        if status is not None and status >= 400:
            record["error"] = f"HTTP {status}"
        # Bounded on its own: a page that polls never goes idle. Waiting the full
        # load timeout there made a 16-cell run of a page polling every 250 ms
        # take 186 s (measured 2026-12-08), most of the 300 s start.sh gives
        # the whole /verify run this step sits inside.
        # Playwright reads timeout=0 as "no limit", so 0 here skips the wait.
        record["network_idle"] = None
        if opts.idle_timeout > 0:
            try:
                await page.wait_for_load_state(
                    "networkidle", timeout=min(opts.idle_timeout, opts.timeout) * 1000)
                record["network_idle"] = True
            except timeout_error:
                record["network_idle"] = False
        opened = await page.evaluate(OPEN_DETAILS_JS)
        await page.wait_for_timeout(opts.settle)
        opened += await page.evaluate(OPEN_DETAILS_JS)
        observed = await page.evaluate(OBSERVE_JS)
        await page.screenshot(path=str(out_dir / record["file"]), full_page=True,
                              animations="disabled")
        observed["details_opened"] = opened
        # Against the REQUESTED width, not innerWidth: Chromium's phone
        # emulation zooms out to fit wide content, so innerWidth grows with the
        # overflow and the comparison would never fire there.
        observed["viewport_width"] = cell.width
        observed["horizontal_overflow"] = observed["scroll_width"] > cell.width
        record["observed"] = observed
        record["final_url"] = page.url
        record["console_errors"] = console_errors[:20]
        if record["error"] is None:
            record["status"] = "ok"
    except Exception as exc:  # one cell's failure must not lose the others
        record["error"] = f"{type(exc).__name__}: {str(exc).splitlines()[0] if str(exc) else ''}"
    finally:
        if context is not None:
            await context.close()
    return record


async def run_matrix(cells: list[Cell], url: str, opts: argparse.Namespace,
                     out_dir: Path, async_api) -> tuple[list[dict], dict]:
    records: list[dict] = []
    launched: dict = {}
    not_run: dict = {}
    sem = asyncio.Semaphore(max(1, opts.jobs))
    async with async_api.async_playwright() as pw:
        for engine in sorted({c.engine for c in cells}):
            try:
                launched[engine] = await getattr(pw, engine).launch()
            except Exception as exc:
                first = str(exc).strip().splitlines()[0] if str(exc).strip() else type(exc).__name__
                not_run[engine] = first

        async def one(cell: Cell) -> dict:
            if cell.engine in not_run:
                return {
                    "engine": cell.engine, "width": cell.width, "scheme": cell.scheme,
                    "file": None, "status": "not-run",
                    "error": f"{cell.engine} did not launch: {not_run[cell.engine]}",
                }
            async with sem:
                return await capture_cell(launched[cell.engine], cell, url, opts, out_dir,
                                          async_api.TimeoutError)

        records = list(await asyncio.gather(*(one(c) for c in cells)))
        sheet = None
        if any(r["status"] != "not-run" for r in records):
            sheet_engine = "chromium" if "chromium" in launched else next(iter(launched), None)
            if sheet_engine:
                sheet = await render_contact_sheet(launched[sheet_engine], records, url, out_dir)
        for browser in launched.values():
            await browser.close()
    return records, {"not_run_engines": not_run, "contact_sheet": sheet}


# ─── Contact sheet ───────────────────────────────────────────────────────────


def contact_sheet_html(records: list[dict], url: str) -> str:
    """One row per engine x scheme, one column per width."""
    widths = sorted({r["width"] for r in records})
    order = {name: i for i, name in enumerate(ENGINES + SCHEMES)}
    rows = sorted({(r["engine"], r["scheme"]) for r in records},
                  key=lambda k: (order.get(k[0], 99), order.get(k[1], 99)))
    by_key = {(r["engine"], r["scheme"], r["width"]): r for r in records}
    cols = len(widths)
    out = [
        "<!doctype html><html><head><meta charset='utf-8'>",
        "<title>render-matrix contact sheet</title><style>",
        "body{margin:16px;background:#fff;color:#111;font:13px/1.4 system-ui,sans-serif}",
        "h1{font-size:15px;margin:0 0 4px} p.u{margin:0 0 16px;word-break:break-all;color:#444}",
        f".grid{{display:grid;grid-template-columns:repeat({cols},{THUMB_WIDTH}px);gap:16px;align-items:start}}",
        "figure{margin:0} .frame{max-height:%dpx;overflow:hidden;border:1px solid #888;background:#eee}" % THUMB_MAX_HEIGHT,
        "img{display:block;width:100%;height:auto} figcaption{margin-top:4px;font-weight:600}",
        ".bad{color:#b00020} .warn{color:#8a5a00} .missing{padding:24px 8px;border:1px dashed #b00020}",
        "</style></head><body>",
        "<h1>render-matrix contact sheet</h1>",
        f"<p class='u'>{html.escape(url)}</p><div class='grid'>",
    ]
    for engine, scheme in rows:
        for width in widths:
            r = by_key.get((engine, scheme, width))
            if r is None:
                out.append("<div></div>")
                continue
            label = f"{engine} · {width} · {scheme}"
            notes = []
            obs = r.get("observed") or {}
            if obs.get("horizontal_overflow"):
                notes.append(f"<div class='warn'>horizontal overflow: {obs['scroll_width']}px &gt; {obs['viewport_width']}px</div>")
            if r.get("console_errors"):
                notes.append(f"<div class='warn'>{len(r['console_errors'])} console error(s)</div>")
            if r["status"] == "ok" or (r.get("file") and (r.get("observed") is not None)):
                body = (f"<a href='{html.escape(r['file'])}'><div class='frame'>"
                        f"<img src='{html.escape(r['file'])}' alt='{html.escape(label)}'></div></a>")
            else:
                body = f"<div class='missing bad'>{html.escape(r['status'].upper())}: {html.escape(r.get('error') or '')}</div>"
            out.append(f"<figure>{body}<figcaption>{html.escape(label)}</figcaption>{''.join(notes)}</figure>")
    out.append("</div></body></html>")
    return "\n".join(out)


async def render_contact_sheet(browser, records: list[dict], url: str, out_dir: Path) -> str | None:
    sheet_html = out_dir / "contact-sheet.html"
    sheet_html.write_text(contact_sheet_html(records, url), encoding="utf-8")
    cols = len({r["width"] for r in records})
    width = 32 + cols * THUMB_WIDTH + (cols - 1) * 16
    context = await browser.new_context(viewport={"width": width, "height": 900},
                                        color_scheme="light", device_scale_factor=1)
    try:
        page = await context.new_page()
        await page.goto(sheet_html.as_uri(), wait_until="load")
        await page.screenshot(path=str(out_dir / "contact-sheet.png"), full_page=True)
    except Exception as exc:
        print(f"render-matrix: contact sheet failed: {exc}", file=sys.stderr)
        return None
    finally:
        await context.close()
    return "contact-sheet.png"


# ─── Stale output ────────────────────────────────────────────────────────────

# Every file name this script writes. A reused --out directory (the verify
# skill always passes .claude/render-matrix) would otherwise keep the previous
# run's contact sheet when this run draws none — and the reviewer, told to open
# contact-sheet.png, would judge a stale picture as this run's.
_OWN_FILES = ("contact-sheet.png", "contact-sheet.html", "manifest.json")
_CELL_PNG = re.compile(r"^(?:%s)-\d+-(?:%s)\.png$" % ("|".join(ENGINES), "|".join(SCHEMES)))


def clear_previous_run(out_dir: Path) -> list[str]:
    """Remove what an earlier run wrote into out_dir; nothing else is touched."""
    removed: list[str] = []
    if not out_dir.is_dir():
        return removed
    for entry in sorted(out_dir.iterdir()):
        if entry.is_file() and (entry.name in _OWN_FILES or _CELL_PNG.match(entry.name)):
            entry.unlink()
            removed.append(entry.name)
    return removed


# ─── Report ──────────────────────────────────────────────────────────────────


def verdict_of(records: list[dict]) -> str:
    if not records or all(r["status"] == "not-run" for r in records):
        return "not-run"
    if any(r["status"] == "failed" for r in records):
        return "failed"
    if any(r["status"] == "not-run" for r in records):
        return "partial"
    return "complete"


EXIT_FOR = {"complete": EXIT_OK, "failed": EXIT_FAILED, "partial": EXIT_NOT_RUN, "not-run": EXIT_NOT_RUN}


def print_report(manifest: dict, out_dir: Path) -> None:
    for r in manifest["cells"]:
        obs = r.get("observed") or {}
        extra = []
        if obs.get("horizontal_overflow"):
            extra.append(f"OVERFLOW {obs['scroll_width']}>{obs['viewport_width']}")
        if r.get("console_errors"):
            extra.append(f"{len(r['console_errors'])} console error(s)")
        if r.get("error"):
            extra.append(r["error"])
        print(f"  {r['status']:<8} {r['engine']:<9} {r['width']:>5} {r['scheme']:<5} {'; '.join(extra)}")
    cls = manifest["url_class"]
    if cls.get("note"):
        print(f"WARNING: {manifest['url']} — {cls['note']}")
    if not manifest["signed_in"]:
        print("note: rendered signed-out (no --storage-state); a signed-in view was not captured")
    ok = sum(1 for r in manifest["cells"] if r["status"] == "ok")
    print(f"render-matrix: {manifest['verdict'].upper()} — {ok}/{len(manifest['cells'])} cells "
          f"({manifest['mode']}) in {out_dir}")
    if manifest["not_run_engines"]:
        print(f"NOT RUN engines: {', '.join(sorted(manifest['not_run_engines']))} — install with: "
              f"{install_hint(sorted(manifest['not_run_engines']))}")
    print(f"manifest: {out_dir / 'manifest.json'}")
    if manifest["contact_sheet"]:
        sheet = out_dir / manifest["contact_sheet"]
        print(f"contact sheet: {sheet}")
        print(f"NEXT: open {sheet} and look at every tile before calling this UI verified.")
    else:
        print("contact sheet: none written — nothing was rendered, so nothing is verified.")


# ─── CLI ─────────────────────────────────────────────────────────────────────


def parse_widths(raw: str | None) -> tuple[int, ...] | None:
    if not raw:
        return None
    try:
        ws = tuple(int(x) for x in raw.split(",") if x.strip())
    except ValueError:
        raise InputError(f"--widths must be comma-separated integers, got {raw!r}") from None
    if not ws or any(w < 200 or w > 4000 for w in ws):
        raise InputError(f"--widths must be between 200 and 4000 px, got {raw!r}")
    return ws


class _Parser(argparse.ArgumentParser):
    """argparse exits 2 on a usage error, which is this script's NOT RUN code."""

    def error(self, message: str):  # type: ignore[override]
        raise InputError(message)


def build_parser() -> argparse.ArgumentParser:
    p = _Parser(
        prog="render-matrix.py",
        description="Render a page across widths, colour schemes and engines; write PNGs, "
                    "a contact sheet and a manifest.",
    )
    p.add_argument("url", help="http(s) URL, file:// URL, or a local HTML path")
    p.add_argument("--out", help="output directory (default: a fresh temp dir)")
    p.add_argument("--quick", action="store_true",
                   help="two cells: WebKit at phone width, Chromium at desktop width, light only")
    p.add_argument("--widths", help="comma-separated widths instead of 390,768,1280,1440")
    p.add_argument("--storage-state", help="Playwright storage-state JSON of a signed-in session")
    p.add_argument("--latency", type=int, default=0, help="delay each http(s) request by MS")
    p.add_argument("--settle", type=int, default=500, help="ms to wait after load (default 500)")
    p.add_argument("--timeout", type=int, default=45, help="seconds per page load (default 45)")
    p.add_argument("--idle-timeout", type=int, default=5,
                   help="seconds to wait for network idle after load (default 5; "
                        "a page that polls never goes idle)")
    p.add_argument("--jobs", type=int, default=4, help="cells rendered at once (default 4)")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        opts = parser.parse_args(argv)
        url = normalize_target(opts.url)
        widths = parse_widths(opts.widths)
        if opts.storage_state:
            st = Path(opts.storage_state).expanduser()
            try:
                json.loads(st.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise InputError(f"--storage-state {st}: {exc}") from None
            opts.storage_state = str(st.resolve())
        if opts.latency < 0 or opts.settle < 0 or opts.idle_timeout < 0 or opts.timeout <= 0:
            raise InputError("--latency/--settle/--idle-timeout must be >= 0 and --timeout > 0")
    except InputError as exc:
        print(f"render-matrix: {exc}", file=sys.stderr)
        return EXIT_BAD_INPUT

    cells = build_matrix(opts.quick, widths)
    if opts.out:
        clear_previous_run(Path(opts.out).expanduser())
    try:
        from playwright import async_api  # noqa: PLC0415 - optional dependency
    except ImportError as exc:
        py = sys.executable or "python3"
        print(f"render-matrix: NOT RUN — Playwright is not importable ({exc}).")
        print(f"Install it with: {py} -m pip install playwright && "
              f"{py} -m playwright install chromium webkit")
        print("Nothing was rendered, so nothing is verified.")
        return EXIT_NOT_RUN

    out_dir = Path(opts.out).expanduser() if opts.out else Path(tempfile.mkdtemp(prefix="render-matrix-"))
    out_dir.mkdir(parents=True, exist_ok=True)
    records, meta = asyncio.run(run_matrix(cells, url, opts, out_dir, async_api))
    verdict = verdict_of(records)
    try:
        from importlib.metadata import version as _v
        pw_version = _v("playwright")
    except Exception:
        pw_version = None
    manifest = {
        "tool": "render-matrix",
        "schema": 1,
        "created_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "url": url,
        "url_class": classify_url(url),
        "looks_like_dev_server": classify_url(url)["looks_like_dev_server"],
        "git": git_state(Path.cwd()),
        "mode": "quick" if opts.quick else "full",
        "signed_in": bool(opts.storage_state),
        "latency_ms": opts.latency,
        "reduced_motion": "reduce",
        "details_forced_open": True,
        "playwright": pw_version,
        "verdict": verdict,
        "not_run_engines": meta["not_run_engines"],
        "contact_sheet": meta["contact_sheet"],
        "cells": records,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print_report(manifest, out_dir)
    if verdict == "complete" and not meta["contact_sheet"]:
        return EXIT_FAILED
    return EXIT_FOR[verdict]


if __name__ == "__main__":
    sys.exit(main())
