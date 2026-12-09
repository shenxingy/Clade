#!/usr/bin/env bash
# loop_args.sh — CLI surface for loop-runner.sh: option parsing and usage.
#
# Extracted from loop-runner.sh, which had grown to exactly the 1500-line
# ceiling in CLAUDE.md Code Rules — leaving no room to fix the parser or
# document a flag without tripping the convention test. Sourced, not executed:
# it sets the same globals in the caller as before.


# ─── PARSE ARGS ─────────────────────────────────────────────────
parse_args() {
  # Handle --status and --stop before GOAL_FILE is required
  for arg in "$@"; do
    case "$arg" in
      --help|-h) print_usage; exit 0 ;;
      --status) show_status; exit 0 ;;
      --stop)   write_stop_sentinel; exit 0 ;;
      --interrupt)
        # Write interrupt state file and exit (LangGraph pattern)
        mkdir -p .claude
        python3 -c "
import json, sys, time
state = {'interrupted': True, 'reason': 'manual', 'timestamp': time.time()}
path = '.claude/interrupt-state.json'
with open(path, 'w') as f:
    json.dump(state, f, indent=2)
print(f'Interrupt state written to {path}')
"
        exit 0 ;;
    esac
  done

  # Positional goal file, accepted on either side of the flags. Taking "$1"
  # unconditionally made the documented `--dry-run goal.md` form set
  # GOAL_FILE=--dry-run, failing as "Goal file not found" rather than a parse error.
  if [ $# -gt 0 ] && [ "${1#-}" = "$1" ]; then
    GOAL_FILE="$1"
    shift
  fi

  while [ $# -gt 0 ]; do
    case "$1" in
      --model)        SUPERVISOR_MODEL="$2"; shift 2 ;;
      --worker-model) WORKER_MODEL="$2"; shift 2 ;;
      --max-iter)     MAX_ITER="$2"; shift 2 ;;
      --max-runtime)  MAX_RUNTIME_MIN="$2"; shift 2 ;;
      --max-cost)     MAX_COST_USD="$2"; shift 2 ;;
      --max-workers)  MAX_WORKERS="$2"; shift 2 ;;
      --supervisor-timeout) SUPERVISOR_TIMEOUT="$2"; shift 2 ;;
      --max-consecutive-failures) MAX_CONSECUTIVE_FAILURESOverride="$2"; shift 2 ;;
      --context)      CONTEXT_FILE="$2"; shift 2 ;;
      --state)        STATE_FILE="$2"; shift 2 ;;
      --log-dir)      LOG_DIR="$2"; shift 2 ;;
      --holdout)
        # An empty value must not read as "no holdout": `--holdout "$UNSET"`
        # would otherwise run the loop with its acceptance gate silently off.
        if [ -z "${2:-}" ]; then
          echo "ERROR: --holdout needs a directory argument" >&2
          exit 1
        fi
        HOLDOUT_DIR="$2"; shift 2 ;;
      --resume)       RESUME=true; shift ;;
      --budget)       shift 2 ;;  # accepted but not used in Blueprint mode
      --exit-gate)    shift 2 ;;  # accepted but not used in Blueprint mode
      --dry-run)      DRY_RUN=true; shift ;;
      --freeform)     FREEFORM=true; shift ;;
      -*) log_warn "Unknown flag: $1"; shift ;;
      *)
        # Trailing positional: the goal file when it followed the flags.
        if [ -z "$GOAL_FILE" ]; then GOAL_FILE="$1"; else log_warn "Ignoring extra argument: $1"; fi
        shift ;;
    esac
  done

  # Apply --max-consecutive-failures override if provided
  if [ -n "$MAX_CONSECUTIVE_FAILURESOverride" ]; then
    MAX_CONSECUTIVE_FAILURES="$MAX_CONSECUTIVE_FAILURESOverride"
  fi
}


