#!/usr/bin/env bash
# test-ensure-dev-server.sh — Tests for configs/scripts/ensure-dev-server.sh
#   (Round-4 gap: idempotent dev-server discovery/start shared across
#   /verify, verify-app, and concurrent worktree workers)
#
# Uses REAL toy Node "dev servers" (a trivial http server via `node -e`) under
# throwaway /tmp project dirs — no mocking of curl/flock/jq, since the whole
# point of this script is real process + port + lock behavior. Every spawned
# server is tracked and force-killed on exit.
#
# Usage:
#   bash tests/test-ensure-dev-server.sh        # Run all tests; a failed case
#                                               # prints what the script printed

set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT="$REPO_ROOT/configs/scripts/ensure-dev-server.sh"

# Every case runs the script under with_timeout, since macOS has no timeout(1).
# shellcheck source=lib/with-timeout.sh
. "$REPO_ROOT/tests/lib/with-timeout.sh"

# ─── Test framework (mirrors tests/test-mailbox-drain.sh) ────────────
TESTS_RUN=0
TESTS_PASSED=0
TESTS_FAILED=0

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
NC='\033[0m'

pass() { TESTS_PASSED=$((TESTS_PASSED + 1)); echo -e "  ${GREEN}✓${NC} $1"; }
fail() {
  TESTS_FAILED=$((TESTS_FAILED + 1))
  echo -e "  ${RED}✗${NC} $1"
  [[ -n "${2:-}" ]] && echo -e "    ${RED}→ $2${NC}"
}
section() { echo ""; echo -e "${YELLOW}━━━ $1 ━━━${NC}"; }

assert_contains() {
  local haystack="$1" needle="$2" msg="$3"
  TESTS_RUN=$((TESTS_RUN + 1))
  if grep -qF "$needle" <<< "$haystack"; then pass "$msg"
  else
    # On every failure, not only under a -v flag: a hosted run that failed a
    # case printed nothing of the script's output, so its cause had to be
    # worked out from the code.
    fail "$msg" "output does not contain '$needle'"
    echo "    output: $haystack"
  fi
}
assert_eq() {
  local actual="$1" expected="$2" msg="$3"
  TESTS_RUN=$((TESTS_RUN + 1))
  if [[ "$actual" == "$expected" ]]; then pass "$msg"
  else fail "$msg" "expected '$expected', got '$actual'"; fi
}

for bin in node curl jq python3; do
  if ! command -v "$bin" >/dev/null 2>&1; then
    echo "$bin not found — skipping (CI installs it)"; exit 0
  fi
done

# ─── Sandbox ─────────────────────────────────────────────────────────

SANDBOX="$(mktemp -d /tmp/clade-test-dev-server-XXXXXX)"
case "$SANDBOX" in
  /tmp/clade-test-dev-server-*) : ;;
  *) echo "FATAL: sandbox '$SANDBOX' not under /tmp — aborting"; exit 1 ;;
esac
_SPAWNED_PIDS=()
cleanup() {
  for p in "${_SPAWNED_PIDS[@]:-}"; do
    [[ -n "$p" ]] && kill -9 "$p" 2>/dev/null
    [[ -n "$p" ]] && kill -9 -- "-$p" 2>/dev/null  # process group too
  done
  # The pid in a state file is not always enough. A broken lock lets several
  # callers each start a server, and they share one pid file, so the state file
  # can name a server that already exited while the one serving the port runs
  # on. And a server started without setsid leads no process group, so the
  # group kill above misses its children. End every toy server by its port. A
  # fixed-string match: as a pattern, `PORT||` matches any process.
  local port pid
  while read -r port; do
    [[ "$port" =~ ^[0-9]+$ ]] || continue
    for pid in $(ps -eo pid=,args= | grep -F "listen(process.env.PORT||$port)" | awk '{print $1}'); do
      kill -9 "$pid" 2>/dev/null
    done
  done < <(cat "$SANDBOX/toy-ports" 2>/dev/null)
  rm -rf "$SANDBOX"
}
trap cleanup EXIT

# shellcheck source=lib/lock-fixtures.sh
. "$REPO_ROOT/tests/lib/lock-fixtures.sh"

