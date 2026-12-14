#!/usr/bin/env bash
# Commands longer than one exec argument may be — cases for
# tests/test-pre-tool-guardian.sh, which sources this file and calls
# large_cases. Apart because that suite sits near the 1,500-line cap
# (test_conventions.py). It uses the suite's payload, run_sh, run_py,
# classify, case_failed and counters. GUARDIAN_LARGE_ONLY=1 runs only these,
# which is how orchestrator/tests/test_hook_guards_can_fire.py mutates the
# guards they pin; GUARDIAN_SIDE=sh skips the Codex mirror. scale_cases,
# the commands that once outlasted the 15 s timeout, run as
# GUARDIAN_SCALE_ONLY=1: apart, since a wall-clock limit wants few neighbours.
#
# Linux will not start a program when any one argument is over 128 KiB
# (MAX_ARG_STRLEN, 131,072 bytes). Every deny reason quotes the command, and
# until 2026-11-26 pre-tool-guardian.sh handed it to jq with --arg: past that
# size jq never ran, the hook printed nothing and exited 0, and Claude Code ran
# the call. Probed that day: a heredoc of harmless lines and then a delete of
# the home directory was refused at 122,924 and 129,098 bytes, and ran at
# 131,107 and above. Both rewrites failed the same way and ran the original.
# The Codex mirror refused at every size.
#
# Each lg_ok reads the status of the [[ … ]] test on the line before it.
# shellcheck disable=SC2319

# lg_body — about 140 KiB of harmless heredoc lines
lg_body() {
  awk 'BEGIN { for (i = 1; i <= 1840; i++) printf "harmless line %04d of a heredoc that pads this command past one exec argument\n", i }'
}
# lg_word <n> — one word of n x's
lg_word() { awk -v n="$1" 'BEGIN { s = "x"; while (length(s) < n) s = s s; print substr(s, 1, n) }'; }

# lg_ok <label> <status> <detail> — one case: status 0 passes
lg_ok() {
  TESTS_RUN=$((TESTS_RUN + 1))
  if [[ "$2" == 0 ]]; then
    TESTS_PASSED=$((TESTS_PASSED + 1))
    printf "  ${GREEN}✓${NC} %s\n" "$1"
  else
    printf "  ${RED}✗${NC} %s\n      %s\n" "$1" "$3"
    case_failed
  fi
  return 0
}
# lg_run <sh|py> <command> [PATH prefix] — sets LG_V (verdict), LG_WHY (deny
# reason) and LG_NEW (rewritten command). A PATH prefix puts a jq shim first.
lg_run() {
  if [[ "$1" == py ]]; then
    run_py "$2"; LG_V=$(classify "$RUN_OUT" "$RUN_RC" codex)
  else
    RUN_OUT=$(payload "$2" | PATH="${3:+$3:}$PATH" bash "$HOOK" 2>/dev/null); RUN_RC=$?
    LG_V=$(classify "$RUN_OUT" "$RUN_RC" claude)
  fi
  LG_WHY=$(jq -r '.hookSpecificOutput.permissionDecisionReason // empty' <<< "$RUN_OUT" 2>/dev/null)
  LG_NEW=$(jq -r '.hookSpecificOutput.updatedInput.command // empty' <<< "$RUN_OUT" 2>/dev/null)
}
lg_py() { [[ "${GUARDIAN_SIDE:-both}" != sh ]]; }
lg_sh() { [[ "${GUARDIAN_SIDE:-both}" != py ]]; }
# shellcheck source=with-timeout.sh
source "$REPO_ROOT/tests/lib/with-timeout.sh"
# lg_timed <sh|py> <command> — the verdict under the guardian's own timeout,
# 15 s in settings-hooks.json: past it Claude Code 2.1.295+ refuses the call
# and an older CLI runs it unchecked. A kill reads CRASH. Sets LG_V and
# LG_SECS, the hook's own seconds: the payload is built before the clock.
LG_LIMIT=15
# The shell guardian's walk runs in whatever `awk` is first on PATH, and the
# awks differ: gawk appends to a string in amortized linear time, mawk (the
# Debian and Ubuntu default) and the BSD awk macOS ships do not. Put back, the
# walk that grew a word a character at a time took 4 s at 3 MiB under gawk and
# 104 s under mawk (2026-12-09), so on a gawk host these cases could not tell
# it from the real one. Where mawk is installed they run under it.
LG_AWK_DIR="" LG_AWK_NAME="the default awk"
if command -v mawk >/dev/null 2>&1; then
  LG_AWK_DIR=$(mktemp -d "$NOREPO_CWD/awk.XXXXXX")
  ln -s "$(command -v mawk)" "$LG_AWK_DIR/awk"
  LG_AWK_NAME=mawk
