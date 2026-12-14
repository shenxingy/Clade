#!/usr/bin/env bash
# ci-local-failure-lines.sh — a failed step's tail ends with the lines above it
# that look like a failure: the cases of tests/test-ci-local.sh that pin it.
#
# Sourced by that suite, never run on its own: it uses the suite's helpers
# (pass, fail, assert_*, section), its $RUNNER and $SANDBOX, and — for
# ci_local_failure_lines_mutations, called from the suite's mutation table —
# its `mutation` function. The suite sits at its 1500-line cap, so these live
# here (2026-11-29).
#
# Why: a gate on 2026-11-29 recorded "1 FAILED / 176 passed" of
# tests/test-hooks.sh, and the one ✗ line was far above the 40 lines the record
# keeps. fast-run hands a worker only that tail, so nobody could tell which
# case had failed.

section "a failed step's tail ends with the failure lines above it"
FL="$SANDBOX/failure-lines"; mkdir -p "$FL/.github/workflows"
cat > "$FL/emit.sh" <<'EOF'
#!/usr/bin/env bash
case "$1" in
  long)    # the failure 64 lines up, coloured as a suite prints it
    for i in $(seq 1 60); do printf '  \033[0;32m✓\033[0m case %s\n' "$i"; done
    printf '  \033[0;31m✗\033[0m the one that failed\n'
    printf "    \033[0;31m→ want='1' got='7'\033[0m\n"
    printf '  ✓ fails closed\n'
    printf 'FAILED tests/x.py::test_y - AssertionError: boom\n'
    for i in $(seq 1 39); do printf '  ✓ later %s\n' "$i"; done
    printf '  1 FAILED / 99 passed / 100 total\n'
    exit 1 ;;
  many)    # more failure lines above the tail than it shows
    for i in $(seq 1 15); do printf '  ✗ broken %s\n' "$i"; done
    for i in $(seq 1 45); do printf '  ✓ fine %s\n' "$i"; done
    exit 1 ;;
  longline)  # one failure line far longer than a record line may be
    printf '  ✗ %s\n' "$(printf 'x%.0s' $(seq 1 300))"
    for i in $(seq 1 40); do printf '  ✓ case %s\n' "$i"; done
    exit 1 ;;
  shapes)  # each runner's failure line, all above the last 40
    printf 'not ok 3 - a tap case\n'
    printf -- '--- FAIL: TestGo (0.00s)\n'
    printf 'FAIL: test_unit (tests.test_x.T.test_unit)\n'
    printf '  ✕ a jest case (5 ms)\n'
    printf '  ✖ a node case (1.2ms)\n'
    printf 'Traceback (most recent call last):\n'
    printf '  File "x.py", line 3, in <module>\n'
    printf '    raise AssertionError("boom")\n'
    for i in $(seq 1 40); do printf '  ✓ case %s\n' "$i"; done
    exit 1 ;;
  intail)  # the failure inside the last 40 lines: nothing to add
    for i in $(seq 1 50); do printf '  ✓ case %s\n' "$i"; done
    printf '  ✗ near the end\n'
    for i in $(seq 1 5); do printf '  ✓ after %s\n' "$i"; done
    exit 1 ;;
esac
EOF
printf 'name: CI\non: [push]\njobs:\n' > "$FL/.github/workflows/ci.yml"
for fl_job in long:"Long Fail" many:"Many Fails" longline:"Long Line" shapes:"Shapes" \
    intail:"Fail In Tail"; do
  printf '  %s:\n    name: %s\n    runs-on: TEST_HOST\n    steps:\n      - name: Emit\n        run: bash emit.sh %s\n' \
    "${fl_job%%:*}" "${fl_job#*:}" "${fl_job%%:*}" | ci_test_workflow >> "$FL/.github/workflows/ci.yml"
done
git -C "$FL" init -q && git -C "$FL" add -A \
  && git -C "$FL" -c user.name=t -c user.email=t@example.invalid -c commit.gpgsign=false commit -q -m base
FL_JSON="$SANDBOX/failure-lines.json"
python3 "$RUNNER" --repo "$FL" --json --no-rerun > "$FL_JSON" 2>/dev/null
# fl_tail JOB — that job's recorded output tail, or MISSING.
fl_tail() { python3 - "$FL_JSON" "$1" <<'PY' 2>/dev/null || echo MISSING
import json, sys
d = json.load(open(sys.argv[1]))
print(next(f["output_tail"] for f in d["failed"] if f["job"] == sys.argv[2]))
PY
}

TAIL="$(fl_tail "Long Fail")"
assert_contains "$TAIL" "1 FAILED / 99 passed / 100 total" "the tail still keeps the end of the output"
assert_eq "$(sed -n '40p' <<< "$TAIL")" "  1 FAILED / 99 passed / 100 total" "and keeps exactly the last 40 lines before what it adds"
assert_contains "$TAIL" "ci-local: 3 line(s) above these last 40 look like a failure:" \
  "the tail ends by counting the failure lines above it"