toy_project() {
  # $1 = subdir name, $2 = port
  local dir="$SANDBOX/$1"
  # Callers take the dir from $(toy_project ...), a subshell, so an array this
  # appended to never reached cleanup, and until 2026-11-28 the cleanup by port
  # ended nothing. A file outlives the subshell.
  echo "$2" >> "$SANDBOX/toy-ports"
  mkdir -p "$dir/.claude"
  cat > "$dir/package.json" <<EOF
{"name":"toy","scripts":{"dev":"node -e \\"require('http').createServer((req,res)=>res.end('ok')).listen(process.env.PORT||$2)\\""}}
EOF
  echo "$dir"
}

# free_ports N: N different ports nothing on this host listens on, chosen per
# run. The cases used the fixed ports 4501-4504 and 4599 until 2026-11-26, so
# two runs on one host (concurrent gates, or a dev server already on 4501)
# shared servers: one run's cold start found the other's server, reported
# STATUS=reused, and three cases failed while the suite read as a flake.
# Then until 2026-12-01 each port came from its own python3 call, which closed
# its socket before the next call, so the kernel could hand out one port twice
# and two cases shared it. A hosted run failed that way on 2026-12-01: the
# CLAUDE.md-port case found a server on its port, and nothing in that job but
# an earlier case of this suite starts one. Eight successive picks repeated a
# port in 101 of 50,000 tries on one Linux host. Eight held open together, as
# below, cannot: the kernel never hands out a port a live socket holds.
free_ports() {
  python3 -c 'import socket, sys
held = []
for _ in range(int(sys.argv[1])):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    held.append(s)
print(" ".join(str(s.getsockname()[1]) for s in held))' "$1"
}
# need_free PORT: the port must not answer before a case starts its own server,
# so a case never tests a server some other process owns.
need_free() {
  if curl -s -o /dev/null --max-time 1 "http://localhost:$1" 2>/dev/null; then
    echo "FATAL: port $1 already answers before the case started — another process owns it"; exit 1
  fi
}
read -r PORT1 PORT2 PORT3 PORT4 PORT5 PORT6 PORT7 PORT8 < <(free_ports 8)
for _p in "$PORT1" "$PORT2" "$PORT3" "$PORT4" "$PORT5" "$PORT6" "$PORT7" "$PORT8"; do
  [[ "$_p" =~ ^[0-9]+$ ]] || { echo "FATAL: free_ports returned '$_p'"; exit 1; }
  need_free "$_p"
done
# Two cases on one port test each other's server, not the script.
_distinct=$(printf '%s\n' "$PORT1" "$PORT2" "$PORT3" "$PORT4" "$PORT5" "$PORT6" "$PORT7" "$PORT8" \
  | sort -u | wc -l | tr -d ' ')
[[ "$_distinct" == "8" ]] || {
  echo "FATAL: two cases got the same port: $PORT1 $PORT2 $PORT3 $PORT4 $PORT5 $PORT6 $PORT7 $PORT8"; exit 1; }

track_state_pid() {
  # Records the pid from a project's dev-server.json for cleanup.
  local dir="$1"
  local pid
  pid=$(jq -r '.pid // empty' "$dir/.claude/dev-server.json" 2>/dev/null)
  [[ -n "$pid" ]] && _SPAWNED_PIDS+=("$pid")
}

# ─── 1. Cold start ─────────────────────────────────────────────────────
section "Cold start"

P1=$(toy_project proj1 "$PORT1")
OUT1=$(with_timeout 40 bash "$SCRIPT" "$PORT1" "$P1")
RC1=$?
track_state_pid "$P1"
assert_eq "$RC1" "0" "cold start exits 0"
assert_contains "$OUT1" "PORT=$PORT1" "reports the requested port"
assert_contains "$OUT1" "STATUS=started" "reports STATUS=started on cold start"
TESTS_RUN=$((TESTS_RUN + 1))
[[ -f "$P1/.claude/dev-server.json" ]] && pass "state file written" \
  || fail "state file written" "missing $P1/.claude/dev-server.json"

# ─── 2. Reuse (fast, same pid, no double-start) ────────────────────────
section "Reuse"