# ─── GOAL CHECKLIST GUARD ───────────────────────────────────────
# Convergence is read off the goal's '- [ ]' / '- [x]' lines. A goal with none
# (plain prose) can never converge, so the loop would spend every iteration up
# to --max-iter. Refuse before the first supervisor call. --freeform waives it
# for callers whose goal is checkbox-free by construction (start.sh feeds
# ===TASK=== blocks). A goal whose items are all ticked is not refused: the
# convergence check settles it after one iteration, as before.
refuse_checkbox_free_goal() {
  [ "$FREEFORM" = "true" ] && return 0
  [ -f "$GOAL_FILE" ] || return 0   # node_pre_flight reports a missing file
  local total
  total=$(grep -c '^\- \[' "$GOAL_FILE" 2>/dev/null || true)
  [ "${total:-0}" -gt 0 ] && return 0
  cat >&2 <<EOF
ERROR: goal file has no '- [ ]' items: $GOAL_FILE
  The loop converges by ticking '- [ ]' lines, so a prose goal would run to
  --max-iter without ever finishing. Write each requirement as a
  '- [ ] <requirement>' line, or pass --freeform to run it anyway.
EOF
  return 1
}


# ─── ENTRY POINT ────────────────────────────────────────────────
print_usage() {
  cat <<'EOF'
Usage: loop-runner.sh GOAL_FILE [options]
       loop-runner.sh [options] GOAL_FILE
       loop-runner.sh --status
       loop-runner.sh --stop

GOAL_FILE may appear before or after the options.

Options:
  --model MODEL         supervisor model (default from models.env)
  --worker-model MODEL  worker model (default: same as supervisor)
  --max-iter N          max iterations (default: 10)
  --max-runtime N       wall-clock minutes before the loop stops between
                        iterations (default: 480 = 8h; 0 disables). Iterations
                        are not a time bound — one can run for hours.
  --max-cost USD        stop between iterations once the run's reported spend
                        reaches this (default: 0 = unlimited). Summed from the
                        CLI's own total_cost_usd; time is not a cost proxy.
  --max-workers N       max parallel workers (default: 4)
  --supervisor-timeout N  seconds the supervisor gets to produce a plan
                        (default: 300). Planning cost scales with goal size;
                        raise this for very large goals.
  --max-consecutive-failures N  stop after N consecutive worker failures
  --context FILE        pre-generated context file
  --state FILE          state file (default: .claude/loop-state.json)
  --log-dir DIR         log directory (default: logs/loop)
  --holdout DIR         acceptance scenarios kept OUTSIDE the repository. Every
                        executable file in DIR runs after verify with cwd = the
                        checkout root; exit 0 = satisfied. A failure blocks goal
                        reconciliation and convergence. Refused when DIR
                        resolves inside the repository. Scenario names and paths
                        never reach a prompt or the checkout; the supervisor and
                        loop.log see counts only. Names, exit codes and output
                        go to ~/.claude/loop-holdout/<checkout>-<hash>/
                        (CLADE_LOOP_HOLDOUT_LOG_DIR=PATH to change; refused
                        inside the repository or DIR). What a scenario writes
                        into the checkout is put back. Each scenario is cut off
                        after 120s (CLADE_LOOP_HOLDOUT_TIMEOUT=N to change) by a
                        python3 watchdog that kills its whole process group; no
                        timeout binary is needed. --resume needs the same
                        --holdout DIR as the interrupted run.
  --dry-run             preview iteration plan, no claude calls
  --freeform            run a goal file that has no '- [ ]' items. Without it
                        such a goal is refused at start: convergence is read
                        off its checkboxes, so it would run to --max-iter.
  --resume              resume an identity-matched interrupted run
EOF
  # The block above is a quoted heredoc, so it cannot show what the defaults
  # actually resolve to on this install. Printing them separately is the only
  # way `--help` can be checked against models.env rather than against a
  # literal someone has to remember to update.
  printf '\nResolved on this install:\n  supervisor model      %s\n  worker model          %s\n' \
    "${SUPERVISOR_MODEL:-unset}" "${WORKER_MODEL:-unset}"
}