fi
lg_timed() {
  local f t0
  f=$(mktemp "$NOREPO_CWD/timed.XXXXXX")
  payload "$2" > "$f"
  t0=$SECONDS
  if [[ "$1" == py ]]; then
    RUN_OUT=$(with_timeout "$LG_LIMIT" python3 "$PY_HOOK" < "$f" 2>/dev/null); RUN_RC=$?
    LG_V=$(classify "$RUN_OUT" "$RUN_RC" codex)
  else
    RUN_OUT=$(PATH="${LG_AWK_DIR:+$LG_AWK_DIR:}$PATH" with_timeout "$LG_LIMIT" bash "$HOOK" < "$f" 2>/dev/null); RUN_RC=$?
    LG_V=$(classify "$RUN_OUT" "$RUN_RC" claude)
  fi
  LG_SECS=$((SECONDS - t0))
  rm -f "$f"
}
# lg_repeat <n> <text> — text written n times
lg_repeat() { awk -v n="$1" -v t="$2" 'BEGIN { for (i = 0; i < n; i++) printf "%s", t }'; }
# lg_in_time <label> <command> <verdict> — each guardian the side allows
# decides it, inside the limit
lg_in_time() {
  local side
  for side in sh py; do
    if [[ $side == sh ]]; then lg_sh || continue; else lg_py || continue; fi
    lg_timed "$side" "$2"
    [[ "$LG_V" == "$3" ]]
    lg_ok "$side: $1: $3 in ${LG_SECS} s" $? "got $LG_V after ${LG_SECS} s (limit $LG_LIMIT s)"
  done
}

# On a fast host even the quadratic substitution can finish in 15 seconds.
# Record the input of the real filter as well as checking the verdict.
lg_quote_filter() {
  local d real cmd
  d=$(mktemp -d "$NOREPO_CWD/quote-filter.XXXXXX")
  real=$(command -v tr)
  cat > "$d/tr" <<'SH'
#!/usr/bin/env bash
if [[ "$1" == -d && "$2" == *'"'* ]]; then
  tee -a "$LG_SEEN" | "$LG_REAL" "$@"
else
  exec "$LG_REAL" "$@"
fi
SH
  chmod +x "$d/tr"
  cmd="echo $(lg_word 4091)"
  LG_REAL="$real" LG_SEEN="$d/input" lg_run sh "$cmd" "$d"
  [[ "$LG_V" == ALLOW && ! -e "$d/input" ]]
  lg_ok "sh: 4096 bytes stays on the short path" $? "got $LG_V, or called the large filter"
  cmd="$cmd "
  LG_REAL="$real" LG_SEEN="$d/input" lg_run sh "$cmd" "$d"
  [[ "$LG_V" == ALLOW && -f "$d/input" && "$(< "$d/input")" == "$cmd" ]]
  lg_ok "sh: the quote filter receives all 4097 bytes once" $? "got $LG_V or wrong filter input"
}

