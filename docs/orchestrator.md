**English**（中文版尚未提供 — [README 中文版](../README.zh-CN.md)）

← Back to [README](../README.md)

# Orchestrator Web UI

> **This layer is dormant.** `docs/layers.json` declares it so: the owner works
> entirely in the terminal, and the FastAPI server, its React UI and the worker
> pool behind them are kept building and green but are not in use. Nothing here
> is deleted and it may be rebuilt — but this is not load-bearing code, and a
> finding here weighs less than one on the terminal path (`configs/`).

The GUI is also an optional entry point for users who prefer the browser.
The owner continues to use the terminal; the local web workflow below does
not require changing that habit.


## Table of Contents

1. [Overview](#overview)
2. [Trust Pipeline](#trust-pipeline)
3. [Control Plane](#control-plane)
4. [GUI Settings Reference](#gui-settings-reference)
5. [Broadcast to All Workers](#broadcast-to-all-workers)
6. [Iteration Loop (Autonomous Refinement)](#iteration-loop-autonomous-refinement)

---

## Overview

**Identity + evidence + evaluation + delivery + fleet truth.** The Orchestrator
is an optional control plane around native Claude Code and Codex workers. It
resolves a secret-free connection identity, records append-only attempt
evidence, calibrates verifiers, and tracks exact delivery state across projects.

The web UI shows queues, workers, provider catalogs, evidence/eval health,
usage, and delivery state. Task and settings mutations are explicit control
actions; viewing a green card never grants publish or merge authority.

Claude/Codex runtime selection is distinct from the inference provider, native
profile, wire protocol, and model. The Orchestrator stores references and
provenance, not credentials.

```bash
cd orchestrator && ./start.sh
# → Opens http://localhost:8765 in your browser
```

The FastAPI backend requires Python 3.10+. The React UI must be built —
`start.sh` does it for you on first run, or `cd orchestrator/web && npm ci &&
npm run build` by hand. Until it is built, `/web` answers 503 naming that
command and `/` redirects there; the API itself is unaffected. There is no
longer a legacy fallback UI: the pre-Vite `app-*.js` files were removed once
`index.html` became the Vite shell, which had left the fallback serving a page
that could not boot.

Every route requires a bearer token — see
[Control-plane authentication](configuration.md#control-plane-authentication).

### Your first task in the browser

1. Run `./orchestrator/start.sh` from the repository root and open the printed
   sign-in URL. If the page asks for access, use that link or enter its token.
2. Choose **Open project** and enter an existing folder on the machine running
   Clade. Opening a project starts its configured agent session. Reopening the
   same resolved folder reuses the session.
3. Choose **New task** and describe the work and how to verify it. The form
   shows whether automatic execution, push and merge are enabled; adjust these
   in **Settings** before submitting if needed.
4. **Add to queue** follows the current automatic-execution setting. With it
   disabled, open the task and choose **Run task**. Failed, blocked or
   interrupted tasks have **Retry task**, which returns them to the queue.
5. Open a task to inspect its status, failure reason, logs, commit and attempt
   evidence. Completion is not proof of verification or publication; inspect
   the recorded results. **Refresh results** retrieves updated evidence/logs.

Switch projects with the header selector. Task state is stored by the server,
and the browser remembers the selected project. If the live connection drops,
the task queue refreshes every five seconds; live agent views need that
connection to recover. Independent native TUI sessions are not imported.

This is a local web application, with the existing authenticated remote-access
behavior. It is not a hosted service or a packaged desktop installer. See the
[GUI design and verification note](design/gui-first-web.md) for boundaries and
browser-test commands.

## Verify an attempt against a separate receipt

A consistent database can still contain a different history. At the time a
trusted controller commits a revision, retain the returned attempt ID and
digest in a private receipt store outside the worker's write access. Only
the controller or an operator may add receipts. Keep earlier receipts and
select the intended revision independently. A digest read back from the
database under review cannot establish its authenticity.

On a trusted machine, use a clean copy of the verifier and a standalone
SQLite backup of the task database. Run this command from the repository
root with the attempt ID and digest from that receipt.

```sh
python3 orchestrator/verify_evidence.py /path/to/backup.db \
  --attempt "$ATTEMPT_ID" --expected-digest "$TRUSTED_DIGEST"
```

Exit 0 means that every revision validated and the final digest matched
exactly. A missing attempt, a later revision, a broken chain or a different
history fails the check. Use an offline backup without a WAL or rollback
journal. This optional check never creates receipts or changes live task
status. It cannot establish whether a worker's claims were true.

## Trust Pipeline

```
queued task
  → resolve runtime + native connection + provider + protocol + opaque model
  → execute in an isolated worker/worktree
  → append timing + Git SHA + test + oracle + cost + artifact evidence
  → quarantine failures, disagreements, reverts, and explicit corrections
  → human review may promote a sanitized regression fixture
  → exact-SHA delivery state follows CI, repository policy, and authority
```

Verifier-aware cheap→strong routing is default-off. It requires automatic
routing, a deterministic verifier contract, bounded low-risk ownership, and
replay evidence. Production break-even reports are observational and cannot
change routing policy.

## Control Plane

```
┌──────────────────────────────┬───────────────────────────────┐
│ Fleet                        │ Evidence + evaluation         │
│ projects / queues / workers  │ North Star / guardrails       │
│ provider catalogs / usage    │ quarantine / human review     │
├──────────────────────────────┼───────────────────────────────┤
│ Execution                    │ Delivery                      │
│ runtime / connection / model │ exact SHA / CI / PR topology  │
│ capability provenance        │ history semantics / cleanup   │
└──────────────────────────────┴───────────────────────────────┘
```

## GUI Settings Reference

Open the **⚙ Settings** panel (top-right of the Web UI) to configure:

| Setting | Default | Effect |
|---------|---------|--------|
| Auto-start workers | ON | Workers launch immediately when `proposed-tasks.md` is written |
| Auto-push | ON | Push to feature branch after each commit |
| Auto-merge | ON | Queue or merge `orchestrator/task-*` PRs only after label, metadata, and repository-policy checks |
| Merge history | `auto` | Live child topology → merge commit; one coherent commit → rebase; ambiguous multi-commit history stops for an explicit choice. Squash requires explicit/sole-policy semantics |
| Auto-review | ON | Post AI code review comment on each PR |
| **Oracle validation** | OFF | Haiku independently reviews each diff before push — catches "completed but wrong" silently; rejects bad pushes |
| **Auto model routing** | OFF | Picks model by scout score: score ≥80 → haiku, 50-79 → sonnet, <50 → sonnet + ask-first warning |
| **Context budget warnings** | ON | Token bar on every worker card (green → amber at 120K → red at 160K); writes `.claude/context-warning-{id}.md` with `/compact` instructions |
| **AGENTS.md → Generate** | — | Builds file→branch ownership map from `git log`; copy output to `.claude/AGENTS.md` to prevent cross-worker collisions |
| **Webhook secret** | _(empty)_ | HMAC-SHA256 secret for `POST /api/webhooks/github`. **Security note:** if left empty, the endpoint accepts all requests — set this before exposing the orchestrator to the internet |

## Broadcast to All Workers

When all running workers need the same correction mid-run, use the **→ All Workers** bar visible at the top of the workers section in Execute mode:

```
Example: "The DB schema changed — column is now user_id not userId"
→ All running workers stop, receive the message as prepended context, and restart
```

Useful when you realize a global constraint changed and every worker needs to know.

## Iteration Loop (Autonomous Refinement)

Closes the review → fix → verify feedback loop for any iterative artifact (papers, code audits, content QA).

```
1. Execute mode → Loop section
2. Enter: artifact path = paper.tex  (or server.py, README.md, etc.)
           codebase dir = ./src       (optional, for DATA_CHECK workers)
           K = 2, N = 3               (converge when ≤2 changes for 3 consecutive iters)

3. ▶ Start Loop — the supervisor:
     FIXABLE   → spawns a worker to fix it automatically
     DATA_CHECK → spawns a read-only worker to verify a claim against your codebase
     DEFERRED  → adds to the accordion below (requires human review — never auto-fixed)
     CONVERGED → loop ends, toast fires

4. After all workers finish → count changes → check convergence → repeat
5. Converged? Review deferred items in the accordion.
```

The loop runs fully unattended. Set `max_iterations` in Settings as a safety cap.
