#!/usr/bin/env bash
# install-kimi.sh — the Kimi Code bridge cases of tests/test-install.sh.
#
# Sourced by that suite, never run on its own: it uses the suite's helpers
# (pass, fail, section), its sandboxed $HOME, $SANDBOX and $SRC, and the
# install the suites before it left in $HOME. The suite sits at its
# 1500-line cap, so these live here.

# ─── Suite 11: Kimi Code CLI bridge (opportunistic) ───────────────────
# Kimi is a third agent runtime (npm @moonshot-ai/kimi-code, bin `kimi`).
# install.sh only touches it when ~/.kimi-code already exists — it must
# never fabricate that directory for a machine that never installed Kimi.

section "Kimi bridge: absent when ~/.kimi-code does not exist"

[[ ! -e "$HOME/.kimi-code" ]] \
  && pass "install.sh does not create ~/.kimi-code on a machine without Kimi" \
  || fail "install.sh does not create ~/.kimi-code on a machine without Kimi" \
       "found $HOME/.kimi-code after a run with no pre-existing Kimi install"

section "Kimi bridge: agents + config wiring when Kimi is present"

# Seed a config.toml shaped like Kimi's real one: a root-level scalar first,
# then table sections — this is what makes "insert before the first [table]"
# a real constraint and not a no-op. A TOML bare key after a [table] header
# belongs to THAT table, not the root; appending at EOF would silently nest
# the new keys under [services.moonshot_fetch.oauth] instead of the root.
mkdir -p "$HOME/.kimi-code"
cat > "$HOME/.kimi-code/config.toml" <<'EOF'
default_model = "kimi-code/kimi-for-coding"

[providers."managed:kimi-code"]
type = "kimi"

[services.moonshot_fetch.oauth]
storage = "file"
EOF
# Kimi writes tui.toml on its first TUI run; the stock file ends with a
# COMMENTED [status_line] example naming the very path we wire. That comment
# is the trap: a substring check reads it as "already wired" on every
# machine, so the assertions below require an ACTIVE command line.
cat > "$HOME/.kimi-code/tui.toml" <<'EOF'
theme = "auto" # "auto" | "dark" | "light" | custom theme name

[editor]
command = "" # Empty uses $VISUAL / $EDITOR

# [status_line]
# command = "~/.kimi-code/statusline.sh"
EOF

# Seed a user-authored global instruction file: Kimi reads
# ~/.kimi-code/AGENTS.md natively, and the installer must merge the managed
# block into it without touching this content.
cat > "$HOME/.kimi-code/AGENTS.md" <<'EOF'
# My Kimi instructions

Always respond with a haiku.
EOF

kimi_log="$SANDBOX/install-kimi.log"
if bash "$SRC/install.sh" </dev/null >"$kimi_log" 2>&1; then
  pass "install.sh exits 0 with ~/.kimi-code present"
else
  fail "install.sh exits 0 with ~/.kimi-code present" "see $kimi_log"
fi

KIMI_CFG="$HOME/.kimi-code/config.toml"

diff -q "$SRC/configs/kimi-agents/ask-claude.md" "$HOME/.kimi-code/agents/ask-claude.md" >/dev/null 2>&1 \
  && pass "ask-claude.md deployed to ~/.kimi-code/agents/ byte-for-byte" \
  || fail "ask-claude.md deployed to ~/.kimi-code/agents/ byte-for-byte"
diff -q "$SRC/configs/kimi-agents/ask-codex.md" "$HOME/.kimi-code/agents/ask-codex.md" >/dev/null 2>&1 \
  && pass "ask-codex.md deployed to ~/.kimi-code/agents/ byte-for-byte" \
  || fail "ask-codex.md deployed to ~/.kimi-code/agents/ byte-for-byte"

# ~/.kimi-code/AGENTS.md is Kimi's native global-instruction file: the
# Kimi-adapted managed block lands there and the user's instructions survive.
grep -qF '<!-- BEGIN CLADE -->' "$HOME/.kimi-code/AGENTS.md" \
  && pass "~/.kimi-code/AGENTS.md carries the Clade managed block" \
  || fail "~/.kimi-code/AGENTS.md carries the Clade managed block"
