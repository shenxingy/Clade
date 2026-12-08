#!/usr/bin/env bash
# test-ephemeral-path.sh — lib/ephemeral-path.sh through the two hooks that use it.
#
#   post-edit-check.sh     a memory file, handoff, STATUS file or .claude/ record whose NEW text cites a
#                          path under /tmp, a session scratchpad, /var/tmp, /var/folders or
#                          ~/Library/Caches wakes Claude (exit 2) unless the line marks it; a unit or
#                          compose file that binds one does too; other files, other paths, a container
#                          path and old text stay silent
#   pre-tool-guardian.sh   a long-lived container (docker/podman run or create without --rm), a compose
#                          project brought up, a unit file linked or enabled, or unit/compose text that
#                          binds such a path gets a WARNING and runs unchanged; a deny still wins, and
#                          a subagent-wait warning is kept beside it
#
# EPH_SIDE=post|guard runs one half (orchestrator/tests/test_hook_guards_can_fire.py mutates each half
# through EPH_POST_EDIT_HOOK / EPH_GUARDIAN_HOOK); EPH_FAIL_FAST=1 stops at the first red case.
# Every path is redirected to a throwaway dir under /tmp; the real ~/.claude is never touched.
#
# Usage:
#   bash tests/test-ephemeral-path.sh        # Run all tests
#   bash tests/test-ephemeral-path.sh -v     # Verbose mode

set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
POST_EDIT_HOOK="${EPH_POST_EDIT_HOOK:-$REPO_ROOT/configs/hooks/post-edit-check.sh}"
GUARDIAN_HOOK="${EPH_GUARDIAN_HOOK:-$REPO_ROOT/configs/hooks/pre-tool-guardian.sh}"
SIDE="${EPH_SIDE:-all}"

# ─── Test framework (mirrors tests/test-hooks.sh) ───────
TESTS_RUN=0; TESTS_PASSED=0; TESTS_FAILED=0
VERBOSE="${1:-}"
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[0;33m'; NC='\033[0m'

finish() {
  echo ""
  echo "Tests run: $TESTS_RUN, passed: $TESTS_PASSED, failed: $TESTS_FAILED"
  [[ "$TESTS_FAILED" -eq 0 ]] && exit 0
  exit 1
}
pass() { TESTS_RUN=$((TESTS_RUN + 1)); TESTS_PASSED=$((TESTS_PASSED + 1)); echo -e "  ${GREEN}✓${NC} $1"; }
fail() {
  TESTS_RUN=$((TESTS_RUN + 1)); TESTS_FAILED=$((TESTS_FAILED + 1))
  echo -e "  ${RED}✗${NC} $1"
  [[ -n "${2:-}" ]] && echo -e "    ${RED}→ $2${NC}"
  [[ -n "${EPH_FAIL_FAST:-}" ]] && finish
  return 0
}
section() { echo ""; echo -e "${YELLOW}━━━ $1 ━━━${NC}"; }

assert_eq() {
  local got="$1" want="$2" msg="$3"
  if [[ "$got" == "$want" ]]; then pass "$msg"
  else fail "$msg" "got '$got', want '$want'"; fi
}
assert_contains() {
  local haystack="$1" needle="$2" msg="$3"
  if grep -qF -- "$needle" <<< "$haystack"; then pass "$msg"
  else
    fail "$msg" "output does not contain '$needle'"
    [[ "$VERBOSE" == "-v" ]] && echo "    output: $(head -8 <<< "$haystack")"
  fi
}
assert_not_contains() {
  local haystack="$1" needle="$2" msg="$3"
  if grep -qF -- "$needle" <<< "$haystack"; then fail "$msg" "output unexpectedly contains '$needle'"
  else pass "$msg"; fi
}

if ! command -v jq >/dev/null 2>&1; then
  echo "jq not found — skipping (CI installs jq)"; exit 0
fi

# ─── Sandbox ─────────────────────────────────────────────────────────
TMP_ROOT="$(mktemp -d /tmp/clade-ephemeral-test-XXXXXX)"
case "$TMP_ROOT" in
  /tmp/clade-ephemeral-test-*) : ;;
  *) echo "FATAL: sandbox '$TMP_ROOT' is not under /tmp — aborting"; exit 1 ;;
esac
trap 'rm -rf "$TMP_ROOT"' EXIT
export PYTHONUSERBASE="${PYTHONUSERBASE:-$HOME/.local}"
export HOME="$TMP_ROOT/home"
mkdir -p "$HOME/.claude"
export POST_EDIT_REPEAT_WINDOW=0

# A scratchpad path of the shape Claude Code hands a session.
SCRATCH="/tmp/claude-1000/-home-u-proj/0b1c2d3e/scratchpad"

