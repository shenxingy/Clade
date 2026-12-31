#!/usr/bin/env python3
"""
ci-local.py — run this repository's GitHub Actions gates on the machine you own.

Why
---
Hosted CI minutes are billed per job, rounded UP to the minute, per job, and
multiplied by platform: Linux 1x, Windows 2x, macOS 10x. A four-job workflow
whose jobs take 24s, 39s, 60s and 73s bills **five minutes**, not three. Push
fifty times in a day and that is 250 minutes for work a 32-core machine sitting
idle on the same desk would have done in ninety seconds.

The saving is only real on PRIVATE repositories — public repos get standard
runners free — but the *latency* saving is real everywhere: a local run answers
in seconds and does not need a push to start.

Why derive instead of duplicate
-------------------------------
This repository already had a hand-written "run these before committing"
checklist in CLAUDE.md, and it drifted twice: 4 of 7 gates in 2026-08, then 7
of 11 plus 0 of 17 shell suites. A second gate (`check-ci-checklist.py`) now
compares the two lists, which works but means maintaining both. This script
does not maintain a list at all — it reads the workflow files and runs what
they run, so it cannot drift by construction.

Usage
-----
    ci-local.py                 run every job runnable on this machine
    ci-local.py --list          what would run, what would be skipped, and why
    ci-local.py --job pytest    one job; NARROWED, not the whole gate
    ci-local.py --all           also run jobs no push or pull request starts
    ci-local.py --json          machine-readable result, for an automatic fixer
    ci-local.py --repo PATH     another repository
    ci-local.py --no-strict     exit 0, not 2, when nothing failed but the run is
                                not green (see below)
    ci-local.py --no-rerun      a failed step is a failure at once, never rerun
    ci-local.py --jobs 1        one job at a time, in the checkout itself (see below)
    ci-local.py --allow-host-mutation   on a throwaway VM: run skipped-unsafe steps

Every job and step that did not run is listed as `not tested` with its reason
(`not_tested` in the JSON), save actions known only to set up: "nothing ran" and "everything
passed" must not look the same, which is the failure mode two instruments in
this repository have already shipped.

A step that changes the host the way only a throwaway runner may — sudo,
docker image/system prune, rm -rf of a path outside the checkout, apt-get
remove — is not run: it is skipped-unsafe (ci_local_runner.host_mutation). A
pure setup or cleanup step leaves the result intact; a gate step is unproven.

What did not run is of two kinds, and only the first leaves the result intact:

  skipped    the hosted push/PR run does not execute it either (`counts` is
             false in the JSON): a workflow triggered by pull_request_target
             and by no push or pull_request, one whose push trigger filters on
             tags alone (a tag tier, run on a head that carries a tag), a job
             whose `if:` is false on every push and pull_request.
  unproven   the run is PARTIAL, never a pass: a workflow only a schedule (or
             a schedule and a manual run) starts, since its tests run nowhere
             else before a merge; a job whose runner labels name another OS or
             architecture, compared case-insensitively as GitHub does
             (`[self-hosted, macOS]`); triggers, or a workflow, it cannot read;
             a lane this runner cannot reproduce: a job using services:,
             container:, strategy:, a reusable workflow, a defaults: setting
             anything but `run:` `shell: bash` and `working-directory`, an env
             block scalar, an env or a line in steps: it cannot read whole, a
             step other than an artifact upload with continue-on-error:, a
             steps: block or a job body it cannot parse; a
             runs-on: or job-level `if:` it cannot evaluate; a step whose
             `if:`, working-directory or `${{ }}` expression it cannot
             evaluate; a step that needs a repository secret — declared,
             inherited from job or workflow env, or used in run: — which never
             runs here, because a tool run without it falls back to this
             machine's own credentials; an action step other than checkout,
             cache, artifact upload/download or a known setup action (a lint
             action, a local composite), so a job whose only gates are actions
             is unproven, not setup-only. A step whose INHERITED env holds a
             non-secret `${{ }}` value runs with that variable unset, and its
             pass is unproven too.

A run step starts in its working-directory: its own, else the job's
`defaults: run: working-directory`, else the workflow's, relative to the
checkout as on GitHub (`${{ github.workspace }}` is the checkout). One that
does not exist fails the step, as it does there.

A step that exits non-zero is rerun once — same command, env and directory.
Red again, it failed as it always did. Green the second time, it is FLAKY:
its job does not count as failed, and the run is not green either, because
a pass on rerun is a failure nobody has explained (measured: one case of 206
in a context-policy suite failed once on a host at load ~80 and passed on an
immediate rerun, and the run said FAILED with no record that it was a flake).
A step that hit the step timeout is not rerun. --no-rerun turns reruns off.
Its limit is the workflow's own timeout-minutes when that is longer than the
default. With no failed test in its output it is not proven rather than failed:
the run stays `fail`, exit 1, and its entry says `time_limit_only`.

Each job gets what a runner gives it: an empty $RUNNER_TEMP, $GITHUB_WORKSPACE,
and fresh $GITHUB_ENV, $GITHUB_PATH, $GITHUB_OUTPUT and $GITHUB_STEP_SUMMARY
files per step. What a step writes to $GITHUB_ENV and $GITHUB_PATH reaches the
later steps of that job; outputs are written and never read, since
`${{ steps.<id>.outputs.* }}` is an expression this runner does not evaluate.
It also gets an empty npm global prefix of its own (NPM_CONFIG_PREFIX, its
bins first on PATH), so a step's `npm install -g` lands there, not in this
host's global packages, and two gates at once do not race there; npm's cache
stays shared. Four things still change this host's npm state: a prefix the
workflow names itself, `sudo npm install -g` (sudo resets the environment;
such a step runs only under --allow-host-mutation),
`npm config set prefix` (it writes ~/.npmrc), and a step that uses nvm, which
refuses the variable. Such a step runs without it: from the start when its
text shows nvm, and once more when its output shows nvm's refusal of the job's
prefix. That is not a flake rerun, so --no-rerun leaves it on, but a step that
timed out is not run again. Its output says so, and the JSON lists each such
step under `no_npm_prefix`. For a literal shell entrypoint such as
`./ci/build.sh` or `bash build.sh`, the runner also checks for a direct
nvm.sh load in its setup lines before execution. This avoids rerunning a
mkdir or silently using the wrong Node. Nested scripts, shell pipelines
and dynamic paths still depend on seeing the refusal in the output. A retry
resets runner files only, so other side effects of the first attempt remain.

A job's actions/setup-python gets a venv made by the pythonX.Y on PATH its
`python-version` names; with none here the job runs on this interpreter, and
the JSON names it under `other_python` (the verdict does not change).

Jobs run at once, each in a copy of the checkout, as a hosted run starts each
on a fresh machine: with a slot for every job, the run takes about as long as
its longest job rather than the sum. The copy holds HEAD on the same branch name, the remotes and
their tracking refs, and the tracked and untracked changes; ignored files
(build output, a venv, node_modules) stay behind, as on a runner. In a shared
tree a job that edits files in place would show its edits to every job
beside it. Each copied job gets its own python env and, under --clean-home,
its own HOME, all removed at the end, and its lines print together when it
ends. (--clean-home keeps PATH and the real PYTHONUSERBASE, so a `pip install
--user` tool on PATH still imports its packages.) --jobs N caps how many run
at once (default: every job, up to half the CPUs); --jobs 1 runs them one
after another in the checkout itself, as before, and so does a checkout a copy cannot hold (not git, not its top
level, submodules, Git LFS). The JSON names the choice (`jobs_at_once`,
`workspace`, `workspace_why`) and each job's time (`job_seconds`); `seconds`
is the run's wall clock.

Exit 1 when a job that ran failed. Otherwise any unproven lane makes the
summary read PARTIAL, a step that passed only on rerun makes it read FLAKY,
and a run in which no job ran at all reads NOTHING RAN; the JSON `verdict` is
pass, partial, flaky, none or fail (a run with both an unproven lane and a
flaky step is partial, and still lists the flaky steps), and only pass is
green. Exit 2 when nothing failed and the verdict is partial, flaky or none:
not green, and not a failure either. --no-strict exits 0 there instead, as the
report-only week (2026-11-06 to 11-13) did; the verdict says the same either
way, so a caller that reads the JSON reads `verdict`, not the exit code.

The JSON also names the tree it judged: `head` (the commit checked out when the
run started, null outside a git checkout), `dirty` (tracked or untracked
changes at that moment, so the run did not test `head` alone), `exit` and
`ended`. That makes the output a gate record for one commit: land-pr.py merges
a PR whose head it names with a pass verdict and no dirt. A --job run is not
that record: `left_out` names each job a plain run would run, or report
unproven, that it did not, and land-pr.py refuses such a record unless
--allow-narrowed finds main fresh green (mainline-ci.py status).
Every run, --json or not, saves that record as <git common dir>/clade-gate/
<head>.json (gate_record.py): the path land-pr.py reads by default, and what
create-pr and committer ask before a pull request's hosted CI sees the head. A
dirty or --job run never replaces a record already there.

Stdlib only — the syntax-check job installs no dependencies.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import site
import subprocess
import tempfile
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

# What a runner gives a job beyond the workflow text (runner labels, tag-only
# push tiers, the files every step gets, an npm prefix, the shell a step runs
# in) lives in ci_local_runner.py beside this file, which sits near the
# 1500-line cap. No bytecode is written there.
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ci_local_runner as runner  # noqa: E402
import ci_local_triggers as triggers  # noqa: E402
try:  # the record store; an install that predates it still gates
    import gate_record  # noqa: E402
except ImportError:
    gate_record = None  # type: ignore[assignment]

# ─── Workflow parsing ────────────────────────────────────────────────────────
# Line-based, not a YAML parser: configs/scripts/ is stdlib-only and workflow
# files are highly regular. check-ci-checklist.py already reads them this way.

# Every line at the jobs: indent IS a job in YAML. A lowercase-only regex read
# `  Build:`, `  _lint:` and `  backend:  # note` as nothing, and every key
# under them then landed on the job BEFORE — its name overwritten, its steps
# merged, the lane gone from the plan. So a header is read loosely (any id, a
# quoted one, a trailing comment) and a line it still cannot read becomes a
# flagged job of its own, never part of its neighbour.
_JOB_HEADER = re.compile(r"""("[^"]*"|'[^']*'|[^\s"'#][^:]*?)\s*:(?:\s(.*))?""")
# A key may be quoted (`"env":`). Missed, its value was dropped without a word.
_KEY = re.compile(r"""^    ["']?([a-z-]+)["']?\s*:\s*(.*)$""")
_STEP_KEY = re.compile(r"""["']?([a-z-]+)["']?\s*:\s*(.*)$""")
# The first `- ` under a job's `steps:` fixes the column its steps sit at: 6
# in most workflows, 4 in GitHub's own starter templates, which put the dash
# level with `steps:`. A fixed 6 read every step of that shape as nothing, and
# the job was reported as a setup-only skip — a reasoned class, not unproven.
_STEP_DASH = re.compile(r"^( {4,})- \S")
_EXPR = re.compile(r"\$\{\{")
_EXPR_SPAN = re.compile(r"\$\{\{(.*?)\}\}", re.S)
# A credential a developer machine should not be holding. Every other
# expression (github.*, runner.*, steps.*, matrix.*) is context this runner
# does not have — which is a different thing, and was labelled as a secret
# until 2026-11, hiding an E2E suite's only real step behind a "good reason".
# Any reference to the secrets context counts, not only the dot form: the
# index form `secrets['NPM_TOKEN']` and `toJSON(secrets)` are legal, and the
# dot-only pattern ran those steps with the variable unset, so a tool could
# fall back to this machine's own credentials. A word "secrets" inside a
# string literal also matches; that fails closed (a lane left unproven).
_SECRET_REF = re.compile(r"""\bsecrets\b|\bgithub\s*(?:\.\s*token\b|\[\s*['"]token['"]\s*\])""")

