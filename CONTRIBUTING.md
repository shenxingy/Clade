# Contributing to Clade

Thanks for contributing. Focused reports, documentation, tests, and small
workflow improvements are welcome.

## Ways to Contribute

Contributions aren't just code:

- **Bug reports** — reproducible reports with logs are extremely valuable
- **Documentation** — fix typos, clarify confusing sections, add examples
- **Issue triage** — help confirm and reproduce reported bugs
- **Testing** — try features on different OS/shell combos, report edge cases
- **Features** — new hooks, skills, agents, or workflow improvements

## Local Setup

```bash
# 1. Fork and clone
git clone https://github.com/YOUR_USERNAME/clade.git
cd clade

# 2. Work from a branch and validate without changing your personal install.
git checkout -b docs/your-change
python3 configs/scripts/regen-codex-plugin.py --check
python3 configs/scripts/validate-skills.py configs/skills --quiet
```

**Requirements:** Python 3.10+ for the orchestrator and MCP package; `jq` is
needed when testing the Claude settings merge. The authoritative full test and
syntax commands are in [CI gates](docs/ci-gates.md), and
`python3 configs/scripts/ci-local.py` runs all of them; setup and surface checks
are in [Getting started](docs/getting-started.md).

**Test your changes:** Run the focused checks first, then the relevant tests.
Only deploy to `~/.claude/` in an isolated test profile or on a machine where
you have reviewed the installer output; never use a real user's credentials or
state as test fixtures. For behavior that depends on a fresh agent session,
record that limitation in the PR.

## Commit Format

We use [Conventional Commits](https://www.conventionalcommits.org/):

```
feat: add retry support to run-tasks.sh
fix: prevent double-firing of correction-detector on short messages
docs: clarify /batch-tasks --parallel usage in README
refactor: extract model detection logic into shared function
test: add unit tests for loop convergence logic
chore: bump orchestrator dependencies
```

**For parallel agent sessions**, use the `committer` script instead of `git add .` to avoid staging conflicts:

```bash
~/.local/bin/committer "feat: your message" file1.sh file2.py
```

`committer` is installed by `./install.sh`. It stages only named files, preventing parallel agents from accidentally staging each other's work. While a merge, cherry-pick, revert, rebase or `git am` is stopped, it keeps the index that operation staged and adds the named files to it, so the commit holds the whole result. After committing it pushes only to the remote branch with the same name as your local branch, so a branch started from `origin/main` is committed but never pushed onto `main`. The remote's default branch itself is committed but not pushed unless you pass `--push-default` or set `git config clade.pushDefault true`; committer prints the push command instead. A branch with an open pull request is pushed only when `ci-local.py` has passed that exact head (its record, which every run saves under `.git/clade-gate/`), because the push starts the PR's hosted CI; otherwise committer commits, holds the push and says how to gate it, and `--push-ungated` (or `CLADE_PUSH_UNGATED=1`) pushes it anyway. Pass `--no-push` to skip the push everywhere.

## PR Process

1. Fork the repo and create a branch: `git checkout -b feat/your-feature`
2. Make your changes following the code style
3. Verify syntax: `bash -n configs/hooks/your-hook.sh`
4. Commit with Conventional Commits format
5. Open a PR against `main`
6. A maintainer will review the scope, evidence, and compatibility before deciding
   whether to merge

Merge strategy follows the PR's actual history semantics. A single verified
commit is normally rebased; curated independently useful commits may be
rebased; disposable checkpoint/fixup history may be squashed; and merge commits
are reserved for stacks or cases where the PR boundary/topology must remain
visible. Multi-commit PRs must not be auto-squashed without inspecting those
commits.

## Good First Issues

Look for issues labeled [`good first issue`](https://github.com/shenxingy/clade/labels/good%20first%20issue) — these are well-scoped and have clear acceptance criteria.

Good areas for first contributions:
- Adding language support to an existing hook (e.g., adding Zig/Julia detection to `post-edit-check.sh`)
- Improving error messages in shell scripts
- Documentation improvements
- New skill prompts in `configs/skills/`

## Architecture Overview

The kit has two layers:

### CLI Layer (`configs/`)

Shell-based hooks and scripts that run on every Claude Code event:

```
configs/hooks/         # Event-driven shell scripts (SessionStart, PreToolUse, etc.)
configs/scripts/       # Task runners called by /batch-tasks
configs/skills/        # Slash command prompts (Markdown files)
configs/agents/        # Sub-agent definitions (frontmatter + prompt)
```

Hooks are registered in `configs/settings-hooks.json` and merged into `~/.claude/settings.json` by `install.sh`.

### GUI Layer (`orchestrator/`)

A FastAPI + vanilla JS web UI for parallel agent orchestration:

```
orchestrator/server.py      # FastAPI backend (PTY management, SQLite task queue)
orchestrator/web/src/       # Vite + React + TypeScript source
orchestrator/web/index.html # Vite entry shell — the build input, never served
orchestrator/web/dist/      # The ONLY servable root; /web is 503 until it exists
orchestrator/start.sh       # Launch script (builds dist/ on first run)
```

Build it by hand with `cd orchestrator/web && npm ci && npm run build`.

**This layer is dormant** — see `docs/layers.json`. The owner works entirely in
the terminal, so the server and its UI are kept building and green but are not
in use. Nothing here is deleted, and a finding here weighs less than one on the
terminal path.

For deeper context, see:
- [`docs/orchestrator-architecture.md`](docs/orchestrator-architecture.md) — the orchestrator's import DAG and key files
- [`docs/research/2026-04-07-claude-hooks.md`](docs/research/2026-04-07-claude-hooks.md) — Claude Code hook system design and patterns
- [`docs/reference/hooks.md`](docs/reference/hooks.md) — current hook reference
- [`docs/reference/batch-tasks.md`](docs/reference/batch-tasks.md) — current batch execution reference

## Getting Help

- **Questions** → [GitHub Discussions](https://github.com/shenxingy/clade/discussions)
- **Bugs** → [Open an issue](https://github.com/shenxingy/clade/issues/new/choose) using the Bug Report template
- **Security** → See [SECURITY.md](SECURITY.md)

## Labels Reference

When triaging issues, maintainers use these labels:

| Label | Color | Meaning |
|-------|-------|---------|
| `good first issue` | `#7057ff` | Well-scoped, low complexity |
| `help wanted` | `#008672` | Extra attention needed |
| `triage` | `#e4e669` | Needs reproduction/confirmation |
| `enhancement` | `#a2eeef` | New feature or improvement |
| `documentation` | `#0075ca` | Docs-only change |
| `blocked` | `#B60205` | Waiting on external dependency |