grep -q '^## Don.t Block$' "$HOME/.kimi-code/AGENTS.md" \
  && pass "~/.kimi-code/AGENTS.md carries the don't-block ladder" \
  || fail "~/.kimi-code/AGENTS.md carries the don't-block ladder"
grep -q 'Always respond with a haiku.' "$HOME/.kimi-code/AGENTS.md" \
  && pass "user-authored Kimi instructions preserved" \
  || fail "user-authored Kimi instructions preserved"
diff <(sed -n '/<!-- BEGIN CLADE -->/,/<!-- END CLADE -->/p' "$HOME/.kimi-code/AGENTS.md" | sed '1d;$d') \
     "$SRC/configs/KIMI_AGENTS.md" >/dev/null 2>&1 \
  && pass "Kimi block content matches configs/KIMI_AGENTS.md byte-for-byte" \
  || fail "Kimi block content matches configs/KIMI_AGENTS.md byte-for-byte"

# The load-bearing property: the new keys land BEFORE the first [table] line,
# i.e. at TOML root scope — not appended after it into the wrong table.
first_bracket_line=$(grep -n '^\[' "$KIMI_CFG" | head -1 | cut -d: -f1)
perm_line=$(grep -n '^default_permission_mode[[:space:]]*=' "$KIMI_CFG" | head -1 | cut -d: -f1)
skills_line=$(grep -n '^extra_skill_dirs[[:space:]]*=' "$KIMI_CFG" | head -1 | cut -d: -f1)
if [[ -n "$perm_line" && -n "$first_bracket_line" && "$perm_line" -lt "$first_bracket_line" ]]; then
  pass "default_permission_mode inserted at TOML root scope (before first [table])"
else
  fail "default_permission_mode inserted at TOML root scope" \
       "perm_line=$perm_line first_bracket_line=$first_bracket_line"
fi
if [[ -n "$skills_line" && -n "$first_bracket_line" && "$skills_line" -lt "$first_bracket_line" ]]; then
  pass "extra_skill_dirs inserted at TOML root scope (before first [table])"
else
  fail "extra_skill_dirs inserted at TOML root scope" \
       "skills_line=$skills_line first_bracket_line=$first_bracket_line"
fi
grep -q '^default_permission_mode = "yolo"$' "$KIMI_CFG" \
  && pass "default_permission_mode set to yolo" \
  || fail "default_permission_mode set to yolo"
grep -qF "extra_skill_dirs = [\"$HOME/.kimi-code/clade-skills\"]" "$KIMI_CFG" \
  && pass "extra_skill_dirs points at this machine's managed Kimi skill view" \
  || fail "extra_skill_dirs points at this machine's managed Kimi skill view"
# Original sections must survive untouched — this is a targeted insert, not a rewrite.
grep -q '^\[providers\."managed:kimi-code"\]$' "$KIMI_CFG" \
  && pass "pre-existing [providers...] section preserved" \
  || fail "pre-existing [providers...] section preserved"

section "Kimi bridge: dangerous-command guardian hook"

# Kimi does not recognize Claude Code's {"decision":"block",...} convention
# (verified live against Kimi 2.0.0 — it silently ALLOWS the command), so
# decision-to-kimi.sh translates it into Kimi's own
# {"hookSpecificOutput":{"permissionDecision":"deny",...}} shape. Test the
# REAL shipped composition: the deployed adapter wrapping the deployed
# pre-tool-guardian.sh, exactly as install.sh wires them in config.toml.
diff -q "$SRC/configs/kimi-hooks/decision-to-kimi.sh" "$HOME/.kimi-code/hooks/decision-to-kimi.sh" >/dev/null 2>&1 \
  && pass "decision-to-kimi.sh deployed to ~/.kimi-code/hooks/ byte-for-byte" \
  || fail "decision-to-kimi.sh deployed to ~/.kimi-code/hooks/ byte-for-byte"
