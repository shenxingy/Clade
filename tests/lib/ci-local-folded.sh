#!/usr/bin/env bash
# ci-local-folded.sh — a `run: >` block runs as YAML folds it: the cases of
# tests/test-ci-local.sh that pin what bash receives from a folded run block.
#
# Sourced by that suite, never run on its own: it uses the suite's helpers
# (pass, fail, assert_*, section), its $RUNNER and $SANDBOX, and — for
# ci_local_folded_mutations, called from the suite's mutation table — its
# `mutation` function. The suite sits at its 1500-line cap, so these live here.
#
# Until 2026-11-30 the parser read `run: >-` as the plain value `>-`. To bash
# that is a redirect into a file named `-`, which exits 0: the step passed
# without running, and no guard saw the secret or the sudo inside the block. A
# private repository's Android gate, red on every hosted run since 2026-09-16,
# read green in 1.3 s. orchestrator/tests/test_ci_local_block_properties.py
# checks the folding itself against a YAML parser; this file checks that a run
# executes it.

FOLDED="$SANDBOX/folded"; mkdir -p "$FOLDED/.github/workflows"
ci_test_workflow > "$FOLDED/.github/workflows/folded.yml" <<'YAML'
name: Folded
on: [push, pull_request]
jobs:
  secretive:
    name: Folded Secret
    runs-on: TEST_HOST
    steps:
      - name: Build
        run: echo built
      - name: Deploy with a token
        run: >-
          curl -fsS -H "Authorization: Bearer ${{ secrets.DEPLOY_TOKEN }}"
          https://example.invalid/deploy
  failing:
    name: Folded Failure
    runs-on: TEST_HOST
    steps:
      - name: Exit three
        run: > # a comment after the indicator; the command is the next two lines
          sh -c
          'exit 3'
      - name: Never reached
        run: touch "$FOLD_OUT.unreached"
  # Last in the file, so its block is still open when the file ends.
  folded:
    name: Folded Run
    runs-on: TEST_HOST
    steps:
      - name: Write by folded lines
        run: >-
          printf '%s ' one
          two >> "$FOLD_OUT"

          printf '%s\n' three >> "$FOLD_OUT"
            echo four >> "$FOLD_OUT"
          printf 'five\n' >> "$FOLD_OUT"
YAML

section "a run: > block runs as YAML folds it, and the guards read what it runs"
rm -f "$SANDBOX/fold.out" "$SANDBOX/fold.out.unreached"
JSON="$(FOLD_OUT="$SANDBOX/fold.out" python3 "$RUNNER" --repo "$FOLDED" --no-rerun --json 2>/dev/null)"
CHECK=$(python3 - "$JSON" <<'PY'
import json, sys
d = json.loads(sys.argv[1])
problems = []
if d.get("verdict") != "fail":
    problems.append(f"verdict={d.get('verdict')!r}")
failed = [(f.get("job"), f.get("step"), f.get("exit_code")) for f in d.get("failed", [])]
if failed != [("Folded Failure", "Exit three", 3)]:
    problems.append(f"failed={failed}")
if d.get("passed") != ["Folded Secret", "Folded Run"]:
    problems.append(f"passed={d.get('passed')}")
unproven = [(u.get("job"), u.get("step")) for u in d.get("unproven", [])]
if unproven != [("Folded Secret", "Deploy with a token")]:
    problems.append(f"unproven={unproven}")
print("; ".join(problems) or "ok")
PY
)
assert_eq "$CHECK" "ok" \
  "the folded failure fails with its own exit 3, the folded secret step is unproven, the rest passes"
assert_eq "$(cat "$SANDBOX/fold.out" 2>/dev/null)" "$(printf 'one two three\nfour\nfive')" \
  "lines fold into one command; a blank line and a more-indented line keep their breaks"
if [[ ! -e "$SANDBOX/fold.out.unreached" ]]; then
  pass "the step after a failed folded step does not run"
else
  fail "the step after a failed folded step does not run" "fold.out.unreached exists"
fi

ci_local_folded_mutations() {
  mutation red "a run: > block being read as a block" \
    '            if _is_block_scalar(value):
                collecting, collect_indent = [], dash + 2' \
    '            if value.startswith("|"):
                collecting, collect_indent = [], dash + 2'
  mutation red "a run: > block being folded" \
    'folding = _scalar(value).startswith(">")' 'folding = False'
  mutation red "the fold where a block ends at the next line" \
    'close_step_run = runner.block_text(collecting, folding)' 'close_step_run = runner.block_text(collecting)'
  mutation red "the fold where a block ends with the file" \
    'step.run = runner.block_text(collecting, folding)' 'step.run = runner.block_text(collecting)'
}
