"""
Claude Code Orchestrator — FastAPI server
Routes, WebSocket endpoints, and application entry point.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import runpy
import subprocess
import time
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

from fastapi import Body, Depends, FastAPI, HTTPException, Query, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
import httpx

from agent_runtime import AgentRuntimeSelectionError, normalize_agent_runtime
from execution_envelope import (
    ExecutionResolutionError,
    InvalidExecutionConfig,
    resolve_connection,
)
from provider_registry import DEFAULT_REGISTRY
from merge_policy import MERGE_STRATEGIES
from api_auth import TokenAuthMiddleware, redact_settings, strip_redacted
from config import (
    GLOBAL_SETTINGS,
    PROJECT_DIR,
    WEB_DIR,
    _SETTINGS_DEFAULTS,
    _deps_met,
    _settings_file,
    ensure_api_token,
    _recover_orphaned_tasks,
    _replay_interrupted_tasks,
    _save_settings,
    scan_projects,
)
from session import (
    ProjectSession,
    _resolve_session,
    registry,
    status_loop,
)
from github_sync import (
    _gh_pull_issues,
    _gh_push_all,
)
from run_contract import (
    contract_fingerprint,
    effective_settings,
    load_run_contract,
    validate_run_contract,
)
from tracing import TracingService
from run_budget import attribution
from compatibility_telemetry import (
    SETTINGS_WORKER_PROVIDER,
    read_compatibility_telemetry,
    record_compatibility_use,
)

logger = logging.getLogger(__name__)


class _TokenRedactingFilter(logging.Filter):
    """Keep the control-plane token out of the server's own log.

    A browser cannot set headers on a WebSocket handshake, so the SPA passes the
    token as `?token=` — and uvicorn logs the handshake line, query string and
    all, at INFO. The credential therefore landed in the server log on every
    connect and reconnect. The same applies to the sign-in URL an operator pastes
    once. Masking at the logging layer covers every emitter without changing the
    wire protocol.
    """

    _PATTERN = re.compile(r"([?&]token=)[^&\s\"']+")

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            if isinstance(record.msg, str) and "token=" in record.msg:
                record.msg = self._PATTERN.sub(r"\1<redacted>", record.msg)
            if record.args:
                record.args = tuple(
                    self._PATTERN.sub(r"\1<redacted>", a) if isinstance(a, str) else a
                    for a in record.args
                )
        except Exception:  # never let logging hygiene break a request
            pass
        return True


for _log_name in ("uvicorn", "uvicorn.error", "uvicorn.access", "websockets.server"):
    logging.getLogger(_log_name).addFilter(_TokenRedactingFilter())

# ─── App ──────────────────────────────────────────────────────────────────────


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Mint the control-plane token before anything can serve a request. Logged
    # in full only on the run that created it — start.sh binds 0.0.0.0 when it
    # sees Tailscale, so this line is how the operator gets in from another
    # device, and reprinting a live credential every restart is not worth it.
    _token, _minted = ensure_api_token()
    if GLOBAL_SETTINGS.get("api_allow_unauthenticated", False):
        logger.warning(
            "api_allow_unauthenticated is on — the control plane is being served "
            "with NO authentication. Every route here can spawn a worker that runs "
            "with permissions bypassed."
        )
    elif _minted:
        # WARNING, not INFO: uvicorn's default logging config does not enable
        # the application logger at INFO, so this line — the one-time credential
        # handoff the docs tell the operator to look for — was never printed at
        # all. A credential handoff is not routine information anyway.
        logger.warning(
            "Control-plane token minted. Open the UI with: "
            "http://<host>:<port>/web/?token=%s  (stored in %s)",
            _token,
            _settings_file,
        )
    else:
        logger.warning(
            "Control-plane token loaded from %s — append ?token=<value> once to "
            "sign the browser in.",
            _settings_file,
        )
    if os.environ.get("ORCHESTRATOR_PROJECT_DIR"):
        default_session = registry.create(str(PROJECT_DIR))
        recovered = await _recover_orphaned_tasks(default_session.task_queue)
        if recovered:
            logger.info("Recovered %d orphaned tasks as 'interrupted'", recovered)
        # Fault-tolerant replay: re-queue interrupted tasks with prior context (opt-in)
        to_requeue = await _replay_interrupted_tasks(
            default_session.task_queue, default_session.claude_dir
        )
        for _orig_task_id, resume_desc in to_requeue:
            await default_session.task_queue.add(
                resume_desc,
                phase="implement",
            )
        if to_requeue:
            logger.info("Re-queued %d interrupted tasks for replay", len(to_requeue))
        default_session.start_watch()
    asyncio.create_task(status_loop())
    # Multi-machine usage poller — opt-out via setting
    if GLOBAL_SETTINGS.get("usage_poll_enabled", True):
        import usage_tracker
        usage_tracker.start_poller(
            interval_sec=int(GLOBAL_SETTINGS.get("usage_poll_interval_sec", 900)),
            hub_url=str(GLOBAL_SETTINGS.get("usage_hub_url", "")),
            hub_token=str(GLOBAL_SETTINGS.get("usage_hub_token", "")),
            since_days=int(GLOBAL_SETTINGS.get("usage_poll_since_days", 7)),
        )
        logger.info("Usage poller started (interval=%ss, hub=%s)",
                    GLOBAL_SETTINGS.get("usage_poll_interval_sec"),
                    GLOBAL_SETTINGS.get("usage_hub_url") or "local-only")
    yield
    # Shutdown: close shared DB connections and stop background processes
    for session in registry.all():
        await session.ideas_manager.close()
    from process_manager import process_pool
    stopped = await process_pool.stop_all()
    if stopped:
        logger.info("Stopped %d background processes on shutdown", stopped)
    with __import__("contextlib").suppress(Exception):
        import usage_tracker
        await usage_tracker.stop_poller()


app = FastAPI(title="Clade Orchestrator", lifespan=lifespan)


@app.exception_handler(AgentRuntimeSelectionError)
async def agent_runtime_selection_error(_request, exc: AgentRuntimeSelectionError):
    """Expose configuration mistakes as typed client errors, never HTTP 500."""

    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.exception_handler(ExecutionResolutionError)
async def execution_resolution_error(_request, exc: ExecutionResolutionError):
    """Preflight failures are typed client errors, never hidden server errors."""

    return JSONResponse(status_code=422, content={"detail": str(exc)})


# Added FIRST so CORSMiddleware below ends up OUTSIDE it: Starlette builds the
# stack with the last-added middleware outermost, and a preflight OPTIONS carries
# no credentials, so an outer auth layer would reject it before CORS could answer.
# TokenAuthMiddleware exempts OPTIONS as well, so the two orderings agree.
app.add_middleware(TokenAuthMiddleware, settings_getter=lambda: GLOBAL_SETTINGS)

# allow_origins is an exact-match list — CORSMiddleware does not glob, so the
# former default of "http://localhost:*" matched nothing and every request was
# in fact being admitted by the regex below. Default to empty and let the regex
# state the policy in one place, with CORS_ORIGINS still available to name exact
# extra origins. The regex now allows https so a TLS front end (see
# orchestrator/caddy-setup.sh) is not silently blocked.
_cors_origins = [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]

# Origins the browser UI may be served from. Starlette compares allow_origins
# entries with `==` (starlette/middleware/cors.py:103), so the former
# "http://localhost:*" default was dead text and this regex was doing all the
# work unnoticed. Second octet pinned to 64-127 because Tailscale's CGNAT range
# is 100.64.0.0/10 — the old \d+ also granted 100.0.0.0/8, which is publicly
# routable, so any host under e.g. http://100.20.1.5 held a CORS grant.
_CORS_ORIGIN_REGEX = (
    r"https?://(localhost|127\.0\.0\.1|"
    r"100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3})(:\d+)?"
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_origin_regex=_CORS_ORIGIN_REGEX,
    allow_methods=["*"],
    allow_headers=["*"],
)

from routes.webhooks import router as webhooks_router  # noqa: E402
from routes.ideas import router as ideas_router  # noqa: E402
from routes.process import router as process_router  # noqa: E402
from routes.tasks import router as tasks_router  # noqa: E402
from routes.workers import router as workers_router  # noqa: E402
from routes.usage import router as usage_router  # noqa: E402
from routes.evals import router as evals_router  # noqa: E402
from routes.providers import router as providers_router  # noqa: E402
app.include_router(webhooks_router)
app.include_router(ideas_router)
app.include_router(process_router)
app.include_router(tasks_router)
app.include_router(workers_router)
app.include_router(usage_router)
app.include_router(evals_router)
app.include_router(providers_router)

# ─── Static: the web UI ───────────────────────────────────────────────────────
#
# `web/index.html` is the Vite *source* shell: it loads `/src/main.tsx`, which
# no browser can execute (raw TypeScript, served under a non-JS MIME type). It
# stopped being a usable fallback the moment 7d5603b overwrote the legacy
# xterm + app-*.js page with it, so the old "prefer dist/, fall back to web/"
# mount served a permanently blank screen on any machine that had not built.
# `web/dist` is therefore the only servable root; when it is missing, say so
# with the command that fixes it rather than rendering nothing.
WEB_DIST = Path(__file__).parent / "web" / "dist"

UI_NOT_BUILT = "Web UI is not built. Run: cd orchestrator/web && npm ci && npm run build"


def mount_web_ui(target_app: FastAPI, dist_dir: Path, source_dir: Path) -> None:
    """Register the `/web` surface on ``target_app``.

    Registration order is load-bearing. Starlette matches routes in the order
    they were added, and a ``Mount`` at ``/web`` swallows every path beneath
    it — so ``/web/usage.html`` has to be declared *before* the mount. That
    page is hand-written and lives outside the Vite graph (``vite.config.ts``
    declares no ``publicDir``), so the build never copies it into ``dist/``:
    without its own route it 404s on exactly the machines that did build.
    """

    usage_page = source_dir / "usage.html"

    @target_app.get("/web/usage.html", include_in_schema=False)
    async def usage_dashboard():
        if not usage_page.exists():
            return JSONResponse({"error": "usage.html not found"}, status_code=404)
        return FileResponse(str(usage_page))

    if dist_dir.exists():
        target_app.mount(
            "/web", StaticFiles(directory=str(dist_dir), html=True), name="web"
        )
        return

    @target_app.get("/web", include_in_schema=False)
    @target_app.get("/web/{path:path}", include_in_schema=False)
    async def web_ui_not_built(path: str = ""):
        return JSONResponse({"error": UI_NOT_BUILT}, status_code=503)


mount_web_ui(app, WEB_DIST, WEB_DIR)

# ─── REST: Version (stale-process guard) ──────────────────────────────────────

# Captured once at import: the commit this process is actually running. A
# long-lived orchestrator silently runs stale code after `git pull` (it sat 9
# days behind once — PM2 doesn't watch files). /status compares this against
# repo HEAD and tells the user to restart.
def _capture_running_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=Path(__file__).parent, capture_output=True, text=True, timeout=5,
        )
        return out.stdout.strip() if out.returncode == 0 else "unknown"
    except Exception:
        return "unknown"


RUNNING_COMMIT = _capture_running_commit()
STARTED_AT = datetime.now(timezone.utc).isoformat()


@app.get("/api/version")
async def get_version():
    return {"running_commit": RUNNING_COMMIT, "started_at": STARTED_AT}


# ─── REST: Sessions ───────────────────────────────────────────────────────────


@app.get("/api/sessions")
async def list_sessions():
    return [s.to_dict() for s in registry.all()]


@app.post("/api/sessions")
async def create_session(body: dict):
    path_str = body.get("path", "").strip()
    if not path_str:
        raise HTTPException(status_code=400, detail="path is required")
    path = Path(path_str).expanduser().resolve()
    if not path.is_dir():
        raise HTTPException(status_code=400, detail=f"Directory not found: {path}")
    # The GUI opens projects; alternate spellings must not start another agent.
    # Explicit API callers can still create separate sessions for the same path.
    if body.get("reuse_existing") is True:
        for existing in registry.all():
            if existing.project_dir.resolve() == path:
                return existing.to_dict()
    try:
        rows = int(body.get("rows", 24))
        cols = int(body.get("cols", 80))
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="rows and cols must be integers")
    session = registry.create(str(path))
    try:
        recovered = await _recover_orphaned_tasks(session.task_queue)
        if recovered:
            logger.info("Recovered %d orphaned tasks as 'interrupted' for new session", recovered)
        session.orchestrator.start(session.project_dir, rows=rows, cols=cols)
        session.start_watch()
    except Exception:
        registry.remove(session.session_id)
        raise
    return session.to_dict()



@app.get("/api/sessions/overview")
async def sessions_overview():
    result = []
    for s in registry.all():
        try:
            tasks = await s.task_queue.list()
        except Exception:
            tasks = []
        pending = sum(1 for t in tasks if t["status"] in ("pending", "queued"))
        running = sum(1 for t in tasks if t["status"] == "running")
        done = sum(1 for t in tasks if t["status"] == "done")
        failed = sum(1 for t in tasks if t["status"] == "failed")
        total_attempted = done + failed
        success_rate = round(done / total_attempted * 100) if total_attempted else None
        done_workers = [w for w in s.worker_pool.all() if w.status == "done"]
        avg_s = (sum(w.elapsed_s for w in done_workers) / len(done_workers)) if done_workers else None
        eta_s = round(avg_s * pending / max(1, running)) if (avg_s and pending) else None
        # Cost metrics
        try:
            total_cost = sum((t.get("estimated_cost") or 0.0) for t in tasks)
            started_ats = [t["started_at"] for t in tasks if t.get("started_at") is not None]
            if started_ats:
                first_started = min(started_ats)
                elapsed_hours = (time.time() - first_started) / 3600
                cost_rate_per_hour = total_cost / elapsed_hours if elapsed_hours > 0 else None
            else:
                cost_rate_per_hour = None
        except Exception:
            total_cost = 0.0
            cost_rate_per_hour = None
        result.append({
            "session_id": s.session_id,
            "name": s.name,
            "pending": pending,
            "running": running,
            "done": done,
            "failed": failed,
            "success_rate": success_rate,
            "eta_seconds": eta_s,
            "total_cost": round(total_cost, 6),
            "cost_rate_per_hour": round(cost_rate_per_hour, 6) if cost_rate_per_hour is not None else None,
        })
    return result


@app.get("/api/sessions/{session_id}/analytics")
async def session_analytics(session_id: str):
    s = registry.get(session_id)
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    tasks = await s.task_queue.list()
    total = len(tasks)
    done = sum(1 for t in tasks if t["status"] == "done")
    failed = sum(1 for t in tasks if t["status"] == "failed")
    interrupted = sum(1 for t in tasks if t["status"] == "interrupted")
    pending = sum(1 for t in tasks if t["status"] in ("pending", "queued"))
    attempted = done + failed
    success_rate = round(done / attempted * 100, 1) if attempted else 0

    total_cost = 0.0
    total_input = 0
    total_output = 0
    model_stats: dict[str, dict] = {}
    for t in tasks:
        model = t.get("model", "sonnet")
        cost = t.get("estimated_cost") or 0
        inp = t.get("input_tokens") or 0
        out = t.get("output_tokens") or 0
        total_cost += cost
        total_input += inp
        total_output += out
        if model not in model_stats:
            model_stats[model] = {"count": 0, "done": 0, "failed": 0,
                                  "total_elapsed_s": 0, "total_cost": 0.0,
                                  "total_input_tokens": 0, "total_output_tokens": 0}
        ms = model_stats[model]
        ms["count"] += 1
        if t["status"] == "done":
            ms["done"] += 1
        elif t["status"] == "failed":
            ms["failed"] += 1
        ms["total_elapsed_s"] += t.get("elapsed_s") or 0
        ms["total_cost"] += cost
        ms["total_input_tokens"] += inp
        ms["total_output_tokens"] += out

    for ms in model_stats.values():
        ms["avg_elapsed_s"] = round(ms["total_elapsed_s"] / ms["count"], 1) if ms["count"] else 0
        ms["total_cost"] = round(ms["total_cost"], 4)

    return {
        "total": total, "done": done, "failed": failed,
        "interrupted": interrupted, "pending": pending,
        "success_rate": success_rate,
        "model_stats": model_stats,
        "total_cost": round(total_cost, 4),
        "total_input_tokens": total_input,
        "total_output_tokens": total_output,
    }


@app.post("/api/sessions/start-all-queued")
async def global_start_all():
    total_started = 0
    session_results = []
    for s in registry.all():
        tasks = await s.task_queue.list()
        done_ids = {t["id"] for t in tasks if t["status"] == "done"}
        pending = [t for t in tasks if t["status"] in ("pending", "queued")]
        max_w = GLOBAL_SETTINGS.get("max_workers", 0)
        running_count = sum(1 for w in s.worker_pool.all() if w.status == "running")
        available = max(0, max_w - running_count) if max_w > 0 else len(pending)
        started = []
        for task in pending:
            if not _deps_met(task, done_ids) or available <= 0:
                continue
            await s.worker_pool.start_worker(task, s.task_queue, s.project_dir, s.claude_dir)
            started.append(task["id"])
            available -= 1
        total_started += len(started)
        session_results.append({"session_id": s.session_id, "name": s.name, "started": len(started)})
    return {"total_started": total_started, "sessions": session_results}

# ─── REST: Iteration Loop ────────────────────────────────────────────────────


@app.post("/api/sessions/{session_id}/loop/start")
async def start_loop(session_id: str, body: dict):
    s = registry.get(session_id)
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    # Mutual exclusion with swarm
    if s._swarm and s._swarm.status in ("active", "draining"):
        raise HTTPException(status_code=409, detail="Cannot start loop while swarm is active")
    artifact_path = body.get("artifact_path", "").strip()
    if not artifact_path:
        raise HTTPException(status_code=400, detail="artifact_path required")
    context_dir = body.get("context_dir") or None
    # Repository contract is opt-in. Keep the historical GLOBAL_SETTINGS path
    # literally unchanged when CLADE_WORKFLOW.md is absent.
    contract = load_run_contract(s.project_dir)
    run_settings = GLOBAL_SETTINGS
    contract_sha = None
    if contract is not None:
        for warning in validate_run_contract(contract):
            logger.warning("CLADE_WORKFLOW.md: %s", warning)
        run_settings = effective_settings(contract, GLOBAL_SETTINGS)
        contract_sha = contract_fingerprint(s.project_dir)
    try:
        convergence_k = int(body.get("convergence_k", run_settings.get("loop_convergence_k", 2)))
        convergence_n = int(body.get("convergence_n", run_settings.get("loop_convergence_n", 3)))
        max_iterations = int(body.get("max_iterations", run_settings.get("loop_max_iterations", 20)))
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="convergence_k, convergence_n, max_iterations must be integers")
    supervisor_model = body.get("supervisor_model", GLOBAL_SETTINGS.get("loop_supervisor_model", "sonnet"))
    mode = body.get("mode", "review")

    # Cancel any running loop coroutine — await to prevent race
    if s._loop_task and not s._loop_task.done():
        s._loop_task.cancel()
        try:
            await s._loop_task
        except (asyncio.CancelledError, Exception):
            pass
        s._loop_task = None

    # Reset loop state (delete old row, create fresh)
    await s.task_queue.delete_loop()
    await s.task_queue.upsert_loop(
        artifact_path=artifact_path,
        context_dir=context_dir,
        status="running",
        iteration=0,
        changes_history=[],
        deferred_items=[],
        convergence_k=convergence_k,
        convergence_n=convergence_n,
        max_iterations=max_iterations,
        supervisor_model=supervisor_model,
        mode=mode,
    )

    async def _run_with_contract_trace() -> None:
        trace_key = f"loop-{s.session_id}"
        span = TracingService.get_instance().start_span(
            trace_key,
            "autonomous loop",
            span_type="run",
            attributes={
                "run_contract_version": contract.get("version"),
                "run_contract_sha": contract_sha,
                **attribution(
                    str(s.project_dir),
                    "clade-orchestrator",
                    supervisor_model,
                ),
            },
        )
        try:
            await s._run_supervisor()
        finally:
            service = TracingService.get_instance()
            service.end_span(trace_key, span)
            service.write_trace(trace_key)

    if contract is None:
        s._loop_task = asyncio.create_task(s._run_supervisor())
    else:
        s._loop_task = asyncio.create_task(_run_with_contract_trace())
    return await s.task_queue.get_loop()


@app.get("/api/sessions/{session_id}/loop")
async def get_loop_state(session_id: str):
    s = registry.get(session_id)
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    return await s.task_queue.get_loop() or {}


@app.post("/api/sessions/{session_id}/loop/pause")
async def pause_loop(session_id: str):
    s = registry.get(session_id)
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    if s._loop_task and not s._loop_task.done():
        s._loop_task.cancel()
        try:
            await s._loop_task
        except (asyncio.CancelledError, Exception):
            pass
        s._loop_task = None
    await s.task_queue.upsert_loop(status="paused")
    return await s.task_queue.get_loop()


@app.post("/api/sessions/{session_id}/loop/resume")
async def resume_loop(session_id: str):
    s = registry.get(session_id)
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    loop_state = await s.task_queue.get_loop()
    if not loop_state:
        raise HTTPException(status_code=404, detail="No loop to resume")
    await s.task_queue.upsert_loop(status="running")
    if s._loop_task is None or s._loop_task.done():
        s._loop_task = asyncio.create_task(s._run_supervisor())
    return await s.task_queue.get_loop()


@app.delete("/api/sessions/{session_id}/loop")
async def cancel_loop(session_id: str):
    s = registry.get(session_id)
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    if s._loop_task and not s._loop_task.done():
        s._loop_task.cancel()
        try:
            await s._loop_task
        except (asyncio.CancelledError, Exception):
            pass
        s._loop_task = None
    await s.task_queue.upsert_loop(
        status="cancelled", iteration=0, changes_history=[], deferred_items=[]
    )
    return {"ok": True}


@app.post("/api/interrupt")
async def interrupt_loop(payload: dict | None = None):
    """Write interrupt state file for loop runner to pick up (LangGraph pattern).

    The interrupt-state.json file signals the Blueprint loop to pause at its
    next checkpoint, write human review context, and wait for a resume signal.
    """
    import json
    from pathlib import Path

    session_id = payload.get("session_id") if payload else None
    reason = payload.get("reason", "human_review") if payload else "human_review"

    interrupt_path = Path(".claude/interrupt-state.json")
    interrupt_path.parent.mkdir(parents=True, exist_ok=True)

    state = {
        "interrupted": True,
        "reason": reason,
        "session_id": session_id,
        "timestamp": time.time(),
    }
    interrupt_path.write_text(json.dumps(state, indent=2))

    # Also write a per-session interrupt for the orchestrator loop
    if session_id:
        session_interrupt = Path(f".claude/sessions/{session_id}/interrupt.json")
        session_interrupt.parent.mkdir(parents=True, exist_ok=True)
        session_interrupt.write_text(json.dumps(state, indent=2))

    return {"ok": True, "interrupt_file": str(interrupt_path)}


@app.post("/api/interrupt/resume")
async def resume_from_interrupt():
    """Clear interrupt state and signal loop to resume (LangGraph pattern)."""
    from pathlib import Path

    interrupt_path = Path(".claude/interrupt-state.json")
    if interrupt_path.exists():
        interrupt_path.unlink()

    return {"ok": True}


@app.get("/api/sessions/{session_id}/loop/sources")
async def get_loop_sources(session_id: str):
    s = registry.get(session_id)
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    project_dir = s.project_dir
    priority_names = ["BRAINSTORM.md", "TODO.md", "VISION.md", "PROGRESS.md"]
    results: list[dict] = []
    seen: set[str] = set()
    for name in priority_names:
        p = project_dir / name
        if p.exists():
            results.append({"label": name, "path": str(p)})
            seen.add(str(p))
    candidates: list[Path] = []
    for pattern in ("*.tex", "*.md"):
        for p in project_dir.glob(pattern):
            if str(p) not in seen:
                candidates.append(p)
    def _mtime(p: Path) -> float:
        try:
            return p.stat().st_mtime
        except OSError:
            return 0.0
    candidates.sort(key=_mtime, reverse=True)
    for p in candidates[:5]:
        results.append({"label": p.name, "path": str(p)})
    return results


# ─── REST: Swarm ──────────────────────────────────────────────────────────────


@app.post("/api/sessions/{session_id}/swarm/start")
async def start_swarm(session_id: str, body: dict):
    from swarm import SwarmManager
    s = registry.get(session_id)
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    # Mutual exclusion with iteration loop
    loop_state = await s.task_queue.get_loop()
    if loop_state and loop_state.get("status") == "running":
        raise HTTPException(status_code=409, detail="Cannot start swarm while iteration loop is running")
    if s._swarm and s._swarm.status == "active":
        raise HTTPException(status_code=409, detail="Swarm already active")
    # Cancel old refill loop if still running
    if s._swarm and s._swarm._task and not s._swarm._task.done():
        s._swarm._task.cancel()
        try:
            await s._swarm._task
        except (asyncio.CancelledError, Exception):
            pass
    try:
        slots = int(body.get("slots", 3))
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="slots must be an integer")
    s._swarm = SwarmManager(s)
    return s._swarm.start(slots)


@app.post("/api/sessions/{session_id}/swarm/stop")
async def stop_swarm(session_id: str, body: dict = Body(default={})):
    s = registry.get(session_id)
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    if not s._swarm:
        raise HTTPException(status_code=404, detail="No swarm active")
    force = (body or {}).get("force", False)
    if force:
        return await s._swarm.force_stop()
    return s._swarm.stop()


@app.post("/api/sessions/{session_id}/swarm/resize")
async def resize_swarm(session_id: str, body: dict):
    s = registry.get(session_id)
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    if not s._swarm:
        raise HTTPException(status_code=404, detail="No swarm active")
    try:
        slots = int(body.get("slots", 3))
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="slots must be an integer")
    return s._swarm.resize(slots)


@app.get("/api/sessions/{session_id}/swarm")
async def get_swarm(session_id: str):
    s = registry.get(session_id)
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    if not s._swarm:
        return {"status": "idle"}
    return s._swarm.to_dict()


@app.get("/api/sessions/{session_id}")
async def get_session_detail(session_id: str):
    s = registry.get(session_id)
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    return s.to_dict()


@app.delete("/api/sessions/{session_id}")
async def delete_session(session_id: str):
    s = registry.get(session_id)
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    registry.remove(session_id)
    return {"ok": True}

# ─── REST: Scheduler ──────────────────────────────────────────────────────────


@app.post("/api/sessions/{session_id}/schedule")
async def set_schedule(session_id: str, body: dict):
    """Schedule auto-start at HH:MM (24h). Past today => schedules for tomorrow."""
    s = registry.get(session_id)
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    time_str = body.get("time", "")
    now = datetime.now()
    try:
        h, m = map(int, time_str.split(":"))
        scheduled = now.replace(hour=h, minute=m, second=0, microsecond=0)
        if scheduled <= now:
            scheduled += timedelta(days=1)
        s._scheduled_start = scheduled
        s._schedule_triggered = False
        await s.task_queue.save_schedule(scheduled.isoformat())
        in_sec = int((scheduled - now).total_seconds())
        return {"scheduled_at": scheduled.isoformat(), "in_seconds": in_sec}
    except Exception as e:
        raise HTTPException(status_code=400, detail="Invalid time format. Use HH:MM (24h), e.g. 09:00")


@app.delete("/api/sessions/{session_id}/schedule")
async def cancel_schedule(session_id: str):
    s = registry.get(session_id)
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    s._scheduled_start = None
    s._schedule_triggered = False
    await s.task_queue.save_schedule(None)
    return {"ok": True}


@app.get("/api/sessions/{session_id}/schedule")
async def get_schedule(session_id: str):
    s = registry.get(session_id)
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    if not s._scheduled_start:
        return {"scheduled": False}
    now = datetime.now()
    return {
        "scheduled": True,
        "at": s._scheduled_start.isoformat(),
        "in_seconds": max(0, int((s._scheduled_start - now).total_seconds())),
        "triggered": s._schedule_triggered,
    }

# ─── REST: PROGRESS.md ────────────────────────────────────────────────────────


@app.post("/api/sessions/{session_id}/set-orchestrate-goal")
async def set_orchestrate_goal(session_id: str, body: dict):
    """Save goal + PROGRESS.md context to .claude/orchestrate-goal.md so the
    orchestrate skill can read it without a separate PTY message (avoids race)."""
    s = registry.get(session_id)
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    goal = body.get("goal", "").strip()
    if not goal:
        raise HTTPException(status_code=422, detail="Goal must not be empty")

    # Build context: recent PROGRESS.md + goal
    lines = ["# Orchestrate Goal\n"]
    progress_file = s.project_dir / "PROGRESS.md"
    if progress_file.exists():
        try:
            content = progress_file.read_text(errors="replace")
            recent = content[-3000:] if len(content) > 3000 else content
            lines.append(f"## PROGRESS.md (recent lessons)\n{recent}\n---\n")
        except Exception:
            pass
    lines.append(f"## Goal\n{goal}\n")

    goal_file = s.project_dir / ".claude" / "orchestrate-goal.md"
    goal_file.parent.mkdir(parents=True, exist_ok=True)
    goal_file.write_text("".join(lines))
    return {"ok": True, "path": str(goal_file)}


@app.get("/api/sessions/{session_id}/progress-md")
async def get_progress_md(session_id: str, chars: int = 3000):
    """Return recent PROGRESS.md content for injection into orchestrate prompt."""
    s = registry.get(session_id)
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    progress_file = s.project_dir / "PROGRESS.md"
    if not progress_file.exists():
        return {"content": ""}
    try:
        content = progress_file.read_text(errors="replace")
        return {"content": content[-chars:] if len(content) > chars else content}
    except Exception:
        return {"content": ""}

# ─── REST: Project (backward compat) ──────────────────────────────────────────


@app.get("/api/project")
async def get_project():
    s = registry.default()
    if not s:
        return {"path": str(PROJECT_DIR), "name": PROJECT_DIR.name}
    return {"path": str(s.project_dir), "name": s.name}


@app.post("/api/project")
async def switch_project(body: dict):
    path_str = body.get("path", "").strip()
    if not path_str:
        raise HTTPException(status_code=400, detail="path is required")
    new_path = Path(path_str).expanduser().resolve()
    if not new_path.is_dir():
        raise HTTPException(status_code=400, detail=f"Directory not found: {new_path}")
    old = registry.default()
    if old:
        registry.remove(old.session_id)
    new_session = registry.create(str(new_path))
    await _recover_orphaned_tasks(new_session.task_queue)
    await asyncio.sleep(0.3)
    new_session.start_watch()
    return {"path": str(new_session.project_dir), "name": new_session.name}


@app.get("/api/projects")
async def list_projects(base: str | None = None):
    base_path = Path(base).expanduser() if base else None
    return await asyncio.to_thread(scan_projects, base_path)


@app.get("/")
async def root():
    # Never FileResponse(WEB_DIR/"index.html"): that is the un-built Vite
    # source shell, which this served unconditionally — even on machines that
    # had built dist/ — so the documented entry URL (start.sh prints
    # http://localhost:8765) was blank everywhere. One code path owns the
    # shell, and the redirect is correct in both the built and unbuilt cases.
    return RedirectResponse("/web/")

# ─── WebSocket: /ws/chat ──────────────────────────────────────────────────────


@app.websocket("/ws/chat")
async def ws_chat(websocket: WebSocket, session: str | None = Query(default=None)):
    await websocket.accept()
    s = registry.get(session) if session else registry.default()
    if s is None:
        await websocket.close(code=4004)
        return

    s.orchestrator.clients.append(websocket)

    if not s.orchestrator.is_alive():
        rows, cols = 24, 80
        try:
            first_data = await asyncio.wait_for(websocket.receive_text(), timeout=2.0)
            first_msg = json.loads(first_data)
            if first_msg.get("type") == "resize":
                rows = int(first_msg.get("rows", rows))
                cols = int(first_msg.get("cols", cols))
        except Exception:
            pass
        s.orchestrator.start(s.project_dir, rows=rows, cols=cols)
        await asyncio.sleep(0.3)

    try:
        while True:
            data = await websocket.receive_text()
            msg = json.loads(data)
            if msg.get("type") == "input":
                s.orchestrator.send_input(msg.get("data", ""))
            elif msg.get("type") == "resize":
                s.orchestrator.resize(msg.get("rows", 24), msg.get("cols", 80))
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.warning("ws_chat unexpected error: %s", e)
    finally:
        if websocket in s.orchestrator.clients:
            s.orchestrator.clients.remove(websocket)

# ─── WebSocket: /ws/status ────────────────────────────────────────────────────


@app.websocket("/ws/status")
async def ws_status(websocket: WebSocket, session: str | None = Query(default=None)):
    await websocket.accept()
    s = registry.get(session) if session else registry.default()
    if s is None:
        await websocket.close(code=4004)
        return

    s.status_subscribers.append(websocket)
    s.proposed_tasks_subscribers.append(websocket)
    try:
        while True:
            await websocket.receive_text()  # keep alive
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.warning("ws_status unexpected error: %s", e)
    finally:
        if websocket in s.status_subscribers:
            s.status_subscribers.remove(websocket)
        if websocket in s.proposed_tasks_subscribers:
            s.proposed_tasks_subscribers.remove(websocket)

# ─── REST: Usage ──────────────────────────────────────────────────────────────


async def _get_minimax_usage() -> dict | None:
    """Fetch usage from Minimax Coding Plan API."""
    # Prefer settings, fall back to env vars
    api_key = GLOBAL_SETTINGS.get("minimax_api_key", "") or os.environ.get("MINIMAX_CODING_API_KEY", "")
    group_id = GLOBAL_SETTINGS.get("minimax_group_id", "") or os.environ.get("MINIMAX_GROUP_ID", "")

    if not api_key or not group_id:
        return None

    try:
        url = f"https://platform.minimax.io/v1/api/openplatform/coding_plan/remains?GroupId={group_id}"
        headers = {
            "accept": "application/json",
            "authorization": f"Bearer {api_key}",
            "referer": "https://platform.minimax.io/user-center/payment/coding-plan",
        }
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, headers=headers)
            resp.raise_for_status()
            data = resp.json()

            # API returns: { "model_remains": [{ "current_interval_total_count": 4500, "current_interval_usage_count": 3087 }] }
            # IMPORTANT: current_interval_usage_count = REMAINS (not used!)
            model_remains = data.get("model_remains", [])
            if model_remains:
                total = model_remains[0].get("current_interval_total_count", 0)
                remains = model_remains[0].get("current_interval_usage_count", 0)
            else:
                total = data.get("data", {}).get("TOTAL", 0)
                remains = data.get("data", {}).get("REMAINS", 0)

            used = total - remains
            usage_pct = (used / total * 100) if total > 0 else 0

            # Calculate pace (assuming monthly billing)
            now = datetime.now()
            days_in_month = (date(now.year, now.month % 12 + 1, 1) - timedelta(days=1)).day
            day_of_month = now.day
            elapsed_pct = (day_of_month / days_in_month) * 100

            return {
                "provider": "minimax",
                "total": total,
                "used": used,
                "remaining": remains,
                "usage_pct": round(usage_pct, 1),
                "elapsed_pct": round(elapsed_pct, 1),
                "remaining_days": days_in_month - day_of_month,
                "last_updated": now.isoformat(),
            }
    except Exception:
        return None


@lru_cache(maxsize=1)
def _usage_contract() -> dict:
    # Load only the bundled producer, never code from a user's profile.
    script = Path(__file__).resolve().parents[1] / "configs/scripts/claude-usage-watch.py"
    return runpy.run_path(str(script))


def _weekly_pace(profile: Path) -> dict | None:
    try:
        data = json.loads((profile / "usage-watch-cache.json").read_text())
        contract = _usage_contract()
        # The producer's _load_cache removes mismatches. This endpoint is read-only.
        account = contract["_account_id"]()
        if account is not None and data.get("_account") != account:
            return None
        at = data["_at"]
        if type(at) not in (int, float) or not 0 <= time.time() - at < contract["CACHE_TTL"]:
            return None
        week = data["seven_day"]
        usage = week["utilization"]
        if type(usage) not in (int, float) or not 0 <= usage <= 100:
            return None
        reset = datetime.fromisoformat(week["resets_at"].replace("Z", "+00:00"))
        remaining = (reset - datetime.now(timezone.utc)).total_seconds() / 86400
        if not 0 < remaining <= 7:
            return None
    except (OSError, ValueError, TypeError, AttributeError, KeyError, OverflowError):
        return None

    elapsed = (7 - remaining) / 7 * 100
    delta = round(usage - elapsed * contract["TARGET_RATE"], 1)
    symbol = ["🥚", "🐣", "🐥", "🦢"][sum(abs(delta) >= cutoff for cutoff in (3, 8, 15))]
    return {
        "delta": delta,
        "symbol": symbol,
        "remaining": f"{remaining:.1f}d",
        "usage_pct": round(usage, 1),
        "elapsed_pct": round(elapsed, 1),
    }


def _get_usage() -> dict:
    override = os.environ.get("CLAUDE_CONFIG_DIR")
    profile = Path(override).expanduser() if override else Path.home() / ".claude"
    stats_file = profile / "stats-cache.json"
    today_str = date.today().isoformat()
    cutoff = datetime.now() - timedelta(hours=24)

    daily: list[dict] = []
    last_updated = "?"
    total_sessions = 0

    if stats_file.exists():
        try:
            stats = json.loads(stats_file.read_text())
            last_updated = stats.get("lastComputedDate", "?")
            total_sessions = stats.get("totalSessions", 0)
            cutoff_date = (date.today() - timedelta(days=6)).isoformat()
            daily = [
                {
                    "date": e["date"],
                    "messages": e.get("messageCount", 0),
                    "sessions": e.get("sessionCount", 0),
                }
                for e in stats.get("dailyActivity", [])
                if e.get("date", "") >= cutoff_date
            ]
        except Exception:
            pass

    today_messages = 0
    today_sessions: set[str] = set()
    today_tool_calls = 0
    projects_dir = profile / "projects"
    if projects_dir.exists():
        for jsonl_file in projects_dir.rglob("*.jsonl"):
            try:
                mtime = datetime.fromtimestamp(jsonl_file.stat().st_mtime)
                if mtime < cutoff:
                    continue
                for line in jsonl_file.read_text(errors="replace").splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        entry = json.loads(line)
                    except Exception:
                        continue
                    ts = entry.get("timestamp", "")
                    if isinstance(ts, str) and ts[:10] != today_str:
                        continue
                    if entry.get("type") == "user":
                        today_messages += 1
                        sid = entry.get("sessionId")
                        if sid:
                            today_sessions.add(sid)
            except Exception:
                pass

    cached_today = next((e for e in daily if e["date"] == today_str), None)
    if today_messages > 0 or cached_today is None:
        today_entry = {
            "messages": today_messages,
            "sessions": len(today_sessions),
            "tool_calls": today_tool_calls,
        }
        if cached_today is None:
            daily.append({"date": today_str, "messages": today_messages, "sessions": len(today_sessions)})
    else:
        today_entry = {
            "messages": cached_today["messages"],
            "sessions": cached_today["sessions"],
            "tool_calls": 0,
        }

    week_messages = sum(e["messages"] for e in daily)
    week_sessions = sum(e["sessions"] for e in daily)

    result = {
        "today": today_entry,
        "this_week": {"messages": week_messages, "sessions": week_sessions},
        "daily": sorted(daily, key=lambda e: e["date"]),
        "last_updated": last_updated,
        "total_sessions": total_sessions,
    }

    pace = _weekly_pace(profile)
    if pace is not None:
        result["pace"] = pace

    return result


@app.get("/api/usage")
async def get_usage():
    provider = GLOBAL_SETTINGS.get("usage_provider", "claude")

    if provider == "minimax":
        minimax_data = await _get_minimax_usage()
        if minimax_data:
            # Build simplified response for Minimax
            return {
                "provider": "minimax",
                "pace": {
                    "delta": round(minimax_data["usage_pct"] - minimax_data["elapsed_pct"] * 0.95, 1),
                    "symbol": "💻",
                    "remaining": f"{minimax_data['remaining_days']}d",
                    "usage_pct": minimax_data["usage_pct"],
                    "elapsed_pct": minimax_data["elapsed_pct"],
                },
                "minimax": {
                    "total": minimax_data["total"],
                    "used": minimax_data["used"],
                    "remaining": minimax_data["remaining"],
                },
                "last_updated": minimax_data["last_updated"],
            }

    # Default: Claude Code usage
    return await asyncio.to_thread(_get_usage)

# ─── REST: GitHub Issues Sync ─────────────────────────────────────────────────


@app.post("/api/issues/sync-pull")
async def issues_sync_pull(s: ProjectSession = Depends(_resolve_session)):
    if not GLOBAL_SETTINGS.get("github_issues_sync"):
        raise HTTPException(status_code=400, detail="GitHub Issues sync is disabled")
    result = await _gh_pull_issues(s.project_dir, s.task_queue)
    return result


@app.post("/api/issues/sync-push")
async def issues_sync_push(s: ProjectSession = Depends(_resolve_session)):
    if not GLOBAL_SETTINGS.get("github_issues_sync"):
        raise HTTPException(status_code=400, detail="GitHub Issues sync is disabled")
    result = await _gh_push_all(s.project_dir, s.task_queue)
    return result

# ─── REST: Settings ───────────────────────────────────────────────────────────


@app.get("/api/settings")
async def get_settings():
    """Settings with every credential masked.

    This used to return GLOBAL_SETTINGS verbatim, which handed the caller
    webhook_secret, the usage hub tokens and the control-plane token itself.
    Masking is by key-name suffix rather than a hand-kept list, so a secret
    added later is covered on the day it is added.
    """

    return redact_settings(GLOBAL_SETTINGS)


@app.get("/api/compatibility")
async def get_compatibility():
    return read_compatibility_telemetry()


@app.post("/api/settings")
async def post_settings(body: dict = Body(...), response: Response = None):
    # The settings panel GETs the whole object and POSTs the whole object back.
    # Now that GET masks credentials, a save would otherwise write the mask over
    # every secret — including the token the caller authenticated with. Drop any
    # secret-named key the client returned still masked; it means "unchanged".
    body = strip_redacted(body)
    valid_keys = set(_SETTINGS_DEFAULTS.keys())
    unknown = sorted(set(body) - valid_keys - {"worker_provider"})
    if unknown:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown settings: {', '.join(unknown)}",
        )
    if (
        "auto_merge_strategy" in body
        and (
            not isinstance(body["auto_merge_strategy"], str)
            or body["auto_merge_strategy"] not in MERGE_STRATEGIES
        )
    ):
        raise HTTPException(
            status_code=422,
            detail="auto_merge_strategy must be one of: auto, merge, rebase, squash",
        )
    if "worker_provider" in body:
        record_compatibility_use(SETTINGS_WORKER_PROVIDER)
        logger.warning("Deprecated settings field worker_provider received; use agent_runtime")
        if response is not None:
            response.headers["Deprecation"] = "true"
            response.headers["Warning"] = (
                '299 Clade "worker_provider is deprecated; use agent_runtime"'
            )
    updates = dict(body)
    canonical = body.get("agent_runtime")
    legacy = body.get("worker_provider")
    if "agent_runtime" in body or "worker_provider" in body:
        try:
            normalized = normalize_agent_runtime(
                canonical if "agent_runtime" in body else legacy
            )
            if (
                canonical is not None
                and legacy is not None
                and normalize_agent_runtime(legacy) != normalized
            ):
                raise HTTPException(
                    status_code=422,
                    detail="agent_runtime conflicts with legacy worker_provider",
                )
            updates["agent_runtime"] = normalized
            updates.pop("worker_provider", None)
        except AgentRuntimeSelectionError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    merged_connections = updates.get(
        "connections", GLOBAL_SETTINGS.get("connections") or {}
    )
    runtime_connections = updates.get(
        "runtime_connections",
        GLOBAL_SETTINGS.get("runtime_connections") or {},
    )
    if not isinstance(merged_connections, dict):
        raise HTTPException(status_code=422, detail="connections must be an object")
    if not isinstance(runtime_connections, dict):
        raise HTTPException(
            status_code=422,
            detail="runtime_connections must be an object",
        )
    try:
        for runtime, connection_id in runtime_connections.items():
            normalized_runtime = normalize_agent_runtime(runtime)
            resolve_connection(
                connection_id=str(connection_id),
                runtime_id=normalized_runtime,
                connections=merged_connections,
            )
        for connection in merged_connections.values():
            if not isinstance(connection, dict):
                raise InvalidExecutionConfig("connection must be an object")
            DEFAULT_REGISTRY.validate_connection(connection)
    except (AgentRuntimeSelectionError, InvalidExecutionConfig) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    for k, v in updates.items():
        GLOBAL_SETTINGS[k] = v
    snapshot = dict(GLOBAL_SETTINGS)
    await asyncio.to_thread(_save_settings, snapshot)
    # Masked, exactly like the GET. The panel replaces its whole form state
    # with this response body, so returning it raw handed every secret back on
    # the first toggle and defeated the masking two functions above.
    return redact_settings(GLOBAL_SETTINGS)

# ─── REST: Status ─────────────────────────────────────────────────────────────


@app.get("/api/status")
async def get_status(s: ProjectSession = Depends(_resolve_session)):
    tasks = await s.task_queue.list()
    workers = [w.to_dict() for w in s.worker_pool.all()]
    total = len(tasks)
    done = sum(1 for t in tasks if t["status"] in ("done", "failed"))
    return {
        "workers": workers,
        "queue": tasks,
        "progress_pct": int(done / total * 100) if total > 0 else None,
        "orchestrator_alive": s.orchestrator.is_alive(),
        "session_id": s.session_id,
        "schedule": s._schedule_dict(),
    }
