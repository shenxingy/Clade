#!/usr/bin/env bash
# ci-local-record.sh — the --json output is a gate record: the cases of
# tests/test-ci-local.sh that pin what land-pr.py and /green read from it.
#
# Sourced by that suite, never run on its own: it uses the suite's helpers
# (pass, fail, assert_*, section), its $RUNNER, $SANDBOX and $FAKE, and — for
# ci_local_record_mutations, called from the suite's mutation table — its
# `mutation` function. Moved out of the suite, at its 1500-line cap, on
# 2026-11-26.

# ─── Head and dirty ──────────────────────────────────────────────────
# land-pr.py merges a PR whose head a green record names, so a record must say
# which commit it tested and whether the tree held more than that commit.
section "the JSON is a gate record: head and dirty"
REC="$SANDBOX/record-repo"; mkdir -p "$REC/.github/workflows"
printf 'name: CI\non: [push]\njobs:\n  ok:\n    name: Ok\n    runs-on: TEST_HOST\n    steps:\n      - name: Pass\n        run: "true"\n' \
  | ci_test_workflow > "$REC/.github/workflows/ci.yml"
git -C "$REC" init -q && git -C "$REC" add -A \
  && git -C "$REC" -c user.name=t -c user.email=t@example.invalid -c commit.gpgsign=false commit -q -m base
REC_HEAD="$(git -C "$REC" rev-parse HEAD)"
rec_field() { python3 "$RUNNER" --repo "$REC" --json 2>/dev/null \
  | python3 -c "import json,sys; d=json.load(sys.stdin); print(d['head'], d['dirty'], d['exit'], bool(d['ended']))" 2>/dev/null; }
assert_eq "$(rec_field)" "$REC_HEAD False 0 True" "a clean checkout's record names HEAD, not dirty, exit 0, ended"
touch "$REC/untracked.txt"
assert_eq "$(rec_field)" "$REC_HEAD True 0 True" "an untracked file marks the record dirty"
HEADLESS=$(python3 "$RUNNER" --repo "$FAKE" --json 2>/dev/null | python3 -c "import json,sys; print(json.load(sys.stdin)['head'])" 2>/dev/null)
assert_eq "$HEADLESS" "None" "outside git the record names no head"

# ─── Nothing but the record on stdout ────────────────────────────────
# --clean-home names its HOME on stderr. On stdout the banner came before the
# JSON, so a gate run with it wrote a record no caller could parse.
CH_OUT="$(python3 "$RUNNER" --repo "$FAKE" --clean-home --json 2>"$SANDBOX/clean-home.err")"
if python3 -c "import json,sys; json.load(sys.stdin)" <<< "$CH_OUT" 2>/dev/null; then
  pass "--clean-home --json prints only the JSON on stdout"
else
  fail "--clean-home --json prints only the JSON on stdout" "first line: $(head -1 <<< "$CH_OUT")"
fi
assert_contains "$(cat "$SANDBOX/clean-home.err")" "clean HOME: " "--clean-home names its HOME on stderr"

# --all names the normally-skipped jobs it adds before it runs them. On stdout
# that notice came before the JSON as well: a run with a normal verdict could
# not be parsed, and a caller that found no verdict could note the head as red.
ALL_OUT="$(python3 "$RUNNER" --repo "$FAKE" --all --json 2>"$SANDBOX/all.err")"
assert_eq "$(check_json "$ALL_OUT" '
if d["verdict"] != "fail" or d["exit"] != 1: problems.append("verdict %s, exit %s" % (d["verdict"], d["exit"]))
if "Gated Job" not in d["passed"]: problems.append("the job --all adds is not in the record")
')" "ok" "--all --json prints only the JSON on stdout, whole"
assert_contains "$(cat "$SANDBOX/all.err")" "--all also runs these normally-skipped jobs:" "--all names what it adds on stderr"
assert_contains "$(cat "$SANDBOX/all.err")" "· Gated Job   (ci.yml)" "each job --all adds is on stderr"
assert_contains "$(cat "$SANDBOX/all.err")" "spend money or touch the network" "the warning about their cost is on stderr"

# ─── What a --job run left out ───────────────────────────────────────
# A --job run is not the gate. Its record names each job a plain run would
# run, or report unproven, that it did not, and land-pr.py refuses such a
# record; until 2026-11-28 it named none, and a run of 1 job of 10 certified a
# head. A job a plain run skips and still reads green (Gated Job, which runs
# only on a schedule) is not left out.
section "a --job record names the jobs it left out"
left_of() { python3 "$RUNNER" --repo "$FAKE" "$@" --json 2>/dev/null \
  | python3 -c "import json,sys; print('|' + '|'.join(json.load(sys.stdin)['left_out']) + '|')" 2>/dev/null; }
LEFT="$(left_of --job "Good Job")"
assert_contains "$LEFT" "|Bad Job|" "a --job record names a runnable job it left out"
assert_contains "$LEFT" "|Matrix Job|" "a --job record names a job a plain run would report unproven"
assert_lacks "$LEFT" "|Gated Job|" "a job no push or pull request runs is not counted as left out"
assert_eq "$(left_of)" "||" "a plain run's record leaves nothing out"
OUT="$(run_it --job "Good Job")"
assert_contains "$OUT" "left out by --job" "the text summary says a --job run is not the gate"
assert_contains "$OUT" "ci-local: NARROWED: 1/1 job(s) passed" "and its first line says the run was narrowed"

ci_local_record_mutations() {
  mutation red "the --clean-home banner kept off stdout" \
    '(no ~/.claude, no installed skills)", file=sys.stderr)' '(no ~/.claude, no installed skills)")'
  mutation red "the --all notice kept off stdout" \
    'normally-skipped jobs:", file=sys.stderr)' 'normally-skipped jobs:")'
  mutation red "each job --all adds kept off stdout" \
    '({job.workflow})", file=sys.stderr)' '({job.workflow})")'
  mutation red "the --all cost warning kept off stdout" \
    'touch the network.\n", file=sys.stderr)' 'touch the network.\n")'
  mutation red "the dirty flag on the record" \
    'return head.stdout.strip(), bool(status.stdout.strip())' 'return head.stdout.strip(), False'
  mutation red "a --job record naming the jobs it left out" \
    '"left_out": [ln.job.display for ln in left_out],' '"left_out": [],'
  mutation red "a --job record naming an unproven job it left out" \
    'if (r is None or r.unproven) and' 'if r is None and'
  mutation red "a narrowed run saying so in its first line" \
    '"NARROWED: " if left_out else ""' '""'
  mutation red "the text summary naming the jobs --job left out" \
    '    if left_out:
        print(f"  not tested, left out by --job:' '    if False:
        print(f"  not tested, left out by --job:'
}