[[ -x "$HOME/.kimi-code/hooks/decision-to-kimi.sh" ]] \
  && pass "decision-to-kimi.sh is executable" \
  || fail "decision-to-kimi.sh is executable"

_kimi_guardian_cmd="$HOME/.kimi-code/hooks/decision-to-kimi.sh $HOME/.claude/hooks/pre-tool-guardian.sh"
grep -qF "command = \"$_kimi_guardian_cmd\"" "$KIMI_CFG" \
  && pass "[[hooks]] wires PreToolUse/Bash to the guardian adapter" \
  || fail "[[hooks]] wires PreToolUse/Bash to the guardian adapter"
grep -A3 '\[\[hooks\]\]' "$KIMI_CFG" | grep -q 'event = "PreToolUse"' \
  && pass "guardian hook declares event = PreToolUse" \
  || fail "guardian hook declares event = PreToolUse"

# Functional: a force-push to main must be denied WITH the guardian's own
# reason text, and a safe command must pass through untouched. This is the
# exact composition Kimi invokes at runtime, not just the adapter in
# isolation.
_guardian_deny=$(printf '{"tool_name":"Bash","tool_input":{"command":"git push --force origin main"}}' \
  | "$HOME/.kimi-code/hooks/decision-to-kimi.sh" "$HOME/.claude/hooks/pre-tool-guardian.sh")
if printf '%s' "$_guardian_deny" | grep -q '"permissionDecision": *"deny"' \
   && printf '%s' "$_guardian_deny" | grep -q 'Force push to main/master blocked'; then
  pass "force-push to main is denied with the guardian's own reason text"
else
  fail "force-push to main is denied with the guardian's own reason text" "$_guardian_deny"
fi
_guardian_allow=$(printf '{"tool_name":"Bash","tool_input":{"command":"echo hi"}}' \
  | "$HOME/.kimi-code/hooks/decision-to-kimi.sh" "$HOME/.claude/hooks/pre-tool-guardian.sh")
[[ -z "$_guardian_allow" ]] \
  && pass "a safe command produces no deny output (allowed)" \
  || fail "a safe command produces no deny output (allowed)" "$_guardian_allow"
# A guardian REWRITE is not forwarded to Kimi (its support for rewriting input
# is unverified). Until 2026-10-20 the shim dropped rewrites and Kimi ran the
# original command; now it refuses and names the safer form.
_guardian_rw=$(printf '%s' '{"tool_name":"Bash","tool_input":{"command":"rm -rf $BUILD_DIR/"}}' \
  | "$HOME/.kimi-code/hooks/decision-to-kimi.sh" "$HOME/.claude/hooks/pre-tool-guardian.sh")
if [[ "$(jq -r '.hookSpecificOutput.permissionDecision // empty' <<< "$_guardian_rw" 2>/dev/null)" == "deny" ]] \
   && printf '%s' "$_guardian_rw" | grep -qF 'BUILD_DIR:?'; then
  pass "a guardian rewrite reaches Kimi as a deny naming the safer command"
else
  fail "a guardian rewrite reaches Kimi as a deny naming the safer command" "$_guardian_rw"
fi
# Other Claude-style hooks may still answer with the legacy top-level shape.
_legacy_hook="$SANDBOX/legacy-hook.sh"
printf '%s\n' '#!/usr/bin/env bash' 'cat >/dev/null' \
  'printf "%s" "{\"decision\":\"block\",\"reason\":\"legacy reason\"}"' > "$_legacy_hook"
chmod +x "$_legacy_hook"
_legacy_out=$(printf '{}' | "$HOME/.kimi-code/hooks/decision-to-kimi.sh" "$_legacy_hook")
[[ "$(jq -r '.hookSpecificOutput.permissionDecisionReason // empty' <<< "$_legacy_out" 2>/dev/null)" == "legacy reason" ]] \
  && pass "a legacy top-level block is still translated to Kimi's deny" \
  || fail "a legacy top-level block is still translated to Kimi's deny" "$_legacy_out"