# Job-level keys whose semantics this runner does not reproduce. `defaults:`
# is handled on its own (see _run_defaults), and `uses:` — a reusable
# workflow — names the workflow it calls rather than the key.
_UNMODELLED_JOB_KEYS = frozenset({"strategy", "container", "services"})
_ONE_LINE_STEP_KEYS = frozenset({"run", "if", "uses", "working-directory"})   # `run: |` apart

# Which runner labels name which platform: ci_local_runner.platform_need.


@dataclass
class Step:
    name: str
    run: str | None = None
    uses: str | None = None
    working_directory: str | None = None
    condition: str = ""
    env: dict[str, str] = field(default_factory=dict)
    # An action's `with:` inputs, literal pairs only: setup-python's python-version.
    with_: dict[str, str] = field(default_factory=dict)
    # Keys of `env` the step did not declare itself: they came from the job or
    # the workflow. A `${{ }}` declared ON a step says that step reads it; one
    # inherited from above says nothing about whether this step does. (A
    # secret is the exception: own or inherited, the step does not run.)
    inherited: frozenset[str] = frozenset()
    may_fail: bool = False      # it sets continue-on-error
    time_limit: int = 0         # its timeout-minutes in seconds; 0: none it could read

    @property
    def display(self) -> str:
        # GitHub names an unnamed run step "Run <first line>"; so do we, so a
        # lane named in a report can be found in the Actions log.
        if self.name:
            return self.name
        if self.run:
            return "Run " + self.run.strip().splitlines()[0][:60]
        return self.uses or "?"


@dataclass
class Job:
    id: str
    name: str
    workflow: str
    runs_on: str = ""
    condition: str = ""
    time_limit: int = 0         # as a step's
    env: dict[str, str] = field(default_factory=dict)
    steps: list[Step] = field(default_factory=list)
    # Workflow constructs this line-based parser does NOT model. Anything here
    # makes the job a loud skip rather than a partial run: a matrix job silently
    # collapsed to one leg, or a container job run on the host, is a green that
    # covered less than it appears to — the failure this tool exists to prevent,
    # arriving from a new direction.
    unmodelled: list[str] = field(default_factory=list)
    # A `steps:` key was seen. One that yields no step at all is a block this
    # parser could not read (flow style, an indent it does not expect), and
    # must not be reported as a setup-only job — that is a reasoned skip.
    declares_steps: bool = False
    # The lines of a job-level `defaults:`, read by _run_defaults after the parse.
    defaults: list[str] | None = None
    # Job-level keys read at four spaces. A job with neither `runs-on:` nor
    # `uses:` is one whose body this parser did not read (keys at another
    # indent, flow style): it reported "setup-only", a reasoned skip.
    keys: set[str] = field(default_factory=set)
    # Its workflow's tag filter when only a tag push starts it (tags: ["v*"]):
    # a tier the hosted run of a branch push or PR never executes.
    tag_tier: str | None = None
    # A schedule starts its workflow, and no push or pull request does.
    scheduled: bool = False

    @property
    def display(self) -> str:
        return self.name or self.id


# YAML scalars and `defaults: run:` blocks: ci_local_runner.py (YAML fragments).
_scalar = runner.scalar
_is_block_scalar = runner.is_block_scalar
_run_defaults = runner.run_defaults


def _job_header(raw: str) -> tuple[str, str]:
    """(job id, whatever follows its colon) for a line at the jobs: indent.
    A line that does not read as `id:` comes back as its own text twice, so it
    is still a job — flagged — rather than a key of the job above it."""
    body = raw.strip()
    m = _JOB_HEADER.fullmatch(body)
    if m is None:
        return body[:60], body
    return _scalar(m.group(1)), _scalar(m.group(2) or "")


