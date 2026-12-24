#!/usr/bin/env bash
# ci-local-flow-env.sh — an `env:` written on one line, and an env ci-local
# cannot read: the cases of tests/test-ci-local.sh that pin both.
#
# Sourced by that suite, never run on its own: it uses the suite's helpers
# (check_json, assert_*, section), its $RUNNER and $SANDBOX, and — for
# ci_local_flow_env_mutations, called from the suite's mutation table — its
# `mutation` function. The suite sits at its 1500-line cap, so these live here.
#
# Until 2026-12-23 a step's `env: { GH_TOKEN: "${{ github.token }}" }` was
# dropped without a word. The step then declared no secret, so it was planned
# to run, and a release tool in it would have used this machine's own login.
# Every "publish" below only writes a marker file: no tool is ever called.

FE="$SANDBOX/flow-env"; FE_OUT="$SANDBOX/flow-env-out"
mkdir -p "$FE/.github/workflows" "$FE_OUT"
ci_test_workflow > "$FE/.github/workflows/read.yml" <<'YAML'
name: Read
on: [push, pull_request]
jobs:
  step_secret:
    name: Step Secret
    runs-on: TEST_HOST
    steps:
      - name: Publish
        env: { GH_TOKEN: "${{ github.token }}", TAG: v1 }
        run: echo ran > "$FE_OUT/step-secret"
  dash_secret:
    name: Dash Secret
    runs-on: TEST_HOST
    steps:
      - env: { NPM_TOKEN: '${{ secrets.NPM_TOKEN }}' }
        run: echo ran > "$FE_OUT/dash-secret"
  quoted_key:
    name: Quoted Key
    runs-on: TEST_HOST
    steps:
      - name: Publish
        "env": { GH_TOKEN: "${{ github.token }}" }
        run: echo ran > "$FE_OUT/quoted-key"
  anchored:
    name: Anchored
    runs-on: TEST_HOST
    steps:
      - name: Publish
        env: &shared
          DEPLOY_KEY: ${{ secrets.DEPLOY_KEY }}
        run: echo ran > "$FE_OUT/anchored-secret"
  job_anchored:
    name: Job Anchored
    runs-on: TEST_HOST
    env: &job  # note
      DEPLOY_KEY: ${{ secrets.DEPLOY_KEY }}
    steps:
      - run: echo ran > "$FE_OUT/job-anchored-secret"
  job_secret:
    name: Job Secret
    runs-on: TEST_HOST
    env: { TAG: v1, GH_TOKEN: "${{ secrets.GITHUB_TOKEN }}" }
    steps:
      - name: Publish
        run: echo ran > "$FE_OUT/job-secret"
  step_values:
    name: Step Values
    runs-on: TEST_HOST
    steps:
      - name: Show
        env: { A: 'x, y', B: "{z}", C: plain, "D": "it's # ok", E: "", F: 'a: ''b''', G: "say \"hi\"", }  # note
        run: printf '%s|' "$A" "$B" "$C" "$D" "$E" "$F" "$G" > "$FE_OUT/step-values"
  job_values:
    name: Job Values
    runs-on: TEST_HOST
    env: {A: "one, two", B: "}"}
    steps:
      - name: Show
        env: {B: step}
        run: printf '%s|' "$A" "$B" > "$FE_OUT/job-values"
  empty:
    name: Empty Env
    runs-on: TEST_HOST
    env: {}
    steps:
      - name: Show
        env: {}
        run: echo ran > "$FE_OUT/empty"
YAML
ci_test_workflow > "$FE/.github/workflows/workflow-values.yml" <<'YAML'
name: Workflow Values
on: [push, pull_request]
env: { A: "w, x", B: workflow }
jobs:
  show:
    name: Workflow Env
    runs-on: TEST_HOST
    env: { B: job }
    steps:
      - name: Show
        run: printf '%s|' "$A" "$B" > "$FE_OUT/workflow-values"
YAML
ci_test_workflow > "$FE/.github/workflows/workflow-secret.yml" <<'YAML'
name: Workflow Secret
on: [push, pull_request]
env: { GH_TOKEN: "${{ github.token }}" }
jobs:
  publish:
    name: Workflow Token
    runs-on: TEST_HOST
    steps:
      - name: Publish
        run: echo ran > "$FE_OUT/workflow-secret"