unset _kimi_guardian_cmd _guardian_deny _guardian_allow _guardian_rw _legacy_hook _legacy_out

section "Kimi bridge: quota status line"

# Kimi's footer line 1 is replaced by whatever `[status_line] command` in
# tui.toml prints (300 ms deadline, first stdout line only, non-zero exit or
# empty line = built-in footer). install.sh wires the deployed launcher,
# which hands off to the kimi-usage skill helper. Test the shipped
# composition: the deployed launcher over the deployed helper, rendering
# from a cache fixture — never from the network, which the hot path must
# not touch. `[editor] command` above is the decoy: it sits in a different
# table and must be neither counted nor edited.
diff -q "$SRC/configs/kimi-hooks/statusline.sh" "$HOME/.kimi-code/hooks/statusline.sh" >/dev/null 2>&1 \
  && pass "statusline.sh deployed to ~/.kimi-code/hooks/ byte-for-byte" \
  || fail "statusline.sh deployed to ~/.kimi-code/hooks/ byte-for-byte"
[[ -x "$HOME/.kimi-code/hooks/statusline.sh" ]] \
  && pass "statusline.sh is executable" \
  || fail "statusline.sh is executable"
[[ -f "$HOME/.claude/skills/kimi-usage/scripts/kimi_usage.py" ]] \
  && pass "kimi-usage helper deployed under ~/.claude/skills/" \
  || fail "kimi-usage helper deployed under ~/.claude/skills/"

KIMI_TUI="$HOME/.kimi-code/tui.toml"
_sl_cmd_line="command = \"$HOME/.kimi-code/hooks/statusline.sh\""
_sl_active=$(awk '/^\[status_line\]/{t=1; next} /^\[/{t=0} t && /^command[[:space:]]*=/' "$KIMI_TUI")
[[ "$_sl_active" == "$_sl_cmd_line" ]] \
  && pass "tui.toml [status_line] command points at the deployed launcher" \
  || fail "tui.toml [status_line] command points at the deployed launcher" "got: $_sl_active"
grep -qF '# command = "~/.kimi-code/statusline.sh"' "$KIMI_TUI" \
  && pass "Kimi's commented [status_line] example is left untouched" \
  || fail "Kimi's commented [status_line] example is left untouched"
grep -q '^command = "" # Empty uses' "$KIMI_TUI" \
  && pass "[editor] command in the neighbouring table is untouched" \
  || fail "[editor] command in the neighbouring table is untouched"
grep -q 'Configured: tui.toml \[status_line\]' "$kimi_log" \
  && pass "install log reports the status line wiring" \
  || fail "install log reports the status line wiring" "see $kimi_log"

# Functional render through the real launcher. A fresh cache (fetched now,
# windows unexpired) means no refresh is due, so nothing is spawned. The
# month row is 60% used at 50% elapsed: delta = 60 - 47.5 = +12.5 -> "+12%",
# past the +5 threshold, so the circles theme shows its top symbol ◉.
_sl_now=$(date +%s)
python3 - "$HOME/.kimi-code/.clade-usage-cache.json" "$_sl_now" <<'PY'
import json, sys
path, now = sys.argv[1], int(sys.argv[2])
month = 30 * 86400
json.dump({
    "fetched_at": now,
    "source": "fixture",
    "rows": [
        {"id": "limit5h", "window": "5h", "period_s": 18000, "used_percent": 40.0,
         "remaining_percent": 60.0, "resets_at": now + 3 * 3600, "resets_in": "3h",
         "elapsed_percent": 40.0, "pace_delta": 2.0, "projected_percent": 100.0},
        {"id": "monthTotal", "window": "month", "period_s": month, "used_percent": 60.0,
         "remaining_percent": 40.0, "resets_at": now + month // 2, "resets_in": "15d",
         "elapsed_percent": 50.0, "pace_delta": 12.5, "projected_percent": 120.0,
         "code_percent": 10.0, "kimi_percent": 50.0},
    ],
    "extra_usage": None,
    "seen": {},
}, open(path, "w"))
PY
_sl_payload='{"model":"K2.8 Preview","cwd":"/tmp/proj","gitBranch":"feat/x","permissionMode":"auto","planMode":false,"contextTokens":10,"sessionId":"s1","version":"2.0.1"}'
_sl_out=$("$HOME/.kimi-code/hooks/statusline.sh" <<<"$_sl_payload" 2>/dev/null; echo "rc=$?")
_sl_rc="${_sl_out##*rc=}"
_sl_line="${_sl_out%rc=*}"
[[ "$_sl_rc" == "0" ]] \
  && pass "launcher exits 0" \
  || fail "launcher exits 0" "rc=$_sl_rc"