# ─── post-edit-check.sh ──────────────────────────────────────────────
if [[ "$SIDE" == all || "$SIDE" == post ]]; then

PROJ="$TMP_ROOT/proj"
mkdir -p "$PROJ/.claude" "$PROJ/docs"
git -C "$PROJ" init -q 2>/dev/null
git -C "$PROJ" config user.email "test@example.com"
git -C "$PROJ" config user.name "Test"
printf 'base\n' > "$PROJ/README.md"
git -C "$PROJ" add -A >/dev/null 2>&1
git -C "$PROJ" commit -qm base >/dev/null 2>&1
MEM="$HOME/.claude/projects/-home-u-proj/memory"
mkdir -p "$MEM"

# post_write <file> <content> — a Write of <content> to <file>; sets RC and ERR.
post_write() {
  mkdir -p "$(dirname "$1")"; printf '%s\n' "$2" > "$1"
  ERR=$(jq -nc --arg f "$1" --arg c "$2" '{tool_name:"Write",tool_input:{file_path:$f,content:$c}}' \
    | CLAUDE_PROJECT_DIR="$PROJ" bash "$POST_EDIT_HOOK" 2>&1 >/dev/null)
  RC=$?
}
# post_edit <file> <old> <new> — an Edit; sets RC and ERR.
post_edit() {
  mkdir -p "$(dirname "$1")"; printf '%s\n' "$3" > "$1"
  ERR=$(jq -nc --arg f "$1" --arg o "$2" --arg n "$3" '{tool_name:"Edit",tool_input:{file_path:$f,old_string:$o,new_string:$n}}' \
    | CLAUDE_PROJECT_DIR="$PROJ" bash "$POST_EDIT_HOOK" 2>&1 >/dev/null)
  RC=$?
}

section "post-edit-check.sh — a record that cites a path a reboot deletes"

# The memory file is OUTSIDE the project: the hook's containment check used to end the run before
# anything read it, so the check must come first.
post_write "$MEM/gate-script.md" "Gate script lives at $SCRATCH/gate.sh; run it before merge."
assert_eq "$RC" "2" "a memory file citing a scratchpad path wakes Claude"
assert_contains "$ERR" "Not durable" "the finding says why"
assert_contains "$ERR" "$SCRATCH/gate.sh" "the finding names the path"
assert_contains "$ERR" "a session scratchpad" "a scratchpad path is labelled as one"
assert_contains "$ERR" "mark the line (ephemeral)" "the finding names both remedies"

post_write "$MEM/evidence.md" 'Evidence: `/tmp/gpu-q/profile/report.md` (see method above).'
assert_eq "$RC" "2" "a memory file citing a /tmp path in backticks wakes Claude"
assert_contains "$ERR" "/tmp/gpu-q/profile/report.md (/tmp" "the backticks are not part of the path"

post_write "$MEM/app.md" "The running app was built from ~/Library/Caches/app/build/Release."
assert_eq "$RC" "2" "a ~/Library/Caches path wakes Claude"
assert_contains "$ERR" "an OS cache" "a cache path is labelled as one"

post_write "$MEM/mac.md" "Probe output: /var/folders/ab/xy12/T/probe.json"
assert_eq "$RC" "2" "a /var/folders path wakes Claude"
post_write "$MEM/vartmp.md" "Weights staged at /var/tmp/weights/v3.pt."
assert_eq "$RC" "2" "a /var/tmp path wakes Claude"
assert_contains "$ERR" "/var/tmp/weights/v3.pt (" "a sentence's full stop is not part of the path"

post_edit "$PROJ/.claude/handoff-2026-12-08.md" "Brief: TBD" "Brief: /tmp/run7/brief.md"
assert_eq "$RC" "2" "an Edit of a handoff file reads new_string"

ERR=$(jq -nc --arg f "$PROJ/STATUS.md" '{tool_name:"MultiEdit",tool_input:{file_path:$f,edits:[{old_string:"a",new_string:"b"},{old_string:"c",new_string:"resume from /tmp/lane/STATUS.txt"}]}}' \
  | { printf 'x\n' > "$PROJ/STATUS.md"; CLAUDE_PROJECT_DIR="$PROJ" bash "$POST_EDIT_HOOK" 2>&1 >/dev/null; })
RC=$?
assert_eq "$RC" "2" "a MultiEdit of a STATUS file reads every edit's new_string"

post_write "$PROJ/STATUS.txt" "lane state: /tmp/lane/state.json"
assert_eq "$RC" "2" "a STATUS.txt counts as a STATUS file"
post_write "$PROJ/.claude/blockers.md" "## Blocker: the fixture is in /tmp/fx/a.json"
assert_eq "$RC" "2" ".claude/blockers.md inside the project wakes Claude (past the containment check)"
post_write "$PROJ/.claude/skipped.md" "parked: /tmp/fx/b.json"
assert_eq "$RC" "2" ".claude/skipped.md counts"
post_write "$PROJ/docs/decisions.md" "D1: the template is /tmp/tpl/a.html"
assert_eq "$RC" "2" "a decisions.md counts wherever it is"

