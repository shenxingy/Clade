#!/usr/bin/env bash
# test-install.sh — CI executes what install.sh actually ships.
#
# Runs install.sh against a THROWAWAY $HOME under /tmp (never the real home)
# from a THROWAWAY copy of the repo. Covers: clean install, source immutability,
# bytecode exclusion, idempotent re-run, executable
# hooks, generated skill catalog, Cross-Project Rules preservation across
# reinstall (regression for commit ab06c33), settings.json hook-merge
# preserving unrelated keys, and symlink resolution.
#
# Usage: bash tests/test-install.sh

set -uo pipefail

# ─── Harness ──────────────────────────────────────────────────────────

TESTS_RUN=0
TESTS_PASSED=0
TESTS_FAILED=0

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
NC='\033[0m'

pass() {
  TESTS_RUN=$((TESTS_RUN + 1)); TESTS_PASSED=$((TESTS_PASSED + 1))
  echo -e "  ${GREEN}✓${NC} $1"
}

fail() {
  TESTS_RUN=$((TESTS_RUN + 1)); TESTS_FAILED=$((TESTS_FAILED + 1))
  echo -e "  ${RED}✗${NC} $1"
  [[ -n "${2:-}" ]] && echo -e "    ${RED}→ $2${NC}"
}

TESTS_SKIPPED=0
# A skip is not a pass: counted apart, and named in the summary.
skip() {
  TESTS_SKIPPED=$((TESTS_SKIPPED + 1))
  echo -e "  ${YELLOW}○ SKIP${NC} $1"
  [[ -n "${2:-}" ]] && echo -e "    ${YELLOW}→ $2${NC}"
}

section() { echo ""; echo -e "${YELLOW}━━━ $1 ━━━${NC}"; }

# ─── Sandbox setup ───────────────────────────────────────────────────

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REAL_HOME="$HOME"

SANDBOX="$(mktemp -d /tmp/clade-install-test-XXXXXX)"

# HARD SAFETY GATE: everything below operates on $HOME — refuse to continue
# unless the sandbox (and therefore the fake HOME) is provably under /tmp.
case "$SANDBOX" in
  /tmp/clade-install-test-*) : ;;
  *) echo "FATAL: sandbox '$SANDBOX' is not under /tmp — aborting before any write"; exit 1 ;;
esac