YAML

# A list at column 0 under on:, a BOM and a document marker: ordinary YAML.
printf '\357\273\277--- # note\nname: List\non:\n- push\n- pull_request\njobs:\n  listed:\n    name: Listed Triggers\n    runs-on: TEST_HOST\n    steps:\n      - run: echo ran > "$FE_OUT/listed"\n' \
  | ci_test_workflow > "$FE/.github/workflows/listed.yml"
printf '\357\273\277name: Bom\non: [push,\n  pull_request\n]\njobs:\n  bom:\n    name: Bom\n    runs-on: TEST_HOST\n    steps:\n      - run: "true"\n' \
  | ci_test_workflow > "$FE/.github/workflows/bom.yml"
printf 'name: Target\non:\n- pull_request_target\njobs:\n  target:\n    name: Listed Target\n    runs-on: TEST_HOST\n    steps:\n      - run: echo ran > "$FE_OUT/target-secret"\n' \
  | ci_test_workflow > "$FE/.github/workflows/target.yml"
# The same trigger in a list or a mapping that goes on over the next lines.
fe_on() {  # NAME ON — a workflow with this on: block (printf escapes read), one job
  { printf 'name: On\n'; printf '%b\n' "$2"; printf 'jobs:\n  one:\n    name: %s\n' "$1"
    printf '    runs-on: TEST_HOST\n    steps:\n      - run: echo ran > "$FE_OUT/%s"\n' "$1"; } | ci_test_workflow
}
fe_on target-list-secret 'on: [\n  pull_request_target\n]' > "$FE/.github/workflows/on-list.yml"
fe_on target-map-secret 'on: {\n  pull_request_target: {} }' > "$FE/.github/workflows/on-map.yml"
fe_on split-list 'on: [pull_request_target,   # both\n  push\n]' > "$FE/.github/workflows/on-split.yml"
# `- cron` at its key's own indent is no event, and an if: may start with a note.
fe_on flat-schedule 'on:\n  push:\n  schedule:\n  - cron: "0 0 * * *"' > "$FE/.github/workflows/on-flat.yml"
# A job-level if: that goes on below: GitHub reads the whole of it.
ci_test_workflow > "$FE/.github/workflows/conditions.yml" <<'YAML'
name: Conditions
on: [push, pull_request]
jobs:
  either:
    name: If Either
    if: github.event_name == 'schedule'
      || github.event_name == 'push'
    runs-on: TEST_HOST
    steps:
      - run: "true"
  below:
    name: If Below
    if:
      false
    runs-on: TEST_HOST
    steps:
      - run: echo ran > "$FE_OUT/if-below-secret"
  noted:
    name: If Noted
    if:  # always on a push
      success()
    runs-on: TEST_HOST
    steps:
      - run: "true"
  both:
    name: If Both
    if: success()
      # neither line alone decides
      && github.event_name == 'schedule'
    runs-on: TEST_HOST
    steps:
      - run: echo ran > "$FE_OUT/if-both-secret"
YAML

section "a one-line env: { … } is read at step, job and workflow level"
JSON="$(FE_OUT="$FE_OUT" python3 "$RUNNER" --repo "$FE" --no-rerun --json 2>/dev/null)"
assert_eq "$(find "$FE_OUT" -type f -name '*secret' -o -name quoted-key | sort)" "" \
  "no step whose one-line env holds a secret ran, nor a job GitHub would not run here"
assert_eq "$(check_json "$JSON" '
want = ["Bom", "Empty Env", "If Noted", "Job Values", "Listed Triggers", "Step Values", "Workflow Env",
        "flat-schedule", "split-list"]
if sorted(d["passed"]) != want: problems.append("passed=%s" % sorted(d["passed"]))
got = {u["job"]: u.get("reason", "") for u in d["unproven"]}
need = {"Step Secret": "GH_TOKEN", "Dash Secret": "NPM_TOKEN", "Quoted Key": "GH_TOKEN",
        "Anchored": "DEPLOY_KEY", "Job Anchored": "DEPLOY_KEY",
        "Job Secret": "GH_TOKEN", "Workflow Token": "GH_TOKEN"}
