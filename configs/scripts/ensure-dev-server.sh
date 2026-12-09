#!/usr/bin/env bash
# ensure-dev-server.sh — idempotent dev-server discovery/start, shared state.
#
# Round-4 gap (Thorsten Ball, ampcode.com): /verify, verify-app, and
# session-context.sh each independently re-derived dev-server reuse/restart/
# cold-start logic with no shared state — real risk of duplicate dev-server
# starts across concurrent worktree workers hammering the same port.
#
# This script is the single source of truth: check .claude/dev-server.json
# first (reuse if the recorded pid is actually still alive AND the port is
# reachable); otherwise detect + start the project's dev server, wait for it
# to become reachable, and persist the discovery record. flock-guarded (an
# O_EXCL-create fallback on platforms without flock, same pattern as
# run-tasks-parallel.sh's update_progress) so concurrent callers serialize
# instead of racing a double-start.
#
# Usage:
#   ensure-dev-server.sh [port] [project_dir]
#   port defaults to CLAUDE.md's "Frontend: ... port NNNN" line, else 3000.
#   project_dir defaults to $CLAUDE_PROJECT_DIR or the cwd.
#
# Output (stdout, one line, machine-parseable):
#   PORT=<port> STATUS=reused|started|unreachable [PID=<pid>]
# Exit code: 0 = reachable (reused or freshly started), 1 = unreachable.
#
# A server that holds the port but does not answer within one 2 s probe (curl
# connected and then timed out: a server starved of CPU on a loaded host) is
# waited for, up to CLADE_DEV_SERVER_WAIT seconds (default 30), and never
# restarted: a second server on a port a live one holds can only fail to bind.
# A probe that timed out before it connected (curl itself got no CPU) is tried
# again, up to three tries, before the port counts as free. Until 2026-12-08 two
# slow probes sent a reuse down the start path: on a gate host at load ~113 the
# call ran into its caller's 10 s timeout, and under a stalled server it
# reported STATUS=started with the pid of a duplicate that had already died of
# EADDRINUSE, and wrote that dead pid into the state file.

set -u

PROJECT_DIR="${2:-${CLAUDE_PROJECT_DIR:-$(pwd)}}"
CLAUDE_DIR="$PROJECT_DIR/.claude"
mkdir -p "$CLAUDE_DIR"

STATE_FILE="$CLAUDE_DIR/dev-server.json"
LOCK_FILE="$CLAUDE_DIR/dev-server.lock"
LOCK_HELD="$CLAUDE_DIR/dev-server.held"

# ─── Port resolution ────────────────────────────────────────────────
PORT="${1:-}"
if [ -z "$PORT" ] && [ -f "$PROJECT_DIR/CLAUDE.md" ]; then
  PORT=$(grep -oE '^Frontend:.*[Pp]ort[[:space:]]+[0-9]+' "$PROJECT_DIR/CLAUDE.md" 2>/dev/null \
         | grep -oE '[0-9]+$' | head -1)
fi
PORT="${PORT:-3000}"

READY_WAIT="${CLADE_DEV_SERVER_WAIT:-30}"
case "$READY_WAIT" in ''|*[!0-9]*) READY_WAIT=30 ;; esac

# probe_port: one request. 0 = it answered; 2 = the connection was made but no
# answer came within 2 s (curl exit 28 with a connect time above zero), so
# something holds the port; 3 = a timeout before the connection was made
# (curl itself got no CPU), which says nothing about the port; 1 = anything
# else, such as nothing listening (exit 7).
probe_port() {
  local _connect _rc
  _connect=$(curl -sf -o /dev/null -w '%{time_connect}' --max-time 2 \
               "http://localhost:$PORT" 2>/dev/null)
  _rc=$?
  [ "$_rc" -eq 0 ] && return 0
  if [ "$_rc" -eq 28 ]; then
    case "$_connect" in *[1-9]*) return 2 ;; esac
    return 3
  fi
  return 1
}

# wait_for_answer SECS: probe until the port answers (0), stops being held (1),
# or SECS seconds pass with it held and silent (2). A probe that never
# connected is tried again, and the third such probe in a row counts as 1: the
# old script probed twice before it took the start path, and one starved curl
# must not start a duplicate beside a live server.
wait_for_answer() {
  local _start=$SECONDS _rc _blind=0
  while :; do
    probe_port; _rc=$?
    if [ "$_rc" -eq 3 ]; then
      _blind=$((_blind + 1))
      [ "$_blind" -ge 3 ] && return 1
      continue
    fi
    _blind=0
    [ "$_rc" -ne 2 ] && return "$_rc"
    [ $((SECONDS - _start)) -ge "$1" ] && return 2
    sleep 1
  done
}

pid_alive() {
  [ -n "${1:-}" ] && kill -0 "$1" 2>/dev/null
}

emit() {
  # $1=status  $2=optional pid
  if [ -n "${2:-}" ]; then
    echo "PORT=$PORT STATUS=$1 PID=$2"
  else
    echo "PORT=$PORT STATUS=$1"
  fi
}