def parse_workflow(path: Path) -> tuple[list[Job], set[str]]:
    """Return (jobs, the events that start them). Tolerant by design: anything it cannot read
    becomes a skip with a reason, never a silent omission."""
    text = path.read_text(encoding="utf-8-sig", errors="replace")    # a BOM is not a key
    lines = text.splitlines()

    jobs: list[Job] = []
    current: Job | None = None
    step: Step | None = None
    collecting: list[str] | None = None
    collect_indent = 0
    folding = False                     # the block being collected is `>`, not `|`
    # Which top-level key we are under. Only two-space keys UNDER `jobs:` are
    # jobs; the trigger names in the `on:` block are not. `env:` and
    # `defaults:` up here apply to every job.
    section = ""
    workflow_env: dict[str, str] = {}
    workflow_unmodelled: list[str] = []
    workflow_defaults: list[str] | None = None
    # Whose lines are being read: a job-level "env", "defaults", "if"…, or "".
    job_block = ""
    # Inside the current job's `steps:`, and its dashes' column (-1: none seen).
    in_steps = False
    dash = -1
    # The column of the first line under `jobs:`: every line there is a job.
    # The rest of this parser reads job keys at four spaces, so jobs at any
    # other indent are listed and flagged, not dropped as they used to be.
    job_indent = -1
    # The open step's own key whose children follow. Only `env:` children are
    # environment: a uses-step's `with: script: |` is not, and read as one it
    # made every github-script job an unproven "env block scalar".
    step_block = ""

    def close_step() -> None:
        nonlocal step, collecting
        if step is not None and current is not None:
            if collecting is not None:
                step.run = runner.block_text(collecting, folding)
            # Asked once the whole step is read: the key may stand above `uses:`.
            if step.may_fail and not runner.is_upload(step.uses):
                current.unmodelled.append("step-level continue-on-error")
            current.steps.append(step)
        step = None
        collecting = None

    def step_key(key: str, value: str) -> None:
        """One `key: value` of the open step, whether it opened the step
        (`- name: …`) or sat under it."""
        nonlocal collecting, collect_indent, folding, step_block
        assert step is not None and current is not None
        step_block = key
        if key == "run":
            # `|` and `>` alike: read as a plain value, `run: >-` ran as a redirect.
            if _is_block_scalar(value):
                collecting, collect_indent = [], dash + 2
                folding = _scalar(value).startswith(">")
            else:
                step.run = value
        elif key == "uses":
            # Without the `# v4.3.1` after a SHA: an unnamed step shows this.
            step.uses = _scalar(value)
        elif key == "name":
            step.name = _scalar(value)
        elif key == "working-directory":
            step.working_directory = _scalar(value)
        elif key == "if":
            step.condition = value
        elif key == "env" and runner.unanchored(value) and not runner.read_flow_env(value, step.env):
            current.unmodelled.append("a step env that is not a plain mapping")
        elif key == "continue-on-error":
            step.may_fail = True
        elif key == "timeout-minutes":
            step.time_limit = runner.workflow_limit(value)

    for raw in lines:
        # A block scalar under `run: |` continues while indented past its key.
        if collecting is not None:
            if not raw.strip() or (len(raw) - len(raw.lstrip())) > collect_indent:
                collecting.append(raw)
                continue
            close_step_run = runner.block_text(collecting, folding)
            collecting = None
            if step is not None:
                step.run = close_step_run

        # A comment is not a key: at column 0 it read as a new top-level
        # section, and every job after it vanished from the plan.
        if raw.lstrip().startswith("#"):
            continue
        if not raw.strip():
            continue

        if section == "on" and (raw.startswith("- ") or raw[0] in "]}"):
            continue                            # the `on:` block's own list, or its end
        if not raw[0].isspace():
            close_step()
            section = _scalar(raw.split(":", 1)[0])
            rest = runner.unanchored(raw.split(":", 1)[1]) if ":" in raw else ""
            current = None
            job_block = ""
            in_steps = False
            if not re.fullmatch(r"[a-z-]+|\.\.\.", section):    # `? env`, `!!str env`
                workflow_unmodelled.append("a workflow line it could not read")
            if section == "defaults":
                workflow_defaults = [raw] if rest else []    # flow style: not modelled
            elif section == "env" and rest and not runner.read_flow_env(raw.split(":", 1)[1], workflow_env):
                workflow_unmodelled.append("workflow-level env that is not a plain mapping")
            continue

        if section == "defaults":
            if workflow_defaults is not None:
                workflow_defaults.append(raw)
            continue

        if section == "env":
            problem = runner.read_env_line(raw, 2, workflow_env)
            if problem:
                workflow_unmodelled.append(f"a workflow-level {problem}")
            continue

        indent = len(raw) - len(raw.lstrip())
        if section == "jobs" and job_indent < 0:
            job_indent = indent
        if section == "jobs" and indent == job_indent:
            close_step()
            job_id, rest = _job_header(raw)
            current = Job(id=job_id, name="", workflow=path.name)
            if rest:
                # `build: {runs-on: …, steps: […]}`, an alias, or a line
                # that is not `id:` at all: its keys are not on later lines.
                current.unmodelled.append(f"a job written on its key line ({rest[:40]})")
            if job_indent != 2:
                current.unmodelled.append(f"a jobs: block indented {job_indent} spaces")
            jobs.append(current)
            job_block = ""
            in_steps = False
            dash = -1
            continue

        if current is None:
            continue

        if in_steps:
            if dash < 0:
                first = _STEP_DASH.match(raw)
                if first:
                    dash = len(first.group(1))
            pad = " " * dash
            if dash >= 0 and raw.startswith(pad + "- ") and raw[dash + 2:dash + 3].strip():
                close_step()
                step = Step(name="")
                step_block = ""
                key_match = _STEP_KEY.match(raw, dash + 2)
                if key_match:
                    step_key(key_match.group(1), key_match.group(2).strip())
                elif raw[dash + 2] != "#":      # `- { name: …, env: { … }, run: … }`, an alias
                    current.unmodelled.append("a step line it could not read")
                continue
            if dash >= 0 and step is not None:
                sk = _STEP_KEY.match(raw, dash + 2) if indent == dash + 2 else None
                if sk:
                    step_key(sk.group(1), sk.group(2).strip())
                    continue
                # `env:` and `with:` children sit deeper; capture simple literal pairs only.
                if step_block == "env" and indent > dash + 2:
                    problem = runner.read_env_line(raw, dash + 4, step.env)
                    if problem:
                        current.unmodelled.append(f"a step {problem}")
                    continue
                with_match = re.match(rf"{pad}    ([A-Za-z_][A-Za-z0-9_-]*):\s*(.*)$", raw)
                if with_match and step_block == "with":
                    step.with_[with_match.group(1)] = _scalar(with_match.group(2))
                # A `run: a` that goes on below is not `a`. An `if: >-` is unproven already.
                if indent > dash + 2 and (step_block not in _ONE_LINE_STEP_KEYS or (
                        step_block == "if" and _is_block_scalar(step.condition))):
                    continue
            # Skipped, a `-` alone on its line gave its step's env to the step before.
            if indent > 4 or raw[4:5] == "-":
                current.unmodelled.append("a step line it could not read")
                continue

        if job_block == "env" and indent > 4:
            problem = runner.read_env_line(raw, 6, current.env)
            if problem:
                current.unmodelled.append(f"a job-level {problem}")
            continue
        elif job_block == "defaults" and len(raw) - len(raw.lstrip()) > 4:
            assert current.defaults is not None
            current.defaults.append(raw)
            continue
        elif job_block == "runs-on" and len(raw) - len(raw.lstrip()) > 4:
            # A bare `runs-on:` with its labels below: a `- macOS` list, or a
            # group/labels mapping. Dropped, the job named no platform and ran.
            current.runs_on += raw.strip() + "\n"
            continue
        elif job_block == "if" and indent > 4:      # it goes on, joined as YAML joins it
            current.condition = f"{current.condition} {raw.strip()}".strip()
            continue

        jk = _KEY.match(raw)
        if jk:
            # A four-space key is the job's, never a step's: the steps are over.
            close_step()
            key, value = jk.group(1), jk.group(2).strip()
            current.keys.add(key)
            bare = not runner.unanchored(value)
            # A job's own `env:`: every step inherits it (dropped until 2026-11).
            job_block = key if key in ("env", "defaults", "runs-on") and bare else ""
            if key == "if" and not _is_block_scalar(value):    # `if: >-` cannot be evaluated
                job_block = "if"
            in_steps = key == "steps"
            if key == "steps":
                current.declares_steps = True
            elif key == "env" and not bare and not runner.read_flow_env(value, current.env):
                current.unmodelled.append("job-level env that is not a plain mapping")
            elif key == "defaults":
                current.defaults = [] if bare else [raw.strip()]
            elif key == "uses":
                # A reusable workflow: the hosted run executes ITS jobs, and
                # with no steps here this read as a setup-only (reasoned) skip.
                current.unmodelled.append(f"a reusable workflow ({_scalar(value)[:60]})")
            if key in _UNMODELLED_JOB_KEYS:
                current.unmodelled.append(key)
            if key == "name":
                current.name = _scalar(value)
            elif key == "runs-on":
                current.runs_on = "" if bare else value
            elif key == "if":
                current.condition = "" if bare else value
            elif key == "timeout-minutes":
                current.time_limit = runner.workflow_limit(value)
        elif indent == 4 and raw[4] != "-":     # not a key's list: `? env`, `!!str env: …`
            current.unmodelled.append("a job line it could not read")

    close_step()
    workflow_run: dict[str, str] = {}
    if workflow_defaults is not None:
        parsed = _run_defaults(workflow_defaults)
        if parsed is None:
            workflow_unmodelled.append("workflow-level defaults")
        else:
            workflow_run = parsed
    events = triggers.read(lines)
    if events is None:
        workflow_unmodelled.append("an on: block it could not read")
        events = {}                         # half an answer must not decide a skip
    if not jobs and any(ln.strip() and ln.lstrip()[0] != "#" for ln in lines):
        # `jobs: {…}` on one line left no job at all, and so no trace in the report.
        jobs.append(Job(id=path.name, name="", workflow=path.name, keys={"runs-on"},
                        unmodelled=["a workflow with no job it could read"]))
    for job in jobs:
        job.tag_tier = triggers.tag_tier(events)
        job.scheduled = triggers.scheduled_tier(events)
        job_run: dict[str, str] = {}
        if job.defaults is not None:
            parsed = _run_defaults(job.defaults)
            if parsed is None:
                job.unmodelled.append("defaults")
            else:
                job_run = parsed
        # The most specific default wins, setting by setting: a job's own
        # `shell: bash` keeps its workflow's working-directory.
        default_dir = job_run.get("working-directory", workflow_run.get("working-directory"))
        if job.declares_steps and not job.steps:
            job.unmodelled.append("a steps: block it could not parse")
        if not job.keys & {"runs-on", "uses"}:
            job.unmodelled.append("a job body it could not read (no runs-on: at four spaces)")
        job.unmodelled.extend(workflow_unmodelled)
        for st in job.steps:
            # Workflow env < job env < step env, the precedence GitHub applies.
            st.inherited = frozenset((workflow_env.keys() | job.env.keys()) - st.env.keys())
            st.env = {**workflow_env, **job.env, **st.env}
            # A step's own working-directory beats every default.
            if st.working_directory is None:
                st.working_directory = default_dir
    return jobs, set(events)