either = got.pop("If Either", "")     # read by its first line, it was a schedule tier
if "cannot be evaluated" not in either: problems.append("If Either: %r" % either)
if sorted(got) != sorted(need): problems.append("unproven=%s" % sorted(got))
for job, name in need.items():
    if "needs a repository secret (%s)" % name not in got.get(job, ""):
        problems.append("%s: %r" % (job, got.get(job)))
')" "ok" "such a step is unproven and its reason names the secret; the other jobs pass"
fe_at() { cat "$FE_OUT/$1" 2>/dev/null; }
assert_eq "$(fe_at step-values)" "x, y|{z}|plain|it's # ok||a: 'b'|say \"hi\"|" \
  "quoted values keep their commas, braces, colons and #; a trailing comma and comment are not values"
assert_eq "$(fe_at job-values)" "one, two|step|" \
  "a job's one-line env reaches its steps, and a step's own beats it"
assert_eq "$(fe_at workflow-values)" "w, x|job|" \
  "a workflow's one-line env reaches its steps, and a job's own beats it"

# Every env here is YAML this parser does not read, or not YAML at all. A
# token could be in any of them, so nothing may run and nothing may be silent.
FU="$SANDBOX/flow-env-unread"; FU_OUT="$SANDBOX/flow-env-unread-out"
mkdir -p "$FU/.github/workflows" "$FU_OUT"
fu_step() {  # NAME LINE... — a job whose one step also holds these lines
  printf '  %s:\n    name: %s\n    runs-on: TEST_HOST\n    steps:\n      - name: Publish\n' "$1" "$1"
  printf '        run: echo ran > "$FU_OUT/%s"\n' "$1"
  shift
  printf '        %s\n' "$@"
}
fu_job() {  # NAME LINE... — a job holding these lines
  local name="$1"
  printf '  %s:\n    name: %s\n    runs-on: TEST_HOST\n' "$name" "$name"
  shift
  printf '    %s\n' "$@"
  printf '    steps:\n      - name: Publish\n        run: echo ran > "$FU_OUT/%s"\n' "$name"
}
fu_workflow() {  # NAME LINE... — a workflow holding these lines, and one job
  local name="$1"
  shift
  { printf 'name: W\n%b\n' "${FU_ON:-on: [push, pull_request]}"; printf '%s\n' "$@"; printf 'jobs:\n'; fu_job "$name"; } \
    | ci_test_workflow > "$FU/.github/workflows/$name.yml"
}
{
  printf 'name: Unread\non: [push, pull_request]\njobs:\n'
  fu_step over_lines 'env: {' '  GH_TOKEN: "${{ github.token }}",' '}'
  fu_step closed_later 'env: { TAG: v1,' '  GH_TOKEN: "${{ github.token }}" }'
  fu_step unquoted 'env: { GH_TOKEN: ${{ github.token }} }'
  fu_step nested 'env: { A: { GH_TOKEN: x } }'
  fu_step a_list 'env: [GH_TOKEN]'
  fu_step text_after 'env: { A: x } GH_TOKEN'
  fu_step twice 'env: { A: x, A: y }'
  fu_step escape 'env: { A: "x\ty" }'
  fu_step alias 'env: *shared'
  fu_step expression 'env: ${{ fromJSON(needs.x.outputs.env) }}'
  fu_step deeper 'env:' '    GH_TOKEN: "${{ github.token }}"'
  fu_step merge 'env:' '  <<: *shared'
  fu_step value_alias 'env:' '  GH_TOKEN: *token'
  fu_step value_below 'env:' '  GH_TOKEN:' '    "${{ github.token }}"'
  fu_step block_scalar 'env:' '  OPTS: |' '    --one' '    A: b'
  fu_step twice_below 'env:' '  A: x' '  A: "${{ github.token }}"'
  fu_step hash_in_quotes 'env:' '  A: "x' '#${{ github.token }}"'
  fu_step tagged_key '!!str env: { GH_TOKEN: "${{ github.token }}" }'
  fu_step anchored_key '&k env: { GH_TOKEN: "${{ github.token }}" }'
  fu_step question_key '? env' ': { GH_TOKEN: "${{ github.token }}" }'
  fu_step if_goes_on 'env: {}' 'if: success()' '  && true'
  fu_job job_tagged_key '!!str env: { GH_TOKEN: "${{ github.token }}" }'
  # A dash alone: read as one step, the second env replaced the first one's token.
  fu_step dash_alone 'env: { GH_TOKEN: "${{ github.token }}" }'
  printf '      -\n        uses: actions/checkout@v4\n        env: { GH_TOKEN: x }\n'
  fu_step dash_wide 'env: { A: b }'
  printf '      -   name: Never listed\n          run: "true"\n'
  printf '  %s:\n    name: %s\n    runs-on: TEST_HOST\n    steps:\n' run_on run_on
  printf '      - run: echo ran > "$FU_OUT/run_on"\n          "${{ github.token }}"\n'
  printf '  %s:\n    name: %s\n    runs-on: TEST_HOST\n    steps:\n' run_below run_below
  printf '      - run:\n          echo "${{ github.token }}" > "$FU_OUT/run_below"\n'
  fu_job job_deeper 'env:' '    GH_TOKEN: "${{ github.token }}"'
  fu_job job_unquoted 'env: { GH_TOKEN: ${{ github.token }} }'
  printf '  %s:\n    name: %s\n    runs-on: TEST_HOST\n    steps:\n' step_on_one_line step_on_one_line
  printf '      - run: "true"\n      - { name: Publish, env: { GH_TOKEN: x }, run: "true" }\n'
} | ci_test_workflow > "$FU/.github/workflows/unread.yml"
fu_workflow workflow_unquoted 'env: { GH_TOKEN: ${{ github.token }} }'
fu_workflow workflow_tagged_key '!!str env: { GH_TOKEN: "${{ github.token }}" }'
fu_workflow workflow_deeper 'env:' '    GH_TOKEN: "${{ github.token }}"'
FU_ON='on:\n  [pull_request_target]' fu_workflow on_list_below
FU_ON='on:\n-\n  pull_request_target' fu_workflow on_bare_dash
FU_ON='on: [pull_request_target,\npush]' fu_workflow on_closed_later
FU_ON='on:\n- pull_request_target\n-\n  push' fu_workflow on_dash_later