T0=$(date +%s%N)
OUT2=$(with_timeout 10 bash "$SCRIPT" "$PORT1" "$P1")
RC2=$?
T1=$(date +%s%N)
ELAPSED_MS=$(( (T1 - T0) / 1000000 ))
assert_eq "$RC2" "0" "reuse exits 0"
assert_contains "$OUT2" "STATUS=reused" "reports STATUS=reused on second call"
TESTS_RUN=$((TESTS_RUN + 1))
[[ "$ELAPSED_MS" -lt 5000 ]] && pass "reuse is fast (<5s, no restart attempted): ${ELAPSED_MS}ms" \
  || fail "reuse is fast (<5s, no restart attempted)" "took ${ELAPSED_MS}ms"

# ─── 3. Concurrent callers serialize — exactly one real process ───────
section "Concurrency"

P2=$(toy_project proj2 "$PORT2")
for _i in 1 2 3 4; do
  with_timeout 40 bash "$SCRIPT" "$PORT2" "$P2" > "$SANDBOX/race-$_i.out" 2>&1 &
done
wait
STARTED_COUNT=$(grep -l "STATUS=started" "$SANDBOX"/race-*.out 2>/dev/null | wc -l | tr -d ' ')
TESTS_RUN=$((TESTS_RUN + 1))
[[ "$STARTED_COUNT" == "1" ]] && pass "exactly one of 4 concurrent callers actually started the server" \
  || fail "exactly one of 4 concurrent callers actually started the server" "STATUS=started appeared $STARTED_COUNT times"

# Re-run once more now that the race has settled, to read a definitive status
FINAL=$(with_timeout 10 bash "$SCRIPT" "$PORT2" "$P2")
track_state_pid "$P2"
assert_contains "$FINAL" "STATUS=reused" "post-race call finds a single reused server"
NODE_COUNT=$(pgrep -f "PORT.*$PORT2|$PORT2.*listen" 2>/dev/null | wc -l | tr -d ' ')
TESTS_RUN=$((TESTS_RUN + 1))
# One tree is the dev command and at most its shell wrapper. Zero means no
# server ran at all, which `-le 2` alone passed (a record of 2026-11-26 shows
# "found 0" passing while the cold start had found another run's server).
[[ "$NODE_COUNT" -ge 1 && "$NODE_COUNT" -le 2 ]] && pass "exactly one server process tree for the race port (found $NODE_COUNT)" \
  || fail "exactly one server process tree for the race port" "found $NODE_COUNT matching processes — 0 is no server, 3+ a double-start"

# ─── 3b. Without flock, concurrent callers still serialize ─────────────
# A host without flock (macOS has none) takes the script's fallback lock. It
# was a mkdir, and a mkdir that loses a race the way the hosted runner's does
# (tests/lib/lock-fixtures.sh) let all four callers in at once, each to start
# a server. The same race as above, with flock hidden and that mkdir.
section "Concurrency without flock"

NOFLOCK="$SANDBOX/noflock-bin"
racy_mkdir "$NOFLOCK"
path_without flock "$NOFLOCK"
P6=$(toy_project proj6 "$PORT6")
for _i in 1 2 3 4; do
  with_timeout 40 env PATH="$NOFLOCK" bash "$SCRIPT" "$PORT6" "$P6" > "$SANDBOX/race6-$_i.out" 2>&1 &
done
wait
track_state_pid "$P6"
STARTED6=$(grep -l "STATUS=started" "$SANDBOX"/race6-*.out 2>/dev/null | wc -l | tr -d ' ')
TESTS_RUN=$((TESTS_RUN + 1))
[[ "$STARTED6" == "1" ]] && pass "without flock: exactly one of 4 concurrent callers started the server" \
  || fail "without flock: exactly one of 4 concurrent callers started the server" "STATUS=started appeared $STARTED6 times"
REUSED6=$(grep -l "STATUS=reused" "$SANDBOX"/race6-*.out 2>/dev/null | wc -l | tr -d ' ')
assert_eq "$REUSED6" "3" "without flock: the other three reused it"

# ─── 4. Unreachable — no dev-server available ──────────────────────────
section "Unreachable (no dev script)"