# ─── What can run here ───────────────────────────────────────────────────────

def local_platform() -> str:
    return platform.system()


# Step-level `if:` on the SUCCESS path — the only path a passing job takes,
# since a failed step ends the job here as it does on GitHub. There the status
# functions have fixed values and nothing else does: `steps.x.outputs`,
# `github.ref` and `matrix.*` are context this runner does not have, so such a
# step is skipped and the lane is UNPROVEN rather than guessed at.
_SUCCESS_PATH_IF = {
    "success()": True, "always()": True, "!cancelled()": True,
    "!failure()": True, "true": True,
    "failure()": False, "cancelled()": False, "!success()": False,
    "false": False,
}


def _unwrap(condition: str) -> str:
    """An `if:` as an expression: YAML quotes and a `${{ }}` wrapper removed."""
    cond = _scalar(condition)
    wrapped = re.fullmatch(r"\$\{\{(.*)\}\}", cond, re.S)
    return (wrapped.group(1) if wrapped else cond).strip()


def success_path_if(condition: str) -> bool | None:
    """True or False when `condition` has a fixed value on the success path,
    None when it depends on anything this runner cannot know."""
    return _SUCCESS_PATH_IF.get(re.sub(r"\s+", "", _unwrap(condition)))


# ─── Job-level if: ───────────────────────────────────────────────────────────
# A job whose `if:` is false on every push and pull_request belongs to another
# trigger's tier (schedule, workflow_dispatch, release…): the hosted push/PR
# run skips it too, so skipping it here leaves nothing unproven. Any other `if:`
# this runner cannot evaluate — `github.ref == 'refs/heads/main'`, a draft
# check, `github.event_name == 'pull_request'` — guards a lane the hosted run
# executes, and was labelled "conditional (use --all)" like a schedule tier
# until 2026-11.

_PUSH_PR_EVENTS = frozenset({"push", "pull_request"})
_EVENT_EQ = re.compile(
    r"github\.event_name\s*==\s*'([^']*)'|'([^']*)'\s*==\s*github\.event_name")


def _split_top(expr: str, op: str) -> list[str]:
    """`expr` split at `op` outside parentheses and quoted strings."""
    parts: list[str] = []
    depth, quoted, start, i = 0, False, 0, 0
    while i < len(expr):
        c = expr[i]
        if c == "'":
            quoted = not quoted          # '' inside a string toggles twice
        elif not quoted and c == "(":
            depth += 1
        elif not quoted and c == ")":
            depth -= 1
        elif not quoted and depth == 0 and expr.startswith(op, i):
            parts.append(expr[start:i].strip())
            i += len(op)
            start = i
            continue
        i += 1
    parts.append(expr[start:].strip())
    return parts


def _strip_parens(expr: str) -> str:
    """`(a && b)` -> `a && b`, repeatedly; `(a) || (b)` is left alone."""
    e = expr.strip()
    while e.startswith("(") and e.endswith(")"):
        depth = 0
        for c in e[1:-1]:
            depth += (c == "(") - (c == ")")
            if depth < 0:
                return e                 # the first "(" closes before the end
        e = e[1:-1].strip()
    return e


def _off_push_pr(expr: str) -> bool:
    """True only when `expr` is certainly false on a push and on a
    pull_request event. Unknown terms count as possibly true."""
    e = _strip_parens(expr)
    disjuncts = _split_top(e, "||")
    if len(disjuncts) > 1:
        return all(_off_push_pr(d) for d in disjuncts)
    conjuncts = _split_top(e, "&&")
    if len(conjuncts) > 1:
        return any(_off_push_pr(c) for c in conjuncts)
    m = _EVENT_EQ.fullmatch(e)
    if m is None:
        return False
    return (m.group(1) or m.group(2) or "").lower() not in _PUSH_PR_EVENTS


def job_condition(condition: str) -> str:
    """"run" (true on a passing push/PR run), "off" (false there: GitHub skips
    it too) or "unknown" (this runner cannot tell)."""
    fixed = success_path_if(condition)
    if fixed is not None:
        return "run" if fixed else "off"
    return "off" if _off_push_pr(_unwrap(condition)) else "unknown"


# ─── Steps ───────────────────────────────────────────────────────────────────

def _expression_kind(text: str) -> str | None:
    """None, "secret" (a credential), or "expression" (GitHub context)."""
    if not _EXPR.search(text):
        return None
    spans = _EXPR_SPAN.findall(text) or [text]
    return "secret" if any(_SECRET_REF.search(sp) for sp in spans) else "expression"


@dataclass(frozen=True)
class StepPlan:
    run: bool                # executes on the success path
    reason: str = ""         # why not, or what it runs without
    unproven: bool = False   # the hosted run's lane is not proven by this one
    unsafe: bool = False     # not run: it changes the host (skipped-unsafe)


# --allow-host-mutation: this machine is a throwaway VM, so a step that
# changes the host runs as it would on a hosted runner.
_ALLOW_HOST_MUTATION = False


# Why a step that only prepares the runner (runner.is_setup_action) is skipped.
_SETUP_ACTION = "action, not a gate"


def plan_step(step: Step) -> StepPlan:
    """What this runner does with one step on the success path, and whether a
    skip leaves the lane unproven or is the same thing GitHub would do."""
    if step.uses and not step.run:
        if runner.is_setup_action(step.uses):
            return StepPlan(False, _SETUP_ACTION)
        if step.condition and success_path_if(step.condition) is False:
            return StepPlan(False, f"if: {_scalar(step.condition)[:60]} is false on the success path")
        return StepPlan(False, f"action {step.uses[:60]}: this runner executes only run: steps",
                        unproven=True)
    if not step.run:
        return StepPlan(False, "no run: block")
    if step.condition:
        verdict = success_path_if(step.condition)
        cond = _scalar(step.condition)[:60]
        if verdict is None:
            return StepPlan(False, f"step-level if: {cond} cannot be evaluated locally",
                            unproven=True)
        if not verdict:
            # GitHub skips it on a passing run too: nothing is left unproven.
            return StepPlan(False, f"if: {cond} is false on the success path")
    if step.working_directory and runner.workdir_unknowable(step.working_directory):
        return StepPlan(False, f"working-directory {step.working_directory[:60]} uses a GitHub "
                               "expression that cannot be evaluated locally", unproven=True)
    # Written for a VM deleted after the job (sudo, docker image prune -a): on
    # this host it deleted 316 GB of images. Setup-only skips prove nothing less.
    mutation = None if _ALLOW_HOST_MUTATION else runner.host_mutation(step.run)
    if mutation:
        return StepPlan(False, mutation.reason, unproven=not mutation.setup_only, unsafe=True)
    in_run = _expression_kind(step.run)
    # A secret the step declares, inherits from job or workflow env, or uses in
    # run: keeps it from running at all. Run with the variable unset — what
    # this runner did with an inherited one until 2026-11 — aws, gh, npm and
    # docker fall back to ~/.aws, gh auth, ~/.npmrc and ~/.docker/config.json:
    # this machine's own credentials, acting on whatever the step targets.
    # The hosted run executes the step and this one did not: unproven.
    secrets = sorted(k for k, v in step.env.items() if _expression_kind(v) == "secret")
    if in_run == "secret":
        secrets.append("in run:")
    if secrets:
        return StepPlan(False, f"needs a repository secret ({', '.join(secrets)}); run without "
                               "it, a tool falls back to this machine's own credentials",
                        unproven=True)
    own = {_expression_kind(v) for k, v in step.env.items() if k not in step.inherited} - {None}
    if in_run:
        return StepPlan(False, "uses a GitHub expression that cannot be evaluated locally",
                        unproven=True)
    if own:
        return StepPlan(False, "its env uses a GitHub expression that cannot be evaluated locally",
                        unproven=True)
    # An inherited non-secret `${{ }}` (github.repository, vars.*) may not be
    # read by this step at all, so skipping it would throw away coverage the
    # old runner had. Run it with those variables unset instead, and do not
    # let its pass speak for the hosted lane.
    unset = sorted(k for k in step.inherited if _EXPR.search(step.env[k]))
    if unset:
        return StepPlan(True, f"runs without {', '.join(unset)}, inherited env that only the "
                              "hosted run can set", unproven=True)
    return StepPlan(True)