# scale_cases — commands large in the ways the guardians once took quadratic
# time on, each decided inside the timeout. Measured before the fix on one
# host (2026-12-08), at these sizes or smaller: quoted words 39 s at 524 KB
# (bash's ${x//\"/} before the push walk), a heredoc 33 s at 524 KB (that,
# and the ephemeral-path awk joining its lines one copy at a time), one long
# word 3.2 s at 524 KB in the awk walk and 3.9 s in the Codex mirror (a word
# grown a character at a time: quadratic, and these cases are 6x as long),
# 800 short deletes 14 s (forks per statement), 800 deletes under one assigned
# variable 3.8 s (a grep per word), and one operand of 143,000 characters
# 17 s (${t##*/} in rm-targets.sh). That operand is refused now, in both
# guardians: past PATH_MAX no path rm can open is that long, so it is
# unproven (the Codex mirror had called it two levels below home, and let it).
scale_cases() {
  local x
  section "Large commands — decided inside the guardian's 15 s timeout (shell side under $LG_AWK_NAME)"
  if lg_sh; then lg_quote_filter; fi
  x=$(lg_repeat 32768 "a b 'c d' \"e\" ")
  lg_in_time "512 KiB of quoted words, then a force push to main" "echo $x; git push --force origin main" BLOCK
  x=$(lg_repeat 18724 "line of text 'q' \"d\" here"$'\n')
  lg_in_time "a heredoc of 512 KiB under /tmp, then a force push to main" \
    "cat > /tmp/f <<'EOF'"$'\n'"${x}EOF"$'\n'"git push --force origin main" BLOCK
  # 3 MiB, not 1.5: put back, the walk that grew a word a character at a time
  # took 28 s at 1.5 MiB and 104 s at 3 MiB under mawk on one loaded host
  # (2026-12-09), the real walk 3.1 s and 3.9 s, so a host several times
  # faster still crosses 15 s. Under gawk no size would do (LG_AWK_DIR above).
  x=$(lg_word 3145728)
  lg_in_time "one word of 3 MiB, then a force push to main" "echo $x; git push --force origin main" BLOCK
  lg_in_time "one quoted word of 3 MiB, then a force push to main" "echo \"$x\"; git push --force origin main" BLOCK
  x=$(awk 'BEGIN { for (i = 0; i < 6000; i++) printf "rm -f /tmp/x%d; ", i }')
  lg_in_time "6,000 short deletes" "${x}echo done" ALLOW
  # shellcheck disable=SC2016  # the command under test, unexpanded
  x=$(awk 'BEGIN { for (i = 0; i < 8000; i++) printf "rm -rf $X/c%d; ", i }')
  lg_in_time "8,000 deletes under one variable the command assigns" "X=/tmp/q; ${x}echo done" ALLOW
  x=$(lg_word 300000)
  lg_in_time "one delete operand of 300,000 characters under a home directory" "rm -rf ~/a/$x" BLOCK
  # A match on the first of many lines. `printf … | grep -q` under pipefail:
  # grep exits at the match, printf dies of SIGPIPE once the pipe is full, and
  # the pipeline reads as no match. Past ~160 KB the shell guardian let a DROP
  # or a self-killing pkill through, and rewrote a variable the command
  # assigns (2026-12-08); a one-line command was safe, grep reading the line.
  x=$(lg_repeat 20000 "echo line of some text here"$'\n')
  lg_in_time "a DROP TABLE on the first of 20,000 lines" "psql -c 'DROP TABLE users'"$'\n'"${x}echo done" BLOCK
  lg_in_time "pkill -f on the first of 20,000 lines" "pkill -f node"$'\n'"${x}echo done" BLOCK
  # shellcheck disable=SC2016  # the command under test, unexpanded
  x=$(awk 'BEGIN { for (i = 0; i < 12000; i++) printf "rm -rf $X/c%d\n", i }')
  lg_in_time "12,000 delete lines under a variable the first line assigns" "X=/tmp/q"$'\n'"${x}echo done" ALLOW
  # ${COMMAND%pkill*} cut the text after the last pkill in time quadratic in
  # it: 6.7 s on 600 KB with the pkill first, past 15 s near 1 MB.
  x=$(lg_repeat 600000 "a ")
  lg_in_time "pkill -f \"[n]ame\" first, then 1.2 MB" "pkill -f \"[n]ode\" || true; echo $x" ALLOW
}
# lg_jq_failing <text> — a directory holding a jq that exits 5 when one of its
# arguments contains <text> and is the real jq otherwise
lg_jq_failing() {
  local d real
  real=$(command -v jq)
  d=$(mktemp -d "$NOREPO_CWD/jq.XXXXXX")
  # shellcheck disable=SC2016  # the shim's own text: its $@ and $a are for it
  printf '#!/usr/bin/env bash\nfor a in "$@"; do case "$a" in *%s*) exit 5 ;; esac; done\nexec %q "$@"\n' "$1" "$real" > "$d/jq"
  chmod +x "$d/jq"
  printf '%s' "$d"
}

