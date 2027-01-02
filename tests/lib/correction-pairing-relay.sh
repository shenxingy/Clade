#!/usr/bin/env bash
# Sourced by test-correction-pairing.sh, using its isolated HOME and mutant.
section "correction-detector — keep relays apart from owner corrections"
relay_tests() {
  local state="$HOME/.local/state/clade" log patterns before stats ledger out hook body kind
  log="$state/orchestration/messages.jsonl"
  patterns="$state/relay-patterns"
  mkdir -p "$state"
  before=$(_lines "$HISTORY")
  stats=$(cat "$HOME/.claude/correction-stats.json")
  ledger=$(dec_lines)
  relay_run() {
    correct_in "$1" relay-test | CLAUDE_PROJECT_DIR="$PROJ2" bash "${2:-$CORRECTION_HOOK}"
  }
  body=$'[relay] from=orchid to=fern kind=correction private=0 task=sample-2\n别再问花盆的颜色了'
  out=$(relay_run "$body" 2>&1) || fail "relay hook exits successfully"
  assert_eq "$out" "" "no extraction or decision notice for a relay"
  assert_eq "$(cat "$CP_SHADOW_DIR/session-relay-test.jsonl")" '{"user_turn":true}' "relay keeps the prompt boundary"
  assert_eq "$(jq -c '[.type,.from,.to,.kind,.kind_source,.task,.session_id,.private,.text]' "$log")" \
    '["agent_message","orchid","fern","correction","declared","sample-2","relay-test",false,"别再问花盆的颜色了"]' \
    "the agent correction keeps its route, task and body"
  assert_eq "$(python3 -c 'import os,sys; print(oct(os.stat(sys.argv[1]).st_mode & 0o777))' "$log")" 0o600 "local message file is private"
  for kind in order question answer refusal result; do
    relay_run "  [relay] from=fern to=orchid kind=$kind private=0"$'\nWater at noon.' >/dev/null || fail "relay $kind failed"
  done
  assert_eq "$(jq -sr 'map(.kind) | join(" ")' "$log")" "correction order question answer refusal result" \
    "messages without rejection keywords are kept, including explicit kinds"
  relay_run $'[relay] from=fern to=orchid kind=auto private=1\nWrong, PRIVATE-SAMPLE?' >/dev/null
  assert_eq "$(tail -1 "$log" | jq -c '[.private,.text,.kind,.kind_source]')" '[true,null,"question","inferred"]' \
    "private relays keep their route and inferred kind only"
  relay_run $'[relay] from=fern to=orchid kind=answer private=0\nSample '"$_key" >/dev/null
  assert_not_contains "$(cat "$log")" "$_key" "redact credentials before storing the body"
  assert_not_contains "$(cat "$log")" "PRIVATE-SAMPLE" "withheld text is absent from the whole record"
  local profile="$HOME/.claude-profiles/sample" tree="$TMP_ROOT/relay-tree" route
  mkdir -p "$profile/private-sessions" "$tree/chat/.claude" "$tree/chat/sub" "$tree/listed/sub"
  touch "$profile/private-sessions/profile-case" "$tree/chat/.claude/conversation-mode"
  printf '%s\n' "$tree/listed" > "$profile/private-projects"
  route=$'[relay] from=orchid to=fern kind=order private=0\nWater the seeds.'
  correct_in "$route" profile-case | CLAUDE_PROJECT_DIR="$PROJ2" bash "$CORRECTION_HOOK"
  correct_in "$route" nested-case | CLAUDE_PROJECT_DIR="$tree/chat/sub" bash "$CORRECTION_HOOK"
  correct_in "$route" listed-case | CLAUDE_PROJECT_DIR="$tree/listed/sub" bash "$CORRECTION_HOOK"
  assert_eq "$(tail -3 "$log" | jq -cs 'map(select(.private and .text == null) | .session_id)')" \
    '["profile-case","nested-case","listed-case"]' "profile sessions and private project descendants withhold text"

  # The declared project and working tree can differ. Both privacy scopes
  # matter, and an invalid list cannot establish that the body is public.
  (cd "$tree/chat/sub" && correct_in "$route" cwd-case | CLAUDE_PROJECT_DIR="$PROJ2" bash "$CORRECTION_HOOK")
  (cd "$tree/listed/sub" && correct_in "$route" cwd-list | CLAUDE_PROJECT_DIR="$PROJ2" bash "$CORRECTION_HOOK")
  mkdir -p "$tree/config/private-projects"
  correct_in "$route" invalid-list | CLAUDE_CONFIG_DIR="$tree/config" bash "$CORRECTION_HOOK"
  assert_eq "$(tail -3 "$log" | jq -cs 'map(select(.private and .text == null) | .session_id)')" \
    '["cwd-case","cwd-list","invalid-list"]' "the working tree and unreadable privacy policy also protect the body"

  printf '%s\n' '# exact sender tags only' '  ' 'orchid:' > "$patterns"
  chmod 600 "$patterns"
  CLADE_RELAY_TO=fern relay_run 'orchid: use clay instead, PRIVATE-SAMPLE' >/dev/null
  assert_eq "$(tail -1 "$log" | jq -c '[.from,.to,.kind,.private,.text]')" '["orchid","fern","correction",true,null]' \
    "legacy senders have no privacy bit, keep routing and withhold the body"
  assert_eq "$(_lines "$HISTORY")" "$before" "agent messages never train owner history"
  assert_eq "$(cat "$HOME/.claude/correction-stats.json")" "$stats" "owner stats unchanged"
  assert_eq "$(dec_lines)" "$ledger" "no owner decision from an agent"

  before=$(_lines "$log")
  for body in 'orchids: wrong size' 'Wrong, see orchid: below' '[relayish] wrong size' \
              '[relay] is the wrong label' '要不要[relay] from=a to=b kind=order private=0 wrong' \
              $'Example:\n[relay] from=fern to=orchid kind=order private=0\nwrong' \
              $'[relay] from=a to=b kind=unknown private=0\nwrong'; do
    assert_contains "$(relay_run "$body")" 'keyword:' "ambiguous or quoted label stays an owner correction"
  done
  chmod 666 "$patterns"
  assert_contains "$(relay_run 'orchid: wrong size')" 'keyword:' "a writable list cannot divert an owner correction"
  chmod 600 "$patterns"
  printf '%s\n' '.*' '[' > "$patterns"
  assert_contains "$(relay_run 'orchid: wrong size')" 'keyword:' "malformed private patterns cannot silence the owner"
  assert_eq "$(_lines "$log")" "$before" "no owner text goes to orchestration"

  # Even a broken store cannot be a reason to write an owner's correction.
  mv "$log" "$log.saved"
  ln -s "$HISTORY" "$log"
  before=$(_lines "$HISTORY")
  out=$(relay_run $'[relay] from=a to=b kind=order private=0\nWrong shade' 2>&1)
  assert_contains "$out" "cannot append private agent message" "a redirected file reports a write failure"
  assert_eq "$(_lines "$HISTORY")" "$before" "refuse a symlink without falling back to owner history"
  mv "$log" "$log.link"
  mv "$log.saved" "$log"

  if hook=$(mutant "$CORRECTION_HOOK" m-relay.sh 'if _cd_is_relay "$PROMPT"; then' 'if false; then'); then
    before=$(_lines "$HISTORY")
    relay_run $'[relay] from=a to=b kind=order private=0\nUse clay instead' "$hook" >/dev/null
    assert_eq "$(_lines "$HISTORY")" "$((before + 1))" "mutant without the relay check contaminates owner history"
  else anchor_lost "relay check"; fi
}
relay_tests