@dataclass(frozen=True)
class Skip:
    reason: str
    # True when the run is no pass without this job: a push or pull request
    # starts it on GitHub, or a schedule does and nothing says so elsewhere.
    unproven: bool = False


def skip_reason(job: Job, events: set[str], include_conditional: bool,
                head_tags: list[str] | None = None) -> Skip | None:
    """Why this job will not run here, or None if it will.

    The reasoned classes are tested FIRST. A pull_request_target workflow or a
    schedule tier does not run on the hosted push/PR path either, so it must not
    be reported as an unproven lane merely because it also uses a construct this
    runner cannot model — this repository's own honeypot-check and vouch-gate
    were, until 2026-11, because the unmodelled test came first.
    """
    if "pull_request_target" in events and not events & _PUSH_PR_EVENTS:
        return Skip("runs on GitHub's side only (pull_request_target)")
    # A tag tier, like a schedule tier: only a tag push starts it. On a head
    # that carries a tag it runs (the filter's patterns are not matched).
    if job.tag_tier and not head_tags and not include_conditional:
        return Skip(f"tag-only tier — push fires on {job.tag_tier[:40]} alone and this "
                    "head carries no tag (use --all)")
    if job.scheduled and not include_conditional:
        return Skip("only a schedule or a manual run starts its workflow, and this run is "
                    "neither (use --all, or --job)", unproven=True)
    cond = job_condition(job.condition) if job.condition else "run"
    if cond == "off" and not include_conditional:
        if success_path_if(job.condition) is False:
            return Skip(f"if: {_scalar(job.condition)[:60]} is false on a passing run")
        shown = job.condition.replace("github.event_name ==", "").strip()
        return Skip(f"conditional — {shown[:60]} (use --all)")
    # An expression runs-on names no platform yet: it is decided below.
    if "${{" not in job.runs_on:
        need = runner.platform_need(job.runs_on, local_platform(), platform.machine())
        if need:
            return Skip(need, unproven=True)
    # The fifth class: the hosted run executes these, this runner cannot.
    if job.unmodelled:
        what = ", ".join(sorted(set(job.unmodelled)))
        return Skip(f"uses {what}, which this runner does not model — run it hosted, "
                    "or split the job", unproven=True)
    if "${{" in job.runs_on:
        return Skip("runs-on is an expression (matrix leg) — run each leg on its own machine",
                    unproven=True)
    if cond == "unknown" and not include_conditional:
        return Skip(f"job-level if: {_scalar(job.condition)[:60]} cannot be evaluated "
                    "locally (--all runs it anyway)", unproven=True)
    gates = [(s, plan_step(s)) for s in job.steps if s.run or s.uses]
    if not any(s.run for s in job.steps):
        actions = [s.display for s, p in gates if p.unproven]
        if actions:
            return Skip("its gates are actions, which this runner does not execute: "
                        + ", ".join(actions)[:120], unproven=True)
        return Skip("no run: steps (setup-only job)")
    if not any(p.run for _, p in gates):
        # Every step was individually skipped. Reporting the job as PASSED
        # would be the exact lie this tool exists to prevent: it executed
        # nothing. Unproven if any of those skips was.
        reasons = sorted({p.reason for s, p in gates if s.run or p.unproven})
        return Skip(f"every step skipped — {'; '.join(reasons)}",
                    unproven=any(p.unproven for _, p in gates))
    return None


# ─── Execution ───────────────────────────────────────────────────────────────

@dataclass
class StepResult:
    name: str
    status: str            # pass | flaky | fail | skip
    seconds: float = 0.0
    exit_code: int = 0
    reason: str = ""
    command: str = ""
    output_tail: str = ""
    unproven: bool = False
    unsafe: bool = False
    # Set only when the step was rerun: the exit code and output of the FIRST
    # attempt. On a flaky step that output is the only evidence of the flake.
    first_exit: int | None = None
    first_output_tail: str = ""
    time_limit_only: bool = False    # stopped by its time limit, with no failure shown by then
    # Why it ran without the job's npm prefix (it uses nvm); "" when it had it.
    npm_note: str = ""


@dataclass
class JobResult:
    job: Job
    status: str            # pass | fail | skip
    reason: str = ""
    seconds: float = 0.0
    steps: list[StepResult] = field(default_factory=list)
    unproven: bool = False   # a skipped job of the fifth class
    # Why its setup-python got another Python than it names; "" when it did not.
    python_note: str = ""

    @property
    def failed_step(self) -> StepResult | None:
        return next((s for s in self.steps if s.status == "fail"), None)

    @property
    def unproven_steps(self) -> list[StepResult]:
        # Skipped for want of hosted context, or passed without part of it.
        return [s for s in self.steps if s.unproven and s.status != "fail"]

    @property
    def flaky_steps(self) -> list[StepResult]:
        return [s for s in self.steps if s.status == "flaky"]