large_cases() {
  local head home want t0 word shim
  head="cat <<'EOF'"$'\n'"$(lg_body)"$'\n'"EOF"$'\n'
  home="${head}rm -rf ~/"

  section "Commands over 128 KiB — the guardian still decides"
  (( ${#home} > 131072 + 8192 ))
  lg_ok "the fixture is past one exec argument (${#home} > 131,072 bytes)" $? \
    "only ${#home} bytes: every case below would pass on the old hook"

  lg_run sh "$home"
  [[ "$LG_V" == BLOCK && "$LG_WHY" == "Catastrophic rm -rf blocked on system/home directory. Target: ~/. "* ]]
  lg_ok "shell: a home delete after the heredoc is refused, by its own rule" $? "got $LG_V: ${LG_WHY:0:160}"
  [[ ${#LG_WHY} -lt 4096 && "$LG_WHY" == *"… [command clipped: the first 2000 of ${#home} characters are shown]" ]]
  lg_ok "shell: the refusal quotes the first 2,000 characters, and says so" $? \
    "reason of ${#LG_WHY} characters ends: ${LG_WHY: -160}"
  if lg_py; then
    lg_run py "$home"; [[ "$LG_V" == BLOCK ]]
    lg_ok "codex: a home delete after the heredoc is refused" $? "got $LG_V"
  fi

  lg_run sh "${head}echo done"; [[ "$LG_V" == ALLOW && -z "$RUN_OUT" ]]
  lg_ok "shell: the heredoc alone gets no decision (control)" $? "got $LG_V: ${RUN_OUT:0:160}"
  if lg_py; then
    lg_run py "${head}echo done"; [[ "$LG_V" == ALLOW ]]
    lg_ok "codex: the heredoc alone gets no decision (control)" $? "got $LG_V"
  fi

  # The rewrites: the safer command runs, the heredoc kept byte for byte.
  want="${head}rm -rf \"\${BUILD_DIR:?pre-tool-guardian: refusing a recursive delete on unset BUILD_DIR}/out\""
  lg_run sh "${head}rm -rf \"\$BUILD_DIR/out\""; [[ "$LG_V" == REWRITE && "$LG_NEW" == "$want" ]]
  lg_ok "shell: a delete of an unset variable after the heredoc is rewritten" $? "got $LG_V, ${#LG_NEW} characters"
  if lg_py; then
    lg_run py "${head}rm -rf \"\$BUILD_DIR/out\""; [[ "$LG_V" == REWRITE && "${LG_NEW//pre_tool_guardian:/pre-tool-guardian:}" == "$want" ]]
    lg_ok "codex: the same rewrite" $? "got $LG_V, ${#LG_NEW} characters"
  fi
  want="${head}git push --force-with-lease origin feat/x"
  lg_run sh "${head}git push -f origin feat/x"; [[ "$LG_V" == REWRITE && "$LG_NEW" == "$want" ]]
  lg_ok "shell: a force push after the heredoc is rewritten to --force-with-lease" $? "got $LG_V, ${#LG_NEW} characters"
  if lg_py; then
    lg_run py "${head}git push -f origin feat/x"; [[ "$LG_V" == REWRITE && "$LG_NEW" == "$want" ]]
    lg_ok "codex: the same rewrite" $? "got $LG_V, ${#LG_NEW} characters"
  fi
  lg_run sh "${head}git push --force origin main"
  [[ "$LG_V" == BLOCK && "$LG_WHY" == "Force push to main/master blocked: it names main/master. "* ]]
  lg_ok "shell: a force push to main after the heredoc is refused, by its own rule" $? "got $LG_V: ${LG_WHY:0:160}"

  # pkill's pattern written twice. The count was a grep with PAT as its
  # argument, and the text after the last pkill came from ${COMMAND##*pkill},
  # 40 s on this command; the hook is killed at 5 s. The refusal's first
  # sentence names PAT, so this reason is one the clip does not bound: only
  # stdin gets it to jq. The Codex mirror carries the same rule.
  word=$(lg_word 143000)
  t0=$SECONDS
  lg_run sh "pgrep -f $word; pkill -f $word"
  [[ "$LG_V" == BLOCK && "$LG_WHY" == "pkill -f xxx"*" will match the command line of the shell running it, "* ]]
  lg_ok "shell: a 143,000-character pkill pattern written twice is refused" $? "got $LG_V: ${LG_WHY:0:80}"
  (( SECONDS - t0 < 5 ))
  lg_ok "shell: and decided inside the hook's 5 s timeout" $? "took $((SECONDS - t0)) s"
  if lg_py; then
    t0=$SECONDS
    lg_run py "pgrep -f $word; pkill -f $word"
    [[ "$LG_V" == BLOCK && "$LG_WHY" == "pkill -f xxx"*" will match the command line of the shell running it, "* ]]
    lg_ok "codex: the same pattern written twice is refused" $? "got $LG_V: ${LG_WHY:0:80}"
    (( SECONDS - t0 < 5 ))
    lg_ok "codex: and decided inside 5 s" $? "took $((SECONDS - t0)) s"
  fi

  # When jq itself fails, the call is still refused: a fixed refusal, or for a
  # rewrite a refusal of the original command.
  shim=$(lg_jq_failing permissionDecision)
  lg_run sh 'rm -rf ~' "$shim"
  [[ "$LG_V" == BLOCK && "$LG_WHY" == "pre-tool-guardian refused this command and could not write why: jq failed."* ]]
  lg_ok "shell: a refusal jq cannot write goes out as a fixed one" $? "got $LG_V: ${LG_WHY:0:160}"
  shim=$(lg_jq_failing updatedInput)
  # shellcheck disable=SC2016  # the command under test, unexpanded
  lg_run sh 'rm -rf "$BUILD_DIR/out"' "$shim"
  [[ "$LG_V" == BLOCK && "$LG_WHY" == "pre-tool-guardian could not write the safer form of this command, so it refuses it rather than run the original."* ]]
  lg_ok "shell: a rewrite jq cannot write refuses the original command" $? "got $LG_V: ${LG_WHY:0:160}"
}