section "an env, or a step line, ci-local cannot read is UNPROVEN and its job does not run"
JSON="$(FU_OUT="$FU_OUT" python3 "$RUNNER" --repo "$FU" --no-rerun --json 2>/dev/null)"
assert_eq "$(find "$FU_OUT" -type f | sort)" "" "no step of a job with such a line ran"
assert_eq "$(check_json "$JSON" '
STEP_LINE = {"step_on_one_line", "tagged_key", "anchored_key", "question_key", "if_goes_on",
             "dash_alone", "dash_wide", "run_on", "run_below"}
if d["passed"]: problems.append("passed=%s" % d["passed"])
if len(d["unproven"]) != 36: problems.append("unproven=%s" % sorted(u["job"] for u in d["unproven"]))
for u in d["unproven"]:
    words = {"block_scalar": "uses a step env block scalar, which",
             "job_tagged_key": "a job line it could not read",
             "on_list_below": "an on: block it could not read",
             "on_bare_dash": "an on: block it could not read",
             "on_closed_later": "an on: block it could not read",
             "on_dash_later": "an on: block it could not read",
             "workflow_tagged_key": "a workflow line it could not read"}.get(u["job"], "")
    if u["job"] in STEP_LINE: words = "uses a step line it could not read, which"
    if (words or " env ") not in u.get("reason", ""): problems.append("%s: %r" % (u["job"], u.get("reason")))
')" "ok" "all 36 such jobs are unproven, and each reason says what was not read"