def run_job(job: Job, repo: Path, tail_lines: int, echo: bool, timeout: int,
            rerun: bool = True, home: Path | None = None, venv: Path | None = None,
            say=runner.say_now, stop=None, follow_load: bool = False) -> JobResult:
    """One job in `repo`, its checkout: `home` is its --clean-home HOME, `venv`
    its python env, `say` where its lines go, and `stop`, once set by an
    interrupt, fails it before its next step and keeps a failed step from a rerun.
    Each step starts with `timeout` seconds. `follow_load` (the default limit, not
    --timeout) lets the workflow's timeout-minutes and the host's load raise that."""
    result = JobResult(job=job, status="pass")
    started = time.time()
    if echo:
        say(f"  {job.display}")

    bindir, result.python_note = runner.setup_python_env(job.steps, venv or runner.venv_for(repo),
                                                         say if echo else None)
    extra_path = str(bindir) if bindir is not None else None
    # RUNNER_TEMP and the command files, per job: a step's $GITHUB_ENV and
    # $GITHUB_PATH writes reach the later steps of this job and no other.
    files = runner.JobFiles(repo)

    for step in job.steps:
        if stop is not None and stop.is_set():
            result.steps.append(StepResult(step.display, "fail", 0.0, 130, reason="interrupted"))
            result.status = "fail"
            break
        plan = plan_step(step)
        if not plan.run:
            if step.run or step.uses:
                # The job goes on: a skipped step is not a failed one. Whether
                # the skip leaves the lane unproven is recorded, not decided here.
                result.steps.append(StepResult(step.display, "skip", reason=plan.reason,
                                               unproven=plan.unproven, unsafe=plan.unsafe))
            continue
        assert step.run is not None

        cwd = runner.step_cwd(step.working_directory, repo)
        if not cwd.is_dir():
            # GitHub fails the step before it starts ("An error occurred trying
            # to start process … with working directory"). Handed to Popen, it
            # raised FileNotFoundError and the whole run died with a traceback.
            why = (f"working-directory {step.working_directory} does not exist ({cwd}); "
                   "GitHub fails the step the same way")
            if echo:
                say(f"    · {step.display} … FAILED (no working-directory {step.working_directory})")
            result.steps.append(StepResult(step.display, "fail", 0.0, 1, reason=why,
                                           command=step.run))
            result.status = "fail"
            break
        env = dict(os.environ)
        if home:
            # A hosted runner has no ~/.claude, no installed skills, no agents,
            # no shell history. A test that passes here because THIS machine has
            # that state is the one class a local runner cannot otherwise see —
            # measured: three consecutive pushes were green locally and red
            # hosted, on a test that found an agent only because install.sh had
            # run. Not a substitute for the clean-machine property, but it
            # catches the cheap half of it.
            env["HOME"] = str(home)
            env["CLAUDE_CONFIG_DIR"] = str(home / ".claude")
            env["XDG_CACHE_HOME"] = str(home / ".cache")
            # PATH is kept, so a `pip install --user` tool (~/.local/bin/mypy)
            # still runs, but its packages sit in a user site that follows HOME:
            # it crashed with ModuleNotFoundError here and nowhere else. Keep the
            # real user base (this process's HOME); the workflow env below wins.
            env["PYTHONUSERBASE"] = site.getuserbase()
        # The runner's order: workflow and job env < $GITHUB_ENV < the step's own env.
        env.update(files.env)
        for key, value in step.env.items():
            if key in step.inherited and key in files.env:
                continue
            if _EXPR.search(value):
                # Only the hosted run can set it (plan_step). Unset, not the
                # developer's own exported value standing in for it.
                env.pop(key, None)
            else:
                env[key] = value
        # CI=true is what most tools read to pick non-interactive output.
        env.setdefault("CI", "true")
        # `npm install -g` lands in the job's own prefix, not this host's,
        # unless the workflow names one itself (a `${{ }}` one was unset above)
        # or the step uses nvm, which refuses one: its output then says so.
        why = runner.isolate_npm_global(env, files.npm_prefix, [
            *files.env, *(k for k, v in step.env.items() if not _EXPR.search(v))], step.run)
        if why and echo:
            say(f'    ci-local: step "{step.display}" {why}')
        if extra_path:
            env["PATH"] = extra_path + os.pathsep + env.get("PATH", "")
            env["VIRTUAL_ENV"] = str(Path(extra_path).parent)
            # A venv already on PATH makes an inherited PYTHONHOME poisonous.
            env.pop("PYTHONHOME", None)
        if files.path:
            # $GITHUB_PATH entries of earlier steps go first, the newest first.
            env["PATH"] = os.pathsep.join(files.path + [env.get("PATH", "")])

        if echo:
            say(f"    · {step.display} … ", end="")
        limit = runner.StepLimit(timeout, follow_load, step.time_limit or job.time_limit)
        rc, elapsed, out, timed_out, refused = runner.attempt_in_prefix(
            step.run, cwd, env, files, limit, say if echo else None)
        why = refused or why
        note = f'ci-local: step "{step.display}" {why}' if why else ""
        tail = runner.step_tail(note, out, tail_lines)
        first_exit: int | None = None
        first_tail = ""
        if stop is not None and stop.is_set():
            rerun = False  # the interrupt failed it: a rerun would only be waited out
        # One rerun of a failed step, same command, env and cwd: green the
        # second time is FLAKY, never pass. A step that hit the step timeout
        # is NOT rerun — a hang is not a flake signal, and a second wait would
        # double a cost that is already the whole step timeout.
        if rc != 0 and not timed_out and rerun:
            if echo:
                say(f"FAILED ({elapsed:.0f}s, exit {rc}), rerunning once … ", end="")
            first_exit, first_tail = rc, tail
            rc, again, out, timed_out = runner.attempt(step.run, cwd, {**env, **files.begin_step()},
                                                       limit)
            tail = runner.step_tail(note, out, tail_lines)
            elapsed += again
        # A $GITHUB_ENV the runner cannot read fails the step that wrote it.
        bad_files = files.end_step() if rc == 0 and not timed_out else ""
        if bad_files:
            rc, tail = 1, f"{tail}\n{bad_files}".strip()

        if timed_out:
            if echo:
                say(f"TIMED OUT ({elapsed:.0f}s)")
            result.steps.append(
                StepResult(
                    step.display, "fail", elapsed, 124,
                    reason="; ".join(filter(None, [limit.exceeded(), plan.reason])),
                    command=step.run, output_tail=tail, first_exit=first_exit, npm_note=why,
                    time_limit_only=first_exit is None and not runner.shows_failure(out),
                )
            )
            result.status = "fail"
            break

        if rc == 0:
            flaky = first_exit is not None
            if echo:
                say(f"ok ({elapsed:.0f}s)" + (": FLAKY, it failed first" if flaky else ""))
            result.steps.append(
                StepResult(step.display, "flaky" if flaky else "pass", elapsed,
                           command=step.run, reason=plan.reason, unproven=plan.unproven,
                           first_exit=first_exit, first_output_tail=first_tail, npm_note=why)
            )
            # A flaky step does not end its job: the steps after it run, as after a pass.
            continue

        if echo:
            say(f"FAILED ({elapsed:.0f}s, exit {rc})")
        result.steps.append(
            StepResult(
                step.display, "fail", elapsed, rc,
                # A step that ran without inherited env says so: that may be
                # the whole cause, and a fixer should not chase it in the code.
                reason="; ".join(filter(None, [plan.reason, bad_files])),
                command=step.run,
                # After a rerun, the rerun's output: that is the failure reported.
                output_tail=tail, first_exit=first_exit, npm_note=why,
            )
        )
        result.status = "fail"
        # GitHub stops a job at its first failed step; match that.
        break

    files.close()
    result.seconds = time.time() - started
    return result


# ─── Reporting ───────────────────────────────────────────────────────────────

def collect_jobs(repo: Path, include_conditional: bool,
                 head_tags: list[str] | None = None) -> list[tuple[Job, Skip | None]]:
    workflow_dir = repo / ".github" / "workflows"
    if not workflow_dir.is_dir():
        return []
    out: list[tuple[Job, Skip | None]] = []
    for path in sorted(workflow_dir.glob("*.y*ml")):
        jobs, events = parse_workflow(path)
        for job in jobs:
            out.append((job, skip_reason(job, events, include_conditional, head_tags)))
    return out


@dataclass(frozen=True)
class Lane:
    """One thing the hosted run executes that this run did not prove: a whole
    job (step == "") or a single step of a job that otherwise ran."""
    job: Job
    step: str
    reason: str
    ran: bool = False        # it ran, without part of its env
    counts: bool = True      # False: no push or pull request starts it either

    @property
    def label(self) -> str:
        return f"{self.job.display} › {self.step}" if self.step else self.job.display


def unproven_lanes(results: list[JobResult]) -> list[Lane]:
    lanes: list[Lane] = []
    for r in results:
        if r.status == "skip":
            if r.unproven:
                lanes.append(Lane(r.job, "", r.reason))
            continue
        lanes.extend(Lane(r.job, s.name, s.reason, ran=s.status != "skip") for s in r.unproven_steps)
    return lanes


def not_tested(results: list[JobResult]) -> list[Lane]:
    """Every job and step that did not run, whatever kept it from running. A step that
    prepares the runner tests nothing and is not one of them."""
    out: list[Lane] = []
    for r in results:
        if r.status == "skip":
            out.append(Lane(r.job, "", r.reason, counts=r.unproven))
            continue
        out.extend(Lane(r.job, s.name, s.reason, counts=s.unproven)
                   for s in r.steps if s.status == "skip" and s.reason != _SETUP_ACTION)
        # A job ends at its first failed step: what stands after it never started.
        for step in [s for s in r.job.steps if s.run or s.uses][len(r.steps):]:
            plan = plan_step(step)
            if plan.reason != _SETUP_ACTION:
                out.append(Lane(r.job, step.display, "its job failed before it" if plan.run else plan.reason,
                                counts=plan.run or plan.unproven))
    return out