# No case name here holds the ✗ mark: the mutation table reads a mutant's first
# line with one as its first failed case, and a crash as a run with none.
assert_contains "$TAIL" "  ✗ the one that failed" "a suite's failed case from above the tail is named, colour codes removed"
assert_contains "$TAIL" "    → want='1' got='7'" "with the detail line under it"
assert_contains "$TAIL" "FAILED tests/x.py::test_y - AssertionError: boom" "a pytest FAILED line is named too"
assert_lacks "$TAIL" "fails closed" "a passing case whose name says fail is not taken for one"
assert_lacks "$TAIL" "$(printf '\033')" "no colour code reaches the record"
assert_eq "$(tail -1 <<< "$TAIL")" "FAILED tests/x.py::test_y - AssertionError: boom" \
  "the failure lines are the record's last lines, for a reader that keeps only the end"

TAIL="$(fl_tail "Many Fails")"
assert_contains "$TAIL" "ci-local: 15 line(s) above these last 40 look like a failure:" "every failure line above is counted"
assert_contains "$TAIL" "  ✗ broken 10" "the first 10 are shown"
assert_lacks "$TAIL" "  ✗ broken 11" "and no more than 10"
assert_eq "$(tail -1 <<< "$TAIL")" "ci-local: and 5 more above them" "the rest are counted, not dropped silently"

# fast-run hands a worker the last 30 lines of a tail, at most 2,500 characters,
# so each added line is cut to 160: ten of them fit with the end of the tail.
TAIL="$(fl_tail "Long Line")"
# Characters, not bytes: ✗ is three bytes in UTF-8, and awk counts bytes.
assert_eq "$(tail -1 <<< "$TAIL" | python3 -c 'import sys; print(len(sys.stdin.readline().rstrip("\n")))')" "160" \
  "a long failure line is cut to 160 characters"

# Each line is above the last 40, so only the match can bring it into the record.
TAIL="$(fl_tail "Shapes")"
assert_contains "$TAIL" "ci-local: 7 line(s) above these last 40 look like a failure:" \
  "each runner's failure line is found, and a traceback's frame line is not"
for fl_line in "not ok 3 - a tap case" "--- FAIL: TestGo (0.00s)" "FAIL: test_unit (tests.test_x.T.test_unit)" \
    "  ✕ a jest case (5 ms)" "  ✖ a node case (1.2ms)" "Traceback (most recent call last):" \
    '    raise AssertionError("boom")'; do
  assert_contains "$TAIL" "$fl_line" "the record names: ${fl_line#"${fl_line%%[! ]*}"}"
done

TAIL="$(fl_tail "Fail In Tail")"
assert_lacks "$TAIL" "look like a failure" "a failure inside the last 40 lines adds nothing"
assert_eq "$(grep -c '✗ near the end' <<< "$TAIL")" "1" "and is not repeated"

assert_contains "$(python3 "$RUNNER" --repo "$FL" --job "Long Fail" --no-rerun 2>&1)" \
  "ci-local: 3 line(s) above these last 40 look like a failure:" "the text summary shows the added lines too"

ci_local_failure_lines_mutations() {
  mutation red "the failure lines above a failed step's tail" \
    'return "\n".join(filter(None, [note, "\n".join(kept), "\n".join(footer)]))' \
    'return "\n".join(filter(None, [note, "\n".join(kept)]))'
  mutation red "colour codes removed before a line is matched" \
    'line = _ANSI.sub("", raw).rstrip()' 'line = raw.rstrip()'
  mutation red "the detail line under a failure" \
    'if FAILURE_LINE.search(line) or (after_failure and FAILURE_DETAIL.match(line)):' \
    'if FAILURE_LINE.search(line):'
  mutation red "only the lines above the tail being searched" \
    'found = failure_lines(every[:len(every) - len(kept)])' 'found = failure_lines(every)'
  mutation red "the cut of a long failure line" \
    'found.append(line[:FAILURE_LINE_CHARS])' 'found.append(line)'
  mutation red "Jest's ✕" '[✗✕✖]' '[✗✖]'
  mutation red "node's ✖" '[✗✕✖]' '[✗✕]'
  mutation red "a bare FAIL (unittest, go)" '|FAIL(?:ED)?\b|' '|FAILED\b|'
  mutation red "TAP's not ok" '|not ok\b|' '|'
  mutation red "go's --- FAIL" '|--- FAIL\b)"' ')"'
  mutation red "an AssertionError anywhere in a line" '|AssertionError|Traceback' '|Traceback'
  mutation red "a traceback" '|Traceback \(most recent call last\)")' '")'
  mutation red "the cap on the failure lines shown" \
    'footer.extend(found[:FAILURE_LINES_SHOWN])' 'footer.extend(found)'
}