_ensure_locked() {
  # Reuse: the port answers. The state file's pid is reported with it when
  # that pid is alive and was recorded for this port; a server that answers
  # without one was started outside this script (e.g. the user's own
  # terminal) and is reused all the same, never started a second time.
  _rec_pid=""
  if [ -f "$STATE_FILE" ] && command -v jq &>/dev/null; then
    _rec_pid=$(jq -r '.pid // empty' "$STATE_FILE" 2>/dev/null)
    _rec_port=$(jq -r '.port // empty' "$STATE_FILE" 2>/dev/null)
    if [ "$_rec_port" != "$PORT" ] || ! pid_alive "$_rec_pid"; then
      _rec_pid=""
    fi
  fi
  wait_for_answer "$READY_WAIT"
  case $? in
    0) emit reused "$_rec_pid"; return 0 ;;
    2) emit unreachable; return 1 ;;   # held and silent: a start cannot bind
  esac

  # Not reachable — detect a start command.
  START_CMD=""
  if [ -f "$PROJECT_DIR/package.json" ] && command -v jq &>/dev/null \
     && jq -e '.scripts.dev' "$PROJECT_DIR/package.json" &>/dev/null; then
    if [ -f "$PROJECT_DIR/pnpm-lock.yaml" ]; then START_CMD="pnpm dev"
    elif [ -f "$PROJECT_DIR/yarn.lock" ]; then START_CMD="yarn dev"
    else START_CMD="npm run dev"
    fi
  fi
  if [ -z "$START_CMD" ]; then
    emit unreachable
    return 1
  fi

  LOG_FILE="$CLAUDE_DIR/dev-server.log"
  PID_TMP="$CLAUDE_DIR/dev-server.pid.tmp"
  rm -f "$PID_TMP"
  # The detached process reports its OWN pid via $$ as its first action (more
  # robust than capturing $! from the parent — avoids any ambiguity around
  # which layer of nested subshell/background job $! would refer to). `exec`
  # replaces that reporting shell with the real dev-server command, so the pid
  # stays valid for the process's whole lifetime.
  # 200>&- closes the inherited flock fd in the detached child — without it,
  # the long-lived dev server holds fd 200 open forever and the exclusive
  # lock on dev-server.lock never releases, wedging every future call.
  # The server gets a session of its own, so it outlives this call and its
  # terminal. setsid(1) comes with util-linux, and macOS has none: there the
  # start failed, and every cold start read STATUS=unreachable after 30 s
  # (measured on macOS 26). perl, which macOS ships, makes the same setsid(2)
  # call. With neither, the server still starts, in this call's session.
  local detach=()
  if command -v setsid >/dev/null 2>&1; then
    detach=(setsid)
  elif command -v perl >/dev/null 2>&1; then
    # shellcheck disable=SC2016  # @ARGV and $! are perl's
    detach=(perl -MPOSIX -e 'POSIX::setsid(); exec @ARGV or die "exec: $!\n"')
  fi
  ( cd "$PROJECT_DIR" \
      && exec ${detach[@]+"${detach[@]}"} \
           bash -c "echo \$\$ > $(printf '%q' "$PID_TMP"); exec $START_CMD" \
              > "$LOG_FILE" 2>&1 200>&- ) &
  disown %% 2>/dev/null || true
  _waited_pid=0
  while [ "$_waited_pid" -lt 20 ]; do
    [ -s "$PID_TMP" ] && break
    sleep 0.1
    _waited_pid=$((_waited_pid + 1))
  done
  NEW_PID=$(cat "$PID_TMP" 2>/dev/null || true)
  rm -f "$PID_TMP"

  # Wait up to 30 polls for it to answer. The loop's own result decides: a
  # second probe after it could time out on a busy host and report a server
  # that had just answered as unreachable.
  _waited=0
  _up=0
  while [ "$_waited" -lt 30 ]; do
    probe_port && { _up=1; break; }
    sleep 1
    _waited=$((_waited + 1))
  done

  if [ "$_up" -eq 1 ]; then
    if command -v jq &>/dev/null; then
      jq -n --arg port "$PORT" --arg pid "$NEW_PID" --arg cmd "$START_CMD" \
         --arg started "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
        '{port: ($port|tonumber), pid: ($pid|tonumber), command: $cmd, started_at: $started}' \
        > "$STATE_FILE"
    fi
    emit started "$NEW_PID"
    return 0
  else
    emit unreachable
    return 1
  fi
}

(
  if command -v flock &>/dev/null; then
    flock -x 200
  else
    # macOS-without-flock fallback: spin on an O_EXCL create. Not a mkdir:
    # before uutils 0.11.0 a mkdir that loses a race still exits 0.
    until ( set -C; : > "$LOCK_HELD" ) 2>/dev/null; do sleep 0.1; done
    trap 'rm -f "$LOCK_HELD"' EXIT
  fi
  _ensure_locked
) 200>"$LOCK_FILE"
exit $?
