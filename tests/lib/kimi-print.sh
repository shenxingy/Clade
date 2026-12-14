#!/usr/bin/env bash
# Sourced by test-kimi-hooks.sh with an installed temporary profile.
# A real procfs parent with argv[0] set to kimi and -p as argv[1].
# Bash also accepts -p. No agent executable or model is involved.
if [[ -r /proc/$$/cmdline ]]; then
  run_print_fixture() {
    local cmd payload
    cmd=$(hook_command "$RUN_HOME" UserPromptSubmit "$2")
    payload=$(prompt_payload "session_print_$1" "$3")
    RUN_OUT=$(printf '%s' "$payload" | HOME="$RUN_HOME" KIMI_CODE_HOME="$RUN_HOME/.kimi-code" \
      CLAUDE_PROJECT_DIR="$PROJ" CLADE_RUNTIME_DIR="$RUNTIME" PATH="$FAKE_BIN:$PATH" \
      bash -c 'exec -a "$1" bash -p -c "$2; rc=\$?; exit \$rc"' _ "$1" "$cmd" 2>"$TMP_ROOT/last-stderr")
    RUN_RC=$?
  }
  run_print_fixture kimi correction-detector.sh "No, that is wrong. Use the safer approach instead."
  assert_eq "$RUN_RC" 0 "print brief adapter exits successfully"
  assert_eq "$RUN_OUT" "" "a hand-launched print brief adds no correction context"
  assert_eq "$(wc -l < "$HISTORY" | tr -d ' ')" "$BEFORE" "print brief never enters owner history"
  run_print_fixture kimi secret-scanner.sh "credential is $SECRET"
  assert_eq "$(kimi_verdict)" MESSAGE "the print exemption never bypasses secret scanning"
  run_print_fixture another-tool correction-detector.sh "No, that is wrong. Use the safer approach instead."
  assert_eq "$(kimi_verdict)" MESSAGE "an unrelated -p is not print-mode Kimi"
else
  printf '%s\n' 'SKIP print-mode ancestry: this host has no readable procfs'
fi
