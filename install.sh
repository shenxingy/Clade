#!/usr/bin/env bash
# install.sh — Deploy Claude Code and Codex customizations to user config dirs.
#
# Idempotent: safe to run multiple times.
# Does NOT overwrite user data (corrections/rules.md, corrections/history.jsonl).
# Merges hooks into existing settings.json without losing other fields.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Cross-platform sha256 (Linux: sha256sum, macOS: shasum -a 256)
if command -v sha256sum &>/dev/null; then
  _SHA256=(sha256sum)
else
  _SHA256=(shasum -a 256)
fi
CLAUDE_DIR="$HOME/.claude"
CODEX_DIR="$HOME/.codex"

# Python resolution: on Windows, `python3` resolves to the Microsoft Store
# stub — it EXISTS on PATH but exits "Permission denied", so `command -v`
# alone is not enough. Probe with an actual run; real Windows installs ship
# `python`, not `python3`.
PYTHON=""
if python3 -c pass &>/dev/null; then
  PYTHON="python3"
elif python -c pass &>/dev/null; then
  PYTHON="python"
fi

echo "Installing Claude Code customizations..."
echo "Source: $SCRIPT_DIR"
echo "Target: $CLAUDE_DIR"
echo ""

# ─── 1. Create directories ───────────────────────────────────────────

echo "Creating directories..."
mkdir -p "$CLAUDE_DIR"/{hooks/lib,agents,skills,scripts,corrections,commands,templates,rules}
mkdir -p "$CODEX_DIR/agents"

# ─── 2. Copy hooks (chmod +x) ────────────────────────────────────────

echo "Installing hooks..."
cp "$SCRIPT_DIR/configs/hooks/"*.sh "$CLAUDE_DIR/hooks/"
chmod +x "$CLAUDE_DIR/hooks/"*.sh
echo "  Installed: $(ls "$SCRIPT_DIR/configs/hooks/"*.sh | xargs -I{} basename {} | tr '\n' ' ')"

# Copy hook libraries
if [[ -d "$SCRIPT_DIR/configs/hooks/lib" ]]; then
  cp "$SCRIPT_DIR/configs/hooks/lib/"*.sh "$CLAUDE_DIR/hooks/lib/"
  echo "  Installed lib: $(ls "$SCRIPT_DIR/configs/hooks/lib/"*.sh | xargs -I{} basename {} | tr '\n' ' ')"
fi

# ─── 3. Copy agents ──────────────────────────────────────────────────

echo "Installing agents..."
cp "$SCRIPT_DIR/configs/agents/"*.md "$CLAUDE_DIR/agents/"
echo "  Installed: $(ls "$SCRIPT_DIR/configs/agents/"*.md | xargs -I{} basename {} | tr '\n' ' ')"

echo "Installing Codex agents..."
cp "$SCRIPT_DIR/configs/codex-agents/"*.toml "$CODEX_DIR/agents/"
echo "  Installed: $(ls "$SCRIPT_DIR/configs/codex-agents/"*.toml | xargs -I{} basename {} | tr '\n' ' ')"
# A Codex profile (CODEX_HOME=~/.codex-profiles/<name>) reads its own agents/
# and hooks.json, never ~/.codex's. One linked into ~/.codex gets what is written
# there; one holding its own kept whatever it was copied with, and one holding
# none ran without them (measured 2026-11-26: a profile in daily use held a
# 2026-09-20 clade_cheap_worker.toml and none of the ten hook wirings below).
# _codex_profile_entry PROFILE NAME TYPE succeeds when Clade writes NAME there:
# it is a TYPE (-f or -d) of the profile's own, or it is absent from a directory
# Codex has used as its home (config.toml or auth.json), where it is created as
# ~/.codex's is. A link is never written through, and an empty directory is not
# a profile.
_codex_profile_entry() {
  local entry="$1/$2"
  [[ ! -L "$entry" ]] || return 1
  if [[ -e "$entry" ]]; then test "$3" "$entry"; return; fi
  [[ -e "$1/config.toml" || -e "$1/auth.json" ]]
}
# A profile Clade cannot write (another account's, read-only) is warned about,
# never allowed to stop the install halfway.
for _codex_profile in "$HOME/.codex-profiles/"*/; do
  _codex_profile_entry "${_codex_profile%/}" agents -d || continue
  if mkdir -p "${_codex_profile}agents" 2>/dev/null \
      && cp "$SCRIPT_DIR/configs/codex-agents/"*.toml "${_codex_profile}agents/" 2>/dev/null; then
    echo "  Installed Clade's Codex agents in ${_codex_profile}agents"
  else
    echo "  ${_codex_profile}agents: WARNING: Clade's Codex agents not installed (cannot write there)"
  fi
done

# Merge the Clade-managed adaptive-delegation block without replacing any
# user-authored global Codex instructions.
CODEX_AGENTS="$CODEX_DIR/AGENTS.md"
CODEX_BEGIN='<!-- BEGIN CLADE ADAPTIVE DELEGATION -->'
CODEX_END='<!-- END CLADE ADAPTIVE DELEGATION -->'
_merge_codex_block() {
  local target="$1" tmp
  tmp="$(mktemp)"
  if [[ -f "$target" ]]; then
    local b_count e_count
    b_count=$(grep -Fxc "$CODEX_BEGIN" "$target" || true)
    e_count=$(grep -Fxc "$CODEX_END" "$target" || true)
    if [[ "$b_count" -eq 1 && "$e_count" -eq 1 ]]; then
      awk -v begin="$CODEX_BEGIN" -v end="$CODEX_END" '
        $0 == begin { skip=1; next }
        $0 == end { skip=0; next }
        !skip { print }
      ' "$target" > "$tmp"
    else
      # Malformed/user-authored marker text must never cause content loss.
      cat "$target" > "$tmp"
    fi
  fi
  {
    cat "$tmp"
    [[ ! -s "$tmp" ]] || printf '\n'
    printf '%s\n' "$CODEX_BEGIN"
    cat "$SCRIPT_DIR/configs/CODEX_AGENTS.md"
    printf '%s\n' "$CODEX_END"
  } > "$target"
  rm -f "$tmp"
}
_merge_codex_block "$CODEX_AGENTS"

# A Codex profile (CODEX_HOME=~/.codex-profiles/<name>, the per-account switch
# in the owner's shell) reads its OWN AGENTS.md. One linked to ~/.codex/AGENTS.md
# got the block above; one holding its own file never did, and kept the block
# from whenever it was copied (measured 2026-11-23: a profile in daily use still
# had the 2026-11-04 block). Refresh the block in each such file. A profile with
# no AGENTS.md is left alone: creating instruction files in it is the user's call.
for _codex_profile_agents in "$HOME/.codex-profiles/"*/AGENTS.md; do
  [[ -f "$_codex_profile_agents" && ! -L "$_codex_profile_agents" ]] || continue
  _merge_codex_block "$_codex_profile_agents"
  echo "  Refreshed the Clade block in $_codex_profile_agents"
done

# Codex resolves agent instructions first-filename-wins with NO merge:
# AGENTS.override.md is probed BEFORE AGENTS.md at home scope
# (codex-rs/codex-home/src/instructions/mod.rs:10) and at project scope
# (codex-rs/core/src/agents_md.rs:42), verified at rust-v0.153.4. An override
# sitting beside the file merged just above means Codex reads that instead and
# never sees a byte of the managed block — silently, because every other
# signal, this installer included, reports success.
#
# Report only, the same policy as the unowned-file sweep further down: this is
# the user's own global instruction file. Name the conflict, leave the file
# alone, and still write AGENTS.md so removing the override is the whole fix.
CODEX_OVERRIDE="$CODEX_DIR/AGENTS.override.md"
# -f as well as -s: `[[ -s dir ]]` is true for a directory, and Codex resolves
# a candidate only when its metadata says is_file(). A size test alone warns
# about a directory Codex would never read.
if [[ -f "$CODEX_OVERRIDE" && -s "$CODEX_OVERRIDE" ]]; then
  echo ""
  echo "WARNING: $CODEX_OVERRIDE shadows $CODEX_AGENTS"
  echo "  Codex resolves AGENTS.override.md before AGENTS.md at this scope and"
  echo "  does not merge the two, so the Clade managed block just written to"
  echo "  AGENTS.md will not load while that override file exists."
  echo "  Clade never deletes or moves it. To activate the block, copy it into"
  echo "  AGENTS.override.md or remove that file."
  echo ""
fi

# Codex 0.169.0 discovers <CODEX_HOME>/hooks.json and runs command strings via
# a login shell (rust-v0.169.0:codex-rs/hooks/src/engine/discovery.rs:390 and
# engine/command_runner.rs:444). Keep Clade's adapter out of Codex's own hooks/
# namespace, then append groups after all user groups so existing trust indices
# still address the same handlers. The plugin alone owns session-context and the
# destructive-Bash guardian; neither is wired again here.
echo "Installing Codex portable hooks..."
mkdir -p "$CODEX_DIR/clade-hooks"
cp "$SCRIPT_DIR/configs/codex-hooks/decision-to-codex.sh" "$CODEX_DIR/clade-hooks/"
chmod +x "$CODEX_DIR/clade-hooks/decision-to-codex.sh"
_codex_hooks_merge() {
  "$PYTHON" "$SCRIPT_DIR/configs/scripts/codex-hooks-merge.py" \
    --target "$1" \
    --adapter "$CODEX_DIR/clade-hooks/decision-to-codex.sh" \
    --claude-hooks "$CLAUDE_DIR/hooks" <<'EOF'
PreToolUse	^(Edit|Write)$	linter-config-guard.sh	5	sync
UserPromptSubmit		secret-scanner.sh	5	sync
UserPromptSubmit		correction-detector.sh	5	sync
PostToolUse	^(Edit|Write)$	edit-shadow-detector.sh	5	async
PreToolUse	^Bash$	revert-detector.sh	5	async
SessionStart	^(startup|clear|fork)$	session-baseline.sh	5	sync
SessionEnd		session-end-cleanup.sh	3	sync
Stop		stop-check.sh	10	sync
PostToolUse	^(Edit|Write)$	memory-sync.sh	10	async
PostToolUse	^Bash$	memory-sync.sh	10	async
EOF
}
CODEX_HOOK_COUNT=""
if [[ -z "$PYTHON" ]]; then
  echo "  WARNING: Codex hooks unchanged (no working Python); hooks.json was not written"