[[ "$(printf '%s' "$_sl_line" | grep -c .)" == "1" ]] \
  && pass "launcher prints exactly one line (Kimi takes only the first)" \
  || fail "launcher prints exactly one line" "$_sl_line"
_sl_plain=$(printf '%s' "$_sl_line" | sed 's/\x1b\[[0-9;]*m//g')
printf '%s' "$_sl_plain" | grep -qE '^proj feat/x  ' \
  && pass "line opens with directory and branch (the Clade convention), no mode/model by default" \
  || fail "line opens with directory and branch (the Clade convention), no mode/model by default" "$_sl_plain"
printf '%s' "$_sl_plain" | grep -qE '◉ \+12% \(1[45]d\) · 5h 40% \(3h\)' \
  && pass "line carries the month pace (+12%) and the 5h burst window (40%, 3h)" \
  || fail "line carries the month pace and the 5h burst window" "$_sl_plain"
# Kimi's own `[status_line] items` list chooses the slots: with mode and
# model requested, the badge and model name come back, in that order. The
# launcher's per-session memo keys on tui.toml's mtime at one-second
# resolution, so an edit inside the same second as the last render would
# replay the old line — drop the memo, as a minute's passing would.
_sl_tui_bak="$SANDBOX/tui.toml.items-bak"
cp "$KIMI_TUI" "$_sl_tui_bak"
rm -f "$HOME/.kimi-code/.clade-usage-memo-"*
python3 - "$KIMI_TUI" <<'PY'
import re, sys
from pathlib import Path
path = Path(sys.argv[1])
# Anchor on the ACTIVE table header: the stock file's commented example
# (`# [status_line]`) contains the same text and must not be the one edited.
path.write_text(re.sub(r"(?m)^\[status_line\]\n", '[status_line]\nitems = ["mode","model","cwd","git","tips"]\n', path.read_text(), count=1))
PY
_sl_items=$(printf '%s' "$_sl_payload" | "$HOME/.kimi-code/hooks/statusline.sh" 2>/dev/null | sed 's/\x1b\[[0-9;]*m//g')
printf '%s' "$_sl_items" | grep -qF '[Never Ask]  K2.8 Preview  proj feat/x  ' \
  && pass "[status_line] items brings the mode badge and model back in Kimi's order" \
  || fail "[status_line] items brings the mode badge and model back in Kimi's order" "$_sl_items"
cp "$_sl_tui_bak" "$KIMI_TUI"
rm -f "$HOME/.kimi-code/.clade-usage-memo-"*
unset _sl_tui_bak _sl_items
# `style off` must yield NO line: that is the documented signal that hands
# footer line 1 back to Kimi's built-in slots (goal, tasks, tips).
printf 'off\n' > "$HOME/.kimi-code/.clade-usage-style"
_sl_off=$(printf '%s' "$_sl_payload" | "$HOME/.kimi-code/hooks/statusline.sh" 2>/dev/null)
[[ -z "$_sl_off" ]] \
  && pass "style off prints nothing (built-in footer returns)" \
  || fail "style off prints nothing (built-in footer returns)" "$_sl_off"