def print_plan(repo: Path, plan: list[tuple[Job, Skip | None]]) -> None:
    print(f"ci-local: {repo.name} on {local_platform()}\n")
    lanes: list[str] = []
    for job, skip in plan:
        # Action steps are planned too: a gate action is an unproven lane.
        plans = [(s, plan_step(s)) for s in job.steps if s.run or s.uses]
        runs = sum(1 for _, p in plans if p.run)
        total = sum(1 for s, _ in plans if s.run)
        mark = "run " if skip is None else "skip"
        print(f"  [{mark}] {job.display:32} {job.workflow:22} {runs}/{total} runnable")
        if skip is not None:
            print(f"         ↳ {'UNPROVEN — ' if skip.unproven else ''}{skip.reason}")
            if skip.unproven:
                lanes.append(job.display)
            continue
        for step, p in plans:
            if p.unproven:
                print(f"         ↳ UNPROVEN step {step.display}: {p.reason}")
                lanes.append(f"{job.display} › {step.display}")
            elif p.unsafe:
                print(f"         ↳ step {step.display}: {p.reason}")
    if lanes:
        print(f"\n  {len(lanes)} lane(s) would be UNPROVEN — a run here cannot speak for: "
              + ", ".join(lanes))
    missing = [job.display for job, skip in plan if skip is not None]
    if missing:
        print(f"\n  {len(missing)} job(s) would not be tested: " + ", ".join(missing))


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Run this repository's GitHub Actions gates locally.",
        epilog="A skipped job is always reported: nothing-ran must not look like all-passed. "
               "Exit 1: a job failed. Exit 2: nothing failed and the verdict is partial, "
               "flaky or none (--no-strict: exit 0).",
    )
    ap.add_argument("--repo", type=Path, default=Path.cwd())
    ap.add_argument("--job", action="append", help="Job id or name (repeatable).")
    ap.add_argument("--all", action="store_true",
                    help="Also run jobs whose job-level if: keeps them off this run — "
                         "schedule/dispatch tiers, and conditions it cannot evaluate. "
                         "The tiers a repo deliberately keeps off every push; some "
                         "spend real money. Prints what it is about to run first.")
    ap.add_argument("--list", action="store_true", help="Show the plan and exit.")
    ap.add_argument("--clean-home", action="store_true",
                    help="Run every step with HOME pointed at an empty directory, "
                         "so a step that passes only because this machine has "
                         "~/.claude installed fails here instead of on the runner. "
                         "PATH and the real PYTHONUSERBASE are kept, so a pip --user "
                         "tool on PATH still imports; neither is hidden.")
    ap.add_argument("--json", action="store_true", help="Machine-readable result.")
    # On by default since the report-only week (2026-11-06 to 11-13) ended.
    # --no-strict is that week's exit code, for a caller that keys on exit 0.
    ap.add_argument("--strict", action=argparse.BooleanOptionalAction, default=True,
                    help="Exit 2 when nothing failed but the run is not green: a lane is "
                         "unproven (a job or step the hosted run executes and this runner "
                         "could not prove), a step passed only on its rerun (FLAKY), or "
                         "no job ran at all. The default; --no-strict exits 0 there.")
    ap.add_argument("--no-rerun", action="store_true",
                    help="Do not rerun a failed step. By default a step that exits "
                         "non-zero runs once more with the same command, env and "
                         "directory; a pass then is reported FLAKY, never green. A step "
                         "that hit --timeout is never rerun.")
    ap.add_argument("--jobs", type=runner.positive_int, default=None, metavar="N",
                    help="Run up to N jobs at once, each in its own copy of the checkout "
                         "(default: every job, up to half the CPUs). 1 runs them one "
                         "at a time in the checkout itself.")
    ap.add_argument("--allow-host-mutation", action="store_true",
                    help="Run the steps that change this host (sudo, docker prune, rm -rf "
                         "outside the checkout, apt-get remove), skipped-unsafe by "
                         "default. Only on a throwaway VM.")
    ap.add_argument("--tail", type=int, default=40, help="Lines kept from the end of a failed step's output "
                    "(default 40); up to 10 lines above them that look like a failure follow.")
    ap.add_argument("--timeout", type=int, default=None,
                    help="Per-step timeout in seconds. Default: 900, scaled by the "
                         "host's load per CPU (up to 3600), or the workflow's own "
                         "timeout-minutes when longer; it rises with the load while a "
                         "step runs. A hung step is a failure, and is not rerun.")
    args = ap.parse_args()
    global _ALLOW_HOST_MUTATION
    _ALLOW_HOST_MUTATION = args.allow_host_mutation   # before any step is planned

    repo = args.repo.resolve()
    if not (repo / ".github" / "workflows").is_dir():
        print(f"ci-local: no .github/workflows under {repo}")
        return 1

    head, dirty = runner.checkout_state(repo)
    # Tags at HEAD: a tag-only tier runs on such a head, as its tag push would.
    tags = runner.head_tags(repo)

    # An explicitly named job runs even if it is conditional — but it is still
    # planned in full. Clearing only the "conditional" verdict afterwards would
    # now run a conditional job that also uses services:, because the reasoned
    # classes are tested first and the unproven one was never reached.
    plan = collect_jobs(repo, include_conditional=args.all or bool(args.job), head_tags=tags)

    left_out: list[Lane] = []
    if args.job:
        wanted = {w.lower() for w in args.job}
        # The jobs a plain run would run, or report unproven, that this filter
        # drops. Their absence made a run of 1 job of 10 read as the whole gate.
        left_out = [Lane(j, "", r.reason if r else "left out by --job") for j, r in collect_jobs(repo, include_conditional=args.all, head_tags=tags)
                    if (r is None or r.unproven) and j.id.lower() not in wanted and j.name.lower() not in wanted]
        plan = [
            (j, r) for j, r in plan
            if j.id.lower() in wanted or j.name.lower() in wanted
        ]
        if not plan:
            print(f"ci-local: no job matching {args.job}")
            return 1

    if args.all and not args.list:
        # The conditional tier is conditional for a reason. In this repository
        # one of those jobs makes a live billed API call (~$0.05) and another
        # runs `npm audit` against the network; on someone else's repo it could
        # be a deploy. Name them before running, rather than after — and only
        # the ones that survived the --job filter, or the warning names work
        # that is not about to happen.
        conditional = [j for j, r in plan
                       if j.condition and r is None and job_condition(j.condition) != "run"]
        conditional += [j for j, r in plan
                        if r is None and (j.scheduled or j.tag_tier and not tags) and j not in conditional]
        if conditional:
            # stderr: under --json, stdout is the record and nothing else.
            print("--all also runs these normally-skipped jobs:", file=sys.stderr)
            for job in conditional:
                print(f"  · {job.display}   ({job.workflow})", file=sys.stderr)
            print("  Some conditional tiers spend money or touch the network.\n", file=sys.stderr)

    if args.list:
        print_plan(repo, plan)
        return 0

    if not shutil.which("bash"):
        print("ci-local: bash not found")
        return 1

    if args.timeout is not None:
        step_timeout, timeout_why = args.timeout, "--timeout"
    else:
        step_timeout, timeout_why = runner.default_step_timeout(*runner.host_load())
        timeout_why += ", more where the workflow's timeout-minutes says so, rising with the load while a step runs"
    runnable = [job for job, skip in plan if skip is None]
    spaces = runner.Workspaces(repo, len(runnable),
                               args.jobs or runner.default_jobs(len(runnable), os.cpu_count()))
    if args.clean_home:
        # stderr: under --json, stdout is the record and nothing else.
        print(f"clean HOME: {spaces.home_note()}  (no ~/.claude, no installed skills)", file=sys.stderr)
    if not args.json:
        print(f"step timeout {step_timeout} s ({timeout_why}; --timeout N sets it)")
        print(f"jobs: {spaces.note()}")

    started = time.time()
    try:
        done = iter(runner.run_each(runnable, spaces, not args.json, lambda i, job, say: run_job(
            job, spaces.checkout(i), args.tail, echo=not args.json, timeout=step_timeout,
            home=spaces.home(i) if args.clean_home else None, venv=spaces.venv(i), say=say,
            stop=spaces.stop, rerun=not args.no_rerun, follow_load=args.timeout is None)))
    finally:
        spaces.close()
    wall = time.time() - started
    results: list[JobResult] = [
        JobResult(job=job, status="skip", reason=skip.reason, unproven=skip.unproven)
        if skip is not None else next(done) for job, skip in plan]

    ran = [r for r in results if r.status != "skip"]
    failed = [r for r in ran if r.status == "fail"]
    skipped = [r for r in results if r.status == "skip"]
    lanes = unproven_lanes(results)
    missing = not_tested(results) + left_out
    # Steps that failed and then passed on their one rerun, in any job that ran
    # — a failed job's earlier steps included, so the list is never partial.
    flaky = [(r, s) for r in ran for s in r.flaky_steps]
    # Nothing ran is not a pass: every job was skipped, or none was parsed.
    # It read "pass" when this verdict was first added, and /green read that
    # as green — on a GitHub starter workflow whose steps were never parsed.
    # Order: fail > none > partial > flaky > pass. A run that is both partial
    # and flaky reads partial and still lists its flaky steps.
    if failed:
        verdict = "fail"
    elif not ran:
        verdict = "none"
    elif lanes:
        verdict = "partial"
    elif flaky:
        verdict = "flaky"
    else:
        verdict = "pass"
    exit_code = 1 if failed else (2 if verdict != "pass" and args.strict else 0)

    record = {
        "repo": str(repo),
        "platform": local_platform(),
        # pass | partial | flaky | none | fail. PARTIAL: nothing that
        # ran failed, and each lane in `unproven` was not proven here.
        # FLAKY: each step in `flaky` failed, then passed on its one
        # rerun. NONE: no job ran at all. Only `pass` is green.
        "verdict": verdict,
        # The commit this run judged, and whether the tree held more
        # than it: a gate record for land-pr.py (see the docstring).
        "head": head,
        "dirty": dirty,
        # Jobs a plain run covers that --job left out: not a gate.
        "left_out": [ln.job.display for ln in left_out],
        "exit": exit_code,
        "ended": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        # /green's report contract asks how long the whole thing took.
        # A stated field with no way to obtain it gets omitted or invented.
        # The wall clock: with jobs at once it is not their sum.
        "seconds": round(wall, 1),
        "job_seconds": [{"job": r.job.display, "workflow": r.job.workflow,
                         "seconds": round(r.seconds, 1)} for r in ran],
        # How many ran at once, and where: "clone" (each its own copy)
        # or "in place", with workspace_why saying why.
        "jobs_at_once": spaces.at_once,
        "workspace": spaces.kind,
        "workspace_why": spaces.why,
        # --timeout, or the load-scaled default. A step whose workflow allows more gets more.
        "step_timeout": step_timeout,
        # Jobs that ran with no step failing — as before. Those that
        # also skipped an unproven step are named again in `partial`.
        "passed": [r.job.display for r in ran if r.status == "pass"],
        "partial": [r.job.display for r in ran
                    if r.status == "pass" and r.unproven_steps],
        "unproven": [
            {"job": ln.job.display, "workflow": ln.job.workflow,
             "step": ln.step, "reason": ln.reason}
            for ln in lanes
        ],
        # Everything that did not run, and why. `counts`: a push or pull request
        # (or a schedule) starts it, so the run is no pass without it.
        "not_tested": [{"job": ln.job.display, "workflow": ln.job.workflow, "step": ln.step,
                        "reason": ln.reason, "counts": ln.counts} for ln in missing],
        "skipped": [{"job": r.job.display, "reason": r.reason, "unproven": r.unproven}
                    for r in skipped],
        # Steps not run because they change the host; a gate among them
        # is in `unproven` too. --allow-host-mutation runs them.
        "skipped_unsafe": [{"job": r.job.display, "workflow": r.job.workflow,
                            "step": s.name, "reason": s.reason, "unproven": s.unproven}
                           for r in ran for s in r.steps if s.unsafe],
        # Its job still counts as passed above, and the run is not
        # green. The first attempt's output is the flake's evidence.
        "flaky": [
            {"job": r.job.display, "workflow": r.job.workflow, "step": s.name,
             "first_exit": s.first_exit, "first_output_tail": s.first_output_tail}
            for r, s in flaky
        ],
        # Jobs whose setup-python names a Python this host lacks: they
        # ran on this one, which can fail or pass for that alone.
        "other_python": [{"job": r.job.display, "workflow": r.job.workflow, "why": r.python_note}
                         for r in ran if r.python_note],
        # Steps that ran without the job's npm prefix: they use nvm.
        "no_npm_prefix": [{"job": r.job.display, "workflow": r.job.workflow,
                           "step": s.name, "why": s.npm_note}
                          for r in ran for s in r.steps if s.npm_note],
        "failed": [
            {
                "job": r.job.display,
                "workflow": r.job.workflow,
                "step": (r.failed_step.name if r.failed_step else ""),
                # The rerun's exit code when there was one; first_exit
                # is the first attempt's, null when it was not rerun
                # (a timeout, or --no-rerun).
                "exit_code": (r.failed_step.exit_code if r.failed_step else 0),
                "first_exit": (r.failed_step.first_exit if r.failed_step else None),
                # e.g. a timeout, or env the step ran without.
                "reason": (r.failed_step.reason if r.failed_step else ""),
                # Out of time and nothing else against it: not proven, neither red nor green.
                "time_limit_only": bool(r.failed_step and r.failed_step.time_limit_only),
                "command": (r.failed_step.command if r.failed_step else ""),
                "output_tail": (r.failed_step.output_tail if r.failed_step else ""),
            }
            for r in failed
        ],
    }
    # Saved for its head under <git common dir>/clade-gate/, where land-pr.py,
    # create-pr and committer look (gate_record.py). It never fails the run.
    saved = gate_record.save(repo, record) if gate_record else "no gate record saved: gate_record.py is missing"
    if args.json:
        print(f"ci-local: {saved}", file=sys.stderr)
        json.dump(record, sys.stdout, indent=2)
        sys.stdout.write("\n")
        return exit_code

    print()
    for r in failed:
        step = r.failed_step
        print(f"FAILED  {r.job.display}  ({r.job.workflow})")
        if step:
            again = (f" on rerun (first attempt exit {step.first_exit})"
                     if step.first_exit is not None else "")
            print(f"  step: {step.name}   exit {step.exit_code}{again}")
            if step.reason:
                print(f"  note: {step.reason}")
            if step.time_limit_only:
                print("  not proven: its time ran out and its output shows no failed test")
            first = step.command.strip().splitlines()[0] if step.command.strip() else ""
            print(f"  command: {first}")
            if step.output_tail:
                for line in step.output_tail.splitlines():
                    print(f"  | {line}")
        print()
    # The first attempt's output is the only record of why a flaky step failed.
    for r, step in flaky:
        print(f"FLAKY   {r.job.display}  ({r.job.workflow})")
        print(f"  step: {step.name}   first attempt exit {step.first_exit}, then passed on rerun")
        if step.reason:
            print(f"  note: {step.reason}")
        first = step.command.strip().splitlines()[0] if step.command.strip() else ""
        print(f"  command: {first}")
        for line in step.first_output_tail.splitlines():
            print(f"  | {line}")
        print()

    slow = sum(bool(r.failed_step and r.failed_step.time_limit_only) for r in failed)
    summary = (
        f"{len(ran) - len(failed)}/{len(ran)} job(s) passed in {wall:.0f}s"
        + (f", {spaces.at_once} at once" if spaces.at_once > 1 else "")
        + ("  [clean HOME]" if args.clean_home else "")
        + (f", {len(failed)} failed" if failed else "")
        + (f" ({slow} not proven: only a step time limit)" if slow else "")
    )
    if lanes:
        summary += f", {len(lanes)} lane(s) unproven: " + ", ".join(ln.label for ln in lanes)
    if missing:
        summary += f", {len(missing)} not tested"
    if flaky:
        summary += f", {len(flaky)} step(s) flaky"
    prefix = {"partial": "PARTIAL: ", "flaky": "FLAKY: ", "none": "NOTHING RAN: ",
              "pass": "NARROWED: " if left_out else ""}.get(verdict, "")
    print(f"ci-local: {prefix}{summary}")
    print(f"  {saved}")
    if left_out:
        print(f"  not tested, left out by --job: {len(left_out)} job(s) a plain run covers "
              f"({', '.join(ln.label for ln in left_out)}). Not the "
              "gate: land-pr.py refuses this record unless --allow-narrowed finds main fresh green")
    if flaky:
        print("  flaky: " + ", ".join(f"{r.job.display} › {s.name} (first exit {s.first_exit})"
                                      for r, s in flaky))
    for ln in lanes:
        if ln.ran:
            print(f"  unproven {ln.label}: {ln.reason}")
    for ln in missing[:len(missing) - len(left_out)]:
        print(f"  not tested {ln.label}: {ln.reason}")
    strict_note = " — exit 2 (--no-strict: 0)." if args.strict else " — exit 0 under --no-strict."
    if verdict == "partial":
        print("  PARTIAL is not green: this run did not prove the unproven lanes above. Prove "
              "them hosted, or on a machine that has what they need"
              + strict_note)
    elif verdict == "none":
        print("  NOTHING RAN is not green: every job was skipped (reasons above)" + strict_note)
    if flaky:
        print("  FLAKY is not green: each flaky step failed, then passed on one rerun, and "
              "nothing has explained the first failure. Investigate it from the first "
              "attempt's output above; a pass on rerun is not a fix"
              + (strict_note if verdict != "fail" else "."))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