P3="$SANDBOX/proj3"
mkdir -p "$P3/.claude"
echo "no package.json here" > "$P3/README.md"
OUT4=$(with_timeout 10 bash "$SCRIPT" "$PORT3" "$P3")
RC4=$?
assert_eq "$RC4" "1" "no dev server available exits 1"
assert_contains "$OUT4" "STATUS=unreachable" "reports STATUS=unreachable"

# ─── 5. Port resolution from CLAUDE.md ─────────────────────────────────
section "Port from CLAUDE.md"

P4="$SANDBOX/proj4"
mkdir -p "$P4/.claude"
cat > "$P4/CLAUDE.md" <<EOF
## Project Type
Frontend: Next.js, port $PORT4
EOF
OUT5=$(with_timeout 10 bash "$SCRIPT" "" "$P4")
assert_contains "$OUT5" "PORT=$PORT4" "port parsed from CLAUDE.md's Frontend: line"
assert_contains "$OUT5" "STATUS=unreachable" "no package.json here either — still unreachable, not a crash"

# ─── 6. Already-reachable-but-untracked server is reused, not restarted ─
section "Untracked external server"

P5=$(toy_project proj5 "$PORT5")
# Start the toy server directly (bypassing the script) to simulate a server
# the user started by hand outside this script's tracking.
( cd "$P5" && node -e "require('http').createServer((req,res)=>res.end('ok')).listen($PORT5)" \
    > /dev/null 2>&1 & )
_ext_wait=0
while [ "$_ext_wait" -lt 30 ]; do
  curl -sf -o /dev/null --max-time 1 "http://localhost:$PORT5" 2>/dev/null && break
  sleep 0.2
  _ext_wait=$((_ext_wait + 1))
done
OUT6=$(with_timeout 10 bash "$SCRIPT" "$PORT5" "$P5")
_ext_pid=$(pgrep -f "listen\($PORT5\)" 2>/dev/null | head -1)
[[ -n "$_ext_pid" ]] && _SPAWNED_PIDS+=("$_ext_pid")
assert_contains "$OUT6" "STATUS=reused" "untracked-but-reachable server is reused, not restarted"

# ─── 7. A host without setsid (macOS) ──────────────────────────────────
# The script started the server with `exec setsid`, and macOS has no setsid:
# no server ever started there. It now falls back to perl's setsid(2), and
# with no perl either it starts the server in its caller's session.
section "No setsid"

NOSETSID="$SANDBOX/nosetsid-bin"
path_without setsid "$NOSETSID"
P7=$(toy_project proj7 "$PORT7")
OUT7=$(with_timeout 40 env PATH="$NOSETSID" bash "$SCRIPT" "$PORT7" "$P7")
RC7=$?
track_state_pid "$P7"
assert_eq "$RC7" "0" "without setsid: the cold start exits 0"
assert_contains "$OUT7" "STATUS=started" "without setsid: the server is started"
PID7=$(sed -n 's/.*STATUS=started PID=\([0-9][0-9]*\).*/\1/p' <<< "$OUT7")
assert_eq "$(ps -o pgid= -p "${PID7:-0}" 2>/dev/null | tr -d ' ')" "${PID7:-none}" \
  "without setsid: the server leads a process group of its own (perl's setsid)"

NODETACH="$SANDBOX/nodetach-bin"
path_without setsid "$NODETACH"
rm -f "$NODETACH/perl"
P8=$(toy_project proj8 "$PORT8")
OUT8=$(with_timeout 40 env PATH="$NODETACH" bash "$SCRIPT" "$PORT8" "$P8")
RC8=$?
track_state_pid "$P8"
assert_eq "$RC8" "0" "without setsid or perl: the cold start exits 0"
assert_contains "$OUT8" "STATUS=started" "without setsid or perl: the server is still started"

# ─── Summary ─────────────────────────────────────────────────────────
echo ""
echo -e "${YELLOW}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "  Ran: $TESTS_RUN  ${GREEN}Passed: $TESTS_PASSED${NC}  ${RED}Failed: $TESTS_FAILED${NC}"
[[ "$TESTS_FAILED" -eq 0 ]] && { echo -e "  ${GREEN}ALL PASSED${NC}"; exit 0; } || { echo -e "  ${RED}FAILURES${NC}"; exit 1; }