section "post-edit-check.sh — what stays silent"

post_write "$MEM/marked.md" "Draft at $SCRATCH/draft.md (ephemeral)."
assert_eq "$RC" "0" "a line marked (ephemeral) stays silent"
post_write "$MEM/lost.md" "The measurement justifying 0.5 was lost in /tmp/m/x.json."
assert_eq "$RC" "0" "a line that says it was lost stays silent"
post_write "$MEM/temp.md" "Temporary probe at /tmp/p/q.py, deleted after."
assert_eq "$RC" "0" "a line that says temporary stays silent (any case)"
post_write "$MEM/wipe.md" "Not the scratchpad ($SCRATCH/x), which a reboot wipes."
assert_eq "$RC" "0" "a line that says a reboot wipes it stays silent"
post_write "$MEM/rule.md" 'Never write to /tmp or /tmp/ by hand; use ${TMPDIR:-/tmp}/clade-$EUID via runtime-dir.sh.'
assert_eq "$RC" "0" "/tmp alone and \${TMPDIR:-/tmp}/… cite no path"
post_write "$MEM/url.md" "Docs at https://example.com/tmp/page and the mount /srv/data:/tmp/inner"
assert_eq "$RC" "0" "a URL path and a container-side /tmp are not host paths"
post_write "$PROJ/README.md" "Run the probe from /tmp/probe/run.sh"
assert_eq "$RC" "0" "a file that is not a record is not this check's business"
assert_eq "$ERR" "" "and says nothing"
post_edit "$MEM/old.md" "Gate at /tmp/old/gate.sh" "Gate at tools/gate.sh (in the repo)"
assert_eq "$RC" "0" "only the new text is read: moving a path out of /tmp is silent"

section "post-edit-check.sh — unit and compose files that bind one"

post_write "$PROJ/docker-compose.yml" "services:
  web:
    volumes:
      - /tmp/data:/data:ro
      - ./x:/y"
assert_eq "$RC" "2" "a compose volume whose host side is /tmp wakes Claude"
assert_contains "$ERR" "a compose volume: /tmp/data" "the finding names the volume"
post_write "$PROJ/compose.yaml" "services:
  web:
    volumes:
      - /srv/data:/tmp/data"
assert_eq "$RC" "0" "a compose volume whose CONTAINER side is /tmp is silent"
post_write "$HOME/.config/systemd/user/app.service" "[Service]
ExecStart=$SCRATCH/venv/bin/python -m app
WorkingDirectory=/srv/app"
assert_eq "$RC" "2" "a unit whose ExecStart lives in a scratchpad wakes Claude"
assert_contains "$ERR" "ExecStart=" "the finding names the directive"
post_write "$HOME/.config/systemd/user/ok.service" "[Service]
ExecStart=/srv/app/venv/bin/python -m app
PrivateTmp=yes"
assert_eq "$RC" "0" "a unit with durable paths is silent"
post_write "$HOME/.config/containers/systemd/db.container" "[Container]
EnvironmentFile=-/tmp/env/db.env"
assert_eq "$RC" "2" "an optional EnvironmentFile=-/tmp/… in a quadlet wakes Claude (the - prefix is not the path)"
post_write "$PROJ/compose.yml" "services:
  db:
    volumes:
      - source: /var/tmp/pg
        target: /data"
assert_eq "$RC" "2" "a long-syntax volume written as a list item (- source:) wakes Claude"

fi

# ─── pre-tool-guardian.sh ────────────────────────────────────────────
if [[ "$SIDE" == all || "$SIDE" == guard ]]; then

# guard <command> [agent_id] — sets OUT (the hook's stdout), RC and VERDICT (BLOCK, REWRITE, WARN,
# ALLOW or CRASH) and CTX (the warning text).
guard() {
  OUT=$(jq -nc --arg c "$1" --arg a "${2:-}" \
    '{tool_name:"Bash",tool_input:{command:$c,timeout:600000},cwd:"/"} + (if $a == "" then {} else {agent_id:$a} end)' \
    | bash "$GUARDIAN_HOOK" 2>/dev/null)
  RC=$?
  CTX=$(printf '%s' "$OUT" | jq -r '.hookSpecificOutput.additionalContext // ""' 2>/dev/null)
  if [[ "$RC" != 0 ]]; then VERDICT=CRASH
  elif [[ -z "$OUT" ]]; then VERDICT=ALLOW
  elif [[ "$(printf '%s' "$OUT" | jq -r '.hookSpecificOutput.permissionDecision // ""')" == deny ]]; then VERDICT=BLOCK
  elif [[ "$(printf '%s' "$OUT" | jq -r '.hookSpecificOutput.updatedInput // "" | type')" == object ]]; then VERDICT=REWRITE
  elif [[ -n "$CTX" && "$(printf '%s' "$OUT" | jq -r '.hookSpecificOutput | has("permissionDecision")')" == false ]]; then VERDICT=WARN
  else VERDICT="UNKNOWN: $OUT"; fi
}