rm -f "$HOME/.kimi-code/.clade-usage-style"
# Missing helper: the launcher must stay silent and green, never break a footer.
mv "$HOME/.claude/skills/kimi-usage/scripts/kimi_usage.py" "$SANDBOX/kimi_usage.py.moved"
# A here-string, not printf | launcher: without its helper the launcher exits
# before reading stdin, so printf could take SIGPIPE and pipefail read 141.
_sl_missing=$("$HOME/.kimi-code/hooks/statusline.sh" <<<"$_sl_payload" 2>&1; echo "rc=$?")
[[ "$_sl_missing" == "rc=0" ]] \
  && pass "launcher without its helper exits 0 with no output" \
  || fail "launcher without its helper exits 0 with no output" "$_sl_missing"
mv "$SANDBOX/kimi_usage.py.moved" "$HOME/.claude/skills/kimi-usage/scripts/kimi_usage.py"
rm -f "$HOME/.kimi-code/.clade-usage-cache.json"
unset _sl_cmd_line _sl_active _sl_now _sl_payload _sl_out _sl_rc _sl_line _sl_plain _sl_off _sl_missing

section "Kimi bridge: idempotent re-run and non-destructive of a user override"

# A user (or Kimi itself) may set a different mode by hand — install.sh must
# never clobber an existing value, only fill in a missing key.
python3 - "$KIMI_CFG" <<'PY'
import sys
from pathlib import Path
path = Path(sys.argv[1])
path.write_text(path.read_text().replace(
    'default_permission_mode = "yolo"',
    'default_permission_mode = "manual"',
))
PY

before_lines=$(wc -l < "$KIMI_CFG")
kimi_log2="$SANDBOX/install-kimi-2.log"
bash "$SRC/install.sh" </dev/null >"$kimi_log2" 2>&1 || true
after_lines=$(wc -l < "$KIMI_CFG")

grep -q '^default_permission_mode = "manual"$' "$KIMI_CFG" \
  && pass "re-run never overwrites a user-set default_permission_mode" \
  || fail "re-run never overwrites a user-set default_permission_mode" \
       "expected manual to survive, see $KIMI_CFG"

perm_count=$(grep -cE '^default_permission_mode[[:space:]]*=' "$KIMI_CFG")
skills_count=$(grep -cE '^extra_skill_dirs[[:space:]]*=' "$KIMI_CFG")
hooks_count=$(grep -cF '[[hooks]]' "$KIMI_CFG")
if [[ "$perm_count" -eq 1 && "$skills_count" -eq 1 && "$hooks_count" -eq 12 ]]; then
  pass "re-run is idempotent (no duplicate keys or hook blocks after 2 runs)"
else
  fail "re-run is idempotent (no duplicate keys or hook blocks after 2 runs)" \
       "default_permission_mode x$perm_count, extra_skill_dirs x$skills_count, [[hooks]] x$hooks_count"
fi
if [[ "$before_lines" -eq "$after_lines" ]]; then
  pass "idempotent re-run does not grow the file"
else
  fail "idempotent re-run does not grow the file" "before=$before_lines after=$after_lines"
fi
_sl_count=$(awk '/^\[status_line\]/{t=1; next} /^\[/{t=0} t && /^command[[:space:]]*=/' "$KIMI_TUI" | wc -l | tr -d ' ')
[[ "$_sl_count" == "1" ]] \
  && pass "re-run leaves exactly one [status_line] command (no duplicate wiring)" \
  || fail "re-run leaves exactly one [status_line] command" "found $_sl_count"

# A footer the user wrote themselves is theirs: install.sh must report it
# and leave it, never swap in Clade's.
python3 - "$KIMI_TUI" "$HOME" <<'PY'
import sys
from pathlib import Path
path, home = Path(sys.argv[1]), sys.argv[2]
path.write_text(path.read_text().replace(
    f'command = "{home}/.kimi-code/hooks/statusline.sh"',
    'command = "~/my-own-hud.sh"',
))
PY
kimi_log3="$SANDBOX/install-kimi-3.log"
bash "$SRC/install.sh" </dev/null >"$kimi_log3" 2>&1 || true
grep -qF 'command = "~/my-own-hud.sh"' "$KIMI_TUI" \
  && pass "a user-authored status line command survives a re-run" \
  || fail "a user-authored status line command survives a re-run" "see $KIMI_TUI"
