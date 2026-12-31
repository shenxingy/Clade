#!/usr/bin/env bash
# test-other-hooks.sh — configs/other-hooks.jq tells somebody else's hooks in a
# settings.json from Clade's, so an install keeps them and an uninstall leaves
# them. tests/test-install.sh and tests/test-uninstall.sh run the two scripts
# themselves; this suite pins the rule they share:
#   - every hook Clade wires, or wired in any commit of settings-hooks.json this
#     checkout holds, is Clade's (a shallow checkout holds fewer: the count is printed)
#   - a table of hooks that are not
#   - each guard, taken out once, turns a case red
#
# Usage: bash tests/test-other-hooks.sh

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TEMPLATE="$ROOT/configs/settings-hooks.json"
RULE="$ROOT/configs/other-hooks.jq"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
command -v jq >/dev/null 2>&1 || { echo "missing required test tool: jq"; exit 1; }

RUN=0; FAILED=0
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[0;33m'; NC='\033[0m'
section() { printf "\n${YELLOW}━━━ %s ━━━${NC}\n" "$1"; }
assert_eq() {
  RUN=$((RUN + 1))
  if [[ "$1" == "$2" ]]; then printf "  ${GREEN}✓${NC} %s\n" "$3"; return; fi
  FAILED=$((FAILED + 1)); printf "  ${RED}✗${NC} %s\n    ${RED}→ want='%s' got='%s'${NC}\n" "$3" "$2" "$1"
}

# other FILE [RULE] — the hooks in FILE that are not Clade's; ERROR when jq fails.
other() { jq -c --slurpfile clade "${CLADE:-$TEMPLATE}" -f "${2:-$RULE}" "$1" 2>/dev/null || echo ERROR; }

# ─── Clade's own, now and in every earlier version ───────────────────

section "every hook Clade has ever wired is known as Clade's"
assert_eq "$(jq '[.hooks[][].hooks[]] | length > 30' "$TEMPLATE")" "true" "the template holds the hooks this suite is about"
assert_eq "$(other "$TEMPLATE")" "{}" "none of today's is taken for somebody else's"

revisions=0; strangers=""
mkdir -p "$TMP/past"
while IFS= read -r rev; do
  git -C "$ROOT" show "$rev:configs/settings-hooks.json" > "$TMP/past/$rev.json" 2>/dev/null || continue
  revisions=$((revisions + 1)); out=$(other "$TMP/past/$rev.json")
  [[ "$out" == "{}" ]] || strangers+="${rev:0:8} ${out:0:200}; "
done < <(git -C "$ROOT" log --format=%H -- configs/settings-hooks.json)
assert_eq "$([[ $revisions -gt 0 ]] && echo some)" "some" "the checkout holds past versions of the template: $revisions"
assert_eq "$strangers" "" "none of theirs is either; one that is needs its script in retired_scripts, or its opening in prompt_openings"

# The two shapes the installer or a user makes of the same command.
jq '.hooks |= walk(if type == "object" and has("command") then .command |= "\"C:\\\\Program Files\\\\Git\\\\bin\\\\bash.exe\" -c \"exec \(ltrimstr("bash "))\"" else . end)' \
  "$TEMPLATE" > "$TMP/windows.json"
assert_eq "$(jq '[.hooks[][].hooks[].command | strings | select(contains("bash.exe"))] | length > 30' "$TMP/windows.json")" "true" "the Windows copy is rewritten"
assert_eq "$(other "$TMP/windows.json")" "{}" "a command run through Git Bash is still Clade's"

# ─── The table ───────────────────────────────────────────────────────

# one KIND TEXT — a settings.json with that one hook on Stop, matcher "m".
one() {
  jq -n --arg kind "$1" --arg text "$2" '{hooks: {Stop: [{matcher: "m", hooks: [{type: $kind, ($kind): $text, timeout: 7}]}]}}' > "$TMP/one.json"
}
# verdict KIND TEXT [RULE] — clade, other (kept exactly as it stood), or what else came out.
verdict() {
  one "$1" "$2"; local out; out=$(other "$TMP/one.json" "${3:-}")
  if [[ "$out" == "{}" ]]; then echo clade
  elif [[ "$out" == "$(jq -c .hooks "$TMP/one.json")" ]]; then echo other
  else echo "$out"; fi
}

# want | kind | text | what it is
CASES=(
  'clade|command|~/.claude/hooks/stop-check.sh --quiet|one of ours with an argument somebody added'
  'clade|command|bash "$HOME/.claude/hooks/stop-check.sh"|one of ours by its full path'
  'clade|command|/home/u/.claude/scripts/sync-pull.sh|one of ours under scripts/'
  'clade|command|~/.claude/hooks/doc-align-check.sh|a retired one'
  'clade|prompt|[PreCompact State Checkpoint]

Context compaction is about to happen. An older or edited text.|a prompt of ours in another version'
  'other|command|bash /opt/board/stop-hook.sh|a script somewhere else'
  'other|command|~/.claude/hooks/my-own.sh|their own script in the hooks folder'
  'other|command|/opt/tools/stop-check.sh|a script of theirs with the name of one of ours'
  'other|command|~/.claude/hooks/stop-check.sh && ./mine.sh|one of ours and a command of theirs'
  'other|command|"$CLAUDE_PROJECT_DIR"/.claude/hooks/stop-check.sh|a script of a project, by its variable'
  'other|command|$CLAUDE_PROJECT_DIR/.claude/hooks/stop-check.sh|a script of a project, by its bare variable'
  'other|command|.claude/hooks/stop-check.sh|a script of a project, from its folder'
  'other|command|/home/u/project/.claude/hooks/stop-check.sh|a script of a project, by its full path'
  'other|command|~/.claude/hooks/stop-check.sh $(./mine.sh)|one of ours with a command of theirs inside'
  'clade|command|bash ${HOME}/.claude/hooks/stop-check.sh|one of ours by the other spelling of the home folder'
  'other|command|mywrap ~/.claude/hooks/stop-check.sh|their program, given one of ours'
  'other|command|~/.claude/hooks/stop-check.sh
./mine.sh|two lines, the second theirs'
  'other|command|~/.claude/scripts/committer.sh --check|a script we ship and never wire'
  'other|prompt|Is the work done? Answer in JSON.|a prompt of theirs'
  'other|http|https://hooks.example.invalid/stop|a kind of hook we do not use'
)

# failing [RULE] — the names of the cases that come out wrong.
failing() {
  local row want kind text name
  for row in "${CASES[@]}"; do
    want=${row%%|*}; row=${row#*|}; kind=${row%%|*}; row=${row#*|}; name=${row##*|}; text=${row%|*}
    [[ "$(verdict "$kind" "$text" "${1:-}")" == "$want" ]] || echo "$name"
  done
  local mixed; mixed=$(other "$TMP/mixed.json" "${1:-}")
  [[ "$mixed" == '{"Stop":[{"matcher":"x","hooks":[{"type":"command","command":"./b.sh"}]}],"Mine":[{"hooks":[{"type":"command","command":"./c.sh"}]}]}' ]] \
    || echo "a group with both: $mixed"
  local file
  for file in none null list text; do
    [[ "$(other "$TMP/$file.json" "${1:-}")" == "{}" ]] || echo "a hooks field that is $file"
  done
  one command ./mine.sh
  [[ "$(CLADE="$TMP/odd-template.json" other "$TMP/one.json" "${1:-}")" == "$(jq -c .hooks "$TMP/one.json")" ]] \
    || echo "a template with a command of another shape"
  [[ "$(other "$TMP/broken-parts.json" "${1:-}")" == '{"Stop":[{"hooks":[{"type":"command","command":"./b.sh"}]}]}' ]] || echo "unusable parts"
}

cat > "$TMP/mixed.json" <<'EOF'
{"hooks": {
  "Stop": [{"matcher": "x", "hooks": [{"type": "command", "command": "~/.claude/hooks/stop-check.sh"}, {"type": "command", "command": "./b.sh"}]},
           {"hooks": [{"type": "command", "command": "~/.claude/hooks/stop-check.sh"}]}],
  "Mine": [{"hooks": [{"type": "command", "command": "./c.sh"}]}],
  "SessionEnd": [{"hooks": [{"type": "command", "command": "~/.claude/hooks/session-end-cleanup.sh"}]}]}}
EOF
echo '{"model": "m"}' > "$TMP/none.json"
echo '{"hooks": null}' > "$TMP/null.json"
echo '{"hooks": []}' > "$TMP/list.json"
echo '{"hooks": "off"}' > "$TMP/text.json"
cat > "$TMP/broken-parts.json" <<'EOF'
{"hooks": {"SessionEnd": "x", "PreToolUse": [1, {"matcher": "y"}, {"hooks": "z"}], "Stop": [{"hooks": ["w", {"type": "command", "command": "./b.sh"}]}]}}
EOF

jq '.hooks.Stop += [{hooks: [{type: "command", command: "echo done"}]}]' "$TEMPLATE" > "$TMP/odd-template.json"

section "whose hook it is, one case each"
for row in "${CASES[@]}"; do
  want=${row%%|*}; row=${row#*|}; kind=${row%%|*}; row=${row#*|}
  assert_eq "$(verdict "$kind" "${row%|*}")" "$want" "$want: ${row##*|}"
done
assert_eq "$(failing)" "" "a group with both keeps its matcher and only theirs; a field or a part that is no hook is passed over"

# ─── Each guard taken out once ───────────────────────────────────────

section "without a guard, a case turns red"
# planted WHAT OLD NEW — replace OLD, which must stand in the rule exactly once.
planted() {
  local found
  RUN=$((RUN + 1))
  python3 - "$RULE" "$TMP/planted.jq" "$2" "$3" <<'PY' || { FAILED=$((FAILED + 1)); printf "  ${RED}✗${NC} %s: its text does not stand in the rule exactly once\n" "$1"; return; }
import sys
text = open(sys.argv[1], encoding="utf-8").read()
if text.count(sys.argv[3]) != 1:
    raise SystemExit(1)
open(sys.argv[2], "w", encoding="utf-8").write(text.replace(sys.argv[3], sys.argv[4]))
PY
  jq -n --slurpfile clade "$TEMPLATE" -f "$TMP/planted.jq" >/dev/null 2>&1 \
    || { FAILED=$((FAILED + 1)); printf "  ${RED}✗${NC} %s: the planted rule does not run at all\n" "$1"; return; }
  found=$(failing "$TMP/planted.jq" | paste -sd, -)
  if [[ -n "$found" ]]; then printf "  ${GREEN}✓${NC} without %s: red (%s)\n" "$1" "${found:0:90}"; return; fi
  FAILED=$((FAILED + 1)); printf "  ${RED}✗${NC} without %s: every case is still right\n" "$1"
}
planted "the retired scripts" '"doc-align-check.sh", ' ''
planted "the prompts' openings" '| startswith($opening))' '| . == $opening)'
planted "the folder a script stands in" '\\.claude/(?:hooks|scripts)/(?<name>' '(?<name>'
planted "scripts/ beside hooks/" '(?:hooks|scripts)' '(?:hooks)'
planted "the names, not every file in the folder" '| $scripts | index([$name]) != null' '| $name != ""'
planted "a full path in quotes" '[\"'"'"']?(?:~' '(?:~'
planted "the home folder" '(?:~|\\$HOME|\\$\\{HOME\\}|(?:/[^\\s;&|<>()`\"'"'"'/]+){1,2})/\\.claude' '[^\\s;&|<>()`\"'"'"']*\\.claude'
planted "how deep a home folder lies" '{1,2}' '+'
planted "the bash before a path" '(?:bash )?' ''
planted "the start of the command" '(capture("\\A' '(capture("'
planted "the rest of the command" '[^;&|<>()`\\n]*\\z' ''
planted "a command inside the arguments" '[^;&|<>()`\\n]*\\z' '[^;&|<>`\\n]*\\z'
planted "a second line" '`\\n]*\\z' '`]*\\z'
planted "the empty name left out" ' | select(. != "")' ''
planted "an event with nothing left" '| with_entries(select(.value != []))' ''
planted "a group with nothing left" ' | select(.hooks != [])' ''
planted "a field that is no object" '(.hooks | objects) // {}' '.hooks // {}'
planted "a group without a list" ' | select(.hooks | type == "array")' ''

printf "\n"
if [[ $FAILED -eq 0 ]]; then printf "  ${GREEN}ALL PASSED${NC} (%s/%s)\n" "$RUN" "$RUN"
else printf "  ${RED}%s FAILED${NC} / %s passed / %s total\n" "$FAILED" "$((RUN - FAILED))" "$RUN"; fi
[[ $FAILED -eq 0 ]]
