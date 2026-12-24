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
# below, cannot: two live sockets never hold one port.
# Until 2026-12-23 the kernel chose the ports (bind to 0), so they came from
# the range it also serves every outgoing connection from. A case starts its
# server up to minutes after the pick. A gate run on a busy host failed three
# checks of the race case and passed on rerun; holding that case's port with
# another socket gives the same three failures. The ports below lie under that
# range (by default Linux starts at 32768, macOS at 49152), where only a
# program that asks for a port by number takes one.
free_ports() {
  python3 -c 'import random, socket, sys
held = []
for port in random.sample(range(20000, 32768), 2000):
    if len(held) == int(sys.argv[1]):
        break
    s = socket.socket()
    try:
        s.bind(("", port))
    except OSError:
        continue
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
read -r PORT1 PORT2 PORT3 PORT4 PORT5 PORT6 PORT7 PORT8 PORT9 PORT10 < <(free_ports 10)
for _p in "$PORT1" "$PORT2" "$PORT3" "$PORT4" "$PORT5" "$PORT6" "$PORT7" "$PORT8" "$PORT9" "$PORT10"; do
  [[ "$_p" =~ ^[0-9]+$ ]] || { echo "FATAL: free_ports returned '$_p'"; exit 1; }
  [[ "$_p" -lt 32768 ]] || { echo "FATAL: port $_p is one the kernel hands to other programs"; exit 1; }
  need_free "$_p"
done
# Two cases on one port test each other's server, not the script.
_distinct=$(printf '%s\n' "$PORT1" "$PORT2" "$PORT3" "$PORT4" "$PORT5" "$PORT6" "$PORT7" "$PORT8" "$PORT9" "$PORT10" \
  | sort -u | wc -l | tr -d ' ')
[[ "$_distinct" == "10" ]] || {
  echo "FATAL: two cases got the same port: $PORT1 $PORT2 $PORT3 $PORT4 $PORT5 $PORT6 $PORT7 $PORT8 $PORT9 $PORT10"; exit 1; }

track_state_pid() {
  # Records the pid from a project's dev-server.json for cleanup.
  local dir="$1"
  local pid
  pid=$(jq -r '.pid // empty' "$dir/.claude/dev-server.json" 2>/dev/null)
  [[ -n "$pid" ]] && _SPAWNED_PIDS+=("$pid")
}

# toy_pids PORT: this user's processes running the toy server for PORT (the
# node listener and the shell npm starts it through). Fixed-string match, as in
# cleanup.
toy_pids() {
  ps -u "$(id -u)" -o pid=,args= | grep -F "listen(process.env.PORT||$1)" \
    | grep -vF 'grep' | awk '{print $1}'
}

# A start attempt opens dev-server.log with `>`, which truncates it. A marker
# appended before a call and still there after it means the call started
# nothing. (The toy server writes nothing once it listens, so the marker is
# not overwritten.) Unlike a time bound, this does not depend on host load.
mark_log() { echo "# marker $1" >> "$2/.claude/dev-server.log"; }
log_marked() { grep -qxF "# marker $1" "$2/.claude/dev-server.log" 2>/dev/null; }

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

# Until 2026-12-08 this call had 10 s and had to finish in 5. On a gate host
# at load ~113 it timed out at 10 s and passed on rerun: one probe of the
# server timed out and the script went down the start path. The script now
# waits for a server that holds its port, so the call gets the cold start's
# 40 s, and "no restart" is read from the log and state file, not the clock.
STATE1_BEFORE=$(cat "$P1/.claude/dev-server.json" 2>/dev/null)
PID1=$(jq -r '.pid // empty' "$P1/.claude/dev-server.json" 2>/dev/null)
mark_log reuse "$P1"
T0=$(date +%s)
OUT2=$(with_timeout 40 bash "$SCRIPT" "$PORT1" "$P1")
RC2=$?
ELAPSED_S=$(( $(date +%s) - T0 ))
assert_eq "$RC2" "0" "reuse exits 0"
assert_contains "$OUT2" "STATUS=reused PID=${PID1:-none}" "reports STATUS=reused with the recorded pid"
TESTS_RUN=$((TESTS_RUN + 1))
log_marked reuse "$P1" && pass "reuse attempted no restart (dev-server.log not reopened)" \
  || fail "reuse attempted no restart (dev-server.log not reopened)" "the marker is gone: a start opened the log"
assert_eq "$(cat "$P1/.claude/dev-server.json" 2>/dev/null)" "$STATE1_BEFORE" "reuse leaves the state file as it was"
TESTS_RUN=$((TESTS_RUN + 1))
# Only a call that spends the whole 30 s ready budget fails this, not load.
[[ "$ELAPSED_S" -lt 25 ]] && pass "reuse returns inside the ready budget: ${ELAPSED_S}s" \
  || fail "reuse returns inside the ready budget" "took ${ELAPSED_S}s"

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
FINAL=$(with_timeout 40 bash "$SCRIPT" "$PORT2" "$P2")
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
OUT6=$(with_timeout 40 bash "$SCRIPT" "$PORT5" "$P5")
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
# Twice on loaded gate hosts (2026-12-08/09) this start read unreachable and a
# rerun passed; 8 concurrent runs here never failed. Say what it saw.
if [[ "$RC8" != 0 ]]; then
  echo "    script said: $OUT8"
  echo "    dev-server.log: $(tail -c 600 "$P8/.claude/dev-server.log" 2>/dev/null | tr '\n' ' ')"
  echo "    load: $(cut -d' ' -f1-3 /proc/loadavg 2>/dev/null || uptime)"
fi
assert_contains "$OUT8" "STATUS=started" "without setsid or perl: the server is still started"

# ─── 8. A server that holds its port but does not answer ───────────────
# SIGSTOP stands in for a server that gets no CPU on a loaded host: the kernel
# still accepts the connection, and the request times out. Until 2026-12-08
# two such probes sent a reuse down the start path: a duplicate died on the
# port in use, and the call reported STATUS=started with its pid and wrote
# that dead pid into the state file.
section "Stalled server"

P9=$(toy_project proj9 "$PORT9")
OUT9=$(with_timeout 40 bash "$SCRIPT" "$PORT9" "$P9")
track_state_pid "$P9"
assert_contains "$OUT9" "STATUS=started" "stalled: the cold start starts the server"
PID9=$(jq -r '.pid // empty' "$P9/.claude/dev-server.json" 2>/dev/null)
STATE9_BEFORE=$(cat "$P9/.claude/dev-server.json" 2>/dev/null)
STALLED9=$(toy_pids "$PORT9" | tr '\n' ' ')
TESTS_RUN=$((TESTS_RUN + 1))
[[ -n "${STALLED9// /}" ]] && pass "stalled: found the toy server to stop" \
  || fail "stalled: found the toy server to stop" "no process serves $PORT9"

# Stopped for 6 s, longer than two 2 s probes, then resumed.
mark_log stall "$P9"
# shellcheck disable=SC2086  # a list of pids
kill -STOP $STALLED9 2>/dev/null
# shellcheck disable=SC2086
( sleep 6; kill -CONT $STALLED9 2>/dev/null ) &
_cont_pid=$!
OUT9B=$(with_timeout 40 bash "$SCRIPT" "$PORT9" "$P9")
RC9B=$?
wait "$_cont_pid" 2>/dev/null
assert_eq "$RC9B" "0" "stalled: the reuse call exits 0 once the server answers"
assert_contains "$OUT9B" "STATUS=reused PID=${PID9:-none}" "stalled: reports the recorded server as reused"
TESTS_RUN=$((TESTS_RUN + 1))
log_marked stall "$P9" && pass "stalled: no restart attempted (dev-server.log not reopened)" \
  || fail "stalled: no restart attempted (dev-server.log not reopened)" "the marker is gone: a start opened the log"
assert_eq "$(cat "$P9/.claude/dev-server.json" 2>/dev/null)" "$STATE9_BEFORE" "stalled: the state file still names the live server"

# Stopped for the whole wait: the port is held, so a start could not bind.
# The call gives up after CLADE_DEV_SERVER_WAIT seconds and starts nothing.
mark_log silent "$P9"
# shellcheck disable=SC2086
kill -STOP $STALLED9 2>/dev/null
OUT9C=$(with_timeout 40 env CLADE_DEV_SERVER_WAIT=3 bash "$SCRIPT" "$PORT9" "$P9")
RC9C=$?
# shellcheck disable=SC2086
kill -CONT $STALLED9 2>/dev/null
assert_eq "$RC9C" "1" "silent: a held port that never answers exits 1"
assert_contains "$OUT9C" "STATUS=unreachable" "silent: reports STATUS=unreachable"
TESTS_RUN=$((TESTS_RUN + 1))
log_marked silent "$P9" && pass "silent: no second server started on the held port" \
  || fail "silent: no second server started on the held port" "the marker is gone: a start opened the log"

# A probe that times out before it connects (curl itself starved of CPU)
# says nothing about the port, and must not make the call wait out the budget
# for a server that is not there. A curl that always times out unconnected:
SLOWCURL="$SANDBOX/slowcurl-bin"
mkdir -p "$SLOWCURL"
printf '#!/bin/sh\nprintf 0.000000\nexit 28\n' > "$SLOWCURL/curl"
chmod +x "$SLOWCURL/curl"
OUT9D=$(with_timeout 20 env PATH="$SLOWCURL:$PATH" CLADE_DEV_SERVER_WAIT=60 bash "$SCRIPT" "$PORT3" "$P3")
RC9D=$?
assert_eq "$RC9D" "1" "unconnected timeout: no wait, exits 1 at once"
assert_contains "$OUT9D" "STATUS=unreachable" "unconnected timeout: reports STATUS=unreachable"

# One such probe in front of a live server must not start a duplicate beside
# it. The old script probed twice before it took the start path; a single
# probe here reported STATUS=started with the pid of a duplicate that died on
# the port in use. A curl starved once, then the real one:
STARVE1="$SANDBOX/starve-once-bin"
mkdir -p "$STARVE1"
cat > "$STARVE1/curl" <<EOF
#!/bin/sh
if [ ! -e "$STARVE1/used" ]; then : > "$STARVE1/used"; printf 0.000000; exit 28; fi
exec $(printf '%q' "$(command -v curl)") "\$@"
EOF
chmod +x "$STARVE1/curl"
mark_log starved "$P9"
OUT9E=$(with_timeout 40 env PATH="$STARVE1:$PATH" bash "$SCRIPT" "$PORT9" "$P9")
assert_contains "$OUT9E" "STATUS=reused PID=${PID9:-none}" "starved once: the live server is reused"
TESTS_RUN=$((TESTS_RUN + 1))
log_marked starved "$P9" && pass "starved once: no duplicate started" \
  || fail "starved once: no duplicate started" "the marker is gone: a start opened the log"

# ─── 9. The start's wait reads its own result ─────────────────────────
# The wait loop broke on the first answer and then probed once more to decide;
# on a busy host that second probe timed out and a server that had just
# answered was reported STATUS=unreachable. This server answers its first
# request only, so a second probe always times out.
section "Answered once"

P10="$SANDBOX/proj10"
echo "$PORT10" >> "$SANDBOX/toy-ports"
mkdir -p "$P10/.claude"
cat > "$P10/package.json" <<EOF
{"name":"toy","scripts":{"dev":"node -e \\"let n=0;require('http').createServer((req,res)=>{if(n++===0)res.end('ok')}).listen(process.env.PORT||$PORT10)\\""}}
EOF
OUT10=$(with_timeout 40 bash "$SCRIPT" "$PORT10" "$P10")
RC10=$?
track_state_pid "$P10"
assert_eq "$RC10" "0" "answered once: the cold start exits 0"
assert_contains "$OUT10" "STATUS=started" "answered once: the start is reported as started"

# ─── Summary ─────────────────────────────────────────────────────────
echo ""
echo -e "${YELLOW}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "  Ran: $TESTS_RUN  ${GREEN}Passed: $TESTS_PASSED${NC}  ${RED}Failed: $TESTS_FAILED${NC}"
[[ "$TESTS_FAILED" -eq 0 ]] && { echo -e "  ${GREEN}ALL PASSED${NC}"; exit 0; } || { echo -e "  ${RED}FAILURES${NC}"; exit 1; }