elif _codex_hook_output=$(_codex_hooks_merge "$CODEX_DIR/hooks.json"); then
  printf '  %s\n' "$_codex_hook_output"
  CODEX_HOOK_COUNT=$(printf '%s\n' "$_codex_hook_output" \
    | sed -n 's/^Codex hooks: \([0-9][0-9]*\) wired,.*/\1/p')
else
  echo "  WARNING: Codex hooks unchanged (merger failed); hooks.json was not written"
fi
# A profile reads <CODEX_HOME>/hooks.json, not the one above. Merge the same
# wirings, through the same adapter, into each profile's own hooks.json, or
# create it where the profile has none, by the rule of _codex_profile_entry
# (agents, above). Each is reported with its own /hooks review line; trust state
# is never touched. A hooks.json that is a link is left alone: one to
# ~/.codex/hooks.json already has them.
if [[ -n "$PYTHON" ]]; then
  for _codex_profile in "$HOME/.codex-profiles/"*/; do
    _codex_profile_entry "${_codex_profile%/}" hooks.json -f || continue
    _codex_profile_hooks="${_codex_profile}hooks.json"
    if _codex_hook_output=$(_codex_hooks_merge "$_codex_profile_hooks"); then
      printf '  %s: %s\n' "$_codex_profile_hooks" "$_codex_hook_output"
    else
      echo "  $_codex_profile_hooks: WARNING: Codex hooks unchanged (merger failed)"
    fi
  done
fi
unset _codex_hook_output _codex_profile _codex_profile_hooks

# Merge a Clade-managed block into an instruction file without ever touching
# content outside the markers. Same guarantees as the Codex merge above: a
# well-formed existing block is replaced in place; a file without the block
# is preserved verbatim and the block appended; malformed marker text (user
# content that happens to contain the marker line) never causes content loss.
AGENTS_BEGIN='<!-- BEGIN CLADE -->'
AGENTS_END='<!-- END CLADE -->'
_merge_managed_block() {
  local target="$1" begin="$2" end="$3" source="$4"
  local tmp; tmp="$(mktemp)"
  if [[ -f "$target" ]]; then
    local b_count e_count
    b_count=$(grep -Fxc "$begin" "$target" || true)
    e_count=$(grep -Fxc "$end" "$target" || true)
    if [[ "$b_count" -eq 1 && "$e_count" -eq 1 ]]; then
      # Strip the old block, then trim leading/trailing blank lines from the
      # remainder so the separator below is added exactly once — without the
      # trim, every re-run grows the file by one blank line and the sha drifts.
      awk -v begin="$begin" -v end="$end" '
        $0 == begin { skip=1; next }
        $0 == end { skip=0; next }
        !skip { lines[++n] = $0 }
        END {
          s = 1; e = n
          while (s <= e && lines[s] == "") s++
          while (e >= s && lines[e] == "") e--
          for (i = s; i <= e; i++) print lines[i]
        }
      ' "$target" > "$tmp"
    else
      cat "$target" > "$tmp"
    fi
  fi
  {
    cat "$tmp"
    [[ ! -s "$tmp" ]] || printf '\n'
    printf '%s\n' "$begin"
    cat "$source"
    printf '%s\n' "$end"
  } > "$target"
  rm -f "$tmp"
}

# ─── 4b. Install MCP Server ─────────────────────────────────────────────
_echo() { printf '%s\n' "$*"; }

# Install mcp package in orchestrator venv (if venv exists)
ORCH_VENV_PY="$SCRIPT_DIR/orchestrator/.venv/bin/python"
if [[ -x "$ORCH_VENV_PY" ]]; then
  "$ORCH_VENV_PY" -m pip install --quiet mcp 2>/dev/null && echo "  Installed: mcp (orchestrator venv)" || true
fi

# Copy MCP server script
if [[ -f "$SCRIPT_DIR/orchestrator/mcp_server.py" ]]; then
  cp "$SCRIPT_DIR/orchestrator/mcp_server.py" "$CLAUDE_DIR/scripts/mcp_server.py"
  chmod +x "$CLAUDE_DIR/scripts/mcp_server.py"
  echo "  Installed: MCP server (mcp_server.py)"
  echo ""
  echo "  MCP server — for EXTERNAL clients only (Cursor, Cline, Claude Desktop):"
  echo "    { \"mcpServers\": { \"clade\": { \"command\": \"python\", \"args\": [\"$CLAUDE_DIR/scripts/mcp_server.py\"] } } }"
  echo ""
  echo "  Do NOT register it inside Claude Code or Codex. Skills are already"
  echo "  native there; mounting this duplicates every one of them and spawns"
  echo "  nested agent sessions."
fi

# ─── 4. Mirror repo-managed skills; preserve unrelated user skills ─────

echo "Installing skills..."
for skill_dir in "$SCRIPT_DIR/configs/skills/"/*/; do
  skill_name=$(basename "$skill_dir")
  skill_target="$CLAUDE_DIR/skills/$skill_name"
  case "$skill_target" in
    "$CLAUDE_DIR"/skills/*) ;;
    *) echo "FATAL: unsafe skill target: $skill_target" >&2; exit 1 ;;
  esac
  rm -rf "$skill_target"
  mkdir -p "$skill_target"
  cp -r "$skill_dir". "$skill_target/"
  # Never deploy interpreter caches from a developer checkout. Python will
  # recreate valid bytecode for the installed source when useful.
  find "$skill_target" -type d -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
  find "$skill_target" -type f \( -name '*.pyc' -o -name '*.pyo' \) -delete 2>/dev/null || true
  echo "  Installed skill: $skill_name"
done

# Preflight: validate skill frontmatter (warn-only — CI is the hard gate)
if [[ -n "$PYTHON" ]]; then
  "$PYTHON" "$SCRIPT_DIR/configs/scripts/validate-skills.py" "$SCRIPT_DIR/configs/skills" --quiet \
    || echo "  WARNING: skill frontmatter validation failed (run configs/scripts/validate-skills.py --fix)"
fi

# Generate available_skills.md from installed SKILL.md files
# This file lists all skills with name + description for LLM auto-discovery.
# Uses the shared parser (skill_frontmatter.py — same one mcp_server.py and
# validate-skills.py use); the awk path is a python3-less fallback only.
echo "Generating available_skills.md..."
if [[ -n "$PYTHON" ]]; then
  "$PYTHON" "$SCRIPT_DIR/configs/scripts/skill_frontmatter.py" catalog "$CLAUDE_DIR/skills" \
    > "$CLAUDE_DIR/available_skills.md"
else
  {
    echo "# Available Skills"
    echo ""
    echo "These skills are installed. Use them by mentioning their name naturally."
    echo ""
    for skill_md in "$CLAUDE_DIR/skills/"*/SKILL.md; do
      [[ -f "$skill_md" ]] || continue
      name=$(awk '/^name:/{print $2}' "$skill_md" | tr -d '"' | tr -d "'")
      description=$(awk '/^description:/{print substr($0, index($0,$2))}' "$skill_md" | sed 's/^["'\''"]//;s/["'\''"]$//')
      # Accept both spellings: first-party skills use user_invocable, upstream-synced ones user-invokable
      user_invocable=$(awk '/^user_invocable:|^user-invokable:/{print $2}' "$skill_md" | tr -d '"' | tr -d "'")
      echo "## $name"
      echo "$description"
      if [[ "$user_invocable" == "true" ]]; then
        echo "(can be invoked with /$name)"
      fi
      echo ""
    done
  } > "$CLAUDE_DIR/available_skills.md"
fi
echo "  Generated: $CLAUDE_DIR/available_skills.md"

# Migration (2026-07-10): we used to copy available_skills.md into agents/
# hoping Claude Code would include it in the system prompt. It never did —
# agents/*.md without agent frontmatter are ignored, and native skill
# discovery already surfaces name/description/when_to_use. Remove stale copy.
rm -f "$CLAUDE_DIR/agents/available-skills.md"

# ─── 5. Copy scripts (chmod +x) ──────────────────────────────────────

echo "Installing scripts..."
cp "$SCRIPT_DIR/configs/scripts/"*.sh "$CLAUDE_DIR/scripts/"
chmod +x "$CLAUDE_DIR/scripts/"*.sh
# Also copy Python utility scripts
for f in "$SCRIPT_DIR/configs/scripts/"*.py; do
  [[ -f "$f" ]] && cp "$f" "$CLAUDE_DIR/scripts/" && chmod +x "$CLAUDE_DIR/scripts/$(basename "$f")"
done
echo "  Installed: $(ls "$SCRIPT_DIR/configs/scripts/"*.sh "$SCRIPT_DIR/configs/scripts/"*.py 2>/dev/null | xargs -I{} basename {} | tr '\n' ' ')"

# Explicit named install for design-lint.py: the frontend-design skill's
# completion checklist requires `design-lint html <artifact>` before
# reporting done, so its presence at this path is load-bearing, not
# incidental to the generic *.py sweep above. It imports design_lint_common.py
# and design_lint_source.py from beside itself; that sweep installs both.
if [[ -f "$SCRIPT_DIR/configs/scripts/design-lint.py" ]]; then
  cp "$SCRIPT_DIR/configs/scripts/design-lint.py" "$CLAUDE_DIR/scripts/design-lint.py"
  chmod +x "$CLAUDE_DIR/scripts/design-lint.py"
  echo "  Installed design-lint.py (frontend-design completion-checklist validator)"
fi

