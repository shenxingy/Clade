**English**（中文版尚未提供 — [README 中文版](../../README.zh-CN.md)）

← Back to [README](../../README.md) · companion: [Who to Learn From](../who-to-learn-from.md) (the watch-list)

# Research Index — What We've Already Studied

The two docs work as a pair:

- **[who-to-learn-from.md](../who-to-learn-from.md)** = the **watch-list** (WHO to learn from, incl. frontier sources we have *not* read yet).
- **This file** = the **deep-dives we've completed** + their **open gap backlog** — the surface to actually start implementing from.

Each deep-dive in this folder has YAML frontmatter (`status`, `summary`, `integrated_items`, `needs_work_items`). This index rolls that up so you don't re-read 30 KB to find what's left to do. **Source of truth is each doc's frontmatter** — when you close a gap, update the doc, then refresh this index.

> **2026-07-28 closeout:** the historical per-document gap counts below are
> research provenance, not an executable queue. Every unconditional item
> promoted by the July re-screen has landed: MCP v2, redaction, immutable
> evidence, human-reviewed eval learning/metrics, routing replay/cascade/
> break-even, provider registry/conformance, compatibility retirement,
> evidence-qualified North Star, and provider-neutral positioning. The
> authoritative remaining entries in [`TODO.md`](../../TODO.md) are explicitly
> conditional watches; the server rollout and branch cleanup are complete. Do
> not reopen the historical lists without new evidence.

- **Last reviewed:** 2026-12-24 (note on leading many sessions 2026-12-24; fast-run dispatcher note 2026-11-28; 2026-11-26 sweep note, Claude Code 2.1.331 re-check note and Linear integration note indexed; task-duration note 2026-11-19; attention-pass note 2026-11-16; harness-weight note 2026-11-14; agent-memory and Rieseberg ambition notes 2026-11-09; machineslop deep-dive 2026-09-16; prior full re-screen 2026-07-28) · **Cadence:** refresh when a deep-dive's `status` changes or a new one lands.

**Status:** ✅ integrated (absorbed) · 📘 reference (studied, nothing to build) · 🔨 needs_work (open gaps)

## Table of Contents

