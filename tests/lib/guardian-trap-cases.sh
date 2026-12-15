#!/usr/bin/env bash
# Shell-trap warnings (configs/hooks/lib/bash-tool-traps.sh) — cases for
# tests/test-pre-tool-guardian.sh, which sources this file and calls
# trap_cases. Apart because that suite sits near the 1,500-line cap
# (test_conventions.py). It uses the suite's classify, lib_tree, case_failed
# and counters. GUARDIAN_TRAPS_ONLY=1 runs only these, which is how
# orchestrator/tests/test_hook_guards_can_fire.py mutates the guards they pin.
#
# Every case goes through the whole hook and reads what Claude Code receives:
# the verdict and the additionalContext text. A trap is a WARN, never a BLOCK
# or a rewrite: the command runs unchanged. The tool's shell comes from
# CLAUDE_CODE_SHELL, else SHELL, so each case sets both and the result does not
# depend on the login shell of the machine running the suite (a zsh host and
# a bash CI runner must agree). Fixtures are inert text: nothing is executed.
# shellcheck disable=SC2016  # each fixture is shell text, never expanded here

TRAP_ZSH=/bin/zsh
TRAP_BASH=/bin/bash

# tpayload <command> [agent-id] — hook input with a 600 s timeout, and an
# agent_id when given (the subagent-wait warning reads both).
tpayload() {
  jq -nc --arg c "$1" --arg a "${2:-}" --arg cwd "$NOREPO_CWD" '
    {tool_name: "Bash", cwd: $cwd, tool_input: {command: $c, description: "d", timeout: 600000}}
    + (if $a == "" then {} else {agent_id: $a} end)'
}
# t_run <shell> <command> [hook] [agent-id] — the hook's answer, with the Bash
# tool's shell set to <shell>. TRAP_CC_SHELL, when set, is CLAUDE_CODE_SHELL.
t_run() {
  RUN_OUT=$(tpayload "$2" "${4:-}" | env -u CLAUDE_CODE_SHELL -u BASH_DEFAULT_TIMEOUT_MS \
    -u BASH_MAX_TIMEOUT_MS -u FORCE_PROMPT_CACHING_5M -u CLAUDE_CODE_SUBAGENT_PROMPT_CACHE_TTL \
    -u ENABLE_PROMPT_CACHING_1H SHELL="$1" ${TRAP_CC_SHELL:+CLAUDE_CODE_SHELL="$TRAP_CC_SHELL"} \
    bash "${3:-$HOOK}" 2>/dev/null)
  RUN_RC=$?
}

# assert_trap <label> <shell> <command> <want> [substring]... — want is WARN,
# ALLOW or BLOCK. A WARN must be a trap warning, and hold every substring; a
# substring written "!text" must NOT appear.
assert_trap() {
  local label="$1" sh="$2" cmd="$3" want="$4" got ctx s ok=1
  shift 4
  TESTS_RUN=$((TESTS_RUN + 1))
  t_run "$sh" "$cmd" "${TRAP_HOOK:-$HOOK}"
  got=$(classify "$RUN_OUT" "$RUN_RC" claude)
  ctx=$(jq -r '.hookSpecificOutput.additionalContext // empty' <<< "$RUN_OUT" 2>/dev/null)
  [[ "$got" == WARN && "$ctx" != *"shell traps"* ]] && got="WARN-OTHER"
  [[ "$got" == "$want" ]] || ok=0
  for s in "$@"; do
    case "$s" in
      !*) [[ "$ctx" == *"${s#!}"* ]] && ok=0 ;;
      *)  [[ "$ctx" == *"$s"* ]] || ok=0 ;;
    esac
  done
  if (( ok )); then
    TESTS_PASSED=$((TESTS_PASSED + 1))
    printf "  ${GREEN}✓${NC} %s\n" "$label"
  else
    printf "  ${RED}✗${NC} %s (got=%s want=%s)\n      cmd: %s\n      ctx: %s\n" "$label" "$got" "$want" "$cmd" "$ctx"
    case_failed
  fi
  return 0
}