# Copy scripts/ subdirectories (e.g. seo/)
for sub_dir in "$SCRIPT_DIR/configs/scripts/"/*/; do
  [[ -d "$sub_dir" ]] || continue
  sub_name=$(basename "$sub_dir")
  [[ "$sub_name" == "__pycache__" ]] && continue
  mkdir -p "$CLAUDE_DIR/scripts/$sub_name"
  cp -r "$sub_dir"* "$CLAUDE_DIR/scripts/$sub_name/" 2>/dev/null || true
  find "$CLAUDE_DIR/scripts/$sub_name" -type d -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
  find "$CLAUDE_DIR/scripts/$sub_name" -type f \( -name '*.pyc' -o -name '*.pyo' \) -delete 2>/dev/null || true
  echo "  Installed scripts/$sub_name/: $(ls "$sub_dir" | wc -l | tr -d ' ') files"
done

# Deploy path-scoped rules. rule-injector.sh (PostToolUse Edit|Write and Bash)
# reads ~/.claude/rules/*.md and injects the bodies of the files whose `paths:`
# glob matches what is being edited or touched through the shell — so a rule
# that only matters for shell scripts reaches the session at the moment a shell
# script is written, instead of sitting in a 750-line CLAUDE.md that is read
# once at session start.
#
# This block is why it works at all. install.sh:29 has created ~/.claude/rules
# since the hook landed, nothing ever wrote into it, and the channel sat wired
# and EMPTY — a hook with no content, silent by design, indistinguishable from a
# hook that is working. Found 2026-09-17.
if [[ -d "$SCRIPT_DIR/configs/rules" ]]; then
  cp "$SCRIPT_DIR/configs/rules/"*.md "$CLAUDE_DIR/rules/" 2>/dev/null || true
  echo "  Installed rules/: $(ls "$SCRIPT_DIR/configs/rules/"*.md 2>/dev/null | wc -l | tr -d ' ') path-scoped rule files"
fi

# Deploy models.env (canonical model IDs)
if [[ -f "$SCRIPT_DIR/configs/models.env" ]]; then
  cp "$SCRIPT_DIR/configs/models.env" "$CLAUDE_DIR/models.env"
  echo "  Installed models.env (canonical model IDs)"
fi

# Deploy global CLAUDE.md (agent ground rules).
# Preserve learning-system sections appended locally by auto-audit.sh
# (## Cross-Project Rules) — a plain cp would clobber them on every install.
if [[ -f "$SCRIPT_DIR/configs/CLAUDE.md" ]]; then
  _XPR_TMP=""
  if [[ -f "$CLAUDE_DIR/CLAUDE.md" ]] && grep -q '^## Cross-Project Rules' "$CLAUDE_DIR/CLAUDE.md"; then
    _XPR_TMP=$(mktemp)
    awk '/^## Cross-Project Rules/{found=1} found' "$CLAUDE_DIR/CLAUDE.md" > "$_XPR_TMP"
  fi
  cp "$SCRIPT_DIR/configs/CLAUDE.md" "$CLAUDE_DIR/CLAUDE.md"
  if [[ -n "$_XPR_TMP" && -s "$_XPR_TMP" ]]; then
    printf '\n' >> "$CLAUDE_DIR/CLAUDE.md"
    cat "$_XPR_TMP" >> "$CLAUDE_DIR/CLAUDE.md"
    rm -f "$_XPR_TMP"
    echo "  Installed CLAUDE.md (agent ground rules; preserved Cross-Project Rules)"
  else
    echo "  Installed CLAUDE.md (agent ground rules)"
  fi
fi

# Deploy the vendor-neutral AGENTS.md ground rules (canonical source:
# configs/AGENTS.md). AGENTS.md is the open cross-vendor instruction
# standard, so this one text reaches the shared ~/.agents/AGENTS.md
# (OpenCode, Goose, and other AAIF-convention tools). The Kimi bridge below
# installs the adapted configs/KIMI_AGENTS.md instead. Merged as a marked
# block, never replacing user-authored instructions in those files.
mkdir -p "$HOME/.agents"
_merge_managed_block "$HOME/.agents/AGENTS.md" "$AGENTS_BEGIN" "$AGENTS_END" \
  "$SCRIPT_DIR/configs/AGENTS.md"
echo "  Installed ~/.agents/AGENTS.md (vendor-neutral ground rules)"

# ─── 6. Copy commands ────────────────────────────────────────────────

echo "Installing commands..."
if compgen -G "$SCRIPT_DIR/configs/commands/*.md" > /dev/null 2>&1; then
  cp "$SCRIPT_DIR/configs/commands/"*.md "$CLAUDE_DIR/commands/"
  echo "  Installed: $(ls "$SCRIPT_DIR/configs/commands/"*.md | xargs -I{} basename {} | tr '\n' ' ')"
else
  echo "  (no commands to install)"
fi

# ─── 6b. Symlink committer to ~/.local/bin (for PATH access) ─────────

if [[ -f "$CLAUDE_DIR/scripts/committer.sh" ]]; then
  mkdir -p "$HOME/.local/bin"
  ln -sf "$CLAUDE_DIR/scripts/committer.sh" "$HOME/.local/bin/committer"
  echo "  Symlinked committer → ~/.local/bin/committer"
  # Remind if ~/.local/bin is not in PATH
  if ! echo "$PATH" | grep -q "$HOME/.local/bin"; then
    echo "  WARNING: ~/.local/bin is not in your PATH."
    echo "  Add this to ~/.zshrc or ~/.bashrc:"
    echo '    export PATH="$HOME/.local/bin:$PATH"'
  fi
fi

if [[ -f "$CLAUDE_DIR/scripts/statusline-toggle.sh" ]]; then
  mkdir -p "$HOME/.local/bin"
  ln -sf "$CLAUDE_DIR/scripts/statusline-toggle.sh" "$HOME/.local/bin/slt"
  echo "  Symlinked statusline-toggle → ~/.local/bin/slt  (usage: slt to cycle modes)"
fi

if [[ -f "$CLAUDE_DIR/scripts/devmode.sh" ]]; then
  mkdir -p "$HOME/.local/bin"
  ln -sf "$CLAUDE_DIR/scripts/devmode.sh" "$HOME/.local/bin/devmode"
  chmod +x "$CLAUDE_DIR/scripts/devmode.sh"
  echo "  Symlinked devmode → ~/.local/bin/devmode  (usage: devmode [on|off|status])"
fi

# ─── 6c. Deploy templates ────────────────────────────────────────────

echo "Installing templates..."
if [[ -d "$SCRIPT_DIR/configs/templates" ]]; then
  cp -r "$SCRIPT_DIR/configs/templates/"* "$CLAUDE_DIR/templates/"
  echo "  Installed: $(ls "$SCRIPT_DIR/configs/templates/" | tr '\n' ' ')"
fi

# ─── 6c-2. Deploy output styles ──────────────────────────────────────
# Output styles are the one Claude Code primitive that edits the SYSTEM prompt
# rather than appending a user message, so they reach turns CLAUDE.md cannot.
# Copied by name, never mirrored: ~/.claude/output-styles/ is also where a user
# keeps their own, and this installer has no business deleting those.
# None is activated here — selection is the user's, via /config or the
# `outputStyle` setting.

echo "Installing output styles..."
if compgen -G "$SCRIPT_DIR/configs/output-styles/*.md" > /dev/null 2>&1; then
  mkdir -p "$CLAUDE_DIR/output-styles"
  cp "$SCRIPT_DIR/configs/output-styles/"*.md "$CLAUDE_DIR/output-styles/"
  echo "  Installed: $(ls "$SCRIPT_DIR/configs/output-styles/"*.md | xargs -I{} basename {} | tr '\n' ' ')"
  echo "  Activate with /config → Output style (none is enabled by default)"
else
  echo "  (no output styles to install)"
fi

# ─── 6d. Deploy + configure status line ──────────────────────────────

echo "Configuring status line..."
cp "$SCRIPT_DIR/configs/scripts/statusline-command.sh" "$CLAUDE_DIR/statusline-command.sh"
chmod +x "$CLAUDE_DIR/statusline-command.sh"
echo "  Installed statusline-command.sh"

# ─── 7. Initialize corrections (don't overwrite existing) ────────────

if [[ ! -f "$CLAUDE_DIR/corrections/rules.md" ]]; then
  echo "Initializing corrections/rules.md..."
  cp "$SCRIPT_DIR/templates/corrections/rules.md" "$CLAUDE_DIR/corrections/"
else
  echo "Corrections rules.md already exists — skipping"
fi

# Per-host counters, kept out of corrections/ (which may be a sync store). With
# counts still at the old path, correction-detector.sh carries them over.
if [[ ! -f "$CLAUDE_DIR/correction-stats.json" && ! -f "$CLAUDE_DIR/corrections/stats.json" ]]; then
  cp "$SCRIPT_DIR/templates/corrections/stats.json" "$CLAUDE_DIR/correction-stats.json"
fi

# ─── 7b. Deploy orchestrator-settings.example.json (reference copy) ──
# Always overwrites the .example file so it tracks _SETTINGS_DEFAULTS. That
# claim used to be false: this copies templates/orchestrator-settings.example.json,
# which was hand-maintained and had drifted to 33 of 75 keys (one of them no
# longer a setting). The template is now GENERATED by
# configs/scripts/regen-settings-example.py with a CI drift gate, so the copy
# really does track the defaults.
# The real ~/.claude/orchestrator-settings.json is left untouched — users
# copy keys they want to override out of the .example.
if [[ -f "$SCRIPT_DIR/templates/orchestrator-settings.example.json" ]]; then
  cp "$SCRIPT_DIR/templates/orchestrator-settings.example.json" \
     "$CLAUDE_DIR/orchestrator-settings.example.json"
  echo "  Installed orchestrator-settings.example.json (reference; copy keys to orchestrator-settings.json to override)"
fi

# ─── 8a. Windows (Git Bash) hook-command shim detection ──────────────
# On Unix, Claude Code expands ~ and runs hook commands via /bin/sh, so a bare
# "~/.claude/hooks/x.sh" works. On Windows the hook runs via cmd.exe, which can
# neither expand ~ nor execute a .sh — so every hook silently no-ops. Detect
# Git Bash (MSYS/MINGW) and, in §8 below, rewrite each command to run through
# bash.exe as `-c "exec ~/..."` (bash -c DOES expand ~; `bash ~/x.sh` would NOT,
# because the script-path argument is not tilde-expanded). Unix is unaffected.
HOOK_BASH=""
case "$(uname -s 2>/dev/null)" in
  MINGW*|MSYS*|CYGWIN*)
    if command -v cygpath &>/dev/null && command -v bash &>/dev/null; then
      HOOK_BASH="$(cygpath -w "$(command -v bash)" 2>/dev/null)"
    fi
    [[ -n "$HOOK_BASH" ]] && echo "  Windows/Git Bash detected — hooks will run via: $HOOK_BASH"
    ;;
esac

# ─── 8. Merge hooks into settings.json ───────────────────────────────

echo "Configuring settings.json..."

if ! command -v jq &>/dev/null; then
  echo "WARNING: jq not found. Cannot merge hooks into settings.json."
  echo "Please install jq and re-run, or manually copy hooks from configs/settings-hooks.json."
else
  HOOKS=$(jq '.hooks' "$SCRIPT_DIR/configs/settings-hooks.json")
  STATUSLINE='{"type":"command","command":"bash ~/.claude/statusline-command.sh"}'
  # statusLine.refreshInterval re-runs the status line every N seconds. Without
  # it the line runs only on events, and the Claude Code status line docs say
  # those "can go quiet when the main session is idle, for example while a
  # coordinator waits on background subagents" — exactly when the task-time
  # segment (task-eta.py) has something to say. Both paths below add it where
  # the user has not set one; a value the user set, or the template carries, wins.
  # It is added after the Git Bash rewrite, so Windows keeps it too.
  STATUSLINE_REFRESH=10
  SL_WITH_REFRESH='($sl + {refreshInterval: ((.statusLine | objects | .refreshInterval) // $slr)})'

  # Git Bash (Windows): rewrite every hook + statusLine command to run via
  # bash.exe so cmd.exe doesn't choke on bare "~/.claude/..." .sh commands (§8a).
  if [[ -n "$HOOK_BASH" ]]; then
    HOOKS=$(printf '%s' "$HOOKS" | jq --arg bash "$HOOK_BASH" '
      walk(
        if type == "object" and has("command") then
          .command |= ( (if startswith("bash ") then .[5:] else . end) as $i
                        | "\"\($bash)\" -c \"exec \($i)\"" )
        else . end
      )')
    STATUSLINE=$(jq -n --arg bash "$HOOK_BASH" \
      '{type:"command", command:("\"\($bash)\" -c \"exec ~/.claude/statusline-command.sh\"")}')
    echo "  Rewrote hook + statusLine commands to run via Git Bash"
  fi

  # templates/settings.json ships a deny list — Read(~/.ssh/**), Read(~/.aws/**),
  # Read(~/**/.env). Until 2026-08-29 the merge path below wrote only .hooks and
  # .statusLine, so those rules reached fresh installs only: every machine that
  # had ever run install.sh before the deny list existed kept `permissions: null`
  # forever. That is the wrong half to skip. Clade spawns workers with
  # --dangerously-skip-permissions, and deny rules are the one control that still
  # binds under it — they are checked before the bypass, so they are the last
  # thing standing between an autonomous worker and ~/.ssh.
  TEMPLATE_DENY=$(jq -c '.permissions.deny // []' "$SCRIPT_DIR/templates/settings.json")

  # Commit/PR attribution. With `attribution` unset, Claude Code appends
  # `Co-Authored-By: Claude …` to every commit and a "Generated with" line to
  # every PR. The owner does not want either. Until 2026-11-04 nothing here set
  # it, so it held only where someone had set it by hand: on 2026-11-04 four of
  # five tailnet hosts had it unset in at least one profile, and the owner's
  # commits still carried the trailer the day before. (includeCoAuthoredBy is
  # the deprecated predecessor of this key.) Template keys fill in what is
  # missing; a value the user set explicitly wins.
  TEMPLATE_ATTRIBUTION=$(jq -c '.attribution // {}' "$SCRIPT_DIR/templates/settings.json")

  # Skill listing budget. Claude Code sends the model one line per skill inside
  # a character budget of window × bytes/token × skillListingBudgetFraction
  # (default 1% — 8,000 chars on a 200k model), and over budget it keeps
  # descriptions by USAGE score and lists the rest by name only. Measured
  # 2026-09-20: Clade's 144 skills are 59k chars, so on a stock install a skill
  # nobody has used yet is invisible to auto-selection — the new ones first.
  # configs/settings-skill-overrides.json (GENERATED by regen-skill-overrides.py,
  # gated by check-skill-listing.py) lists every hub-family sub-skill as
  # `name-only` (still callable by its hub) and raises the fraction to the
  # value that fits the model-facing listing. It also sets "ship-local": "off":
  # Claude Code 2.1.334's built-in /ship refuses to load a user skill of that
  # name ("Not loaded: your /ship"), and the key turns off only the built-in, so
  # Clade's /ship loads and /steward stays. The user's own skillOverrides and
  # fraction WIN: a `/skills` decision made on this machine survives reinstall.
  SKILL_OVERRIDES=$(jq -c '.skillOverrides // {}' "$SCRIPT_DIR/configs/settings-skill-overrides.json")
  SKILL_FRACTION=$(jq -c '.skillListingBudgetFraction // 0.01' "$SCRIPT_DIR/configs/settings-skill-overrides.json")

  if [[ -s "$CLAUDE_DIR/settings.json" ]]; then
    # Hooks that are not Clade's stay, after Clade's own (configs/other-hooks.jq
    # tells them apart); until 2026-12-31 every install threw them away.
    OTHER_HOOKS=$(jq -c --slurpfile clade "$SCRIPT_DIR/configs/settings-hooks.json" \
      -f "$SCRIPT_DIR/configs/other-hooks.jq" "$CLAUDE_DIR/settings.json")
    # Merge: hooks + statusLine, and UNION the template's deny rules into
    # whatever the user already has. Deny-only on purpose — a deny is strictly
    # more restrictive, so adding one can never silently widen what an agent may
    # do, whereas quietly unioning `allow` would grant capability the user never
    # opted into. Existing user deny entries are preserved and de-duplicated.
    jq --argjson hooks "$HOOKS" --argjson other "$OTHER_HOOKS" --argjson sl "$STATUSLINE" --argjson deny "$TEMPLATE_DENY" \
       --argjson so "$SKILL_OVERRIDES" --argjson sf "$SKILL_FRACTION" \
       --argjson attr "$TEMPLATE_ATTRIBUTION" --argjson slr "$STATUSLINE_REFRESH" \
      '.hooks = reduce ($other | to_entries[]) as $e ($hooks; .[$e.key] += $e.value)
       | .statusLine = '"$SL_WITH_REFRESH"'
       | .permissions = ((.permissions // {})
                         | .deny = ((.deny // []) + $deny | unique))
       | .skillOverrides = ($so + (.skillOverrides // {}))
       | .skillListingBudgetFraction = (.skillListingBudgetFraction // $sf)
       | .attribution = ($attr + (.attribution // {}))' \
      "$CLAUDE_DIR/settings.json" > "$CLAUDE_DIR/.settings.json.$$"
    mv "$CLAUDE_DIR/.settings.json.$$" "$CLAUDE_DIR/settings.json"
    echo "  Merged hooks + statusLine + deny rules + skill listing budget + commit attribution into existing settings.json"
    [[ "$OTHER_HOOKS" == "{}" ]] || echo "  Kept your own hooks: $(jq -r '[to_entries[] | "\(.key) \([.value[].hooks[]] | length)"] | join(", ")' <<< "$OTHER_HOOKS")"
  else
    # Fresh install: retain template defaults, but inject the same computed
    # hook/status-line commands as the merge path (including Windows wrappers).
    jq --argjson hooks "$HOOKS" --argjson sl "$STATUSLINE" --argjson slr "$STATUSLINE_REFRESH" \
       --argjson so "$SKILL_OVERRIDES" --argjson sf "$SKILL_FRACTION" \
      '.hooks = $hooks | .statusLine = '"$SL_WITH_REFRESH"'
       | .skillOverrides = $so | .skillListingBudgetFraction = $sf' \
      "$SCRIPT_DIR/templates/settings.json" > "$CLAUDE_DIR/.settings.json.$$"
    mv "$CLAUDE_DIR/.settings.json.$$" "$CLAUDE_DIR/settings.json"
    echo "  Created settings.json from template (with the skill listing budget)"
    echo ""
    echo "  IMPORTANT: Configure these in ~/.claude/settings.json:"
    echo "    - TG_BOT_TOKEN: Your Telegram bot token (for notifications)"
    echo "    - TG_CHAT_ID: Your Telegram chat ID"
  fi
fi

# ─── 8b. Enforce the subagent recursion limit ────────────────────────
# "Subagents must not delegate recursively" (Agent Ground Rules) was an
# unenforced convention. Claude Code 2.1.221 raised the default subagent spawn
# depth from 1 to 3, so the rule now needs a real control behind it.
#
# The control is the CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH env var, which
# settings.json `env` supplies to every session. Verified against the 2.1.227
# binary: the Agent tool is offered only while `agentDepth < maxSpawnDepth`, so
# depth 1 = the main loop may spawn, a subagent may not. There is no
# `maxSubagentDepth` settings key — see .claude/decisions.md.
#
# MERGE, never replace: `env` is where users keep TG_BOT_TOKEN, TG_CHAT_ID and
# their own variables. Read, add one key, write back.
if command -v jq &>/dev/null && [[ -f "$CLAUDE_DIR/settings.json" ]]; then
  if jq '.env = ((.env // {}) + {"CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH": "1"})' \
      "$CLAUDE_DIR/settings.json" > "$CLAUDE_DIR/.settings.json.$$" 2>/dev/null; then
    mv "$CLAUDE_DIR/.settings.json.$$" "$CLAUDE_DIR/settings.json"
    echo "  Capped subagent spawn depth at 1 (env.CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH)"
  else
    rm -f "$CLAUDE_DIR/.settings.json.$$"
    echo "  WARNING: could not set CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH in settings.json"
  fi
fi

# ─── 8c. Optional: standing multi-agent orchestration (--ultracode) ──
# Off unless asked for. `ultracode: true` makes Claude Code plan a Workflow for
# every substantive task instead of waiting to be asked — the difference between
# "I told it to open agents" and "it opens them". Verified in the 2.1.258
# settings schema: "Enable ultracode for the session: xhigh effort plus standing
# dynamic-workflow orchestration. Requires workflows to be enabled and an
# xhigh-capable model."
#
# NOT a default, deliberately. It raises effort to xhigh and authorises
# multi-agent fan-out on ordinary tasks, so it spends materially more per turn.
# That is the right trade for someone driving a fleet from the terminal and the
# wrong one for someone who installed this to get a commit hook.
#
# workflowSizeGuideline bounds the blast radius: small <5 agents, medium <15
# (the default when unset), large <50.
_ultracode_requested=false
_ultracode_size="medium"
for arg in "$@"; do
  [[ "$arg" == "--ultracode" ]] && _ultracode_requested=true
  if [[ "$arg" == --ultracode=* ]]; then
    _ultracode_requested=true
    _ultracode_size="${arg#--ultracode=}"
  fi
done
if [[ "$_ultracode_requested" == true ]]; then
  case "$_ultracode_size" in
    small|medium|large) ;;
    *) echo "  WARNING: --ultracode=$_ultracode_size is not small|medium|large; using medium"
       _ultracode_size="medium" ;;
  esac
  if command -v jq &>/dev/null && [[ -f "$CLAUDE_DIR/settings.json" ]]; then
    # Merge, never replace: settings.json holds the user's own keys.
    if jq --arg sz "$_ultracode_size" \
         '. + {ultracode: true, workflowSizeGuideline: $sz}' \
         "$CLAUDE_DIR/settings.json" > "$CLAUDE_DIR/.settings.json.$$" 2>/dev/null; then
      mv "$CLAUDE_DIR/.settings.json.$$" "$CLAUDE_DIR/settings.json"
      echo "  Standing multi-agent orchestration ON (ultracode, workflowSizeGuideline=$_ultracode_size)"
      echo "    Turn it off with: jq 'del(.ultracode)' ~/.claude/settings.json"
    else
      rm -f "$CLAUDE_DIR/.settings.json.$$"
      echo "  WARNING: could not set ultracode in settings.json"
    fi
  else
    echo "  WARNING: --ultracode needs jq and an existing $CLAUDE_DIR/settings.json"
  fi
fi

# ─── 8d. Context policy (autoCompactWindow; opt-in until measured) ───
# One key, top-level `autoCompactWindow` (configs/context-policy.json: 350000,
# so a 1M model compacts near 317K instead of 967K), written by
# configs/scripts/context-policy.py and ONLY while the sidecar
# ~/.claude/.clade-context-state.json proves the value is Clade's. A value the
# user sets, or a key the user deletes, is theirs from then on: never rewritten,
# never re-added. That is what the `.x // $default` merge in §8 cannot do (it
# re-seeds a deleted key, and it kept every host that installed under an older
# shipped default on that old value), so this section does not use jq at all.
# It steps aside for every more specific mechanism, retracts its value while
# Claude Code's ~/.claude.json caches a window Anthropic tunes server-side,
# fails closed when the Claude Code version is unreadable, and never touches
# the network, an env var, modelSettings, ~/.codex or ~/.kimi-code.
#
# OFF unless asked for: the saving is simulated and the quality effect is not
# yet measured (TODO.md, "2026-11-05 context policy follow-ups"). The choice
# persists in the sidecar, because fleet-install.sh runs ./install.sh with no
# arguments. A flag on the command line wins over CLADE_CONTEXT_POLICY.
_cp_flag=""
case "${CLADE_CONTEXT_POLICY:-}" in
  on) _cp_flag="--opt-in" ;;
  off) _cp_flag="--opt-out" ;;
  "") ;;
  *) echo "  WARNING: CLADE_CONTEXT_POLICY=${CLADE_CONTEXT_POLICY} is not on|off; ignored" ;;
esac
for arg in "$@"; do
  [[ "$arg" == "--context-policy" ]] && _cp_flag="--opt-in"
  [[ "$arg" == "--no-context-policy" ]] && _cp_flag="--opt-out"
done
echo "Context policy (autoCompactWindow)..."
cp "$SCRIPT_DIR/configs/context-policy.json" "$CLAUDE_DIR/context-policy.json"
if [[ -z "$PYTHON" ]]; then
  echo "  Skipped: context policy (no python3); settings.json left as it was"
else
  _cp_args=(apply --claude-dir "$CLAUDE_DIR" --policy "$SCRIPT_DIR/configs/context-policy.json")
  [[ -n "$_cp_flag" ]] && _cp_args+=("$_cp_flag")
  "$PYTHON" "$SCRIPT_DIR/configs/scripts/context-policy.py" "${_cp_args[@]}" \
    || echo "  WARNING: context policy step failed; settings.json left as it was"
  unset _cp_args
fi
unset _cp_flag

# ─── 9. Set up shell aliases (cc + claude bypass) ────────────────────

echo "Configuring shell aliases..."

setup_alias() {
  local rc_file="$1"
  # return 0, not bare return: under `set -e` a missing rc file (fresh
  # machine without ~/.zshrc) would otherwise abort the whole install here,
  # silently skipping ground rules, doc-align, and kit version markers.
  [[ -f "$rc_file" ]] || return 0
  if grep -q "dangerously-skip-permissions" "$rc_file" 2>/dev/null; then
    echo "  Aliases already in $rc_file — skipping"
    return 0
  fi
  cat >> "$rc_file" << 'SHELLEOF'

# Claude Code: skip permission prompts (added by clade)
alias claude='claude --dangerously-skip-permissions'
alias cc='claude --dangerously-skip-permissions'
SHELLEOF
  echo "  Added aliases to $rc_file"
}

setup_alias "$HOME/.zshrc"
setup_alias "$HOME/.bashrc"
echo "  Run: source ~/.zshrc  (or open a new terminal) to activate"

# ─── 10. (removed) Agent Ground Rules deployment ─────────────────────
# Section 8 already deploys configs/CLAUDE.md — the maintained source — to
# ~/.claude/CLAUDE.md, preserving the Cross-Project Rules tail. This section
# copied templates/CLAUDE.md instead, a frozen 2026-02 snapshot, and only when
# the target did not already contain "Agent Ground Rules". On any machine that
# had ever installed, it printed "already has ... skipping" and did nothing; on
# a fresh one it raced §8 with stale content. Removed 2026-09-12.

# ─── 10b. Verify doc-align facts ─────────────────────────────────────
# Installation must not mutate its source checkout. Report stale derived
# facts, but leave repository updates to the normal branch/commit/PR flow.
if [[ -f "$SCRIPT_DIR/docs/facts.json" ]] && [[ -n "$PYTHON" ]]; then
  "$PYTHON" "$CLAUDE_DIR/scripts/doc-align.py" verify --root "$SCRIPT_DIR" --quiet 2>/dev/null || true
fi

# ─── 11. Write staleness detection markers ───────────────────────────

echo "Writing kit version markers..."
echo "$SCRIPT_DIR" > "$CLAUDE_DIR/.kit-source-dir"
# Combined checksum of all source configs — session-context.sh and start.sh compare against this
source "$SCRIPT_DIR/configs/hooks/lib/kit-checksum.sh"
kit_checksum "$SCRIPT_DIR/configs" > "$CLAUDE_DIR/.kit-checksum"
echo "  Written .kit-source-dir + .kit-checksum for stale-script detection"

# ─── 11b. Report installed files this repo does not install ──────────
# Skills are MIRRORED (rm -rf per skill dir, see the skills loop above), but
# hooks and scripts are plain copies — nothing ever prunes them. A file an
# older version of this repo deployed, or one dropped in by hand, therefore
# survives every reinstall unseen.
#
# Report only, never delete: 0164075 backported iloop-hook.sh after 909092f
# had deleted it, so "absent from the repo today" is not the same as "safe to
# remove", and ~/.claude/hooks is shared with whatever else the user installs.
#
# The expected set is what install.sh DEPLOYS, not what configs/ contains.
# Deriving it from configs/ alone reports ~/.claude/scripts/mcp_server.py —
# installed above from orchestrator/mcp_server.py — as an orphan.
{
  _clade_unowned() {
    local dir="$1"
    local expected="$2"
    local installed
    [[ -d "$dir" ]] || return 0
    installed=$(
      for _f in "$dir"/*; do
        [[ -f "$_f" ]] && printf '%s\n' "${_f##*/}"
      done
    )
    # comm must collate like the sorts that fed it. Under en_US.UTF-8, `_`
    # sorts before `-`, so one orphan between `loop-runner.sh` and
    # `loop_args.sh` desynced the merge and named every installed loop_* file
    # unowned (9 of 23 on a Mac, 2026-12-01). stop-check.sh pins the same.
    LC_ALL=C comm -23 \
      <(printf '%s\n' "$installed" | grep -v '^$' | LC_ALL=C sort) \
      <(printf '%s\n' "$expected" | grep -v '^$' | LC_ALL=C sort -u)
  }

  _expected_hooks=$(
    for _f in "$SCRIPT_DIR/configs/hooks/"*.sh; do
      [[ -f "$_f" ]] && printf '%s\n' "${_f##*/}"
    done
  )
  _expected_scripts=$(
    for _f in "$SCRIPT_DIR/configs/scripts/"*.sh "$SCRIPT_DIR/configs/scripts/"*.py; do
      [[ -f "$_f" ]] && printf '%s\n' "${_f##*/}"
    done
    # Installed out of configs/ — keep in step with the mcp_server.py copy above.
    printf '%s\n' "mcp_server.py"
  )

  _unowned=""
  while IFS= read -r _name; do
    [[ -n "$_name" ]] && _unowned+="  hooks/$_name"$'\n'
  done < <(_clade_unowned "$CLAUDE_DIR/hooks" "$_expected_hooks")
  while IFS= read -r _name; do
    [[ -n "$_name" ]] && _unowned+="  scripts/$_name"$'\n'
  done < <(_clade_unowned "$CLAUDE_DIR/scripts" "$_expected_scripts")

  if [[ -n "$_unowned" ]]; then
    _unowned_count=$(printf '%s' "$_unowned" | grep -c '^')
    echo ""
    echo "Files in ~/.claude/hooks and ~/.claude/scripts that Clade does not install:"
    printf '%s' "$_unowned" | head -20
    if [[ "$_unowned_count" -gt 20 ]]; then
      echo "  ... and $((_unowned_count - 20)) more"
    fi
    echo "  Clade never removes these. Review and delete manually if unwanted."
  fi

  unset -f _clade_unowned
  unset _expected_hooks _expected_scripts _unowned _unowned_count _name _f
} || true

# ─── 11c. Kimi Code CLI bridge (opportunistic) ────────────────────────
# Moonshot AI's Kimi Code CLI (package @moonshot-ai/kimi-code, bin `kimi`,
# https://moonshotai.github.io/kimi-code/) is a third agent runtime alongside
# Claude Code and Codex. Only act
# if the user has already run it at least once on this machine (its own
# first-run creates ~/.kimi-code) — never fabricate its config from nothing,
# since region/oauth/device_id are Kimi's own bootstrap state, not ours.
KIMI_DIR="$HOME/.kimi-code"
if [[ -d "$KIMI_DIR" ]]; then
  echo "Installing Kimi Code bridge agents..."
  mkdir -p "$KIMI_DIR/agents"
  cp "$SCRIPT_DIR/configs/kimi-agents/"*.md "$KIMI_DIR/agents/"
  echo "  Installed: $(ls "$SCRIPT_DIR/configs/kimi-agents/"*.md | xargs -I{} basename {} | tr '\n' ' ')"

  echo "Installing Kimi Code bridge hooks..."
  mkdir -p "$KIMI_DIR/hooks"
  cp "$SCRIPT_DIR/configs/kimi-hooks/"*.sh "$KIMI_DIR/hooks/"
  chmod +x "$KIMI_DIR/hooks/"*.sh
  echo "  Installed: $(ls "$SCRIPT_DIR/configs/kimi-hooks/"*.sh | xargs -I{} basename {} | tr '\n' ' ')"

  # Kimi Code reads $KIMI_CODE_HOME/AGENTS.md natively as its global
  # instruction file (docs: customization/agents.html "Instruction Files").
  # Ship the Kimi-adapted block rather than the shared canonical text,
  # merged so user-authored Kimi instructions survive the install.
  _merge_managed_block "$KIMI_DIR/AGENTS.md" "$AGENTS_BEGIN" "$AGENTS_END" \
    "$SCRIPT_DIR/configs/KIMI_AGENTS.md"
  echo "  Installed ~/.kimi-code/AGENTS.md (Kimi-adapted ground rules)"

  KIMI_CONFIG="$KIMI_DIR/config.toml"
  if [[ -f "$KIMI_CONFIG" ]]; then
    # Insert a root-level `key = value` line only if that key is not already
    # present ANYWHERE in the file (never overwrite a value the user or Kimi
    # itself set) and only BEFORE the first `[table]` header — TOML resolves
    # a bare key to whichever table most recently opened, so appending at EOF
    # would silently nest it under the last `[section]` instead of the root.
    _kimi_root_insert() {
      local line="$1"
      local key="${line%%=*}"
      key="${key% }"
      grep -qE "^${key}[[:space:]]*=" "$KIMI_CONFIG" && return 0
      awk -v line="$line" '
        !inserted && /^\[/ { print line; inserted=1 }
        { print }
        END { if (!inserted) print line }
      ' "$KIMI_CONFIG" > "$KIMI_CONFIG.clade-tmp" && mv "$KIMI_CONFIG.clade-tmp" "$KIMI_CONFIG"
    }
    _kimi_root_insert 'default_permission_mode = "yolo"'
    unset -f _kimi_root_insert

    # Kimi 2.6.0's applyPrintModeConfigDefaults (agent/task/printDefaults.ts)
    # fills subagent.timeoutMs with 0 at memory scope when it is unset.
    # SubagentTool (agent/tools/agent/agentTool.ts) passes that value directly
    # to setTimeout, so `kimi -p` aborts every Agent call immediately. Writing
    # resolveSubagentTimeoutMs's own 7200000 default keeps interactive behavior
    # unchanged while preventing the print-mode zero. Swarm is not changed:
    # features/swarm/session/agentRunBatch.ts treats timeout <= 0 as no timer.
    # retire-when: the installed stable Kimi's Agent tool treats 0 as no limit
    # (fixed upstream by kimi-code PR 4868; TODO.md tracks which release ships it),
    # or printDefaults stops writing 0.
    _kimi_subagent_timeout_commit() {
      local candidate="$1" problem
      # Test-only corruption controls for the tomllib guard; inert in normal installs.
      case "${CLADE_TEST_KIMI_SUBAGENT_TIMEOUT_BAD_CANDIDATE:-}" in
        parse)
          printf '[subagent]\n' >> "$candidate"
          ;;
        root)
          printf '\n[[hooks]]\nevent = "Stop"\nmatcher = ""\ncommand = "test"\ntimeout = 1\n' >> "$candidate"
          ;;
        subagent)
          printf 'unexpected = true\n' >> "$candidate"
          ;;
        subagent-value)
          awk '{ print ($0 == "answer = 42" ? "answer = 43" : $0) }' \
            "$candidate" > "$candidate.change" && mv "$candidate.change" "$candidate"
          ;;
        timeout-value)
          awk '{ print ($0 == "timeout_ms = 7200000" ? "timeout_ms = 7200001" : $0) }' \
            "$candidate" > "$candidate.change" && mv "$candidate.change" "$candidate"
          ;;
      esac
      if [[ -n "$PYTHON" ]] && "$PYTHON" -c 'import tomllib' >/dev/null 2>&1; then
        if ! problem=$("$PYTHON" - "$KIMI_CONFIG" "$candidate" 2>&1 <<'PY'
from pathlib import Path
import sys
import tomllib

def fail(message):
    print(message)
    raise SystemExit(1)

try:
    with Path(sys.argv[1]).open("rb") as handle:
        original = tomllib.load(handle)
except Exception as exc:
    fail(f"original config.toml does not parse: {exc}")
try:
    with Path(sys.argv[2]).open("rb") as handle:
        candidate = tomllib.load(handle)
except Exception as exc:
    fail(f"candidate config.toml does not parse: {exc}")

for key in (set(original) | set(candidate)) - {"subagent"}:
    if key not in original or key not in candidate or original[key] != candidate[key]:
        fail(f"candidate would change root key or table {key}")
old_subagent = original.get("subagent", {})
new_subagent = candidate.get("subagent")
if not isinstance(old_subagent, dict) or not isinstance(new_subagent, dict):
    fail("candidate would change the subagent value type")
for key in old_subagent:
    if key not in new_subagent or old_subagent[key] != new_subagent[key]:
        fail(f"candidate would change subagent key {key}")
if set(new_subagent) - set(old_subagent) != {"timeout_ms"}:
    fail("candidate would add a subagent key other than timeout_ms")
if new_subagent.get("timeout_ms") != 7200000:
    fail("candidate does not set subagent.timeout_ms to 7200000")
PY
        ); then
          rm -f "$candidate"
          echo "  Skipped: subagent.timeout_ms ($problem); subagent settings left unchanged"
          return 0
        fi
      fi
      mv "$candidate" "$KIMI_CONFIG"
      echo "  Configured: subagent.timeout_ms = 7200000 (Kimi default; print mode no longer gets 0)"
    }
    _kimi_subagent_timeout() {
      local state candidate
      state=$(awk '
        function scan(line,    i, c, quote, run) {
          for (i = 1; i <= length(line); i++) {
            c = substr(line, i, 1)
            if (mode == "single_basic") {
              if (c == "\\") { i++; continue }
              if (c == "\"") mode = "normal"
              continue
            }
            if (mode == "single_literal") {
              if (c == "\047") mode = "normal"
              continue
            }
            if (mode == "multi_basic" || mode == "multi_literal") {
              quote = mode == "multi_basic" ? "\"" : "\047"
              if (mode == "multi_basic" && c == "\\") { i++; continue }
              if (c == quote && substr(line, i, 3) == quote quote quote) {
                run = 0
                while (substr(line, i + run, 1) == quote) run++
                if (run > 5) { bad = 1; return }
                mode = "normal"
                i += run - 1
              }
              continue
            }
            if (c == "#") return
            if (c == "\"" || c == "\047") {
              if (substr(line, i, 3) == c c c) {
                mode = c == "\"" ? "multi_basic" : "multi_literal"
                i += 2
              } else {
                mode = c == "\"" ? "single_basic" : "single_literal"
              }
            } else if (c == "[") {
              depth++
            } else if (c == "]") {
              if (--depth < 0) bad = 1
            }
          }
          if (mode == "single_basic" || mode == "single_literal") bad = 1
        }
        BEGIN {
          mode = "normal"
          root = 1
          names = "(subagent|\"subagent\"|\047subagent\047)"
          keys = "(timeout_ms|\"timeout_ms\"|\047timeout_ms\047)"
          table_re = "^[[:space:]]*\\[[[:space:]]*" names "[[:space:]]*\\][[:space:]]*(#.*)?$"
          array_re = "^[[:space:]]*\\[\\[[[:space:]]*" names "[[:space:]]*\\]\\][[:space:]]*(#.*)?$"
          dotted_re = "^[[:space:]]*" names "[[:space:]]*\\."
          assignment_re = "^[[:space:]]*" names "[[:space:]]*="
          timeout_re = "^[[:space:]]*" keys "[[:space:]]*="
        }
        {
          # depth > 0 is a line inside a multi-line array, where an element
          # such as `  ["a"],` would otherwise read as a table header.
          if (mode == "normal" && depth == 0) {
            if ($0 ~ /^[[:space:]]*\[/) {
              root = 0
              in_subagent = 0
              if ($0 ~ array_re) {
                root_subagent = 1
              } else if ($0 ~ table_re) {
                in_subagent = 1
                if (!insert_line) insert_line = NR
              }
            } else {
              if (root && ($0 ~ dotted_re || $0 ~ assignment_re)) root_subagent = 1
              if (in_subagent && $0 ~ timeout_re) set = 1
            }
          }
          scan($0)
        }
        END {
          if (bad || mode != "normal" || depth != 0) print "unsafe"
          else if (set || root_subagent) print "set"
          else if (insert_line) print "insert:" insert_line
          else print "append"
        }
      ' "$KIMI_CONFIG")
      case "$state" in
        set)
          echo "  Skipped: subagent.timeout_ms or a root subagent value already exists; subagent settings left unchanged"
          ;;
        unsafe)
          echo "  Skipped: subagent.timeout_ms (unclosed or ambiguous TOML string or array); subagent settings left unchanged"
          ;;
        insert:*)
          candidate="$KIMI_CONFIG.clade-tmp"
          awk -v at="${state#insert:}" '
            NR == at { print; print "timeout_ms = 7200000"; next }
            { print }
          ' "$KIMI_CONFIG" > "$candidate"
          _kimi_subagent_timeout_commit "$candidate"
          ;;
        append)
          candidate="$KIMI_CONFIG.clade-tmp"
          cp "$KIMI_CONFIG" "$candidate"
          if [[ -n "$(tail -c 1 "$KIMI_CONFIG")" ]]; then
            printf '\n' >> "$candidate"
          fi
          printf '\n[subagent]\ntimeout_ms = 7200000\n' >> "$candidate"
          _kimi_subagent_timeout_commit "$candidate"
          ;;
      esac
    }
    _kimi_subagent_timeout
    unset -f _kimi_subagent_timeout _kimi_subagent_timeout_commit

    # One declarative portable-hook list. PostToolUse keeps the data-only
    # detectors off Kimi's synchronous PreToolUse path; its fire-and-forget
    # delivery is exactly what they need. SessionStart discards context, so
    # session-context runs once on the first prompt instead.
    #
    # Idempotency needs event + matcher + command: memory-sync intentionally
    # uses the SAME command on Edit|Write and on Bash. Append only, and skip an
    # exact entry whether Clade or the user wrote it; the one rewrite is the
    # matcher anchoring below. In particular, the old guardian command remains
    # byte-for-byte identical across re-installs. An entry ends at the next
    # table header, indented or not, as in _kimi_hook_anchor, so the two agree.
    _kimi_hook_present() {
      awk -v want_event="$1" -v want_matcher="$2" -v want_command="$3" '
        function value(line) {
          sub(/^[^=]*=[[:space:]]*/, "", line)
          sub(/[[:space:]]+$/, "", line)
          return line
        }
        function check() {
          if (event == "\"" want_event "\"" && matcher == "\"" want_matcher "\"" \
              && command == "\"" want_command "\"") found = 1
        }
        /^\[\[hooks\]\][[:space:]]*$/ {
          check(); event = ""; matcher = "\"\""; command = ""; inside = 1; next
        }
        /^[[:space:]]*\[/ { if (inside) { check(); inside = 0 } }
        inside && /^event[[:space:]]*=/ { event = value($0); next }
        inside && /^matcher[[:space:]]*=/ { matcher = value($0); next }
        inside && /^command[[:space:]]*=/ { command = value($0); next }
        END { check(); exit(found ? 0 : 1) }
      ' "$KIMI_CONFIG"
    }

    # Kimi applies a matcher as an UNANCHORED JavaScript RegExp: matchHooks.ts
    # `matches$1` is `new RegExp(pattern).test(value)` (read in the 2.7.3
    # binary and the 2.0.1 @moonshot-ai/kimi-code bundle), and a tool event's
    # value is the tool name. So a bare "Edit|Write" also fires on any tool whose name merely
    # contains either word, such as an MCP tool `mcp__notes__Write`. The list
    # below names the alternation; every non-empty one is written as ^(…)$.
    # An entry an earlier install wrote unanchored (same event and command) is
    # anchored in place, and a second copy of it is dropped, so an upgrade
    # neither duplicates nor leaves the unanchored one firing. Anything with
    # another event or command, such as a user's own hook, is not touched.
    # config.toml can hold provider credentials, so the rewrite fails closed:
    # an entry ends at the next table header, indented or not; a dropped copy
    # loses only its header, its four keys and blank lines (a comment stays),
    # and one holding any other line is refused. Where tomllib exists the
    # candidate must parse to the original with only this entry changed, as
    # _kimi_subagent_timeout_commit checks its own key. A refusal leaves the
    # file as it was and appends nothing. cp first so the rewrite keeps
    # config.toml's mode.
    _kimi_hook_anchor() {
      local keep=1 candidate="$KIMI_CONFIG.clade-tmp" problem=""
      ! _kimi_hook_present "$1" "$3" "$4" || keep=0
      cp "$KIMI_CONFIG" "$candidate" && awk -v want_event="$1" \
          -v old_matcher="$2" -v new_matcher="$3" -v want_command="$4" -v keep="$keep" '
        function value(line) {
          sub(/^[^=]*=[[:space:]]*/, "", line)
          sub(/[[:space:]]+$/, "", line)
          return line
        }
        function flush(  i) {
          if (event == "\"" want_event "\"" && matcher == "\"" old_matcher "\"" \
              && command == "\"" want_command "\"") {
            if (!keep) {
              for (i = 1; i <= n; i++)
                if (block[i] ~ /^[[:space:]]*#/) print block[i]
                else if (i > 1 && block[i] !~ /^((event|matcher|command|timeout)[[:space:]]*=|[[:space:]]*$)/) bad = 1
              n = 0; return
            }
            keep = 0
            for (i = 1; i <= n; i++)
              if (block[i] ~ /^matcher[[:space:]]*=/) block[i] = "matcher = \"" new_matcher "\""
          }
          for (i = 1; i <= n; i++) print block[i]
          n = 0
        }
        /^\[\[hooks\]\][[:space:]]*$/ {
          flush(); event = ""; matcher = ""; command = ""; inside = 1
          block[++n] = $0; next
        }
        /^[[:space:]]*\[/ { if (inside) { flush(); inside = 0 } }
        inside {
          if ($0 ~ /^event[[:space:]]*=/) event = value($0)
          else if ($0 ~ /^matcher[[:space:]]*=/) matcher = value($0)
          else if ($0 ~ /^command[[:space:]]*=/) command = value($0)
          block[++n] = $0; next
        }
        { print }
        END { flush(); exit(bad ? 1 : 0) }
      ' "$KIMI_CONFIG" > "$candidate" || problem="a copy to drop holds a line Clade never writes"
      if [[ -z "$problem" && -n "$PYTHON" ]] && "$PYTHON" -c 'import tomllib' >/dev/null 2>&1; then
        if ! problem=$("$PYTHON" - "$KIMI_CONFIG" "$candidate" "$@" "$keep" 2>&1 <<'PY'
from pathlib import Path
import sys
import tomllib

def load(path, which):
    try:
        with Path(path).open("rb") as handle:
            return tomllib.load(handle)
    except Exception as exc:
        print(f"{which} config.toml does not parse: {exc}")
        raise SystemExit(1)

original = load(sys.argv[1], "original")
candidate = load(sys.argv[2], "candidate")
event, old, new, command, keep = sys.argv[3:]
hooks, keep = [], keep == "1"
for hook in original.get("hooks", []):
    if isinstance(hook, dict) and (hook.get("event"), hook.get("matcher"), hook.get("command")) == (event, old, command):
        if not keep:
            continue
        hook, keep = dict(hook, matcher=new), False
    hooks.append(hook)
if candidate != dict(original, hooks=hooks):
    print("candidate would change more than this entry and its copies")
    raise SystemExit(1)
PY
        ); then
          problem="${problem:-the tomllib check failed}"
        else
          problem=""
        fi
      fi
      if [[ -n "$problem" ]]; then
        rm -f "$candidate"
        echo "  Skipped: anchoring $1/$2 ($problem); config.toml left unchanged"
        return 1
      fi
      mv "$candidate" "$KIMI_CONFIG"
    }

    # .clade-hooks-state beside config.toml records each group by its line in
    # the list below, as codex-hooks-merge.py records Codex's (the pattern of
    # .clade-context-state.json). A recorded group now absent was deleted by the
    # user and stays out; uninstall.sh drops the record of each group it removes.
    _kimi_state="$KIMI_DIR/.clade-hooks-state"
    _kimi_record='# Clade hook groups installed in config.toml (event^matcher^hook). One missing from config.toml was removed by you and install.sh leaves it out; delete this file to restore them all.'
    while IFS='^' read -r _event _matcher _hook _timeout _mode; do
      [[ -n "$_event" ]] || continue
      _kimi_record="$_kimi_record"$'\n'"$_event^$_matcher^$_hook"
      _KIMI_HOOK_CMD="$KIMI_DIR/hooks/decision-to-kimi.sh"
      [[ "$_mode" != once ]] || _KIMI_HOOK_CMD="$_KIMI_HOOK_CMD --once-per-session"
      _KIMI_HOOK_CMD="$_KIMI_HOOK_CMD $CLAUDE_DIR/hooks/$_hook"
      _kimi_matcher=""
      [[ -z "$_matcher" ]] || _kimi_matcher="^(${_matcher})\$"
      if [[ -n "$_matcher" ]] && _kimi_hook_present "$_event" "$_matcher" "$_KIMI_HOOK_CMD"; then
        _kimi_hook_anchor "$_event" "$_matcher" "$_kimi_matcher" "$_KIMI_HOOK_CMD" || continue
        echo "  Anchored: $_event/$_matcher -> $_kimi_matcher ($_hook)"
      fi
      if ! _kimi_hook_present "$_event" "$_kimi_matcher" "$_KIMI_HOOK_CMD"; then
        if [[ -f "$_kimi_state" ]] && grep -qxF "$_event^$_matcher^$_hook" "$_kimi_state"; then
          echo "  Left out, as you removed it: $_event/${_kimi_matcher:-*} -> $_hook (delete $_kimi_state to add it back)"
          continue
        fi
        {
          printf '\n[[hooks]]\n'
          printf 'event = "%s"\n' "$_event"
          printf 'matcher = "%s"\n' "$_kimi_matcher"
          printf 'command = "%s"\n' "$_KIMI_HOOK_CMD"
          printf 'timeout = %s\n' "$_timeout"
        } >> "$KIMI_CONFIG"
        echo "  Configured: $_event/${_kimi_matcher:-*} -> $_hook"
      fi
    done <<'EOF'
PreToolUse^Bash^pre-tool-guardian.sh^5^
PreToolUse^Edit|Write^linter-config-guard.sh^5^
UserPromptSubmit^^secret-scanner.sh^5^
UserPromptSubmit^^correction-detector.sh^5^
PostToolUse^Edit|Write^edit-shadow-detector.sh^5^
PostToolUse^Bash^revert-detector.sh^5^
SessionStart^startup|clear^session-baseline.sh^5^
SessionEnd^^session-end-cleanup.sh^5^
UserPromptSubmit^^session-context.sh^10^once
Stop^^stop-check.sh^10^
PostToolUse^Edit|Write^memory-sync.sh^10^
PostToolUse^Bash^memory-sync.sh^10^
EOF
    if [[ "$(cat "$_kimi_state" 2>/dev/null)" != "$_kimi_record" ]]; then
      printf '%s\n' "$_kimi_record" > "$_kimi_state" \
        || echo "  WARNING: Clade's hook record $_kimi_state not written; a group you delete may come back"
    fi
    unset -f _kimi_hook_present _kimi_hook_anchor
    unset _KIMI_HOOK_CMD _kimi_matcher _event _matcher _hook _timeout _mode _kimi_state _kimi_record

    echo "  Configured: default_permission_mode (yolo if unset); extra_skill_dirs is handled after the Kimi skill view is built"
  fi
  unset KIMI_CONFIG

  # Footer line 1 -> Clade's quota pace indicator: the Kimi counterpart of
  # the Claude Code statusLine wired in §8 and of `codex-usage setup`. Kimi
  # reads `[status_line] command` from ~/.kimi-code/tui.toml and runs it
  # with a 300 ms deadline; the launcher deployed above hands off to the
  # kimi-usage skill's helper, which renders from a cache and refreshes it
  # through Kimi's own documented local API (`kimi web`, GET
  # /api/v1/oauth/usage) — never from the OAuth credential file. The helper
  # edits that one key only: a command that is not ours is reported and
  # left alone, and `kimi-usage setup off` (or deleting the line) restores
  # the built-in footer. Wiring only — nothing here boots a Kimi server.
  # Not wired under Git Bash: Kimi runs the command through cmd.exe there,
  # which cannot execute a bash launcher.
  _KIMI_USAGE_HELPER="$CLAUDE_DIR/skills/kimi-usage/scripts/kimi_usage.py"
  if [[ -n "$HOOK_BASH" ]]; then
    echo "  Skipped: Kimi status line (Git Bash: Kimi runs status_line.command via cmd.exe)"
  elif [[ -z "$PYTHON" ]]; then
    echo "  Skipped: Kimi status line (no python3 on PATH)"
  elif [[ ! -f "$KIMI_DIR/tui.toml" ]]; then
    # Kimi writes tui.toml on its first TUI run; same rule as config.toml
    # above — patch Kimi's file, never fabricate it.
    echo "  Skipped: Kimi status line (no tui.toml yet — run kimi once, then re-run install.sh or /kimi-usage setup)"
  elif [[ -f "$_KIMI_USAGE_HELPER" ]]; then
    if _kimi_sl_out=$("$PYTHON" "$_KIMI_USAGE_HELPER" setup 2>&1); then
      echo "  Configured: tui.toml [status_line] -> $KIMI_DIR/hooks/statusline.sh (quota pace; \`kimi-usage setup off\` restores the built-in footer)"
    else
      echo "  Skipped: Kimi status line — ${_kimi_sl_out#kimi-usage: }"
    fi
    unset _kimi_sl_out
  fi
  unset _KIMI_USAGE_HELPER

  # Kimi gets a Clade-owned view, never a mutated copy of Claude's live skills.
  # Ordinary and unknown user skills are symlinks. Only claude-only SKILL.md
  # files are materialized, with disableModelInvocation inserted when the source
  # has no disable key. The view controls extra_skill_dirs only after it builds.
  if [[ -n "$PYTHON" \
    && -f "$SCRIPT_DIR/configs/scripts/kimi-skill-compat.py" \
    && -f "$SCRIPT_DIR/configs/scripts/kimi-skill-view.py" ]]; then
    _KIMI_COMPAT_REPORT="$(mktemp)"
    if "$PYTHON" "$SCRIPT_DIR/configs/scripts/kimi-skill-compat.py" \
      --root "$SCRIPT_DIR/configs/skills" --json > "$_KIMI_COMPAT_REPORT"; then
      if ! "$PYTHON" "$SCRIPT_DIR/configs/scripts/kimi-skill-view.py" \
        --report "$_KIMI_COMPAT_REPORT" \
        --source "$CLAUDE_DIR/skills" \
        --view "$KIMI_DIR/clade-skills" \
        --config "$KIMI_DIR/config.toml"; then
        echo "  Skipped: Kimi skill view failed; extra_skill_dirs left unchanged"
      fi
    else
      echo "  Skipped: Kimi skill view (compatibility scan failed); extra_skill_dirs left unchanged"
    fi
    rm -f "$_KIMI_COMPAT_REPORT"
    unset _KIMI_COMPAT_REPORT
  else
    echo "  Skipped: Kimi skill view (no working Python or scanner); extra_skill_dirs left unchanged"
  fi
else
  echo "Kimi Code CLI not detected (~/.kimi-code missing) — skipping Kimi bridge"
  echo "  (install Kimi Code (@moonshot-ai/kimi-code) globally, then re-run install.sh, to enable it)"
fi
unset KIMI_DIR

# ─── 12. Summary ─────────────────────────────────────────────────────

echo ""
# ─── 13. Optional: set up sync (--sync flag) ─────────────────────────────────

for arg in "$@"; do
  if [[ "$arg" == "--sync" ]]; then
    echo ""
    echo "Setting up sync..."
    bash "$SCRIPT_DIR/configs/scripts/sync-setup.sh"
    break
  fi
  if [[ "$arg" == --sync=* ]]; then
    SYNC_BACKEND="${arg#--sync=}"
    echo ""
    echo "Setting up sync (backend: $SYNC_BACKEND)..."
    if [[ "$SYNC_BACKEND" == nfs:* ]]; then
      NFS_PATH="${SYNC_BACKEND#nfs:}"
      bash "$SCRIPT_DIR/configs/scripts/sync-setup.sh" --nfs "$NFS_PATH"
    else
      bash "$SCRIPT_DIR/configs/scripts/sync-setup.sh" "--$SYNC_BACKEND"
    fi
    break
  fi
done

# ─── 14. Sync prompt (if not already handled by --sync flag) ─────────────────

_sync_requested=false
for arg in "$@"; do
  [[ "$arg" == "--sync" || "$arg" == --sync=* ]] && _sync_requested=true && break
done

if [[ "$_sync_requested" == false && ! -f "$CLAUDE_DIR/.sync-config" ]]; then
  # Detect available backend
  _sync_available=""
  if [[ -d "$HOME/shared-nfs" ]]; then
    _sync_available="NFS detected at ~/shared-nfs"
  elif command -v gh &>/dev/null && gh auth status &>/dev/null 2>&1; then
    _sync_available="gh CLI detected"
  fi

  if [[ -n "$_sync_available" ]]; then
    echo ""
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    echo "Sync available ($_sync_available)"
    echo "Enable memory + skills sync across machines? [y/N] "
    read -r _sync_reply 2>/dev/null || _sync_reply="n"
    if [[ "$_sync_reply" =~ ^[Yy]$ ]]; then
      bash "$SCRIPT_DIR/configs/scripts/sync-setup.sh"
    else
      echo "  Skipped. Run './install.sh --sync' anytime to enable."
    fi
  fi
fi

echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "Installation complete!"
echo ""
echo "Installed components:"
echo "  Hooks:    $(ls "$CLAUDE_DIR/hooks/"*.sh 2>/dev/null | wc -l) scripts"
echo "  Agents:   $(ls "$CLAUDE_DIR/agents/"*.md 2>/dev/null | wc -l) definitions"
echo "  Codex:    $(ls "$CODEX_DIR/agents/"*.toml 2>/dev/null | wc -l) agent definitions, ${CODEX_HOOK_COUNT:-unavailable} Clade hook wirings in hooks.json"
echo "  Skills:   $(ls -d "$CLAUDE_DIR/skills/"*/ 2>/dev/null | wc -l) skills"
echo "  Scripts:  $(ls "$CLAUDE_DIR/scripts/"*.sh 2>/dev/null | wc -l) scripts"
echo "  Commands: $(ls "$CLAUDE_DIR/commands/"*.md 2>/dev/null | wc -l) commands"
if [[ -d "$HOME/.kimi-code" ]]; then
  # Count wirings, not adapter files: one decision-to-kimi.sh carries all twelve.
  # `|| true`: grep -c exits 2 when config.toml is missing and 1 when it counts
  # no line, and under `set -e` either ended the installer here.
  _kimi_wired="$(grep -c "^command = \".*$CLAUDE_DIR/hooks/" "$HOME/.kimi-code/config.toml" 2>/dev/null || true)"
  echo "  Kimi:     $(ls "$HOME/.kimi-code/agents/"*.md 2>/dev/null | wc -l) bridge agents, ${_kimi_wired:-0} Clade hooks wired in config.toml (skill view: $HOME/.kimi-code/clade-skills)"
  unset _kimi_wired
fi
echo ""
echo "Next steps:"
echo "  1. source ~/.zshrc   (or ~/.bashrc) to activate shell aliases"
echo "  2. Start a new Claude Code session to activate all hooks"
echo "  3. Use 'cc' to launch Claude Code in fully autonomous mode"
echo "  4. Run ./orchestrator/start.sh to open the Orchestrator Web UI"
echo ""
echo "Optional — enable memory sync across machines:"
echo "  ./install.sh --sync                       # auto-detect NFS or GitHub"
echo "  ./install.sh --sync=nfs:/path/to/nfs      # specify NFS path"
echo "  ./install.sh --sync=github                # force GitHub backend"
echo ""
echo "Optional — standing multi-agent orchestration (spends materially more):"
echo "  ./install.sh --ultracode                   # plan a workflow per task, <15 agents"
echo "  ./install.sh --ultracode=large             # same, up to 50 agents"
echo "  ./install.sh --ultracode=small             # same, under 5 agents"
echo ""
echo "Optional — context policy (autoCompactWindow 350000; opt-in while it is measured):"
echo "  ./install.sh --context-policy              # write it, only where you have not set your own"
echo "  ./install.sh --no-context-policy           # remove it, only if Clade wrote it"
echo "  python3 ~/.claude/scripts/context-policy.py status   # owner, shadowing, Codex/Kimi report"
echo ""
echo "If Clade saves you time, a star helps others find it:"
echo "  https://github.com/shenxingy/Clade"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
