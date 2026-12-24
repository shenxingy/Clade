**English** | [中文](https://github.com/shenxingy/Clade/blob/main/mcp-package/README.zh-CN.md)

# clade-mcp 0.3.1

**Use Clade workflows from the MCP client you already use.** Connect the bridge,
choose an authenticated Claude or Codex CLI, and start by discovering its tools.
The bridge runs workflow prompts in your repository; it is not a hosted agent service.

[Connect a client](#quick-start) · [Runtime boundaries](#runtime-selection) ·
[Help and updates](#help-and-updates)

> **Experimental bridge.** Review the selected runtime's permissions before executing a task.

<picture>
  <source media="(max-width: 600px)" srcset="https://raw.githubusercontent.com/shenxingy/Clade/a2bfe93879e95616905bdb882acb4ed4ea94bbca/assets/mcp-bridge-mobile.svg">
  <img src="https://raw.githubusercontent.com/shenxingy/Clade/a2bfe93879e95616905bdb882acb4ed4ea94bbca/assets/mcp-bridge.svg" alt="A workflow tool call goes from your MCP client through clade-mcp to the selected agent CLI, which runs in the server's launch directory" width="900">
</picture>

*Task execution diagram. Discovery with `clade_list_skills` does not run a coding task.*

## Contents

- [Quick Start](#quick-start)
- [Runtime Selection](#runtime-selection)
- [Available Skills (36)](#available-skills-36)
- [How It Works](#how-it-works)
- [Full Clade Framework](#full-clade-framework)
- [Help and updates](#help-and-updates)
- [License](#license)


## Quick Start

Add the JSON below to your MCP client's configuration. It requires `uv` and an
installed, authenticated agent CLI on the client's `PATH`. Set the server's
launch working directory to your intended repository: the server uses its own
current directory rather than negotiating a client workspace. After connecting,
call `clade_list_skills` to inspect the selected runtime without executing a task.

The Claude runtime passes `--dangerously-skip-permissions`; use it with isolation
you control. A client approval dialog does not sandbox that subprocess. Codex
defaults to `workspace-write`; the Codex configuration below selects it explicitly.
See [Runtime Selection](#runtime-selection) for defaults and bypass options.

### Claude runtime

Add to your MCP configuration:

```json
{
  "mcpServers": {
    "clade": {
      "command": "uvx",
      "args": ["clade-mcp"]
    }
  }
}
```

### Codex runtime

```json
{
  "mcpServers": {
    "clade": {
      "command": "uvx",
      "args": ["clade-mcp"],
      "env": { "CLADE_RUNTIME": "codex" }
    }
  }
}
```

Use either configuration in Claude Desktop, Cursor, Windsurf, or another MCP
client. Do not mount this server inside Codex when the native Clade plugin is
enabled, or inside Claude Code when the full Clade framework is installed; both
already load Clade workflows directly.

### Install manually

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade clade-mcp
clade-mcp  # starts the stdio server and waits for a client
```

## Runtime Selection

- **Python 3.10+**
- At least one supported agent CLI installed and authenticated

| Variable | Default | Values and behavior |
|----------|---------|---------------------|
| `CLADE_RUNTIME` | `claude` | `claude` executes with `claude -p`; `codex` uses `codex exec --json`; `auto` prefers Claude when installed, otherwise Codex |
| `CLADE_CODEX_SANDBOX` | `workspace-write` | `read-only`, `workspace-write`, or `danger-full-access` |
| `CLADE_CODEX_BYPASS_PERMISSIONS` | unset | Set to `1` only inside an externally isolated environment |

The **Codex** permission bypass takes precedence over its sandbox setting and passes
Codex's `--dangerously-bypass-approvals-and-sandbox` flag. It is intentionally
never enabled by default; the Claude runtime behavior is described above.

## Available Skills (36)

| Skill | Description |
|-------|-------------|
| **commit** | Repository-adaptive checkpoint commits, splitting changes by module; publishing stays separately authorized |
| **compute** | Profile and schedule large CPU/GPU batches with local staging, bounded queues and verified recovery |
| **create-pr** | Publish or update one exact-SHA pull request |
| **delivery** | Run the full checkpoint, review, integration, and cleanup workflow |
| **loop** | Clade goal-driven Blueprint loop (NOT the CC built-in interval poller) |
| **review** | Coverage-driven VERIFY.md review (NOT a PR review — use review-pr) |
| **review-pr** | AI-powered PR code review with structured feedback |
| **investigate** | Root cause analysis — no fix without confirmed hypothesis |
| **incident** | Incident response — diagnose, postmortem, follow-up tasks |
| **cso** | Security audit (OWASP + STRIDE) |
| **map** | Generate ARCHITECTURE.md with Mermaid diagrams |
| **research** | Deep research on a topic with web search |
| **batch-tasks** | Execute TODO steps via unattended sessions |
| **handoff** | Save session state for context relay between agents |
| **pickup** | Resume from a previous handoff |
| **start** | Autonomous session launcher |
| **verify** | Verify project behavior anchors (compile, test, lint) |
| **sync** | End-of-session doc sync (TODO.md, PROGRESS.md) |
| **document-release** | Post-ship documentation sync |
| **brief** | Morning briefing — overnight activity, costs, next steps |
| **retro** | Engineering retrospective from git history |
| **next** | "What's next?" — fast 1-shot recommendation by default; `/next deep` for multi-round interview |
| **orchestrate** | Decompose goals into tasks for worker execution |
| **frontend-design** | Create production-grade frontend interfaces |
| **audit** | Audit correction rules meta-file (NOT a domain audit — use seo-audit/blog-audit/ads-audit) |
| **merge-pr** | Merge the exact reviewed PR under repository policy, then clean up |
| **worktree** | Create git worktrees for parallel sessions |
| **pipeline** | Check health of background pipelines |
| **provider** | Switch LLM provider |
| **slt** | Toggle statusline display mode |
| **model-research** | Research latest Claude models |
| **minimax-usage** | Check API usage quota |
| **poke** | Heartbeat after esc — 3-line status, continue if progressing |
| **status** | Session dashboard — background agents, loops, worktrees, unpushed commits |
| **go** | Execute the recommendation from your most recent A/B/C option set |
| **tasks** | Shared Beads-backed task planning, binding, sessions, snapshots, and guarded handoffs |

## How It Works

1. On startup, the server loads all bundled skill definitions
2. Each skill is registered as an MCP tool with auto-generated JSON Schema
3. When a tool is called, the skill prompt is executed by the selected runtime in your project directory
4. Results are returned through the MCP protocol

Skills from `~/.claude/skills/` (installed by the legacy full framework) are also loaded and merged. Native Codex users should prefer the Clade plugin rather than mounting this MCP server inside Codex.

## Full Clade Framework

This MCP server is one part of Clade. The full framework includes:

- **150 skills** — coding, research, SEO, content, paid ads, and email workflows
- **38 hooks** — safety guardian, correction learning, type-checking, session context
- **46 shell scripts + 101 Python utilities** — commits, loops, parallel tasks, health scanning
- **40 agents** — code, security, compliance, marketing, research, and verification specialists
- **Native Codex plugin** — 32 core workflows, usage visibility, and lifecycle safety hooks
- **Orchestrator** — FastAPI web UI with task queue, worker pool, GitHub sync

Install the full framework:

```bash
git clone https://github.com/shenxingy/clade.git
cd clade && ./install.sh
```

## Help and updates

For setup problems, report the selected runtime, client, working directory, and
error text in [Clade Discussions](https://github.com/shenxingy/Clade/discussions).
Keep credentials and private source out of reports. Start with `clade_list_skills`:
it should return the catalog and selected runtime before you attempt a workflow.

Manual installs update with `python -m pip install --upgrade clade-mcp` in the
active virtual environment. See the [changelog](https://github.com/shenxingy/Clade/blob/main/CHANGELOG.md)
for release details. The source map is `src/clade_mcp/server.py` (tools),
`src/clade_mcp/runtime.py` (agent execution), and `skills/` (generated prompts).
Edit canonical prompts in Clade's `configs/skills/`, then regenerate the bundle.

## License

MIT

See the project [changelog](https://github.com/shenxingy/Clade/blob/main/CHANGELOG.md)
for release and upgrade details.
