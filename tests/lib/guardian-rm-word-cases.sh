#!/usr/bin/env bash
# Where the word rm is — cases for tests/test-pre-tool-guardian.sh, which
# sources this file and calls rm_word_cases. Apart because that suite sits
# near the 1,500-line cap (test_conventions.py). It uses the suite's
# assert_both and counters, so every case is asserted of both guardians.
# GUARDIAN_RM_WORD_ONLY=1 runs only these, which is how
# orchestrator/tests/test_hook_guards_can_fire.py mutates the guards they pin.
#
# Until 2026-12-08 both guardians read `rm` glued to a hyphen as the word rm.
# A statement naming a branch such as fix/x-rm-first-word then held a delete:
# with a later -r/-f-looking token (the Codex mirror read `-first-word` itself
# as -r and -f) beside a home path, it was refused as a recursive delete. Hit
# live while landing #249; the branch was renamed to get past it.
# The Codex mirror also read the flags of a statement with no rm in it at all
# (its "text after the first rm" was the whole statement when there was none),
# so `cp -rf ~ …` was a catastrophic delete there and not in the shell hook.
# Fixtures are inert text: nothing is executed.
# shellcheck disable=SC2016  # each fixture is shell text, never expanded here

rm_word_cases() {
  section "The word rm — a hyphen glued to it makes another word"
  assert_both "a worktree for a branch named fix/x-rm-first-word" \
    'git -C ~/projects/app worktree add -b fix/x-rm-first-word ~/projects/worktrees/x origin/main' ALLOW
  assert_both "a push of that branch from a home checkout" \
    'git -C ~/projects/app push -u origin fix/x-rm-first-word' ALLOW
  assert_both "docker run --rm -it beside a home bind mount" \
    'docker run --rm -it -v ~:/h img' ALLOW
  # The shell hook read flags after the rm in x-rm, so its over-block needed a
  # later -r/-f-looking token, as a commit message has. The live (old) hook
  # refused this very fixture while it was being written.
  assert_both "a commit message naming that branch and -rf" \
    'git -C ~/projects/app commit -m "fix/x-rm-first-word: explain -rf"' ALLOW
  assert_both "a statement with no rm in it is no delete (Codex mirror)" \
    'cp -rf ~ /tmp/backup' ALLOW

  section "The word rm — still read wherever rm runs"
  assert_both "after the hyphenated branch, a real home delete" \
    'git checkout fix/x-rm-first-word && rm -rf ~' BLOCK
  assert_both "in the same statement as the hyphenated word" \
    'rm -rf ~ fix/x-rm-first-word' BLOCK
  assert_both "x-rm is not rm, but the rm after it is" \
    'x-rm -rf /tmp/a; rm -rf ~' BLOCK
  assert_both "after a backslash" '\rm -rf ~' BLOCK
  assert_both "as a path ending in /rm" '/bin/rm -rf ~' BLOCK
  assert_both "in a subshell" '(rm -rf ~)' BLOCK
  assert_both "quoted" '"rm" -rf ~' BLOCK
  assert_both "run by find -exec" 'find ~ -maxdepth 0 -exec rm -rf {} \;' BLOCK
  # Each guardian names itself in the rewrite, so assert_both cannot compare
  # them; assert_parity normalises that name.
  assert_rewrite "an unset variable after the hyphenated word is still rewritten" \
    'git checkout fix/x-rm-first-word; rm -rf "$OUT/x"' \
    'git checkout fix/x-rm-first-word; rm -rf "${OUT:?pre-tool-guardian: refusing a recursive delete on unset OUT}/x"'
  assert_parity "the same rewrite" 'git checkout fix/x-rm-first-word; rm -rf "$OUT/x"'
  # A delete inside a single-quoted string is text: the quotes before the first
  # word rm are counted, and x-rm does not end that text. Read as rm, the quote
  # opening 'x-rm-y' was counted alone and the real delete went unrewritten.
  assert_rewrite "a quoted x-rm before the delete is not where the quotes stop" \
    "git commit -m 'x-rm-y'; rm -rf \"\$OUT/x\"" \
    "git commit -m 'x-rm-y'; rm -rf \"\${OUT:?pre-tool-guardian: refusing a recursive delete on unset OUT}/x\""
  assert_parity "the same rewrite, quoted x-rm" "git commit -m 'x-rm-y'; rm -rf \"\$OUT/x\""

  # A single apostrophe in a later line is data. It cannot quote a
  # command at the very beginning of the input. Never execute a fixture.
  local tail cmd want
  tail=$'\ncat <<\'NOTE\'\nToday\'s report\nNOTE'
  cmd='rm -rf "$OUT/work"'
  want='rm -rf "${OUT:?pre-tool-guardian: refusing a recursive delete on unset OUT}/work"'
  assert_rewrite "a later heredoc does not hide a leading variable target" "$cmd$tail" "$want$tail"
  assert_parity "variable rewrite preserves the later heredoc" "$cmd$tail"
  assert_both "a later apostrophe does not hide a leading glob" $'  /bin/rm -rf ./*\necho "it\'s done"' BLOCK
  assert_both "a quoted example is still data" "echo 'rm -rf \"\$OUT/work\"'$tail" ALLOW
  assert_both "a literal temporary target needs no rewrite" "rm -rf /tmp/example/work$tail" ALLOW
  # A second statement must still be checked. The first line alone cannot
  # exempt it. Use the same glob fixture as the direct-call case above.
  assert_verdict "a printed example does not excuse a later glob" \
    "echo 'rm -rf /tmp/example/work'"$'\nrm -rf ./*'"$tail" BLOCK
}