ci_local_flow_env_mutations() {
  mutation red "a step's one-line env being looked at" \
    'elif key == "env" and runner.unanchored(value) and not runner.read_flow_env(value, step.env):' 'elif False:'
  mutation red "a step env that cannot be read being unproven" \
    'current.unmodelled.append("a step env that is not a plain mapping")' 'pass'
  mutation red "a job's one-line env being read" \
    'elif key == "env" and not bare and not runner.read_flow_env(value, current.env):' \
    'elif key == "env" and not bare:'
  mutation red "a job env that cannot be read being unproven" \
    'current.unmodelled.append("job-level env that is not a plain mapping")' 'pass'
  mutation red "a workflow's one-line env being read" \
    'elif section == "env" and rest and not runner.read_flow_env(raw.split(":", 1)[1], workflow_env):' \
    'elif section == "env" and rest:'
  mutation red "a workflow env that cannot be read being unproven" \
    'workflow_unmodelled.append("workflow-level env that is not a plain mapping")' 'pass'
  mutation red "a step's env line that cannot be read being unproven" \
    'current.unmodelled.append(f"a step {problem}")' 'pass'
  mutation red "a job's env line that cannot be read being unproven" \
    'current.unmodelled.append(f"a job-level {problem}")' 'pass'
  mutation red "a workflow's env line that cannot be read being unproven" \
    'workflow_unmodelled.append(f"a workflow-level {problem}")' 'pass'
  mutation red "a step written on one line being unproven" \
    'elif raw[dash + 2] != "#":' 'elif False:'
  mutation red "every other line of steps: being read or unproven" \
    'if indent > 4 or raw[4:5] == "-":' 'if False:'
  mutation red "a one-line key that goes on below being unproven" \
    '_ONE_LINE_STEP_KEYS = frozenset({"run", "if", "uses", "working-directory"})' '_ONE_LINE_STEP_KEYS = frozenset()'
  mutation red "a job line that cannot be read being unproven" \
    'current.unmodelled.append("a job line it could not read")' 'pass'
  mutation red "a job if: that goes on below being read whole" \
    'if key == "if" and not _is_block_scalar(value):' 'if False:'
  mutation red "a list at column 0 being the on: block's" \
    'if section == "on" and (raw.startswith("- ") or raw[0] in "]}"):' 'if False:'
  mutation red "a list at column 0 naming the triggers" \
    're.match(r"[]#}]|-(\s|$)", lines[i])' 're.match(r"[]#}]", lines[i])'
  mutation red "a list at its key's own indent naming no event" \
    ' or item.startswith("-") != listed:' ':'
  mutation red "an on: list that closes elsewhere being unread" \
    'if flow and not lines[-1].endswith(("]", "}")):' 'if False:'
  mutation red "an on: block read in part deciding nothing" \
    'on_block = ""                       #' 'pass  #'
  mutation red "a comment after if: not being its condition" \
    'current.condition = "" if bare else value' 'current.condition = value'
  mutation red "an on: list over several lines naming the triggers" \
    'return " ".join(lines) if flow else on_block' 'return on_block'
  mutation red "an on: block that names no event being unproven" \
    'workflow_unmodelled.append("an on: block it could not read")' 'pass'
  mutation red "a BOM not being part of the first key" \
    'encoding="utf-8-sig"' 'encoding="utf-8"'
  mutation red "a workflow line that cannot be read being unproven" \
    'workflow_unmodelled.append("a workflow line it could not read")' 'pass'
  mutation red "a quote that closes on a later line being unreadable" \
    "value[:1] in (\"'\", '\"') and scalar(value) == value" 'False'
  mutation red "a name given twice in a block being unreadable" \
    'or pair is None or pair.group(2) in env:' 'or pair is None:'
  mutation red "an anchor on env: not hiding the lines below it" \
    'return re.sub(r"^&[\w-]+(?:\s+|$)", "", scalar(value))' 'return scalar(value)'
  mutation red "a quoted step key being a key" \
    '_STEP_KEY = re.compile(r"""["'"'"']?([a-z-]+)["'"'"']?' '_STEP_KEY = re.compile(r"""([a-z-]+)'
  mutation red "a name given twice being unreadable" \
    'if item is None or item["name"] in found:' 'if item is None:'
  mutation red "a block scalar being reported once, not once more for its body" \
    'if _indent(line) > column and is_block_scalar(' 'if False and is_block_scalar('
  mutation red "an alias as an env value being unreadable" \
    'if value[:1] in tuple("*&!{[") or ' 'if '
}