section "pre-tool-guardian.sh — long-lived things bound to a path a reboot deletes"

guard "docker run -d --restart=always -v $SCRATCH/data:/data img"
assert_eq "$VERDICT" "WARN" "docker run -d with a scratchpad bind mount warns and runs"
assert_contains "$CTX" "warn only" "the warning says the command runs"
assert_contains "$CTX" "$SCRATCH/data" "the warning names the host path"
assert_contains "$CTX" "a container bind mount (docker run -v)" "the warning names what binds it"
guard "docker run -d --volume=/tmp/x:/y img"
assert_eq "$VERDICT" "WARN" "--volume=… is read"
guard "sudo docker run -d -v /tmp/x:/y img"
assert_eq "$VERDICT" "WARN" "a sudo prefix does not hide docker"
guard "podman container create --mount type=bind,source=/var/tmp/v,target=/v img"
assert_eq "$VERDICT" "WARN" "podman container create --mount source=/var/tmp warns"
guard "docker run -d \\
  -v ~/Library/Caches/app:/c img"
assert_eq "$VERDICT" "WARN" "a bind mount after a line continuation, from ~/Library/Caches, warns"
guard "docker compose -f /tmp/w/compose.yml up -d"
assert_eq "$VERDICT" "WARN" "docker compose up from a /tmp compose file warns"
guard "docker-compose --file /tmp/w/compose.yml up -d"
assert_eq "$VERDICT" "WARN" "docker-compose --file … up warns"
guard "systemctl --user link /tmp/u/app.service && systemctl --user start app"
assert_eq "$VERDICT" "WARN" "systemctl link of a unit file in /tmp warns"
guard "mkdir -p ~/.config/systemd/user && cat > ~/.config/systemd/user/app.service <<'EOF'
[Service]
ExecStart=$SCRATCH/venv/bin/python -m app
Restart=on-failure
EOF
systemctl --user daemon-reload && systemctl --user enable --now app"
assert_eq "$VERDICT" "WARN" "a unit written by heredoc whose ExecStart lives in a scratchpad warns"
assert_contains "$CTX" "a systemd unit line (ExecStart=)" "the warning names the directive"
guard "cat > compose.yml <<'EOF'
services:
  db:
    volumes:
      - type: bind
        source: /tmp/pg
        target: /var/lib/postgresql/data
EOF"
assert_eq "$VERDICT" "WARN" "compose text whose long-syntax volume source is /tmp warns"

section "pre-tool-guardian.sh — what stays silent, and what still wins"

guard "docker run --rm -v /tmp/build:/out img make"
assert_eq "$VERDICT" "ALLOW" "a --rm container is gone when it exits: silent"
guard "docker run -d -v /srv/a:/tmp/b img"
assert_eq "$VERDICT" "ALLOW" "a container-side /tmp is silent"
guard "docker run -d -v /tmp/.X11-unix:/tmp/.X11-unix -e DISPLAY img"
assert_eq "$VERDICT" "ALLOW" "the X11 socket dir is rebuilt at every boot: silent"
guard "docker compose -f /tmp/w/compose.yml config"
assert_eq "$VERDICT" "ALLOW" "compose config brings nothing up: silent"
guard "systemctl --user enable --now app"
assert_eq "$VERDICT" "ALLOW" "enabling a unit by name is silent"
guard "ls /tmp/x && cp a.txt /tmp/x/ && python3 /tmp/x/probe.py"
assert_eq "$VERDICT" "ALLOW" "ordinary use of /tmp is silent"
guard "cat > notes.md <<'EOF'
- /tmp/x: the log
EOF"
assert_eq "$VERDICT" "ALLOW" "a markdown list item is not a compose volume"
guard "docker run -d -v /tmp/x:/d img; psql -c 'DROP TABLE t'"
assert_eq "$VERDICT" "BLOCK" "a deny still wins over the warning"
guard "docker run -d -v /tmp/x:/d img; until docker ps | grep -q app; do sleep 10; done" "agent-1"
assert_eq "$VERDICT" "WARN" "with a subagent wait as well, one warning goes out"
assert_contains "$CTX" "prompt cache" "it keeps the wait warning"
assert_contains "$CTX" "a container bind mount" "and adds the bind-mount warning"

fi

finish