- [Where we're weakest (theme view)](#where-were-weakest-theme-view)
- [Index of deep-dives](#index-of-deep-dives)
- [Open-gap backlog (by effort)](#open-gap-backlog-by-effort)
- [Research backlog — watch-list entries not yet deep-dived](#research-backlog--watch-list-entries-not-yet-deep-dived)
- [How to use this for a study session](#how-to-use-this-for-a-study-session)

---

## Where we're weakest (theme view)

The gaps cluster into 5 themes. This is the strategic read — *where the most external lessons point at the same Clade weakness.*

> ⚠️ **2026-06-13 code-audit reconciliation.** The themes below were drafted from the April research docs. A grep+spot-check audit of `orchestrator/` found **most small/medium items already implemented** (several carry gap-citing docstrings like `(Sweep §Gap2)` / `Multi-agent Gap 3` — prior loop work that never got back-filled here). The heat ratings describe where the *lessons* converge, not where Clade is still weak today. **Genuinely-open items are the short list in the [backlog callout](#open-gap-backlog-by-effort) below — trust that, not the per-theme "start here" notes.**

| Theme | Our gap (in one line) | Sources pushing on it | Heat |
|-------|----------------------|----------------------|------|
| **Fault localization / context retrieval** | Clade injects one flat TLDR blob; no ranked "suspect files→methods→lines", no iterative narrowing, no semantic search | Aider (PageRank+tree-sitter), Agentless (hierarchical JSON localize), AutoCodeRover (AST search APIs + SBFL), Moatless (typed search, span budgeting), Sweep (AST bipartite) | 🔥🔥🔥 hottest — 5 sources, our biggest deficit vs SWE-bench scaffolds |
| **Reflection / retry loop** | Clade retries one-shot (re-runs whole subprocess); no failure-mode memory, no repro-test patch filter, no minimal-patch targeting, no constitutional re-check | Aider (3× reflection), Agentless (repro-test filter), AutoCodeRover (cheap LLM-only retry), Reflexion/Self-RAG (episodic memory, minimal patch, constitutional, spec checklist), Sweep (test runner) | 🔥🔥🔥 most 🟢 cheap wins — start here for momentum |
| **Context compression / layering** | TLDR only; no structured condenser strategies, no L1/L2/L3 tiers, no per-span token budget | OpenHands (9 condensers), Aider (ChatChunks layering), Moatless (token budgeting) | 🔥🔥 |
| **Hooks / spec scaffolding** | Hooks don't rewrite-on-block, aren't matcher-scoped, don't persist allow-rules; no source-traced TODOs / VERIFY invariants (Stop + PostToolUseFailure hooks now exist) | Kiro (enhanced stop hook, EARS invariants, traced TODOs), Claude Code hook docs (input rewrite, async, matcher if) | 🔥🔥 |
| **PR-review / oracle craft** | Oracle is single-pass; large diffs truncated at 3000 chars (auto-approve risk); no per-finding fixes or confidence; worker state lost on restart (no event replay) | Qodo Merge (diff chunking, 2-pass, per-finding, confidence), Reflection (per-dimension fixes), Composio (reaction system), OpenHands (EventStream) | 🔥🔥 |

**Takeaway:** strategically, **fault localization** is the deepest deficit (5 sources, needs a real index) — the high-value bet. Tactically, **reflection/retry** and **hooks** hold the most 🟢 cheap wins — start there for momentum, then commit to the fault-localization track.

## Index of deep-dives

Grouped by [watch-list](../who-to-learn-from.md) tier. `Gaps` = count of open `needs_work_items`.

### Code standards after machineslop (2026-09-13, re-verified 2026-09-16)

| Source | Status | Gaps | Core lesson | Doc |
|--------|--------|------|-------------|-----|
- [2026-12-24 — Leading many agent sessions: where the time goes, what others publish, what Clade built](2026-12-24-leading-many-agents.md) — one leader and 96 Claude Code sessions over two days, measured from transcripts: 36.8% of 526 session hours at work, 13.6% waiting until somebody writes, and finished changes that took a median of 2.0 hours to land in small groups and 11.3 hours in two large batches. Published systems put the hand-out, the limits and the watching into a program. Produced `/status fleet`, the local queue in `/tasks` and [the guide for whoever leads](../reference/leading-many-sessions.md)
- [2026-11-28 — Fast-run (快跑): how others run many coding agents at once, and the dispatcher Clade built](2026-11-28-fast-run-dispatcher.md) — every system that scales past the 3-5 sessions a person can watch (Symphony, Gas Town, Cursor's planners and workers, Anthropic's C compiler) moves control out of the chat: a ledger holds the task graph, a daemon gives each ready task its own workspace and worker, and the daemon, not the worker, decides when it is done. Built: `fast-run.py` over `/tasks`, worktrees, `ci-local.py` and `land-pr.py`, with claude, codex and kimi workers, and the `快跑` skill that starts it from each runtime. Open: `abandon`, quota-aware dispatch. **Status:** 🔨 needs_work
- [2026-11-26 — Sweep: do Claude Code and Codex pick skills on their own, the rule channel on 2.1.331, Gemini CLI billing, and upstream](2026-11-26-sweep.md) — four read-only lanes, each re-checked by a second agent. Both runtimes load a matching skill without a slash command: on 16 known-answer prompts Codex 0.172.0 picked 15 and Claude Code 2.1.331 picked 12, with no wrong picks, and Claude Code skipped `investigate`, `green`, `cso` and `code-review` twice. Keep `configs/rules/` and `rule-injector.sh`: Claude Code's own loader covered 6 of the hook's 1,283 deliveries on 2.1.331. Gemini CLI no longer runs on a consumer or Workspace subscription, and `second-opinion-gemini` cannot answer as written. The upstream pass found two Clade defects by probe, both fixed (the guardian failing open on a command over 128 KiB, #295; checkpoints ignoring `info/exclude`, #297), plus `regen-codex-plugin.py`'s "Codex, Codex" (#299). Open: 4 needs_work items, and the follow-ups in TODO.md § 2026-11-26 sweep follow-ups.
- [2026-11-26 — Claude Code 2.1.331: the re-checks queued for after the upgrade from 2.1.283](2026-11-26-claude-code-2.1.331-rechecks.md) — six checks queued in TODO.md for the upgrade. Five hold unchanged: subagent compactions reach the hooks' subagent branch (`agent_id`, 2.1.323); the guardian never answers "allow", so the 2.1.323 permission change misses it; `radar-cron.sh` is system cron running `claude -p` and /radar declares no `allowed-tools`; every model ID in use is one 2.1.331 knows; and 2.1.318's three-minute move does not reach Workflow subagents (103 foreground calls past 270 s), so the 270 s warning stays. One changed: a guardian timeout still ran the command unchecked (7 of the 283 Bash calls of one Workflow run whose own builds starved its cgroup scope; 0 of the 858 other Bash calls in the same 15 minutes), so `pre-tool-guardian` now carries `"onFailure": "block"` and a 15 s timeout; `secret-scanner` stays fail-open on purpose. **Status:** ✅ integrated · 1 open (re-verify the context policy on 2.1.331)
- [2026-11-26 — Working from Linear issues: how coding agents connect, and what Clade does](2026-11-26-linear-integration.md) — Codex, Copilot, Cursor and Linear's own agent all run issue → agent → PR in their cloud, with a human as the responsible assignee; Claude Code has no assignable Linear agent. Clade runs the loop locally: it reads an issue through Linear's MCP server, works it as one delivery, and links back with `Fixes ABC-123` in the PR, which Linear's GitHub integration reads. Built: `delivery start --issue` (#282) and `/linear ABC-123` for Claude Code, Codex and Kimi Code. Not built on purpose: a TODO.md ↔ Linear sync, Triage auto-pickup, unattended writes to Linear. **Status:** ✅ integrated
- [2026-11-19 — How long is left, and where does the time go? Claude Code task duration, measured](2026-11-19-cc-eta-and-bottlenecks.md) — on 1,137 human-started episodes (450 main-thread transcripts, five profiles, 30 days), 74.3% of wall time is waiting on background work between turns; inside a turn the model is 56.3% and foreground Bash 37.0%, hooks about 1%. A model-written ETA is ruled out (no clock; its estimates add little beyond a base rate). A survival lookup on elapsed time gives an honest p25-p75 band on a held-out week but no trustworthy point, so the ETA goes on the statusline as a range with `refreshInterval`. No knob's wall-time effect is measured yet. **Status:** 🔨 needs_work (TODO § 2026-11-19)
- [2026-11-16 — What was the field reading? Hacker News by points, read against the radar ledger](2026-11-16-attention-pass.md) — Clade's research searched by relevance only, so it never saw what practitioners upvote. Of 40 high-attention coding-agent stories from the 30 days to 2026-11-16 the radar ledger held 8, and the same morning's sweep had missed three Claude Code security reports. `/radar` §1 now runs an attention pass; its eight queries returned all 40. Hacker News only, one reader's filter. **Status:** 🔨 needs_work (3 TODO items, plus the unlanded radar branches)
- [2026-11-14 — Harness weight: what Anthropic, OpenAI and Google advise about a heavy harness, read against Clade](2026-11-14-harness-weight.md) — the labs shrink prescriptive context as models improve (Anthropic cut over 80% of Claude Code's system prompt for Claude 5 models with no measurable loss on its coding evals; OpenAI measured leaner prompts at roughly +10-15% on internal coding-agent evals) and keep verification and mechanical enforcement, cutting one component at a time against evals. Clade's deterministic half matches; its always-loaded prose does not: 145,352 characters every session, about 40% of the project CLAUDE.md pinned there by two CI gates. The effect on Clade's outcomes is not measured. Nothing deleted; three proposals: `/doctor prompt-audit`, relocate rather than delete, a one-at-a-time ablation
- [2026-11-09 — Anthropic, "The components of agent memory", read against Clade](2026-11-09-agent-memory-components.md) — 11 components mapped onto Clade and native Claude Code 2.1.283; 10 claimed gaps attacked twice, 1 survived (Workflow agents overwrite each other's scratch files: 24 of 560 runs). The post's central tool, an offline "dream" that corrects notes against transcripts, already ships natively and is switched off server-side on this account, so `autoDreamEnabled: true` does nothing. Its absence measured: 12 of Clade's 32 project memories were stale, wrong or contradicted a CLAUDE.md. Fixed by a hand-run dream; the sync store now ignores the dream's lock and session logs and uses the native 25,000-character index cap
- [2026-11-09 — Rieseberg, "How to be more ambitious", read against Clade](2026-11-09-rieseberg-ambition.md) — 17 techniques (Altitude, Depth, Range) at two levels, each claimed gap attacked twice: 4 covered, 1 declined, 12 refuted, 0 gaps. The supported part — an ambitious target needs a judge the doer cannot edit — is already /loop's design; "tell the model it's reasonable, keep going" is declined for agent-to-agent briefs on ImpossibleBench, system-card and METR evidence. By-product: neither documented /loop goal format could converge. The four-question reframe is kept as a hand-run procedure with a pilot
- [2026-10-16 — Inspiration engines](2026-10-16-inspiration-engines.md) — has anyone built a good one (partly: structure helps in a 20-minute session, lab systems close the loop with a verifier, nothing is shown to improve what a person ships over weeks), how ours should work, and where it lives. Split by the owner on 2026-10-18 into (A) project breakthrough, where the project's own metric is the verifier (piloted on the face-swap SaaS), and (B) big-direction collisions, a `/radar` lane
- [2026-10-23 — Workflow agents: per-stage effort and a lean reader type](2026-10-23-workflow-effort-and-reader-ab.md) — a paired A/B on 15 known-answer claims: low/medium effort matched xhigh's accuracy at 29–52% of its output tokens (xhigh alone reproduced an edge case); `wf-reader` cut turn-1 context 95.8k → 5.4k tokens at equal accuracy, and was adopted on 2026-10-24 once its read-allowlist Bash hook (#160) was shown refusing writes live. A model-tier A/B for implement stages is queued there, not run: 8 replayed fixes × 3 arms, $207–420 at list price for the full design.
- [2026-09-23 — The artifact standard](2026-09-23-artifact-standard.md) — what makes a report page legible at a glance, measured on 1,032 hub pages; produced the `/artifact` skill, `artifact-lint.py` and the path-scoped rule
| **Ronacher's unattended Astra run, 6 cited sources checked against their primaries, 5 repository audits — then 48 agents re-verifying all of it** | 🔨 | 4 | The axis that carves code practice is not human-vs-machine but **checkable / retrieval / perceptual**: checkable properties get STRONGER with no human reader (the human was the residual enforcer of everything not written down), retrieval survives on purely machine grounds (stripping identifiers costs 11–28.6 points), and only perceptual ones were ever bandwidth artifacts — 660 controlled trials found cleanliness bought **no** correctness. So gate naming and behaviour, not formatting. But the sharper lesson is about this document itself: the re-verification pass refuted **eleven** of its own claims, and they failed in exactly the direction it indicts others for — a number inherited from a secondary summary (+4% was v1's; v2 says 2.4%, p = 0.21), an author's *recommendation* quoted as their *finding*, and its own headline erosion statistic published with no arXiv identifier at all. Locally it found three real defects, all shipped: the test-integrity detector could not see a single shell assertion (0 of 825), CLAUDE.md's "100% recall" was derived by nothing while one undetected hack still passes the gate floor, and the meta-gate's exemption list held exactly the gates CI runs under "can the harness go red?" | [→](2026-09-13-ai-legible-code-standards.md) |

### Codex GPT-5.6 generation (2026-09-05)
| Source | Status | Gaps | Core lesson | Doc |
|--------|--------|------|-------------|-----|
| **openai/codex @ `4df8027a97`, the live model catalog, this host's Codex databases** | 🔨 | 4 | Reading upstream mattered less than re-reading ourselves. Almost nothing in the GPT-5.6 generation is a capability this toolkit lacks; what the sweep found is **three things this repository had written down that are false**. Both destructive-command guardians allow every recursive delete an agent actually writes — variable, command-substitution and glob targets all pass, while the literal forms are blocked. "Codex cannot fan out" is wrong and is encoded three times (a capability declaration, the tests pinning it, an open roadmap item), disproved by two spawn edges in this host's database and then reproduced live. The cheap Codex tier is set to the catalog's middle tier. What IS new upstream and worth naming: `ultra` is an effort level meaning automatic delegation, not a model; every 5.6 model is `code_mode_only`; and the base prompt traded engineering advice for a request-verb authority envelope and a destructive-action protocol | [→](2026-09-05-codex-gpt56-and-harness-review.md) |

### Agent orchestration efficiency (2026-09-02)
| Source | Status | Gaps | Core lesson | Doc |
|--------|--------|------|-------------|-----|
| **Our own workflow runs** | 🔨 | 3 | The process data was already being written and nothing had ever read it. Over 285 parallel runs (4,038 agents, 394 h, started 2026-09-22 → 10-24 UTC, the author's two profiles; `workflow-scorecard.py --ledger-summary --recorded-before 2026-10-24T03:34Z` over the author's ledger), **one agent ran alone for 52.4% of makespan**: 35.5% one-agent stages, which no reshaping recovers, and 16.9% an agent outliving its siblings, which a pipeline does. A pipeline absorbs variance; a barrier converts it into idle capacity. The 2026-09-02 figures this row first quoted came from transcripts since deleted and are kept, marked historical, in the doc. Also measured: 25% of the lead session's shell calls were pure status polls | [→](2026-09-02-agent-orchestration-efficiency.md) |

### Ecosystem audit (2026-08-29)
| Source | Status | Gaps | Core lesson | Doc |
|--------|--------|------|-------------|-----|
| **Three rounds + doc audit** | 🔨 | 10 | Almost nothing upstream was a capability Clade lacked; ~90 candidates yielded 20 defects **in Clade**, nearly all of one shape — a control that exists, is documented as working, and never applies. The counter is a gate that RUNS the real thing (load the plugin, read the workflow files, compare `_SETTINGS_DEFAULTS`, run a positive/negative control) rather than asserting about it. Four open decisions are in [TODO.md](../../TODO.md); the eight adversarially-rejected candidates are recorded so they are not re-proposed | [→](2026-08-29-ecosystem-audit.md) |

### OpenAI + frontier sweep (2026-07-15)
| Source | Status | Gaps | Core lesson | Doc |
|--------|--------|------|-------------|-----|
| **OpenAI Codex + frameworks** | 🔨 | 9 | Make Codex workers first-class (`codex exec --json` / `--output-schema`); a CC↔Codex companion adapter (app-server broker, resumable jobs, `ALLOW\|BLOCK` gate); schema handoff envelopes; end-to-end loop eval corpus; oracle calibration (false-approve rate) | [→](2026-07-15-openai-agentic-repos.md) |
| **OpenAI member workflows** | 📘 | 2 | seratch (debuggable orchestration); GrantBirki (supervised PR/issue commands = worker→approval→action); hbagdi (declarative plan/apply/verify + drift) | [→](2026-07-15-openai-people-workflows.md) |
| **Frontier update (since 06-13)** | 🔨 | 8 | reset+handoff > compaction (Anthropic); ACP as control-plane (Goose); lead+cheaper-sidekick topology (Cognition); evaluator-driven skill loop (Warp); run-budgets/interrupt/bounded-concurrency (OpenHands) | [→](2026-07-15-frontier-update.md) |

### Peer harnesses (watch-list Tier 2)
| Source | Status | Gaps | Core lesson | Doc |
|--------|--------|------|-------------|-----|
| **Aider** | ✅ | 0 | repo-map = tree-sitter + PageRank; lint reflection loop; weak-model for cheap work | [→](2026-03-30-aider-research.md) |
| **OpenHands** | ✅ | 0 | EventStream event-sourcing (replayable state); 9 condenser types | [→](2026-03-30-openhands-architecture.md) |
| **Cursor / Devin** | 📘 | 0 | Planner/Worker/Judge triad; deterministic verify phase (we cover via POST) | [→](2026-03-30-cursor-devin-research.md) |
| **SWE-agent** | 📘 | 0 | ACI design principles; lint guardrail after edits (we have this) | [→](2026-03-30-swe-agent-research.md) |
| **mini-swe-agent** | 📘 | 0 | ~150-line core; single bash tool; output truncation (we distill instead) | [→](2026-03-30-mini-swe-agent-deep-dive.md) |
| **Composio** | ✅ | 0 | CI reaction system; activity detection via Claude JSONL | [→](2026-03-30-composio-orchestrator-research.md) |
| **Kiro (AWS)** | ✅ | 0 | 3-file spec system (EARS); steering files; enhanced agentStop hook | [→](2026-03-30-aws-kiro-deep-research.md) |
| **Community CC harnesses** | ✅ | 0 | Query Control Plane (QueryParams vs QueryState + TransitionReason) | [→](2026-04-08-community-harness-repos.md) |

### SWE-bench localization scaffolds (watch-list Tier 2)
| Source | Status | Gaps | Core lesson | Doc |
|--------|--------|------|-------------|-----|
| **Agentless** | ✅ | 0 | Localize→Repair→Validate as explicit phases; 40-patch sampling + repro-test filter | [→](2026-04-07-agentless.md) |
| **AutoCodeRover** | ✅ | 0 | 7 callable AST search APIs; SBFL pre-pass; cheap LLM-only retry | [→](2026-04-07-autocoderover.md) |
| **Moatless Tools** | ✅ | 0 | Typed search actions; span-level FileContext + token budgeting; semantic index | [→](2026-04-08-moatless-tools.md) |
| **Sweep AI** | ✅ | 0 | AST bipartite graph; topological diff propagation; entity pruning; caller hints | [→](2026-04-08-sweep-ai.md) |

*NB: the AutoCodeRover team now leads **Sonar Foundation Agent** (79.2% SWE-bench Verified, open-source w/ traces) — see watch-list bot-behavior section. Re-read this cluster alongside that.*

### Orchestration & academic patterns (watch-list Tier 3 / foundational)
| Source | Status | Gaps | Core lesson | Doc |
|--------|--------|------|-------------|-----|
| **LangGraph / CrewAI** | ✅ | 0 | StateGraph checkpointing; interrupt() human-in-loop; Send API map-reduce | [→](2026-03-30-langgraph-crewai-research.md) |
| **Reflection agents** | ✅ | 0 | Reflexion episodic memory; minimal-patch; constitutional check; spec checklist | [→](2026-04-07-reflection-agents.md) |

### Craft: PR review & hooks
| Source | Status | Gaps | Core lesson | Doc |
|--------|--------|------|-------------|-----|
| **Qodo Merge (PR-Agent)** | ✅ | 0 | Diff chunking; 2-pass oracle; per-finding fixes; confidence scoring | [→](2026-04-08-qodo-merge.md) |
| **Claude Code hooks** | ✅ | 0 | Input rewrite; async hooks; matcher `if`; persistent perms *(Stop + PostToolUseFailure already closed)* | [→](2026-04-07-claude-hooks.md) |

### Frontier sources (studied 2026-06-18 — cleared the research backlog)
| Source | Status | Gaps | Core lesson | Doc |
|--------|--------|------|-------------|-----|
| **Anthropic — Effective Harnesses** | ✅ | 0 | Iteration-start health check (now built); generator≠judge; acceptance-contract grading | [→](2026-06-18-anthropic-effective-harnesses.md) |
| **Sonar Foundation Agent** | ✅ | 0 | Ex-AutoCodeRover team dropped rigid scaffolding for 1 agent + 3 tools — *endorses* Clade's iterating loop | [→](2026-06-18-sonar-foundation-agent.md) |
| **SST opencode** | ✅ | 0 | Client/server split + session model (we have both); read-only judge hardening (now wired) | [→](2026-06-18-sst-opencode.md) |
| **Huntley Ralph / CURSED** | 📘 | 0 | `while:; do cat PROMPT \| claude; done` — confirms Ralph ≈ /loop; our convergence detection is stronger | [→](2026-06-18-huntley-ralph-cursed.md) |
| **12-Factor Agents** | ✅ | 0 | 11/12 covered + bonus factor 13; Factor-7 inline human-contact is different-by-design | [→](2026-06-18-12-factor-agents.md) |
| **Agent Fingerprint** | ✅ | 0 | Commit-type bug FIXED (uncorrupts fix-rate); test-inclusion signal now built | [→](2026-06-18-agent-fingerprint.md) |

## Open-gap backlog (by effort)

> ### ✅ 2026-06-18 — full reconciliation + cleared the research backlog (19 study agents)
>
> Two sweeps in one session: (1) re-verified every `needs_work` deep-dive item-by-item against `orchestrator/` + `configs/` (51 tracked "gaps" across 12 docs → most were already built in prior loop work, never back-filled); (2) deep-dived all **6 remaining watch-list frontier sources** so the research backlog is now empty.
>
> **What got built this sweep** (6 items, all tested — commits `2c034eb`, `32556fd`, `49af13e`):
> - **Worker commit-type classifier** (`config._infer_commit_type`) — stop hardcoding `feat:`; a real bug that *zeroed the agent fix-rate metric* (`commit-archeology.sh` keys `fix` off `/^fix/`, so every agent fix counted as a feat → `0/N`). [Agent-Fingerprint]
> - **Acceptance-criteria extraction** (`worker_hydrate._extract_acceptance_criteria`) — lift done-criteria out of a hydrated issue body into a first-class contract callout. [Reflection §G5]
> - **Loop iteration-start health check** + **per-iteration fix-rate metric** (loop-runner.sh). [Anthropic · last-mile]
> - **Test-inclusion signal** (PR body + commit-archeology dimension). [Agent-Fingerprint]
> - **Read-only judge hardening** — wired `DISALLOWED_TOOLS_JUDGE` to 5 judge spawns that had it defined-but-not-called. [opencode]
>
> **Closed as already-built / different-not-deficient:** Moatless StringReplace discipline (false open — `EDIT_DISCIPLINE_BLOCK` worker_utils.py:50 already wired); Aider tree-sitter index (on-demand `clade_search_*` + grep cover it at <500-file scale; Sonar validates simple-tools-win); Qodo audience-diff (autonomous = no author/reviewer split); 12-Factor Factor-7 (outer-loop human contact already exists). Sonar + Ralph + 12-Factor land as **endorsements** of Clade's design, not gaps.
>
> **Then built the last 4 too (commits `32556fd`, `49af13e`) — backlog is now empty:**
>
> | Gap | Source | What shipped |
> |-----|--------|------|
> | Iteration-start health check | Anthropic | `node_health_check` in loop-runner.sh — verify_cmd at iteration start, broken baseline folded into supervisor context for repair-first |
> | Test-inclusion signal | Agent-Fingerprint | `tests_added` → PR body (`_build_pr_body`) + `detect_agent_test_inclusion` in commit-archeology.sh |
> | Fix-Rate per-iteration metric | last-mile | pytest failed-count delta per iteration → `fix-rate.tsv`, summarized in the loop report |
> | Read-only judge hardening | opencode | wired `DISALLOWED_TOOLS_JUDGE` to the verify + session supervisor/decompose/suggest judges (was defined-but-not-called) — stronger than a deny-list |
>
> **Net for the whole sweep: 0 open gaps across all 23 deep-dives.** Two latent bugs caught and fixed along the way: the always-`feat:` commit type (zeroed the fix-rate metric), and a YAML duplicate-key in `reflection-agents.md` (second `integrated_items:` block clobbered the first). +19 new tests, full suite green (623).
>
> ### 🔬 2026-06-18 — adversarial re-review of the "different-not-deficient" rulings
>
> The sweep above had a confirmation bias: agents incentivized to *close* gaps tend to rationalize SKIPs. So 4 adversarial agents re-attacked every "different-not-deficient" ruling — verify the claimed alternative is actually *in code*, then steelman the expert. Most held (Localize→Repair→Validate, Qodo audience, provider scope, warm-pool, ChatChunks, greenfield init — genuinely different). But the review **overturned 3 rationalizations, found 1 bug, and corrected several over-claims** — all now built:
>
> | Finding | Was claimed | Reality (audit) | Fix |
> |---------|-------------|-----------------|-----|
> | **SWE-bench eval** | "`run_oracle_eval` already covers it" | FALSE — that measures judge *accuracy* + parser robustness, **zero** end-to-end resolution. The whole study's parity was *reasoning, not measurement*; the SKIP protected it from being tested. | `evals/run_resolve_eval.py` — SWE-bench-Lite pipeline + dry-run self-test (`a1272c2`). **Run it for a real number.** |
> | **Patch-sampling** | "iterate covers sampling's benefit" | Rationalization — in-process retry is **lint-only**, the diverse-sample escape shipped **disabled** (`parallel_fix_samples=1`) AND **unreachable** (`is_critical_path` never auto-set), no selection. | plateau-triggered diverse fan-out on the 2nd oracle rejection (`8e47313`). |
> | **PageRank repo-map** | "LLM selection ≈ PageRank" | Cruder — non-deterministic haiku + keyword-substring, no graph centrality; central-but-keyword-poor files missed. | deterministic import-graph PageRank centrality (`d389ed0`). |
> | **`blocked` task** (bug) | — | `_check_blockers` set `blocked`, which **no path could requeue** → orphaned forever. | retry accepts `blocked` (`f0c519a`). |
> | over-claim: "SBFL" | spectrum/Ochiai | traceback-*frequency* | now counts **distinct failing tests** + honest label (`d389ed0`). |
> | over-claim: localizer window | covers the repo | `tldr[:3000]` truncated the relevant file out | 3000→8000 (`d389ed0`). |
> | over-claim: AST search | covers the codebase | Python AST real, **JS/TS was regex** | widened JS/TS parse: interface/type/enum/arrow/export/methods (`d389ed0`). |
>
> **Honest bottom line:** "0 open gaps" is now backed by *builds + a real eval harness*, not just reasoning — but **true parity with the experts is still unproven until `run_resolve_eval.py` is run on real SWE-bench instances** (needs the claude CLI + per-instance Docker envs). The number, not the argument, is the last mile.
>
> ### 🎯 2026-06-18 — live resolve runs (first real datapoints) + multi-language unlock
>
> First end-to-end resolve runs of Clade's worker loop on **real sibling repos** (planted bug → worker `claude -p` → score against FAIL_TO_PASS/PASS_TO_PASS, neither touched a test file):
> - **owlcast (Python)** — planted `_pick_video_file` selection bug → **RESOLVED in 33s** (worker re-derived the exact correct one-liner).
> - **faker-100 (TypeScript)** — planted `classifyPlatform` `&&`→`||` bug → **RESOLVED in 86s** (auto-committed the fix).
>
> Honest scope: both are *easy 1-line bugs* and prove the **loop works end-to-end on a real codebase**, not a SWE-bench-comparable resolve-rate. Notable finding: Clade's Python scaffolding (SBFL/repro) **didn't contribute** — SBFL is blind to *assertion* failures (no impl frame in the traceback), and the haiku localizer fell back to the full map. The worker won on the model's own navigation + a clear symptom + the TLDR.
>
> **Multi-language unlock (B):** Clade was BLIND on non-Python/JS repos (empty TLDR). Now `worker_tldr._parse_with_treesitter` gives real AST signatures for Go/Rust/Java/Ruby/C/C++/C#/PHP via lazy tree-sitter grammars (optional + graceful; `requirements-treesitter.txt`), JS/TS stay on the tuned regex. Verified on real sibling code (companyOS TS schemas, Go AST). This is the audit's "for a multi-lang shop, tree-sitter is the real answer" — now built (`efabb1e`/`0755765`).
>
> ### 🌍 2026-06-19 — localization scaffolding completed to fully multi-language
>
> The TLDR was multi-language (B) but **SBFL/PageRank were still Python-only** (live-run finding). Now closed:
> - **Assertion-aware SBFL** (`6d2785e`) — fixes the owlcast blind spot: an `assert foo(x)==y` failure leaves no impl frame, so SBFL surfaced nothing. Now parses the failing test's AST for the impl symbols it asserts on. Benefits Python *and* generalizes.
> - **Multi-language SBFL** (`422e761`) — new `fault_localize` leaf: detect the runner (orchestrator.json `test_cmd` / sniff), parse Go panics + JS/TS stack frames (vitest/jest/node:test) + language-agnostic assertion fallback. Live-verified on node:test.
> - **Multi-language PageRank** (`f4f7a5d`, `270c86e`) — cross-language import graph (Python/Go/Rust/JS-TS/Java, + tsconfig `@/` path aliases) so central files surface in non-Python repos.
> - **Adversarial review** (35-agent workflow) found **30 verified issues; 24 fixed** (`9069763`) — Go-generics + a real ReDoS in the panic-frame regex, test-file detection by naming convention (not the "test" substring), unittest/assert-helper filtering, Rust grouped/crate-only imports, commented-import stripping, cache-invalidation-on-delete, Python-repo-with-package.json misroute. The ~6 deferred are perf micro-opts + rare edge cases. **679 tests green.**
>
> Honest scope: this strengthens localization on *hard* non-Python bugs. The two live resolve runs (easy 1-line bugs) didn't exercise it — the SWE-bench-comparable resolve-rate (run `evals/run_resolve_eval.py`) remains the real parity proof.
>
> ---
>
> ✅ **Reconciled against code 2026-06-13.** A direct audit of `orchestrator/` found the overwhelming majority of the small + medium items below **already implemented** — episodic failure memory, minimal-patch retry, acceptance-criteria checklist, post-worker test runner, caller hints, diff chunking, confidence scoring, two-pass oracle, entity-level TLDR pruning, all four hook items, and more (many cite their source gap in-code). **Do not build from the lists below without re-grepping first — they predate the audit.**
>
> **Final dispositions after deep study (2026-06-14, 4 parallel study agents + code review):**
> | Item | Source | Disposition |
> |------|--------|-------------|
> | Constitutional check vs CLAUDE.md | Reflection §G4 | ✅ **DONE** (a56d921 + 7d50b0c) — CLAUDE.md "Code Rules" injected into oracle quality + chunked passes; wired in both `_run_oracle_gate` and `oracle_cli.py`. |
> | Reproduction-test filter | Agentless §6B | ✅ **DONE** (601bd9b + 7d50b0c) — Clade already *generated* a confirmed-failing repro then threw it away; now persisted (task-id namespaced) + re-run post-fix, result feeds oracle evidence, hard-block behind `repro_test_gate`. |
> | Split retrieve(P1)/patch(P2) | AutoCodeRover | ❌ **SKIP different-not-deficient** — soft two-phase directive already injected (`worker_taskfile.py:269`); hard process-split forces context re-hydration the native single-context loop avoids. |
> | Localize→Repair→Validate phases | Agentless | ❌ **SKIP different-not-deficient** — localize + validate already deterministic phases; making *repair* non-agentic discards the native navigate/edit/verify loop (Agentless's split only existed to stop weak models distracting themselves). |
> | 7 callable AST search APIs | AutoCodeRover | ❌ **SKIP already-equivalent** — `clade_search_class/method/code` exist + wired (`mcp_server.py:337`); the residual 4 are file-scoped variants subsumed by native Grep/Read-with-path. |
> | Embedding semantic index (FAISS+Voyage) | Moatless | ❌ **SKIP different-not-deficient** — paid API + doubled deps + stale-on-every-commit for negligible gain at <500-file scale (doc's own words: "overkill"); 3/4 search actions already exist as tools. |
> | SBFL / Ochiai pre-pass | AutoCodeRover | ✅ **ALREADY-DONE** — `_sbfl_prepass` (traceback-frequency proxy, `worker_tldr.py:659`); prior grep was a false negative. |
> | SWE-bench eval harness | Moatless | ❌ **SKIP different-not-deficient** — Clade-shaped eval already exists (`evals/run_oracle_eval.py`); SWE-bench measures the wrong thing for a general loop tool. |
>
> **Net: of 7 studied items, 2 were genuinely deficient and are now built; 5 were already-done or different-not-deficient.** Newly-found gaps (separate from this cluster) — all now resolved:
> - ✅ **`test-baseline.json` swarm race** — FIXED (be1e980): namespaced to `test-baseline-{task_id}.json`, same pattern as the repro filter.
> - ✅ **`_sbfl_prepass` had no unit test** — ADDED (94a77ab); the test caught a real bug (traceback regex matched newlines → suspect-ranking corrupted across keys), fixed in the same commit.
> - ❌ **Parallel patch-sampling + majority-vote re-rank** (Agentless Opp. C) — **SKIP, different-not-deficient + cost.** Agentless sampled 40 patches for a one-shot benchmark with a weak base model maximizing pass@1. Clade has a strong base model that already *iterates* (reflection retry w/ episodic memory + minimal-patch targeting) and *verifies* (oracle gate → requeue, repro-test filter) — covering sampling's core benefit (escaping one bad attempt) without the N× per-task token cost. `swarm.py` is a worker-pool manager, not a candidate sampler. Revisit only if we observe tasks where sequential iteration *plateaus* on the same wrong approach — then a diverse multi-angle attempt (judge-panel pattern) is the lever, as an opt-in for hard tasks, not a default.

The lists below are the **pre-audit** backlog, kept for provenance. Cheapest first; re-grep each before building.

### 🟢 Small (cheap wins — start here), grouped by sub-theme

**Reflection / retry**
- ⭐ **[Reflection]** Episodic failure memory — a "Failure Analysis" block (what was tried / why it failed / what to change) in the retry prompt, haiku-generated from lint+oracle output. *Flagged highest-value-smallest-effort.* → `worker.py`.
- **[Reflection]** Minimal-patch reflection — parse lint for `file:line`, then `--continue` with "fix this specific error only, change nothing else." Stops needless full rewrites.
- **[Reflection]** Spec-driven acceptance-criteria checklist — extract "Acceptance Criteria"/"Definition of Done" from pre-hydrated issues, append to the task file. → `_pre_hydrate`.

**Fault localization / retrieval**
- **[AutoCodeRover]** Patch-validation retry budget — retry only the patch-gen LLM call (≤3×), not the whole subprocess. → `worker.py`.
- **[AutoCodeRover]** Explicit exploration cap + LLM "sufficient context" signal before patching (caps at 10 rounds).
- **[Moatless]** Two-phase search-then-identify — secondary haiku distills large result sets before injection. → `worker_tldr.py`.
- **[Moatless]** StringReplace edit-validation discipline (uniqueness + line-number stripping) in the worker **system prompt** — no code change.
- **[Sweep]** Post-worker functional test runner — `test_cmd` in orchestrator config, run after commit, feed failures into retry.
- **[Sweep]** Call-site dependency hints — grep callers of changed functions → "if you change X, also update these." Plain Bash.

**Oracle / PR review**
- **[Qodo]** Diff chunking for diffs >3000 chars — prevents truncated large refactors from auto-approving. → `_oracle_review`.
- **[Qodo]** Confidence-scored findings (high/medium/low per dimension) so the worker fixes high-confidence first.

**Hooks**
- **[Claude-hooks]** Async PostToolUse — `async:true` on formatting/notification hooks to kill per-edit latency (verify current flag).
- **[Claude-hooks]** Input rewriting (`git push -f` → `--force-with-lease`) via `updatedInput` instead of a hard block.
- **[Claude-hooks]** Matcher `if` to skip `pre-tool-guardian.sh` on safe Bash calls.
- **[Claude-hooks]** Persistent allow-rules via `updatedPermissions` to stop reprompting known-safe patterns.

### 🟡 Medium
- **[Agentless]** Hierarchical localization as **structured JSON** ("suspect files→classes→lines") before repair.
- **[Agentless]** Patch sampling + majority-vote re-ranking (N haiku candidates, pick via oracle).
- **[Agentless]** Reproduction-test generation as a patch filter — *highest fix-quality lever in the cluster.* → `worker.py` verify.
- **[AutoCodeRover]** Split context-retrieval (Phase 1) from patch-gen (Phase 2) — freeze context before patching.
- **[AutoCodeRover]** Method-granularity search (full bodies ±3 lines) vs signature-only TLDR.
- **[Moatless]** Span-level FileContext with per-span token budgeting + eviction.
- **[Moatless]** Typed search actions (FindClass/FindFunction/SemanticSearch) in worker system prompt.
- **[Moatless]** `max_tokens_per_worker` budget — orchestrator doesn't observe worker token usage. → `config.py`.
- **[Sweep]** Entity-level TLDR pruning — filter TLDR to issue-relevant entities (3-5× less noise).
- **[Sweep]** Hybrid context retrieval — keyword grep + structural haiku in `_localize_tldr_for_task`.
- **[Qodo + Reflection]** Per-finding / per-dimension targeted fixes — `findings:[{dimension,severity,fix_suggestion}]`; worker applies in order. *(These two overlap — build once.)*
- **[Qodo]** Two-pass oracle — spec-adherence check then quality/bug check, reconciled.
- **[Reflection]** Constitutional check after generation — haiku validates the diff against CLAUDE.md "Code Rules" before commit.

### 🔴 Large (architectural)
- **[Agentless]** Localize→Repair→Validate as explicit first-class phases (we run one end-to-end worker pass).
- **[AutoCodeRover]** Structured AST search APIs exposed to the agent (7 callable tools).
- **[AutoCodeRover]** Spectrum-based fault localization (SBFL / Ochiai scores) as a pre-pass hint.
- **[Moatless]** Embedding-based semantic search index (FAISS + tree-sitter + Voyage).
- **[Moatless]** SWE-bench evaluation harness (no benchmark harness today → can't measure worker quality).

### 🔵 Low (deprioritized)
- **[Qodo]** PR-review audience differentiation (author vs reviewer comments) — author flagged low priority for autonomous flows.

### ⚪ Untagged (need a sizing pass)
*Many cluster into the themes above — Aider reflection → reflection theme, OpenHands condensers → context-compression, Kiro stop hook → hooks.*
- **[Aider]** multi-cycle reflection loop · L1/L2/L3 ChatChunks layering · PageRank `/map` · tree-sitter indexing · adaptive repo-map sizing
- **[Kiro]** source-traced TODOs (`_From: GOALS.md §X.Y`) · conditional CLAUDE.md inclusion by file type · enhanced stop hook (security/spec/coverage) · VERIFY.md invariants · worker-scoped steering files
- **[OpenHands]** EventStream replayable state (fault tolerance) · structured condenser strategies
- **[Composio]** PR-review reaction system (→ `github_sync.py`) · activity detection via Claude JSONL
- **[LangGraph]** interrupt() human-in-loop breakpoints · Send API map-reduce dispatch

## Research backlog — watch-list entries not yet deep-dived

✅ **Empty as of 2026-06-18.** The 6 frontier sources that previously lived here were all deep-dived this sweep — see the [Frontier sources](#frontier-sources-studied-2026-06-18--cleared-the-research-backlog) table above:

- ✅ **Anthropic "Effective harnesses for long-running agents"** (Tier 1) → [doc](2026-06-18-anthropic-effective-harnesses.md) · 0 gaps — iteration-start health check now built.
- ✅ **Sonar Foundation Agent** → [doc](2026-06-18-sonar-foundation-agent.md) · 0 gaps — endorses Clade's iterating-loop design.
- ✅ **SST opencode** → [doc](2026-06-18-sst-opencode.md) · 0 gaps — read-only judge hardening now wired.
- ✅ **Geoffrey Huntley — Ralph/CURSED** → [doc](2026-06-18-huntley-ralph-cursed.md) · 0 gaps — confirms Ralph ≈ /loop.
- ✅ **12-Factor Agents** → [doc](2026-06-18-12-factor-agents.md) · 0 gaps — 11/12 + bonus covered.
- ✅ **Agent Fingerprint study** → [doc](2026-06-18-agent-fingerprint.md) · 0 gaps — commit-type bug fixed + test-inclusion signal built.

New frontier candidates land on the [watch-list](../who-to-learn-from.md); pull one here when it's worth a `/deep-research`.

## How to use this for a study session

1. Open the [theme view](#where-were-weakest-theme-view) → pick the hottest theme you have appetite for (default: **fault localization**).
2. Read the relevant deep-dive(s) for that theme.
3. Pull one item from the [backlog](#open-gap-backlog-by-effort) — prefer 🟢 small for a first win.
4. Apply the **"different ≠ deficient"** gate ([watch-list](../who-to-learn-from.md#how-we-vet-what-we-absorb)) — confirm it's a real deficit before building.
5. Build it (reversible — commit small), update the deep-dive's frontmatter (`needs_work_items` → `integrated_items`), then refresh this index's counts + `Last reviewed`.