export HOME="$SANDBOX/home"
mkdir -p "$HOME"
case "$HOME" in
  /tmp/*) : ;;
  *) echo "FATAL: \$HOME '$HOME' is not under /tmp — aborting"; exit 1 ;;
esac
if [[ "$HOME" == "$REAL_HOME" ]]; then
  echo "FATAL: fake HOME equals real HOME — aborting"
  exit 1
fi

cleanup() { rm -rf "$SANDBOX"; }
trap cleanup EXIT

# Run from a throwaway copy of the repo (working tree, so uncommitted changes
# count) and seed artifacts that must never be deployed.
SRC="$SANDBOX/repo"
mkdir -p "$SRC"
tar -C "$REPO_ROOT" \
  --exclude='.git' \
  --exclude='orchestrator/.venv' \
  --exclude='node_modules' \
  --exclude='__pycache__' \
  -cf - . | tar -xf - -C "$SRC"

mkdir -p "$SRC/configs/scripts/__pycache__"
mkdir -p "$SRC/configs/skills/delivery/scripts/__pycache__"
printf 'stale bytecode\n' > "$SRC/configs/scripts/__pycache__/stale.cpython-312.pyc"
printf 'stale bytecode\n' > "$SRC/configs/skills/delivery/scripts/__pycache__/stale.cpython-312.pyc"

# A local install may diagnose stale repository facts, but must never rewrite
# the checkout. Make the copied fact intentionally stale to exercise that path.
python3 - "$SRC/docs/facts.json" <<'PY'
import json
import sys
from pathlib import Path

path = Path(sys.argv[1])
data = json.loads(path.read_text())
data["facts"][0]["value"] = 0
path.write_text(json.dumps(data, indent=2) + "\n")
PY
cp "$SRC/docs/facts.json" "$SANDBOX/facts-before-install.json"

echo "Sandbox: $SANDBOX"
echo "Fake HOME: $HOME"

# Hermetic Claude Code. install.sh §8d (context policy) runs `claude --version`
# whenever it has something to write or retract. A developer machine has a real
# claude on PATH and CI's install-test job has none, so the same run would take
# two paths; shadow it with a claude that is never there. The context policy's
# own behaviour is pinned in tests/test-context-policy-install.sh.
NO_CLAUDE_BIN="$SANDBOX/no-claude-bin"
mkdir -p "$NO_CLAUDE_BIN"
printf '#!/usr/bin/env bash\necho "claude: command not found" >&2\nexit 127\n' > "$NO_CLAUDE_BIN/claude"
chmod +x "$NO_CLAUDE_BIN/claude"
export PATH="$NO_CLAUDE_BIN:$PATH"

# A shell rc file so the alias step has something to append to
touch "$HOME/.bashrc"

# ─── Suite 1: Fresh install ───────────────────────────────────────────

section "Fresh install into empty \$HOME"

install_log="$SANDBOX/install-1.log"
if bash "$SRC/install.sh" </dev/null >"$install_log" 2>&1; then
  pass "install.sh exits 0 on fresh install"
else
  fail "install.sh exits 0 on fresh install" "see $install_log"
  tail -30 "$install_log"
fi

CLAUDE_DIR="$HOME/.claude"

[[ -d "$CLAUDE_DIR/hooks" ]] && pass "hooks dir created" || fail "hooks dir created"

hook_count=0; nonexec=0
for hook in "$CLAUDE_DIR/hooks/"*.sh; do
  [[ -f "$hook" ]] || continue
  hook_count=$((hook_count + 1))
  [[ -x "$hook" ]] || nonexec=$((nonexec + 1))
done
if [[ $hook_count -gt 0 && $nonexec -eq 0 ]]; then
  pass "all $hook_count installed hooks are executable"
else
  fail "all installed hooks are executable" "$hook_count hooks, $nonexec not executable"
fi

# Path-scoped rules: rule-injector.sh ships and its global rules dir exists
[[ -d "$CLAUDE_DIR/rules" ]] \
  && pass "global rules dir created (~/.claude/rules)" \
  || fail "global rules dir created (~/.claude/rules)"
[[ -x "$CLAUDE_DIR/hooks/rule-injector.sh" ]] \
  && pass "rule-injector.sh installed and executable" \
  || fail "rule-injector.sh installed and executable"

# Output styles: the one primitive that edits the SYSTEM prompt, so CLAUDE.md
# cannot substitute for it. Shipped but never auto-activated.
[[ -d "$CLAUDE_DIR/output-styles" ]] \
  && pass "output-styles dir created (~/.claude/output-styles)" \
  || fail "output-styles dir created (~/.claude/output-styles)"

style_count=0; style_bad=0
for style in "$CLAUDE_DIR/output-styles/"*.md; do
  [[ -f "$style" ]] || continue
  style_count=$((style_count + 1))
  # A style missing keep-coding-instructions silently DROPS Claude Code's
  # built-in engineering instructions — catastrophic for a coding toolkit.
  head -1 "$style" | grep -q '^---$' || style_bad=$((style_bad + 1))
  grep -q '^description:' "$style" || style_bad=$((style_bad + 1))
  grep -q '^keep-coding-instructions: true$' "$style" || style_bad=$((style_bad + 1))
done
if [[ $style_count -gt 0 && $style_bad -eq 0 ]]; then
  pass "all $style_count output styles have frontmatter and keep coding instructions"
else
  fail "output styles well-formed" "$style_count styles, $style_bad frontmatter problems"
fi

# Shipping a style must not silently change how every session talks.
if grep -q '"outputStyle"' "$CLAUDE_DIR/settings.json" 2>/dev/null; then
  fail "install does not activate an output style" "settings.json sets outputStyle"
else
  pass "install ships output styles without activating one"
fi

# Unset `attribution` makes Claude Code add `Co-Authored-By: Claude` to every
# commit. A fresh install must turn both trailers off.
if command -v jq &>/dev/null; then
  jq -e '.attribution.commit == "" and .attribution.pr == ""' \
    "$CLAUDE_DIR/settings.json" >/dev/null 2>&1 \
    && pass "fresh install disables commit and PR attribution" \
    || fail "fresh install disables commit and PR attribution" \
            "attribution=$(jq -c '.attribution' "$CLAUDE_DIR/settings.json" 2>/dev/null)"

  # Claude Code 2.1.334's built-in /ship refuses to load Clade's /ship
  # ("Not loaded: your /ship") unless "ship-local" is "off" in skillOverrides.
  jq -e '.skillOverrides["ship-local"] == "off"' "$CLAUDE_DIR/settings.json" >/dev/null 2>&1 \
    && pass "fresh install turns off the built-in /ship so Clade's /ship loads" \
    || fail "fresh install turns off the built-in /ship so Clade's /ship loads" \
            "ship-local=$(jq -c '.skillOverrides["ship-local"]' "$CLAUDE_DIR/settings.json" 2>/dev/null)"
fi

# Mid-flight worker steering: mailbox-drain.sh ships with the hook set
[[ -x "$CLAUDE_DIR/hooks/mailbox-drain.sh" ]] \
  && pass "mailbox-drain.sh installed and executable" \
  || fail "mailbox-drain.sh installed and executable"

agent_count=$(ls "$CLAUDE_DIR/agents/"*.md 2>/dev/null | wc -l | tr -d ' ')
[[ "$agent_count" -gt 0 ]] && pass "agents installed ($agent_count)" || fail "agents installed"

CODEX_DIR="$HOME/.codex"
codex_agent_count=$(ls "$CODEX_DIR/agents/"*.toml 2>/dev/null | wc -l | tr -d ' ')
[[ "$codex_agent_count" -eq 2 ]] \
  && pass "Codex cheap-tier agents installed ($codex_agent_count)" \
  || fail "Codex cheap-tier agents installed" "found $codex_agent_count, want 2"
grep -q '^## Adaptive Delegation$' "$CODEX_DIR/AGENTS.md" \
  && pass "Codex adaptive-delegation instructions installed" \
  || fail "Codex adaptive-delegation instructions installed"
grep -q '^## Delivery Completion$' "$CODEX_DIR/AGENTS.md" \
  && pass "Codex delivery-completion instructions installed" \
  || fail "Codex delivery-completion instructions installed"
grep -q 'Never report `DONE` while task-owned changes are uncommitted' "$CODEX_DIR/AGENTS.md" \
  && pass "Codex dirty-DONE guard installed" \
  || fail "Codex dirty-DONE guard installed"
grep -q 'The local run is the gate; hosted CI is the receipt.' "$CODEX_DIR/AGENTS.md" \
  && pass "Codex local-CI-first policy installed" \
  || fail "Codex local-CI-first policy installed"
grep -q 'Separate verified, unverified, and unmeasurable results.' "$CODEX_DIR/AGENTS.md" \
  && pass "Codex evidence-first policy installed" \
  || fail "Codex evidence-first policy installed"
grep -q 'Trace settings from definition through read, callsite, and observable effect.' "$CODEX_DIR/AGENTS.md" \
  && pass "Codex settings-wiring policy installed" \
  || fail "Codex settings-wiring policy installed"
grep -q "^## Don't Block$" "$CODEX_DIR/AGENTS.md" \
  && pass "Codex don't-block ladder installed" \
  || fail "Codex don't-block ladder installed"

section "Vendor-neutral AGENTS.md channel (~/.agents)"

# configs/AGENTS.md is the canonical wording in the AGENTS.md open standard.
# It must reach the shared cross-tool location with the managed-block markers,
# and the merge must survive user-authored content in the same file.
grep -qF '<!-- BEGIN CLADE -->' "$HOME/.agents/AGENTS.md" \
  && pass "~/.agents/AGENTS.md carries the Clade managed block" \
  || fail "~/.agents/AGENTS.md carries the Clade managed block"
grep -q '^## Don.t block$' "$HOME/.agents/AGENTS.md" \
  && pass "~/.agents/AGENTS.md carries the don't-block ladder" \
  || fail "~/.agents/AGENTS.md carries the don't-block ladder"
diff <(sed -n '/<!-- BEGIN CLADE -->/,/<!-- END CLADE -->/p' "$HOME/.agents/AGENTS.md" | sed '1d;$d') \
     "$SRC/configs/AGENTS.md" >/dev/null 2>&1 \
  && pass "managed block content matches configs/AGENTS.md byte-for-byte" \
  || fail "managed block content matches configs/AGENTS.md byte-for-byte"

# Merge, not replace: user content outside the markers must survive a re-run
# and the block must stay single. The first re-run may normalize whitespace
# around the block (trim blank lines before re-adding the separator), so
# byte-identity is asserted on the SECOND re-run — that is idempotency.
printf '\n## My own notes\n\nPersonal instruction that predates Clade.\n' >> "$HOME/.agents/AGENTS.md"
bash "$SRC/install.sh" </dev/null >/dev/null 2>&1 || true
grep -q 'Personal instruction that predates Clade.' "$HOME/.agents/AGENTS.md" \
  && pass "re-run preserves user-authored content outside the block" \
  || fail "re-run preserves user-authored content outside the block"
[[ "$(grep -Fxc '<!-- BEGIN CLADE -->' "$HOME/.agents/AGENTS.md")" -eq 1 \
   && "$(grep -Fxc '<!-- END CLADE -->' "$HOME/.agents/AGENTS.md")" -eq 1 ]] \
  && pass "re-run keeps exactly one managed block" \
  || fail "re-run keeps exactly one managed block"
_agents_sha=$(sha256sum "$HOME/.agents/AGENTS.md" | cut -d' ' -f1)
bash "$SRC/install.sh" </dev/null >/dev/null 2>&1 || true
[[ "$(sha256sum "$HOME/.agents/AGENTS.md" | cut -d' ' -f1)" == "$_agents_sha" ]] \
  && pass "second re-run is byte-identical (idempotent)" \
  || fail "second re-run is byte-identical (idempotent)"
unset _agents_sha

script_count=$(ls "$CLAUDE_DIR/scripts/"*.sh 2>/dev/null | wc -l | tr -d ' ')
[[ "$script_count" -gt 0 ]] && pass "scripts installed ($script_count)" || fail "scripts installed"

if find "$CLAUDE_DIR/scripts" "$CLAUDE_DIR/skills" \
    \( -type d -name __pycache__ -o -type f \( -name '*.pyc' -o -name '*.pyo' \) \) \
    -print -quit | grep -q .; then
  fail "install excludes Python bytecode caches"
else
  pass "install excludes Python bytecode caches"
fi

if cmp -s "$SRC/docs/facts.json" "$SANDBOX/facts-before-install.json"; then
  pass "install leaves source checkout facts unchanged"
else
  fail "install leaves source checkout facts unchanged"
fi

# SessionEnd shadow cleanup ships with the hook set
[[ -x "$CLAUDE_DIR/hooks/session-end-cleanup.sh" ]] \
  && pass "session-end-cleanup.sh installed and executable" \
  || fail "session-end-cleanup.sh installed and executable"

# Subagent recursion cap — "subagents must not delegate recursively" needs a
# real control now that Claude Code 2.1.221 defaults the spawn depth to 3.
if command -v jq &>/dev/null; then
  depth=$(jq -r '.env.CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH // ""' \
    "$CLAUDE_DIR/settings.json" 2>/dev/null)
  [[ "$depth" == "1" ]] \
    && pass "fresh install caps subagent spawn depth at 1" \
    || fail "fresh install caps subagent spawn depth at 1" "got '$depth'"

  # The depth merge must not have wiped the template's own env keys.
  if jq -e '.env | has("TG_BOT_TOKEN") and has("TG_CHAT_ID")' \
      "$CLAUDE_DIR/settings.json" >/dev/null 2>&1; then
    pass "depth merge preserves the template's env keys"
  else
    fail "depth merge preserves the template's env keys"
  fi
fi

# ─── Suite 2: Generated skill catalog ────────────────────────────────

section "Generated skill catalog (available_skills.md)"

CATALOG="$CLAUDE_DIR/available_skills.md"
if [[ -s "$CATALOG" ]]; then
  pass "available_skills.md generated and non-empty"
else
  fail "available_skills.md generated and non-empty"
fi

skill_entries=$(grep -c '^## ' "$CATALOG" 2>/dev/null || true)
skill_entries=${skill_entries:-0}
if [[ "$skill_entries" -gt 0 ]]; then
  pass "catalog lists $skill_entries skills (>0)"
else
  fail "catalog lists >0 skills"
fi

grep -q '^## commit$' "$CATALOG" \
  && pass "catalog contains the commit skill" \
  || fail "catalog contains the commit skill"

# Regression: folded `description: >` frontmatter used to surface as a bare
# '>' line in the catalog (line-based awk parser)
if grep -qx '>' "$CATALOG"; then
  fail "catalog has no mangled '>' description lines"
else
  pass "catalog has no mangled '>' description lines"
fi

# Migration (2026-07-10): the agents/ mirror was dropped — CC native skill
# discovery replaced it and the 20KB copy overflowed the hook inline limit.
# install.sh now removes any stale copy; assert the cleanup actually runs.
if [[ -e "$CLAUDE_DIR/agents/available-skills.md" ]]; then
  fail "stale agents/available-skills.md mirror removed by install"
else
  pass "stale agents/available-skills.md mirror removed by install"
fi

# ─── Suite 3: Reinstall preserves learned rules + settings ────────────

section "Reinstall preserves Cross-Project Rules and settings"

SENTINEL_RULE="learned-rule-sentinel-7f3a"
CODEX_SENTINEL="codex-user-rule-sentinel-28c1"
{
  cat "$CLAUDE_DIR/CLAUDE.md"
  echo ""
  echo "## Cross-Project Rules"
  echo "- $SENTINEL_RULE: never delete me"
} > "$CLAUDE_DIR/CLAUDE.md.new"
mv "$CLAUDE_DIR/CLAUDE.md.new" "$CLAUDE_DIR/CLAUDE.md"
printf '\n## User Rules\n- %s\n' "$CODEX_SENTINEL" >> "$CODEX_DIR/AGENTS.md"

ENV_SENTINEL="user-env-sentinel-4b9d"
if command -v jq &>/dev/null; then
  # Seed BOTH a top-level user key and a user-authored key inside `env`. The
  # depth cap lands in `env`, which is user-owned territory, so it must be merged
  # into rather than replaced. Then two hooks of the user's own, one in an event
  # Clade also wires, and one Clade wired in an earlier version.
  jq --arg s "$ENV_SENTINEL" \
    '. + {model: "sentinel-model-keep"}
     | .env = ((.env // {}) + {MY_OWN_VAR: $s})
     | .hooks.Stop += [{hooks: [{type: "command", command: "bash /opt/mine/stop.sh", timeout: 9}]}]
     | .hooks.Stop += [{hooks: [{type: "command", command: "~/.claude/hooks/doc-align-check.sh"}]}]
     | .hooks.MyEvent = [{matcher: "mine", hooks: [{type: "command", command: "~/.claude/hooks/my-own.sh"}]}]' \
    "$CLAUDE_DIR/settings.json" \
    > "$CLAUDE_DIR/settings.json.new" 2>/dev/null \
    && mv "$CLAUDE_DIR/settings.json.new" "$CLAUDE_DIR/settings.json"

  # Reproduce the real upgrade state: every machine installed before the deny
  # list shipped carries settings.json with NO permissions key at all, because
  # the merge path only ever wrote .hooks and .statusLine. Seed a user-authored
  # allow + deny alongside it so the union is exercised, not just the empty case.
  jq '.permissions = {allow: ["Bash(mytool:*)"], deny: ["Read(~/my-secrets/**)"]}' \
    "$CLAUDE_DIR/settings.json" \
    > "$CLAUDE_DIR/settings.json.new" 2>/dev/null \
    && mv "$CLAUDE_DIR/settings.json.new" "$CLAUDE_DIR/settings.json"

  # Upgrade state for attribution: a machine installed before it shipped has no
  # `commit` key (so Claude co-authors every commit), and a user may have set
  # `pr` themselves. The merge must fill the first and keep the second.
  jq '.attribution = {pr: "user-pr-keep"}' \
    "$CLAUDE_DIR/settings.json" \
    > "$CLAUDE_DIR/settings.json.new" 2>/dev/null \
    && mv "$CLAUDE_DIR/settings.json.new" "$CLAUDE_DIR/settings.json"

  # Upgrade state for the /ship override: a machine installed before it shipped
  # has skillOverrides without "ship-local". The merge must add it.
  jq 'del(.skillOverrides["ship-local"])' \
    "$CLAUDE_DIR/settings.json" \
    > "$CLAUDE_DIR/settings.json.new" 2>/dev/null \
    && mv "$CLAUDE_DIR/settings.json.new" "$CLAUDE_DIR/settings.json"
fi

# Seed a stale pre-migration mirror so the reinstall exercises the cleanup path
echo "stale pre-2026-07-10 mirror" > "$CLAUDE_DIR/agents/available-skills.md"
mkdir -p "$CLAUDE_DIR/skills/ads/references/references" "$CLAUDE_DIR/skills/private"
echo "stale nested copy" > "$CLAUDE_DIR/skills/ads/references/references/stale.md"
printf '%s\n' '---' 'name: private' 'description: User-owned test skill.' '---' > "$CLAUDE_DIR/skills/private/SKILL.md"

# ~/.claude/output-styles/ is shared with the user's own styles, so the installer
# copies by name instead of mirroring the directory — a mirror would delete these.
mkdir -p "$CLAUDE_DIR/output-styles"
printf '%s\n' '---' 'name: My Own Style' 'description: User-authored.' '---' \
  > "$CLAUDE_DIR/output-styles/my-own.md"

# Codex profiles (CODEX_HOME=~/.codex-profiles/<name>): one with its own
# AGENTS.md carrying a stale block, one linked to ~/.codex/AGENTS.md, one with none.
PROFILES="$HOME/.codex-profiles"
mkdir -p "$PROFILES/own" "$PROFILES/linked" "$PROFILES/none"
printf '%s\n' '# profile-user-rule-7f3a' '' '<!-- BEGIN CLADE ADAPTIVE DELEGATION -->' \
  'stale-profile-block-7f3a' '<!-- END CLADE ADAPTIVE DELEGATION -->' > "$PROFILES/own/AGENTS.md"
ln -s "$CODEX_DIR/AGENTS.md" "$PROFILES/linked/AGENTS.md"

install_log2="$SANDBOX/install-2.log"
if bash "$SRC/install.sh" </dev/null >"$install_log2" 2>&1; then
  pass "second install.sh run exits 0 (idempotent)"
else
  fail "second install.sh run exits 0 (idempotent)" "see $install_log2"
  tail -30 "$install_log2"
fi

section "Codex profiles with their own AGENTS.md get the current block"
own="$PROFILES/own/AGENTS.md"
own_user=$(grep -c 'profile-user-rule-7f3a' "$own" 2>/dev/null || true)
own_block=$(grep -c '<!-- BEGIN CLADE ADAPTIVE DELEGATION -->' "$own" 2>/dev/null || true)
own_delivery=$(grep -c '^## Delivery Completion$' "$own" 2>/dev/null || true)
if [[ "${own_user:-0}" -eq 1 && "${own_block:-0}" -eq 1 && "${own_delivery:-0}" -eq 1 ]] \
   && ! grep -q 'stale-profile-block-7f3a' "$own"; then
  pass "a profile's own AGENTS.md: stale block replaced, user text kept once"
else
  fail "a profile's own AGENTS.md: stale block replaced, user text kept once" \
    "user=$own_user block=$own_block delivery=$own_delivery stale=$(grep -c stale-profile-block-7f3a "$own")"
fi
[[ -L "$PROFILES/linked/AGENTS.md" ]] \
  && pass "a profile's linked AGENTS.md stays a link" \
  || fail "a profile's linked AGENTS.md stays a link"
[[ ! -e "$PROFILES/none/AGENTS.md" ]] \
  && pass "a profile with no AGENTS.md gets none created" \
  || fail "a profile with no AGENTS.md gets none created"
grep -qF "Refreshed the Clade block in $own" "$install_log2" \
  && pass "install names each refreshed profile file" \
  || fail "install names each refreshed profile file" "see $install_log2"

if [[ -e "$CLAUDE_DIR/agents/available-skills.md" ]]; then
  fail "reinstall migrates away stale agents/available-skills.md"
else
  pass "reinstall migrates away stale agents/available-skills.md"
fi

if [[ -e "$CLAUDE_DIR/skills/ads/references/references" ]]; then
  fail "reinstall removes stale nested repo-managed skill content"
else
  pass "reinstall removes stale nested repo-managed skill content"
fi
[[ -f "$CLAUDE_DIR/skills/private/SKILL.md" ]] \
  && pass "reinstall preserves unrelated user-owned skills" \
  || fail "reinstall preserves unrelated user-owned skills"

[[ -f "$CLAUDE_DIR/output-styles/my-own.md" ]] \
  && pass "reinstall preserves user-authored output styles" \
  || fail "reinstall preserves user-authored output styles"

# Regression for ab06c33: plain cp used to clobber the learned-rules section
sentinel_count=$(grep -c "$SENTINEL_RULE" "$CLAUDE_DIR/CLAUDE.md" 2>/dev/null || true)
sentinel_count=${sentinel_count:-0}
if [[ "$sentinel_count" -eq 1 ]]; then
  pass "Cross-Project Rules survive reinstall (exactly once)"
else
  fail "Cross-Project Rules survive reinstall" "sentinel found $sentinel_count times (want 1)"
fi

grep -q "Agent Ground Rules" "$CLAUDE_DIR/CLAUDE.md" \
  && pass "Agent Ground Rules present after reinstall" \
  || fail "Agent Ground Rules present after reinstall"

codex_sentinel_count=$(grep -c "$CODEX_SENTINEL" "$CODEX_DIR/AGENTS.md" 2>/dev/null || true)
codex_block_count=$(grep -c '<!-- BEGIN CLADE ADAPTIVE DELEGATION -->' "$CODEX_DIR/AGENTS.md" 2>/dev/null || true)
codex_delivery_count=$(grep -c '^## Delivery Completion$' "$CODEX_DIR/AGENTS.md" 2>/dev/null || true)
[[ "$codex_sentinel_count" -eq 1 ]] \
  && pass "Codex user instructions survive reinstall" \
  || fail "Codex user instructions survive reinstall" "sentinel found $codex_sentinel_count times"
[[ "$codex_block_count" -eq 1 ]] \
  && pass "Codex managed instructions remain idempotent" \
  || fail "Codex managed instructions remain idempotent" "block found $codex_block_count times"
[[ "$codex_delivery_count" -eq 1 ]] \
  && pass "Codex delivery instructions remain idempotent" \
  || fail "Codex delivery instructions remain idempotent" "section found $codex_delivery_count times"

if command -v jq &>/dev/null; then
  model_val=$(jq -r '.model // ""' "$CLAUDE_DIR/settings.json" 2>/dev/null)
  [[ "$model_val" == "sentinel-model-keep" ]] \
    && pass "settings.json merge preserves unrelated keys" \
    || fail "settings.json merge preserves unrelated keys" "model='$model_val'"

  attr_val=$(jq -c '.attribution' "$CLAUDE_DIR/settings.json" 2>/dev/null)
  jq -e '.attribution.commit == ""' "$CLAUDE_DIR/settings.json" >/dev/null 2>&1 \
    && pass "reinstall disables commit attribution on an upgraded settings.json" \
    || fail "reinstall disables commit attribution on an upgraded settings.json" \
            "attribution=$attr_val"
  jq -e '.skillOverrides["ship-local"] == "off"' "$CLAUDE_DIR/settings.json" >/dev/null 2>&1 \
    && pass "reinstall turns off the built-in /ship on an upgraded settings.json" \
    || fail "reinstall turns off the built-in /ship on an upgraded settings.json" \
            "ship-local=$(jq -c '.skillOverrides["ship-local"]' "$CLAUDE_DIR/settings.json" 2>/dev/null)"
  jq -e '.attribution.pr == "user-pr-keep"' "$CLAUDE_DIR/settings.json" >/dev/null 2>&1 \
    && pass "reinstall keeps a user-set attribution value" \
    || fail "reinstall keeps a user-set attribution value" "attribution=$attr_val"

  # The deny list is the only permission control that still binds under
  # --dangerously-skip-permissions, which is how every Clade worker spawns.
  # Before 2026-08-29 the merge path never wrote .permissions, so these rules
  # reached fresh installs only and every upgraded machine ran without them.
  missing_deny=""
  while read -r rule; do
    jq -e --arg r "$rule" '.permissions.deny | index($r)' \
      "$CLAUDE_DIR/settings.json" >/dev/null 2>&1 || missing_deny="$missing_deny $rule"
  done < <(jq -r '.permissions.deny[]' "$SRC/templates/settings.json")
  [[ -z "$missing_deny" ]] \
    && pass "reinstall merges the template deny rules into existing settings.json" \
    || fail "reinstall merges the template deny rules into existing settings.json" \
            "missing:$missing_deny"

  jq -e '.permissions.deny | index("Read(~/my-secrets/**)")' \
    "$CLAUDE_DIR/settings.json" >/dev/null 2>&1 \
    && pass "reinstall preserves a user-authored deny rule" \
    || fail "reinstall preserves a user-authored deny rule"

  jq -e '.permissions.allow | index("Bash(mytool:*)")' \
    "$CLAUDE_DIR/settings.json" >/dev/null 2>&1 \
    && pass "reinstall preserves a user-authored allow rule" \
    || fail "reinstall preserves a user-authored allow rule"

  # Deny-only union on purpose: silently adopting the template's allow list
  # would grant an autonomous worker capability the user never opted into.
  jq -e '.permissions.allow | index("Bash(pytest:*)")' \
    "$CLAUDE_DIR/settings.json" >/dev/null 2>&1 \
    && fail "reinstall does not silently widen the allow list" \
            "template allow rule leaked into an existing settings.json" \
    || pass "reinstall does not silently widen the allow list"

  dup_deny=$(jq -r '.permissions.deny | length as $n | (unique | length) as $u
                    | if $n == $u then "ok" else "dupes" end' \
             "$CLAUDE_DIR/settings.json" 2>/dev/null)
  [[ "$dup_deny" == "ok" ]] \
    && pass "deny union de-duplicates across reinstalls" \
    || fail "deny union de-duplicates across reinstalls" "$dup_deny"

  hooks_type=$(jq -r '.hooks | type' "$CLAUDE_DIR/settings.json" 2>/dev/null)
  [[ "$hooks_type" == "object" ]] \
    && pass "settings.json has hooks after merge" \
    || fail "settings.json has hooks after merge" "hooks type='$hooks_type'"

  # Clade's hooks as the repository has them, then the user's; the retired one is gone.
  hooks_want=$(jq -S '.hooks | .Stop += [{hooks: [{type: "command", command: "bash /opt/mine/stop.sh", timeout: 9}]}]
     | .MyEvent = [{matcher: "mine", hooks: [{type: "command", command: "~/.claude/hooks/my-own.sh"}]}]' "$SRC/configs/settings-hooks.json")
  hooks_diff=$(diff <(echo "$hooks_want") <(jq -S .hooks "$CLAUDE_DIR/settings.json") 2>&1 | head -5)
  [[ -z "$hooks_diff" ]] \
    && pass "reinstall keeps the user's own hooks behind Clade's and drops a retired one of Clade's" \
    || fail "reinstall keeps the user's own hooks behind Clade's and drops a retired one of Clade's" "$hooks_diff"
  grep -qF 'Kept your own hooks: Stop 1, MyEvent 1' "$install_log2" \
    && pass "the install says which events hold hooks it kept" \
    || fail "the install says which events hold hooks it kept" "$(grep -F 'own hooks' "$install_log2")"

  if jq -e '[.hooks.PostToolUse[].hooks[].id] | index("rule-injector")' \
      "$CLAUDE_DIR/settings.json" >/dev/null 2>&1; then
    pass "rule-injector wired into PostToolUse hooks"
  else
    fail "rule-injector wired into PostToolUse hooks"
  fi

  if jq -e '[.hooks.PostToolUse[].hooks[].id] | index("mailbox-drain")' \
      "$CLAUDE_DIR/settings.json" >/dev/null 2>&1; then
    pass "mailbox-drain wired into PostToolUse hooks"
  else
    fail "mailbox-drain wired into PostToolUse hooks"
  fi

  if jq -e '[.hooks.SessionEnd[].hooks[].id] | index("session-end-cleanup")' \
      "$CLAUDE_DIR/settings.json" >/dev/null 2>&1; then
    pass "session-end-cleanup wired into SessionEnd hooks"
  else
    fail "session-end-cleanup wired into SessionEnd hooks"
  fi

  # ── Subagent depth: idempotent, and non-destructive to user env keys ──
  depth=$(jq -r '.env.CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH // ""' \
    "$CLAUDE_DIR/settings.json" 2>/dev/null)
  [[ "$depth" == "1" ]] \
    && pass "subagent depth cap survives reinstall (idempotent)" \
    || fail "subagent depth cap survives reinstall" "got '$depth'"

  env_sentinel_val=$(jq -r '.env.MY_OWN_VAR // ""' "$CLAUDE_DIR/settings.json" 2>/dev/null)
  [[ "$env_sentinel_val" == "$ENV_SENTINEL" ]] \
    && pass "depth merge preserves user-authored keys in env" \
    || fail "depth merge preserves user-authored keys in env" "got '$env_sentinel_val'"

  # A merge that replaced `env` wholesale would also have dropped these.
  if jq -e '.env | has("TG_BOT_TOKEN") and has("TG_CHAT_ID")' \
      "$CLAUDE_DIR/settings.json" >/dev/null 2>&1; then
    pass "reinstall preserves the template env keys alongside the cap"
  else
    fail "reinstall preserves the template env keys alongside the cap"
  fi

  # The cap is a real Claude Code control, not an invented settings key: the
  # 2.1.227 binary reads CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH from the process
  # env (settings `env` feeds it) and has no `maxSubagentDepth` key at all.
  if jq -e 'has("maxSubagentDepth")' "$CLAUDE_DIR/settings.json" >/dev/null 2>&1; then
    fail "no inert maxSubagentDepth key written" "that key does not exist in Claude Code"
  else
    pass "no inert maxSubagentDepth key written"
  fi
else
  echo "  (jq not available — skipping settings merge checks)"
fi

# ─── Suite 4: Windows/Git Bash settings commands ────────────────────

section "Windows/Git Bash fresh + existing settings"

if command -v jq &>/dev/null; then
  WINDOWS_HOME="$SANDBOX/windows-home"
  WINDOWS_BIN="$SANDBOX/windows-bin"
  mkdir -p "$WINDOWS_HOME" "$WINDOWS_BIN"
  touch "$WINDOWS_HOME/.bashrc"

  cat > "$WINDOWS_BIN/uname" <<'SH'
#!/bin/sh
printf '%s\n' 'MINGW64_NT-10.0'
SH
  cat > "$WINDOWS_BIN/cygpath" <<'SH'
#!/bin/sh
printf '%s\n' 'C:\Program Files\Git\bin\bash.exe'
SH
  cat > "$WINDOWS_BIN/bash" <<'SH'
#!/bin/sh
exec /bin/bash "$@"
SH
  chmod +x "$WINDOWS_BIN/uname" "$WINDOWS_BIN/cygpath" "$WINDOWS_BIN/bash"

  windows_install_log="$SANDBOX/install-windows-1.log"
  if HOME="$WINDOWS_HOME" PATH="$WINDOWS_BIN:$PATH" \
      /bin/bash "$SRC/install.sh" </dev/null >"$windows_install_log" 2>&1; then
    pass "Windows/Git Bash fresh install exits 0"
  else
    fail "Windows/Git Bash fresh install exits 0" "see $windows_install_log"
    tail -30 "$windows_install_log"
  fi

  WINDOWS_SETTINGS="$WINDOWS_HOME/.claude/settings.json"
  WINDOWS_PREFIX='"C:\Program Files\Git\bin\bash.exe" -c "exec '
  if jq -e --arg prefix "$WINDOWS_PREFIX" '
      [.. | objects | select(has("command")) | .command
       | startswith($prefix)] | length > 0 and all
    ' "$WINDOWS_SETTINGS" >/dev/null 2>&1; then
    pass "fresh Windows settings wrap every hook + statusLine command"
  else
    fail "fresh Windows settings wrap every hook + statusLine command"
  fi
  # The Git Bash rewrite rebuilds the statusLine object; refreshInterval is added after it.
  if jq -e '.statusLine.refreshInterval == 10' "$WINDOWS_SETTINGS" >/dev/null 2>&1; then
    pass "fresh Windows settings keep statusLine.refreshInterval 10 through the rewrite"
  else
    fail "fresh Windows settings keep statusLine.refreshInterval 10 through the rewrite" \
      "statusLine=$(jq -c .statusLine "$WINDOWS_SETTINGS" 2>/dev/null)"
  fi

  jq '. + {model: "windows-sentinel-keep"} | .statusLine.refreshInterval = 4' "$WINDOWS_SETTINGS" \
    > "$WINDOWS_SETTINGS.new"
  mv "$WINDOWS_SETTINGS.new" "$WINDOWS_SETTINGS"
  windows_install_log2="$SANDBOX/install-windows-2.log"
  if HOME="$WINDOWS_HOME" PATH="$WINDOWS_BIN:$PATH" \
      /bin/bash "$SRC/install.sh" </dev/null >"$windows_install_log2" 2>&1; then
    pass "Windows/Git Bash reinstall exits 0"
  else
    fail "Windows/Git Bash reinstall exits 0" "see $windows_install_log2"
    tail -30 "$windows_install_log2"
  fi

  if jq -e --arg prefix "$WINDOWS_PREFIX" '
      .model == "windows-sentinel-keep"
      and ([.. | objects | select(has("command")) | .command
            | startswith($prefix)] | length > 0 and all)
    ' "$WINDOWS_SETTINGS" >/dev/null 2>&1; then
    pass "existing Windows settings preserve user keys and wrapped commands"
  else
    fail "existing Windows settings preserve user keys and wrapped commands"
  fi
  if jq -e '.statusLine.refreshInterval == 4' "$WINDOWS_SETTINGS" >/dev/null 2>&1; then
    pass "a Windows reinstall keeps the refreshInterval the user set"
  else
    fail "a Windows reinstall keeps the refreshInterval the user set" \
      "statusLine=$(jq -c .statusLine "$WINDOWS_SETTINGS" 2>/dev/null)"
  fi
else
  echo "  (jq not available — skipping Windows settings checks)"
fi

# ─── Suite 5: Idempotency markers ────────────────────────────────────

section "Idempotency markers"

if [[ -f "$CLAUDE_DIR/.kit-checksum" ]]; then
  pass ".kit-checksum written"
  cs1=$(cat "$CLAUDE_DIR/.kit-checksum")
  bash "$SRC/install.sh" </dev/null >/dev/null 2>&1
  cs2=$(cat "$CLAUDE_DIR/.kit-checksum")
  [[ -n "$cs1" && "$cs1" == "$cs2" ]] \
    && pass ".kit-checksum stable across reinstalls" \
    || fail ".kit-checksum stable across reinstalls" "'$cs1' vs '$cs2'"
else
  fail ".kit-checksum written"
fi

[[ "$(cat "$CLAUDE_DIR/.kit-source-dir" 2>/dev/null)" == "$SRC" ]] \
  && pass ".kit-source-dir points at the install source" \
  || fail ".kit-source-dir points at the install source"

# Aliases were appended exactly once across all three install runs
alias_count=$(grep -c "dangerously-skip-permissions" "$HOME/.bashrc" 2>/dev/null || true)
alias_count=${alias_count:-0}
if [[ "$alias_count" -eq 2 ]]; then  # one claude= line + one cc= line
  pass "shell aliases appended exactly once across reinstalls"
else
  fail "shell aliases appended exactly once" "found $alias_count alias lines (want 2)"
fi

# ─── Suite 6: Symlinks resolve ───────────────────────────────────────

section "Symlinks"

for pair in "committer:committer.sh" "slt:statusline-toggle.sh"; do
  link_name="${pair%%:*}"; target_base="${pair##*:}"
  link="$HOME/.local/bin/$link_name"
  if [[ -L "$link" ]]; then
    resolved=$(readlink -f "$link" 2>/dev/null || true)
    # macOS canonicalizes /tmp to /private/tmp, so compare file identity
    # instead of path spelling after readlink -f.
    if [[ -f "$resolved" && "$resolved" -ef "$CLAUDE_DIR/scripts/$target_base" ]]; then
      pass "$link_name symlink resolves to installed $target_base"
    else
      fail "$link_name symlink resolves" "points at '$resolved'"
    fi
  else
    fail "$link_name symlink created"
  fi
done

# ─── Suite 7: Smoke-run installed copies (not the repo copies) ───────

section "Smoke-run installed scripts"

if command -v python3 &>/dev/null; then
  # Captured, not piped: `| grep -q` exits at its first match and the catalog
  # writer then dies of a broken pipe, which pipefail reports as a failure
  # (a branch whose catalog outgrew the pipe buffer failed here every run).
  _catalog=$(python3 "$CLAUDE_DIR/scripts/skill_frontmatter.py" catalog "$CLAUDE_DIR/skills"); _catalog_rc=$?
  if [[ $_catalog_rc -eq 0 ]] && grep -q '^## commit$' <<<"$_catalog"; then
    pass "installed skill_frontmatter.py catalog runs"
  else
    fail "installed skill_frontmatter.py catalog runs"
  fi

  if python3 "$CLAUDE_DIR/scripts/validate-skills.py" "$CLAUDE_DIR/skills" --quiet \
      >/dev/null 2>&1; then
    pass "installed validate-skills.py passes on installed skills"
  else
    fail "installed validate-skills.py passes on installed skills"
  fi

  # design-lint.py imports design_lint_common.py and design_lint_source.py
  # from beside itself, so the *.py sweep must have installed both, and the
  # run must leave no bytecode for them in the installed scripts directory.
  printf '.x { padding: 13px; }\n' > "$SANDBOX/design-lint-probe.css"
  _dl_out=$(env -u PYTHONDONTWRITEBYTECODE python3 "$CLAUDE_DIR/scripts/design-lint.py" source \
      "$SANDBOX/design-lint-probe.css" --json 2>&1); _dl_rc=$?
  if [[ $_dl_rc -eq 0 ]] && grep -q '"check": "source.spacing.grid"' <<<"$_dl_out"; then
    pass "installed design-lint.py runs its source lane"
  else
    fail "installed design-lint.py runs its source lane"
  fi
  if find "$CLAUDE_DIR/scripts" -name 'design_lint_*.pyc' -print -quit | grep -q .; then
    fail "installed design-lint.py writes no bytecode"
  else
    pass "installed design-lint.py writes no bytecode"
  fi

  # artifact-lint.py --contrast imports artifact_lint_contrast.py from beside
  # itself, which loads design-lint.py from there too; its self-test drives
  # --contrast through main(), so a sibling the sweep missed turns it red.
  if env -u PYTHONDONTWRITEBYTECODE python3 "$CLAUDE_DIR/scripts/artifact-lint.py" --self-test \
      2>&1 | grep -q 'PASSED'; then
    pass "installed artifact-lint.py --contrast reaches design-lint.py"
  else
    fail "installed artifact-lint.py --contrast reaches design-lint.py"
  fi
  if find "$CLAUDE_DIR/scripts" -name 'artifact_lint_*.pyc' -print -quit | grep -q .; then
    fail "installed artifact-lint.py writes no bytecode"
  else
    pass "installed artifact-lint.py writes no bytecode"
  fi

  # Claude Code >=2.1.80 supplies authoritative rate-limit data in the
  # status-line JSON. The installed command must prefer it over its own
  # OAuth/cache fallback so the display tracks the current API response.
  printf 'percent\n' > "$CLAUDE_DIR/.statusline-mode"
  reset_epoch=$(( $(date +%s) + 5 * 86400 ))
  statusline_out=$(printf \
    '{"cwd":"%s","rate_limits":{"seven_day":{"used_percentage":80,"resets_at":%s}}}\n' \
    "$SRC" "$reset_epoch" | bash "$CLAUDE_DIR/statusline-command.sh")
  if [[ "$statusline_out" == *"+53%"* && "$statusline_out" == *"(5d)"* ]]; then
    pass "installed status line prefers native weekly rate-limit data"
  else
    fail "installed status line prefers native weekly rate-limit data" \
      "expected native +53% (5d), got '$statusline_out'"
  fi
else
  echo "  (python3 not available — skipping installed-script smoke runs)"
fi

# committer.sh with no args must print usage and exit non-zero
if bash "$CLAUDE_DIR/scripts/committer.sh" >/dev/null 2>&1; then
  fail "installed committer.sh rejects empty invocation"
else
  pass "installed committer.sh rejects empty invocation"
fi

# ─── Suite 8: Unowned-file report ────────────────────────────────────
#
# install.sh MIRRORS skills but plain-copies hooks and scripts, so anything an
# older version deployed survives forever, invisibly. The report closes the
# visibility gap without closing the door: it must never delete, because a
# removal can be reversed (0164075 backported iloop-hook.sh after 909092f had
# deleted it) and ~/.claude is shared with whatever else the user installs.

section "Reports unowned hooks/scripts without deleting them"

# Nothing to say on a clean install — the report must not be noise.
if grep -q "that Clade does not install:" "$SANDBOX/install-1.log"; then
  fail "clean install prints no unowned-file report" \
    "heading appeared with an empty \$HOME"
else
  pass "clean install prints no unowned-file report"
fi

printf '#!/usr/bin/env bash\necho orphan\n' > "$CLAUDE_DIR/hooks/zz-orphan.sh"
printf '#!/usr/bin/env bash\necho orphan\n' > "$CLAUDE_DIR/scripts/zz-orphan.sh"
printf 'not even a shell script\n' > "$CLAUDE_DIR/scripts/zz-orphan-noext"
# Sorts between loop-runner.sh and loop_args.sh in C order but not under
# en_US.UTF-8 — the orphan that made the report name every installed loop_*.
printf '#!/usr/bin/env bash\n' > "$CLAUDE_DIR/scripts/loop-runner.sh.bak-test"

# Run this install under a locale that collates `_` before `-`, as a Mac
# user's shell does. CI's C.UTF-8 collates like C and cannot show the defect.
COLLATE_LOCALE=""
for _loc in en_US.UTF-8 en_US.utf8 en_GB.UTF-8; do
  if [[ "$(printf 'loop-b\nloop_a\n' | LC_ALL="$_loc" sort 2>/dev/null | head -1)" == "loop_a" ]]; then
    COLLATE_LOCALE="$_loc"
    break
  fi
done

install_log4="$SANDBOX/install-4.log"
if env ${COLLATE_LOCALE:+LC_ALL=$COLLATE_LOCALE} bash "$SRC/install.sh" \
     </dev/null >"$install_log4" 2>&1; then
  pass "install.sh still exits 0 when unowned files are present"
else
  fail "install.sh still exits 0 when unowned files are present" "see $install_log4"
  tail -30 "$install_log4"
fi

# The load-bearing assertion: report-only, never destructive.
if [[ -f "$CLAUDE_DIR/hooks/zz-orphan.sh" && -f "$CLAUDE_DIR/scripts/zz-orphan.sh" \
   && -f "$CLAUDE_DIR/scripts/zz-orphan-noext" ]]; then
  pass "unowned files survive the reinstall (report never deletes)"
else
  fail "unowned files survive the reinstall (report never deletes)"
fi

orphan_block=$(sed -n '/that Clade does not install:/,/Clade never removes these/p' \
  "$install_log4")

if [[ -n "$orphan_block" ]]; then
  pass "unowned-file report is printed when there is something to report"
else
  fail "unowned-file report is printed when there is something to report" \
    "see $install_log4"
fi

for expected in "hooks/zz-orphan.sh" "scripts/zz-orphan.sh" "scripts/zz-orphan-noext" \
                "scripts/loop-runner.sh.bak-test"; do
  if grep -qF "$expected" <<<"$orphan_block"; then
    pass "report names $expected"
  else
    fail "report names $expected"
  fi
done

# The false positive the finding that prompted this feature made about itself:
# ~/.claude/scripts/mcp_server.py is absent from configs/scripts/ but IS
# installed, from orchestrator/mcp_server.py. Deriving the expected set from
# configs/ alone reports it as an orphan.
[[ -f "$CLAUDE_DIR/scripts/mcp_server.py" ]] \
  && pass "mcp_server.py is installed outside configs/ (precondition)" \
  || fail "mcp_server.py is installed outside configs/ (precondition)"
if grep -qF "mcp_server.py" <<<"$orphan_block"; then
  fail "installed-but-not-in-configs mcp_server.py is not reported as unowned" \
    "the expected set was derived from configs/ instead of from what installs"
else
  pass "installed-but-not-in-configs mcp_server.py is not reported as unowned"
fi

# The property, whatever the caller's locale: nothing install.sh deploys from
# configs/ is ever reported as unowned.
falsely_unowned=""
for _f in "$SRC/configs/hooks/"*.sh; do
  grep -qxF "  hooks/${_f##*/}" <<<"$orphan_block" && falsely_unowned+=" hooks/${_f##*/}"
done
for _f in "$SRC/configs/scripts/"*.sh "$SRC/configs/scripts/"*.py; do
  grep -qxF "  scripts/${_f##*/}" <<<"$orphan_block" && falsely_unowned+=" scripts/${_f##*/}"
done
if [[ -z "$falsely_unowned" ]]; then
  pass "no file install.sh deploys is reported as unowned (locale: ${COLLATE_LOCALE:-inherited})"
else
  fail "no file install.sh deploys is reported as unowned (locale: ${COLLATE_LOCALE:-inherited})" \
    "reported:$falsely_unowned — comm must collate like the sorts that fed it"
fi
if [[ -z "$COLLATE_LOCALE" ]]; then
  skip "unowned report under a non-C collation" \
    "no en_US/en_GB UTF-8 locale here sorts _ before -; the case above ran under C order only"
fi

# Subdirectories are not files: hooks/lib and scripts/ads must never appear.
if grep -qE "hooks/lib|scripts/(ads|blog)\\b" <<<"$orphan_block"; then
  fail "report skips subdirectories"
else
  pass "report skips subdirectories"
fi

# ─── Suite 8b: AGENTS.override.md shadows the managed block ──────────
#
# Codex resolves agent instructions first-filename-wins with NO merge:
# AGENTS.override.md is probed before AGENTS.md at home scope
# (codex-rs/codex-home/src/instructions/mod.rs:10) and at project scope
# (codex-rs/core/src/agents_md.rs:42), verified at rust-v0.153.4. So the
# careful merge above can write the Clade block into ~/.codex/AGENTS.md and
# Codex will never read a byte of it — silently, because every other signal
# says the install succeeded.
#
# Report only, exactly like the orphan sweep above: AGENTS.override.md is the
# user's own global instruction file and install.sh must neither delete nor
# move it. The merge still runs, so removing the override later works.

section "Warns when ~/.codex/AGENTS.override.md shadows the managed block"

# No override, no warning — the report must not be noise on a clean install.
if grep -q "AGENTS.override.md" "$SANDBOX/install-1.log"; then
  fail "clean install prints no override warning" \
    "warned with no AGENTS.override.md present"
else
  pass "clean install prints no override warning"
fi

CODEX_OVERRIDE="$CODEX_DIR/AGENTS.override.md"
printf '# My own global Codex instructions\n\n- keep me verbatim\n' > "$CODEX_OVERRIDE"
override_before="$(cat "$CODEX_OVERRIDE")"

install_log_override="$SANDBOX/install-override.log"
if bash "$SRC/install.sh" </dev/null >"$install_log_override" 2>&1; then
  pass "install.sh exits 0 when AGENTS.override.md is present"
else
  fail "install.sh exits 0 when AGENTS.override.md is present" \
    "see $install_log_override"
  tail -30 "$install_log_override"
fi

if grep -qF "AGENTS.override.md" "$install_log_override"; then
  pass "install warning names AGENTS.override.md"
else
  fail "install warning names AGENTS.override.md" "see $install_log_override"
fi

# Naming the file is not enough. A reader who is not told the consequence has
# no reason to act, and the whole defect is that the failure is silent.
if grep -qiE 'will not load|not be loaded|never loaded' "$install_log_override"; then
  pass "install warning states the managed block will not load"
else
  fail "install warning states the managed block will not load" \
    "see $install_log_override"
fi

# The warning has to be findable in a long install log.
if grep -qE '^(WARNING|Warning):.*AGENTS\.override\.md' "$install_log_override"; then
  pass "override warning is announced as a warning, not buried in prose"
else
  fail "override warning is announced as a warning, not buried in prose" \
    "see $install_log_override"
fi

# Load-bearing: report only. Never delete, never move, never rewrite.
if [[ -f "$CODEX_OVERRIDE" && "$(cat "$CODEX_OVERRIDE")" == "$override_before" ]]; then
  pass "AGENTS.override.md survives the install byte-for-byte"
else
  fail "AGENTS.override.md survives the install byte-for-byte" \
    "install.sh must report the shadowing, not resolve it"
fi

if compgen -G "$CODEX_DIR/AGENTS.override.md.*" >/dev/null 2>&1; then
  fail "install leaves no AGENTS.override.md backup/rename behind" \
    "$(ls "$CODEX_DIR"/AGENTS.override.md.* 2>/dev/null | tr '\n' ' ')"
else
  pass "install leaves no AGENTS.override.md backup/rename behind"
fi

# ...and the merge still happens, so deleting the override later is the fix.
override_block_count=$(grep -c '<!-- BEGIN CLADE ADAPTIVE DELEGATION -->' \
  "$CODEX_DIR/AGENTS.md" 2>/dev/null || true)
override_block_count=${override_block_count:-0}
if [[ "$override_block_count" -eq 1 ]]; then
  pass "managed block is still merged into AGENTS.md while shadowed"
else
  fail "managed block is still merged into AGENTS.md while shadowed" \
    "block found $override_block_count times (want 1)"
fi

# An empty override file does not shadow anything Codex reads as instructions,
# so warning about it would be the noise this suite's first case forbids.
: > "$CODEX_OVERRIDE"
install_log_empty="$SANDBOX/install-override-empty.log"
bash "$SRC/install.sh" </dev/null >"$install_log_empty" 2>&1 || true
if grep -q "AGENTS.override.md" "$install_log_empty"; then
  fail "an empty AGENTS.override.md draws no warning"
else
  pass "an empty AGENTS.override.md draws no warning"
fi

# `[[ -s X ]]` is true for a DIRECTORY, so a size test alone misfires on one.
# Codex resolves a candidate only when its metadata says is_file(), at both
# scopes, so a directory of that name shadows nothing and must not warn.
rm -f "$CODEX_OVERRIDE"
mkdir -p "$CODEX_OVERRIDE"
install_log_dir="$SANDBOX/install-override-dir.log"
bash "$SRC/install.sh" </dev/null >"$install_log_dir" 2>&1 || true
if grep -q "AGENTS.override.md" "$install_log_dir"; then
  fail "a directory named AGENTS.override.md draws no warning" \
    "[[ -s ]] is true for a directory; Codex resolves regular files only"
else
  pass "a directory named AGENTS.override.md draws no warning"
fi
rm -rf "$CODEX_OVERRIDE"

# ─── Suite 9: install.sh stays node-free ─────────────────────────────
#
# The web UI build belongs where the server is, not in the installer: this
# script deploys skills and hooks to ~/.claude and must work on a machine with
# no node toolchain at all.

section "install.sh needs no node toolchain"

if grep -Eqn '(^|[^[:alnum:]_./-])(npm|npx|yarn|pnpm|vite)([[:space:]]|$)' "$SRC/install.sh"; then
  fail "install.sh invokes no package manager" \
    "$(grep -Enm3 '(^|[^[:alnum:]_./-])(npm|npx|yarn|pnpm|vite)([[:space:]]|$)' "$SRC/install.sh")"
else
  pass "install.sh invokes no package manager"
fi

# Behavioural half: with npm/node/npx failing, install.sh must still succeed.
NO_NODE_BIN="$SANDBOX/no-node-bin"
mkdir -p "$NO_NODE_BIN"
for shim in npm npx node; do
  printf '#!/usr/bin/env bash\necho "%s: command not found" >&2\nexit 127\n' "$shim" \
    > "$NO_NODE_BIN/$shim"
  chmod +x "$NO_NODE_BIN/$shim"
done

install_log5="$SANDBOX/install-5.log"
if PATH="$NO_NODE_BIN:$PATH" bash "$SRC/install.sh" </dev/null >"$install_log5" 2>&1; then
  pass "install.sh exits 0 with npm/node/npx unusable"
else
  fail "install.sh exits 0 with npm/node/npx unusable" "see $install_log5"
  tail -30 "$install_log5"
fi

# ─── Suite 10: --ultracode is an opt-in that actually lands ──────────
#
# The flag writes two keys into the user's own settings.json. Every failure
# mode here is silent by construction: a merge that clobbers the file, a
# rejected size that gets written verbatim, an opt-in that is on by default, or
# a documented "turn it off with" line that does not turn it off. None of them
# raise an error, and the installer prints a success line either way.

section "--ultracode opt-in"

SETTINGS="$HOME/.claude/settings.json"

# The preceding suites all ran the installer with no flags. If the key is here
# now, the opt-in defaults to on, which is the one thing it must never do.
if [[ -f "$SETTINGS" ]] && ! jq -e 'has("ultracode")' "$SETTINGS" >/dev/null 2>&1; then
  pass "ultracode is absent after a plain install (opt-in, not default)"
else
  fail "ultracode is absent after a plain install (opt-in, not default)" \
       "settings.json: $(cat "$SETTINGS" 2>/dev/null | head -c 200)"
fi

# Seed a key the merge must preserve. `. + {...}` is a merge, but only if the
# temp-file dance around it works; a truncated write would lose this.
#
# The canary has to be a key install.sh does NOT own. The first version of this
# test used statusLine and failed — correctly, because §8 sets `.statusLine`
# outright on every run. cleanupPeriodDays appears nowhere in the installer, so
# losing it can only mean the merge clobbered the file.
jq '. + {cleanupPeriodDays: 4242}' "$SETTINGS" \
  > "$SETTINGS.seed" && mv "$SETTINGS.seed" "$SETTINGS"

uc_log="$SANDBOX/install-ultracode.log"
if bash "$SRC/install.sh" --ultracode </dev/null >"$uc_log" 2>&1; then
  pass "install.sh --ultracode exits 0"
else
  fail "install.sh --ultracode exits 0" "see $uc_log"
fi

if jq -e '.ultracode == true and .workflowSizeGuideline == "medium"' "$SETTINGS" >/dev/null 2>&1; then
  pass "--ultracode sets ultracode=true and the medium size guideline"
else
  fail "--ultracode sets ultracode=true and the medium size guideline" \
       "got: $(jq -c '{ultracode, workflowSizeGuideline}' "$SETTINGS" 2>&1)"
fi

if jq -e '.cleanupPeriodDays == 4242' "$SETTINGS" >/dev/null 2>&1; then
  pass "--ultracode merges into settings.json without dropping the user's keys"
else
  fail "--ultracode merges into settings.json without dropping the user's keys" \
       "the seeded cleanupPeriodDays key did not survive"
fi

if bash "$SRC/install.sh" --ultracode=large </dev/null >/dev/null 2>&1 \
   && jq -e '.workflowSizeGuideline == "large"' "$SETTINGS" >/dev/null 2>&1; then
  pass "--ultracode=large raises the size guideline"
else
  fail "--ultracode=large raises the size guideline" \
       "got: $(jq -r '.workflowSizeGuideline' "$SETTINGS" 2>&1)"
fi

# A rejected size must not reach the file. Writing "enormous" verbatim would be
# read by Claude Code as an unknown value, not as the medium it warned about.
uc_bad_log="$SANDBOX/install-ultracode-bad.log"
bash "$SRC/install.sh" --ultracode=enormous </dev/null >"$uc_bad_log" 2>&1
if jq -e '.workflowSizeGuideline == "medium"' "$SETTINGS" >/dev/null 2>&1 \
   && grep -q "is not small|medium|large" "$uc_bad_log"; then
  pass "--ultracode=<bogus> warns and falls back to medium instead of writing it"
else
  fail "--ultracode=<bogus> warns and falls back to medium instead of writing it" \
       "value: $(jq -r '.workflowSizeGuideline' "$SETTINGS" 2>&1)"
fi

# The installer prints a removal command. An escape hatch nobody can run is the
# same defect as no escape hatch; run the literal line it printed.
removal=$(grep -o "jq 'del(\.ultracode)' [^ ]*" "$uc_log" | head -1)
if [[ -n "$removal" ]]; then
  expanded=${removal/\~\/.claude/$HOME/.claude}
  if eval "$expanded" > "$SETTINGS.off" 2>/dev/null \
     && jq -e 'has("ultracode") | not' "$SETTINGS.off" >/dev/null 2>&1; then
    pass "the printed 'turn it off' command actually removes the key"
  else
    fail "the printed 'turn it off' command actually removes the key" "ran: $expanded"
  fi
  rm -f "$SETTINGS.off"
else
  fail "the installer prints a removal command" "no jq del line in $uc_log"
fi

# Last, because it destroys the sandbox's settings.json: the flag must degrade
# to a warning rather than a crash when there is nothing to merge into.
mv "$SETTINGS" "$SETTINGS.bak"
uc_nofile_log="$SANDBOX/install-ultracode-nofile.log"
if bash "$SRC/install.sh" --ultracode </dev/null >"$uc_nofile_log" 2>&1; then
  pass "install.sh --ultracode still exits 0 when settings.json is absent"
else
  fail "install.sh --ultracode still exits 0 when settings.json is absent" \
       "see $uc_nofile_log"
fi
# An empty file holds nothing to merge either; it gets the whole template.
: > "$SETTINGS"
if bash "$SRC/install.sh" </dev/null >"$SANDBOX/install-empty-settings.log" 2>&1 \
    && [[ "$(jq -S .hooks "$SETTINGS")" == "$(jq -S .hooks "$SRC/configs/settings-hooks.json")" ]]; then
  pass "an empty settings.json gets Clade's hooks like a missing one"
else
  fail "an empty settings.json gets Clade's hooks like a missing one" "see $SANDBOX/install-empty-settings.log"
fi
mv "$SETTINGS.bak" "$SETTINGS" 2>/dev/null || true

# ─── Suite 11: Kimi Code CLI bridge (opportunistic) ───────────────────
# In tests/lib/install-kimi.sh: this suite reached its 1500-line cap.
# shellcheck source=lib/install-kimi.sh
. "$REPO_ROOT/tests/lib/install-kimi.sh"

# ─── Summary ─────────────────────────────────────────────────────────

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
if [[ $TESTS_FAILED -eq 0 ]]; then
  echo -e "  ${GREEN}ALL PASSED${NC} ($TESTS_PASSED/$TESTS_RUN)"
else
  echo -e "  ${RED}$TESTS_FAILED FAILED${NC} / $TESTS_PASSED passed / $TESTS_RUN total"
fi
[[ $TESTS_SKIPPED -gt 0 ]] && echo -e "  ${YELLOW}$TESTS_SKIPPED SKIPPED${NC} (not counted as passed)"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

exit "$TESTS_FAILED"