trap_cases() {
  local Z=$TRAP_ZSH B=$TRAP_BASH t1 t2

  section "Shell traps — pgrep -f matches its own shell (any shell)"
  assert_trap "an until ! pgrep -f wait"        "$B" 'until ! pgrep -f train.py; do sleep 5; done' WARN \
    "pgrep -f train.py" '[t]rain.py'
  assert_trap "a while pgrep -f wait"           "$B" 'while pgrep -f worker >/dev/null; do sleep 1; done' WARN "pgrep -f worker"
  assert_trap "a listing"                       "$B" 'pgrep -af "next start" | head -3' WARN "pgrep -f next start"
  assert_trap "--full"                          "$B" 'pgrep --full uvicorn && echo up' WARN "pgrep -f uvicorn"
  assert_trap "inside a remote command"         "$B" "ssh host 'pgrep -f worker.py'" WARN "pgrep -f worker.py"
  assert_trap "in a script bash reads from a heredoc" "$B" $'bash <<\'EOF\'\npgrep -f foo\nEOF' WARN "pgrep -f foo"
  assert_trap "a bracketed pattern"             "$B" 'until ! pgrep -f "[t]rain.py"; do sleep 5; done' ALLOW
  assert_trap "a pattern after an option value"  "$B" 'pgrep -u me -f train.py' WARN "pgrep -f train.py"
  assert_trap "an option value is not the pattern" "$B" 'pgrep -u me -f "[x]yz"' ALLOW
  assert_trap "no -f"                           "$B" 'pgrep train' ALLOW
  assert_trap "a pattern held in a variable"    "$B" 'pgrep -f "$PAT"' ALLOW
  assert_trap "a listing piped into grep -v"    "$B" 'pgrep -af python | grep -v pgrep' ALLOW
  assert_trap "named in a commit message"       "$B" 'git commit -m "fix: pgrep -f foo never ends"' ALLOW
  assert_trap "searched for"                    "$B" 'grep -n "pgrep -f" notes.md' ALLOW
  assert_trap "written to a file in a heredoc"  "$B" $'cat > s.sh <<\'EOF\'\npgrep -f foo\nEOF' ALLOW

  section "Shell traps — a while-read loop whose body eats its stdin (any shell)"
  assert_trap "ssh in a loop over a file"       "$B" 'while read -r h; do ssh "$h" uptime; done < hosts.txt' WARN \
    "ssh inside a while read loop" "ssh -n"
  assert_trap "ssh in a piped loop"             "$B" 'cat hosts | while read h; do ssh $h uptime; done' WARN "ssh inside"
  assert_trap "ssh behind timeout"              "$B" 'while read h; do timeout 9 ssh $h true; done < hosts' WARN "ssh inside"
  assert_trap "ssh in a loop inside the loop"   "$B" 'while read h; do for y in a b; do ssh $h $y; done; done < hosts' WARN "ssh inside"
  assert_trap "a loop fed by a heredoc"         "$B" $'while read h; do ssh $h up; done <<EOF\na\nEOF' WARN "ssh inside"
  assert_trap "git told to read stdin"          "$B" 'while read f; do git hash-object --stdin; done < list' WARN "git --stdin inside"
  assert_trap "git apply with no file"          "$B" 'while read p; do git apply; done < patches' WARN "git apply inside"
  assert_trap "gh secret set with no value"     "$B" 'while read n; do gh secret set $n; done < names' WARN "gh secret set inside"
  assert_trap "gh api --input -"                "$B" 'while read l; do gh api x --input -; done < f' WARN "gh --input - inside"
  assert_trap "gcloud compute ssh"              "$B" 'while read v; do gcloud compute ssh $v; done < vms' WARN "gcloud ssh inside"
  assert_trap "ssh -n"                          "$B" 'while read -r h; do ssh -n "$h" uptime; done < hosts.txt' ALLOW
  assert_trap "ssh -n after an option value"    "$B" 'while read h; do ssh -o BatchMode=yes -n $h up; done < hosts' ALLOW
  assert_trap "ssh given /dev/null"             "$B" 'while read h; do ssh $h uptime </dev/null; done < hosts' ALLOW
  assert_trap "ssh fed by its own pipe"         "$B" 'while read h; do echo x | ssh $h cat; done < hosts' ALLOW
  assert_trap "a loop on the tool's own stdin"  "$B" 'while read h; do ssh $h uptime; done' ALLOW
  assert_trap "a loop reading fd 3"             "$B" 'while read -u 3 h; do ssh $h up; done 3< hosts' ALLOW
  # The while loop puts the command past the fast path, so the for loop is read.
  assert_trap "a for loop"                      "$B" 'for h in a b; do ssh $h up; done; while read x; do echo $x; done < f' ALLOW
  assert_trap "git log (measured: reads no stdin)" "$B" 'while read f; do git log -1 -- "$f"; done < files' ALLOW
  assert_trap "gh pr view (measured: reads none)"  "$B" 'gh pr list | while read n r; do gh pr view $n; done' ALLOW
  assert_trap "gh secret set --body"            "$B" 'while read n; do gh secret set $n --body x; done < names' ALLOW

  section "Shell traps — zsh modifiers on an unbraced \$name:x"
  assert_trap "git show \$B:apps/…"             "$Z" 'B=origin/main; git show $B:apps/x.swift' WARN '${B}:a' ':a modifier'
  assert_trap "in double quotes"                "$Z" 'echo "verifit/$u:local"' WARN '${u}:l'
  assert_trap "a push refspec"                  "$Z" 'git push origin $br:refs/heads/x' WARN '${br}:r'
  assert_trap "an unquoted heredoc body"        "$Z" $'cat > f <<EOF\n$x:t\nEOF' WARN '${x}:t'
  assert_trap "braced"                          "$Z" 'git show ${B}:apps/x.swift' ALLOW
  assert_trap "single-quoted"                   "$Z" "echo '\$B:apps'" ALLOW
  assert_trap "a quoted heredoc body"           "$Z" $'cat > f <<\'EOF\'\n$x:t\nEOF' ALLOW
  assert_trap "a port"                          "$Z" 'curl "$host:8080/x"' ALLOW
  # The for loop makes the awk run: the fast path alone would pass :p by.
  assert_trap "a letter zsh does not take (:p)" "$Z" 'for x in a b; do echo "$user:pass"; done' ALLOW
  assert_trap "a commit message in \"\$(cat <<'EOF' …)\"" "$Z" \
    $'git commit -m "$(cat <<\'EOF\'\nzsh reads $n:r as a modifier\nEOF\n)"' ALLOW
  assert_trap "a script handed to bash"         "$Z" $'bash <<\'EOF\'\ngit show $B:apps/x\nEOF' ALLOW
  assert_trap "under bash"                      "$B" 'git show $B:apps/x.swift' ALLOW
  TRAP_CC_SHELL=$B assert_trap "CLAUDE_CODE_SHELL=bash over a zsh SHELL" "$Z" 'git show $B:apps/x.swift' ALLOW
  TRAP_CC_SHELL=$Z assert_trap "CLAUDE_CODE_SHELL=zsh over a bash SHELL" "$B" 'git show $B:apps/x.swift' WARN '${B}:a'

  section "Shell traps — zsh does not split an unquoted variable"
  assert_trap "for … in \$files"                "$Z" 'files=$(ls); for f in $files; do echo $f; done' WARN \
    'for ... in $files runs ONCE' '${=files}'
  assert_trap "set -- \$u"                      "$Z" 'for p in "1 a" "2 b"; do set -- $p; echo $1; done' WARN 'set -- ${=p}'
  assert_trap "a multi-word value as arguments" "$Z" 'T="a.test.ts b.test.ts"; npx jest $T' WARN 'npx gets $T as ONE argument'
  assert_trap "local with a multi-word value"   "$Z" 'f() { local A="-h db -p 5432"; psql $A -c q; }' WARN 'psql gets $A'
  assert_trap "for … in an array"               "$Z" 'arr=(a b); for f in $arr; do :; done' ALLOW
  assert_trap "for … in a declared array"       "$Z" 'typeset -a arr; for f in $arr; do :; done' ALLOW
  assert_trap "for … in \${=files}"             "$Z" 'for f in ${=files}; do :; done' ALLOW
  assert_trap "for … in \$@"                    "$Z" 'for f in $@; do :; done' ALLOW
  assert_trap "for … in \$path, zsh's own array" "$Z" 'for d in $path; do :; done' ALLOW
  assert_trap "a list that names its items"     "$Z" 'for c in $base $(git rev-parse HEAD); do :; done' ALLOW
  assert_trap "a list of two words"             "$Z" 'for c in $base main; do :; done' ALLOW
  assert_trap "SH_WORD_SPLIT on"                "$Z" 'setopt shwordsplit; for f in $files; do :; done' ALLOW
  assert_trap "set -- \${=u}"                   "$Z" 'set -- ${=u}' ALLOW
  assert_trap "a one-word value"                "$Z" 'T="a.test.ts"; npx jest $T' ALLOW
  assert_trap "a command substitution's value"  "$Z" 'D=$(mktemp -d); git worktree add $D' ALLOW
  assert_trap "a multi-word value, quoted"      "$Z" 'T="a b"; npx jest "$T"' ALLOW
  assert_trap "a multi-word value to echo"      "$Z" 'T="a b"; echo $T' ALLOW
  assert_trap "set -- inside eval \"…\""        "$Z" 'for c in "1 a" "2 b"; do eval "set -- $c"; done' ALLOW
  assert_trap "under bash"                      "$B" 'files=$(ls); for f in $files; do echo $f; done' ALLOW

  section "Shell traps — zsh ties a variable named path to \$PATH"
  assert_trap "for path in"                     "$Z" 'for path in a b; do echo $path; done' WARN 'named path'
  assert_trap "read path"                       "$Z" 'while read -r path; do echo $path; done < f' WARN 'read path'
  assert_trap "path="                           "$Z" 'path=$(pwd)/out; ls $path' WARN 'path=... replaces'
  assert_trap "local path="                     "$Z" 'f() { local path=/tmp/x; ls $path; }' WARN 'path=... replaces'
  assert_trap "a name that ends in path"        "$Z" 'outpath=$(pwd)/out; ls $outpath' ALLOW
  assert_trap "another name"                    "$Z" 'for p in a b; do echo $p; done' ALLOW
  assert_trap "under bash"                      "$B" 'for path in a b; do echo $path; done' ALLOW

  section "Shell traps — a warning, never a refusal, and never lost"
  assert_trap "a deny still denies"             "$B" 'pgrep -f x; pkill -f worker; ./worker' BLOCK
  assert_trap "several traps, one line each"    "$Z" 'until ! pgrep -f a.py; do sleep 1; done; git show $B:apps/x' WARN \
    "pgrep -f a.py" '${B}:a'
  # Inside a subagent the wait warning and the trap warning both arrive.
  TESTS_RUN=$((TESTS_RUN + 1))
  t_run "$B" 'until ! pgrep -f train.py; do sleep 5; done' "$HOOK" a1b2c3
  t1=$(jq -r '.hookSpecificOutput.additionalContext // empty' <<< "$RUN_OUT" 2>/dev/null)
  if [[ "$t1" == *"subagent call can block"* && "$t1" == *"pgrep -f train.py"* ]]; then
    TESTS_PASSED=$((TESTS_PASSED + 1)); printf "  ${GREEN}✓${NC} %s\n" "a subagent wait gets both warnings"
  else
    printf "  ${RED}✗${NC} %s\n      ctx: %s\n" "a subagent wait gets both warnings" "$t1"; case_failed
  fi
  # The lib is warn-only: a hook installed without it runs the command
  # silently, where a missing rm or push lib refuses.
  t1=$(lib_tree rm-guard.sh rm-targets.sh force-push-walk.sh)
  t2=$(lib_tree rm-guard.sh rm-targets.sh force-push-walk.sh bash-tool-traps.sh)
  TRAP_HOOK=$t1 assert_trap "without lib/bash-tool-traps.sh: no warning, no refusal" "$B" 'until ! pgrep -f a.py; do sleep 1; done' ALLOW
  TRAP_HOOK=$t2 assert_trap "with it beside the hook copy: the warning" "$B" 'until ! pgrep -f a.py; do sleep 1; done' WARN "pgrep -f a.py"
}