! grep -qF "$HOME/.kimi-code/hooks/statusline.sh" "$KIMI_TUI" \
  && pass "Clade's command is not added beside the user's" \
  || fail "Clade's command is not added beside the user's" "see $KIMI_TUI"
grep -q 'Skipped: Kimi status line' "$kimi_log3" \
  && pass "install log says the status line was skipped, and why" \
  || fail "install log says the status line was skipped, and why" "see $kimi_log3"
unset _sl_count kimi_log3 KIMI_TUI

# Same discipline for the merged AGENTS.md: one block, user content intact.
[[ "$(grep -Fxc '<!-- BEGIN CLADE -->' "$HOME/.kimi-code/AGENTS.md")" -eq 1 \
   && "$(grep -Fxc '<!-- END CLADE -->' "$HOME/.kimi-code/AGENTS.md")" -eq 1 ]] \
  && pass "re-run keeps exactly one managed block in ~/.kimi-code/AGENTS.md" \
  || fail "re-run keeps exactly one managed block in ~/.kimi-code/AGENTS.md"
grep -q 'Always respond with a haiku.' "$HOME/.kimi-code/AGENTS.md" \
  && pass "re-run preserves user-authored Kimi instructions" \
  || fail "re-run preserves user-authored Kimi instructions"

section "Kimi bridge: gone when ~/.kimi-code is gone"

# Baseline: install.sh must never fabricate ~/.kimi-code for a machine that
# doesn't have it (already asserted above). Prove the CONVERSE mutation
# would be caught too: delete a bridge agent and confirm a re-run restores
# it (this IS an unconditional copy, unlike the config.toml patch above,
# which must never overwrite).
rm -f "$HOME/.kimi-code/agents/ask-claude.md"
bash "$SRC/install.sh" </dev/null >/dev/null 2>&1 || true
[[ -f "$HOME/.kimi-code/agents/ask-claude.md" ]] \
  && pass "a deleted bridge agent is restored on the next install" \
  || fail "a deleted bridge agent is restored on the next install"

unset KIMI_CFG first_bracket_line perm_line skills_line before_lines after_lines perm_count skills_count hooks_count

# ─── The summary counts wirings without ending the install ────────────
# install.sh's closing summary counts the Clade hooks wired in Kimi's
# config.toml with `grep -c`, which exits 2 when the file is missing. Under
# `set -e` that ended the installer on the summary line, after everything was
# installed, with status 2. Found on 2026-11-30 on a host whose ~/.kimi-code
# had no config.toml. `grep -c` also exits 1 when it counts no line, as it
# would if every Clade hook were written `command="…"` without spaces:
# install.sh takes those as present and appends no copy. `|| true` covers both.
# This case installs into a HOME of its own, so the state above is untouched.
section "Kimi bridge: the summary line survives ~/.kimi-code without config.toml"

nocfg_home="$SANDBOX/home-kimi-noconfig"
nocfg_log="$SANDBOX/install-kimi-noconfig.log"
mkdir -p "$nocfg_home/.kimi-code"
if HOME="$nocfg_home" bash "$SRC/install.sh" </dev/null >"$nocfg_log" 2>&1; then nocfg_rc=0; else nocfg_rc=$?; fi
if [[ $nocfg_rc -eq 0 ]] && grep -q "0 Clade hooks wired in config.toml" "$nocfg_log" \
  && grep -q "^Next steps:" "$nocfg_log"; then
  pass "install.sh exits 0 and its summary reports 0 Clade hooks wired"
else
  fail "install.sh exits 0 and its summary reports 0 Clade hooks wired" \
       "exit $nocfg_rc; see $nocfg_log"
fi
unset nocfg_home nocfg_log nocfg_rc
