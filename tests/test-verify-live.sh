#!/usr/bin/env bash
# test-verify-live.sh — Tests for configs/scripts/verify-live.sh
#   (read-only proof of what a running process loaded: cwd, HEAD, start time
#   against the checkout and the build, environment, container image, and a
#   served marker)
#
# Every process check runs against a real throwaway process (`sleep` started
# in a fixture git checkout with a known environment), and every URL check
# against a local HTTP server on 127.0.0.1. systemctl, pm2 and docker are
# shims on PATH that print the shapes the real tools print and point at that
# throwaway process, so the parsing is exercised without a service manager.
#
# Runs under bash 3.2 (macOS /bin/bash) as well as 5.x. Off Linux the real
# process suites print SKIP. A procfs fixture covers the empty verdicts.
#
# The last suite removes each guard of the script in turn and requires this
# suite to go red, with a no-op control that must stay green. A mutation whose
# anchor no longer matches is a failure, not a skip.
#
# Usage:
#   bash tests/test-verify-live.sh
# Internal (the mutation suite sets these for each mutant run):
#   VL_SCRIPT=<path>   test this copy instead of the repository's script
#   VL_MUTANT=1        stop at the first failure; skip the mutation suite

set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VL="${VL_SCRIPT:-$REPO_ROOT/configs/scripts/verify-live.sh}"
VL_MUTANT="${VL_MUTANT:-}"

# ─── Test framework (mirrors tests/test-ask-while-live.sh) ───────────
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
  [[ -n "$VL_MUTANT" ]] && exit 1
  return 0
}
section() { echo ""; echo -e "${YELLOW}━━━ $1 ━━━${NC}"; }
check() {  # check MSG RESULT(0 = ok) [DETAIL]
  TESTS_RUN=$((TESTS_RUN + 1))
  if [[ "$2" -eq 0 ]]; then pass "$1"; else fail "$1" "${3:-}"; fi
}

# ─── Sandbox ─────────────────────────────────────────────────────────

SANDBOX="$(mktemp -d /tmp/clade-test-verify-live-XXXXXX)"
case "$SANDBOX" in
  /tmp/clade-test-verify-live-*) : ;;
  *) echo "FATAL: sandbox '$SANDBOX' not under /tmp — aborting"; exit 1 ;;
esac
SANDBOX="$(cd "$SANDBOX" && pwd -P)"
BG_PIDS=""
cleanup() {
  local p
  for p in $BG_PIDS; do kill "$p" 2>/dev/null; done
  chmod -R u+rwx "$SANDBOX" 2>/dev/null; rm -rf "$SANDBOX"
}
trap cleanup EXIT

# A test must not reach this machine's own git config, hooks or proxies.
export HOME="$SANDBOX/home"
mkdir -p "$HOME"
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@example.invalid GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@example.invalid
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY all_proxy ALL_PROXY 2>/dev/null

PAST=1600000000                      # 2020-09-13
FUTURE=$(( $(date +%s) + 3600 ))     # an hour after every fixture process started

# run_vl ARGS... — sets OUT and RC.
run_vl() { OUT=$(bash "$VL" "$@" 2>&1); RC=$?; }

# expect DESC WANT_RC [MUST_CONTAIN] [MUST_NOT_CONTAIN]
expect() {
  local desc="$1" want="$2" has="${3:-}" hasnt="${4:-}" bad=0 why=""
  if [[ "$RC" -ne "$want" ]]; then bad=1; why="rc=$RC, want $want"; fi
  # With pipefail, grep -q can close a pipe on a match and make its writer
  # fail with SIGPIPE. Match the captured output directly.
  if [[ -n "$has" && "$OUT" != *"$has"* ]]; then bad=1; why="$why; missing '$has'"; fi
  if [[ -n "$hasnt" && "$OUT" == *"$hasnt"* ]]; then bad=1; why="$why; must not contain '$hasnt'"; fi
  check "$desc" "$bad" "$why | $(printf '%s\n' "$OUT" | tail -4 | tr '\n' '|')"
}

# new_repo DIR — a git checkout whose commit AND reflog are in the past.
new_repo() {
  mkdir -p "$1"
  git -C "$1" init -q
  echo "v1" > "$1/app.txt"
  git -C "$1" add app.txt
  GIT_COMMITTER_DATE="@$PAST +0000" GIT_AUTHOR_DATE="@$PAST +0000" \
    git -C "$1" -c commit.gpgsign=false commit -q -m init
  touch -d "@$PAST" "$1/.git/logs/HEAD"
}

# start_proc DIR [ENV=VAL...] — a sleep whose cwd is DIR; sets PROC_PID once
# /proc shows it running `sleep` there (so the exec has happened). Not called
# in $(...): a subshell would lose BG_PIDS, and cleanup would leak the sleep.
start_proc() {
  local dir="$1" pid i
  shift
  (cd "$dir" && exec env "$@" sleep 300) >/dev/null 2>&1 &
  pid=$!
  BG_PIDS="$BG_PIDS $pid"
  PROC_PID=$pid
  i=0
  while [[ "$i" -lt 50 ]]; do
    [[ "$(readlink "/proc/$pid/cwd" 2>/dev/null)" == "$dir" ]] && [[ "$(cat "/proc/$pid/comm" 2>/dev/null)" == "sleep" ]] && break
    sleep 0.1; i=$((i + 1))
  done
}

HAVE_PROC=""
[[ -r /proc/self/stat ]] && HAVE_PROC=1

# Service-manager shims: they print what the real tools print, pointing at the
# fixture processes, and shadow any real systemctl, pm2 or docker.
SHIMS="$SANDBOX/shims"; mkdir -p "$SHIMS"
export SHIM_LOG="$SANDBOX/shim.log"
cat > "$SHIMS/systemctl" <<'SH'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "$SHIM_LOG"
printf 'LoadState=%s\nActiveState=%s\nSubState=%s\nMainPID=%s\nWorkingDirectory=%s\n' \
  "${FAKE_LOAD:-loaded}" "${FAKE_ACTIVE:-active}" "${FAKE_SUB:-running}" "${FAKE_MAINPID:-0}" "${FAKE_WD:-}"
SH
cat > "$SHIMS/pm2" <<'SH'
#!/usr/bin/env bash
cat "$FAKE_PM2_JSON"
SH
cat > "$SHIMS/docker" <<'SH'
#!/usr/bin/env bash
case "$1" in
  inspect) if [ -f "${FAKE_DOCKER_JSON:-}" ]; then cat "$FAKE_DOCKER_JSON"; else echo "Error: No such object: $3" >&2; exit 1; fi ;;
  image) if [ -n "${FAKE_IMAGE_ID:-}" ]; then echo "$FAKE_IMAGE_ID"; else echo "Error: No such image" >&2; exit 1; fi ;;
  *) exit 2 ;;
esac
SH
chmod +x "$SHIMS"/*
export PATH="$SHIMS:$PATH"

# ─── Suite 0: the deploy skill runs it ───────────────────────────────
section "internal-deploy Mode B requires verify-live"

DEPLOY_PROMPT="${VL_DEPLOY_PROMPT:-$REPO_ROOT/configs/skills/internal-deploy/prompt.md}"
MODE_B=$(awk '/^## Mode B/{on=1; next} /^## /{on=0} on' "$DEPLOY_PROMPT" 2>/dev/null)
check "Mode B has a required step that runs ~/.claude/scripts/verify-live.sh" \
  "$(grep -qF 'bash ~/.claude/scripts/verify-live.sh' <<< "$MODE_B" \
     && grep -qF '(required)' <<< "$MODE_B"; echo $?)" "not found in the Mode B section of $DEPLOY_PROMPT"
check "the script that step names is in configs/scripts and executable" \
  "$([[ -x "$REPO_ROOT/configs/scripts/verify-live.sh" ]]; echo $?)"
check "Mode B says exit 3 never counts as a pass" \
  "$(grep -q 'Exit 3 never *counts as a pass' <<< "${MODE_B//$'\n'/ }"; echo $?)"

# ─── Suite 1: usage ──────────────────────────────────────────────────
section "Usage errors exit 2"

run_vl;                                   expect "no target and no --url"            2 "nothing to verify"
run_vl --pid 1 --unit x;                  expect "two targets"                       2 "give one of"
run_vl --url http://127.0.0.1:1/ --marker; expect "--marker without a value"          2 "needs a value"
run_vl --pid 1 --marker m;                expect "--marker without --url"            2 "--marker needs --url"
run_vl --pid 1 --expect-sha xyz1234;      expect "--expect-sha that is not hex"      2 "must be hex"
run_vl --pid 1 --expect-sha abc;          expect "--expect-sha shorter than 7"       2 "7-40"
run_vl --pid abc;                         expect "--pid that is not a number"        2 "must be a number"
run_vl --pid 1 --env 'BAD-KEY';           expect "an env key with a dash"            2 "bad env key"
run_vl --pm2 -x;                          expect "a target name starting with '-'"   2 "cannot start with"
run_vl --url http://127.0.0.1:1/ --env A; expect "--env with no target"              2 "--env needs a target"
run_vl --help;                            expect "--help prints usage, exit 0"       0 "--expect-sha SHA"

# The first line must count even if the rest cannot fit in a pipe. Check
# both directions: losing an early forbidden match could hide a leaked value.
if [[ -z "$VL_MUTANT" ]]; then
  printf -v OUT 'first line\n%524288s\n1\n2\n3\n4' ''
  RC=0
  expect "a required match before a long tail" 0 "first line"
  probe=$(VL_MUTANT=1 expect "forbidden" 0 "" "first line")
  probe_rc=$?
  [[ "$probe_rc" -eq 1 && "$probe" == *"must not contain 'first line'"* ]]
  check "a forbidden match before a long tail" "$?" "$probe"
fi

# ─── Suite 2: NOT SUPPORTED off Linux ────────────────────────────────
section "No procfs: NOT SUPPORTED, never a pass"

VERIFY_LIVE_PROC="$SANDBOX/no-proc" run_vl --pid $$
expect "--pid without procfs says NOT SUPPORTED, exit 3" 3 "NOT SUPPORTED"
VERIFY_LIVE_PROC="$SANDBOX/no-proc" run_vl --pm2 web
expect "--pm2 without procfs says NOT SUPPORTED, exit 3" 3 "NOT SUPPORTED"

# ─── Suite 3: URL and marker ─────────────────────────────────────────
section "URL: transport, status, marker"

WWW="$SANDBOX/www"; mkdir -p "$WWW"
echo '<html><body>build-marker-7f3a</body></html>' > "$WWW/index.html"
cat > "$SANDBOX/server.py" <<'PY'
import http.server, os, sys
os.chdir(sys.argv[1])
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
tmp = sys.argv[2] + ".tmp"
with open(tmp, "w") as fh:
    fh.write(str(srv.server_address[1]))
os.rename(tmp, sys.argv[2])
srv.serve_forever()
PY
python3 "$SANDBOX/server.py" "$WWW" "$SANDBOX/port" >/dev/null 2>&1 &
BG_PIDS="$BG_PIDS $!"
i=0; while [[ ! -s "$SANDBOX/port" && "$i" -lt 100 ]]; do sleep 0.1; i=$((i + 1)); done
PORT=$(cat "$SANDBOX/port" 2>/dev/null)
BASE="http://127.0.0.1:$PORT"

run_vl --url "$BASE/" --marker build-marker-7f3a
expect "served body with the marker: LIVE, exit 0" 0 "served body contains the marker"
run_vl --url "$BASE/" --marker build-marker-NEW
expect "served body without the marker: MISMATCH, exit 1" 1 "does not contain the marker"
run_vl --url "$BASE/missing.html"
expect "HTTP 404: MISMATCH, exit 1" 1 "answered HTTP 404"
run_vl --url "http://127.0.0.1:1/" --timeout 5
expect "connection refused: MISMATCH naming the curl failure, exit 1" 1 "curl exit"

# ─── Process suites (Linux /proc) ────────────────────────────────────
if [[ -z "$HAVE_PROC" ]]; then
  echo "  SKIP process suites: no /proc on this system"
  # The two verdict mutations run everywhere. Give them a process with a
  # readable start time and a cwd outside git, then add a missing artifact.
  STUB="$SANDBOX/proc"
  mkdir -p "$STUB/42" "$SANDBOX/plain"
  ln -s 42 "$STUB/self"
  ln -s "$SANDBOX/plain" "$STUB/42/cwd"
  echo "btime $PAST" > "$STUB/stat"
  { printf '42 (fixture) S'; printf ' %d' {4..22}; printf '\n'; } > "$STUB/42/stat"
  VERIFY_LIVE_PROC="$STUB" run_vl --pid 42
  expect "nothing checkable (no git, no workdir): NOTHING CHECKED, exit 3" 3 "NOTHING CHECKED"
  # One successful check keeps NOTHING CHECKED from masking a lost UNVERIFIED.
  VERIFY_LIVE_PROC="$STUB" run_vl --pid 42 --workdir "$SANDBOX/plain" --artifact "$SANDBOX/does-not-exist"
  expect "a missing artifact: UNVERIFIED, exit 3" 3 "does not exist"
else

APP="$SANDBOX/app"; new_repo "$APP"
HEAD_SHA=$(git -C "$APP" rev-parse HEAD)
start_proc "$APP" FOO=bar-secret-value EMPTYV=; P=$PROC_PID

# ─── Suite 4: --pid basics ───────────────────────────────────────────
section "--pid: cwd, HEAD, checkout timing"

run_vl --pid "$P" --workdir "$APP" --expect-sha "${HEAD_SHA:0:12}"
expect "right cwd and commit: LIVE, exit 0" 0 "verdict: LIVE"
expect "  … and the cwd check passed" 0 "cwd matches the expected directory"
expect "  … and the commit check passed" 0 "HEAD matches the expected commit"
run_vl --pid "$P" --expect-sha 0000000
expect "wrong commit: MISMATCH, exit 1" 1 "is not the expected commit 0000000"
mkdir -p "$SANDBOX/other"
run_vl --pid "$P" --workdir "$SANDBOX/other"
expect "a different directory: MISMATCH, exit 1" 1 "is not the expected directory"
ln -s "$APP" "$SANDBOX/app-link"
run_vl --pid "$P" --workdir "$SANDBOX/app-link"
expect "a symlink to the cwd counts as the cwd" 0 "cwd matches the expected directory"

touch -d "@$FUTURE" "$APP/.git/logs/HEAD"
run_vl --pid "$P"
expect "checkout moved (reflog) after the process started: MISMATCH" 1 "after the process started"
touch -d "@$PAST" "$APP/.git/logs/HEAD"

APP2="$SANDBOX/app2"; new_repo "$APP2"
start_proc "$APP2"; P2=$PROC_PID
echo v2 > "$APP2/app.txt"
GIT_COMMITTER_DATE="@$FUTURE +0000" git -C "$APP2" -c commit.gpgsign=false commit -qam v2
touch -d "@$PAST" "$APP2/.git/logs/HEAD"
run_vl --pid "$P2"
expect "HEAD committed after the process started: MISMATCH" 1 "running code older than HEAD"

start_proc "$APP"; DEAD=$PROC_PID; kill "$DEAD" 2>/dev/null; wait "$DEAD" 2>/dev/null
run_vl --pid "$DEAD"
expect "a pid that is not running: MISMATCH, exit 1" 1 "is not running"

PLAIN="$SANDBOX/plain"; mkdir -p "$PLAIN"
start_proc "$PLAIN"; P3=$PROC_PID
run_vl --pid "$P3"
expect "nothing checkable (no git, no workdir): NOTHING CHECKED, exit 3" 3 "NOTHING CHECKED"
run_vl --pid "$P3" --expect-sha abcdef1
expect "--expect-sha outside a git checkout: UNVERIFIED, exit 3" 3 "not a readable git checkout"

GONE="$SANDBOX/gone"; mkdir -p "$GONE"
start_proc "$GONE"; P4=$PROC_PID; rmdir "$GONE"
run_vl --pid "$P4"
expect "cwd deleted under the process: MISMATCH, exit 1" 1 "its cwd was deleted"

mkdir -p "$SANDBOX/bin2"
cp "$(command -v sleep)" "$SANDBOX/bin2/sleep"
(cd "$PLAIN" && exec "$SANDBOX/bin2/sleep" 300) >/dev/null 2>&1 &
P5=$!; BG_PIDS="$BG_PIDS $P5"
i=0; while [[ "$(readlink "/proc/$P5/exe" 2>/dev/null)" != "$SANDBOX/bin2/sleep" && "$i" -lt 50 ]]; do sleep 0.1; i=$((i + 1)); done
rm -f "$SANDBOX/bin2/sleep"
run_vl --pid "$P5" --workdir "$PLAIN"
expect "executable replaced on disk: MISMATCH, exit 1" 1 "runs an executable replaced on disk"

# ─── Suite 5: build artifacts ────────────────────────────────────────
section "Build output against process start"

touch -d "@$FUTURE" "$SANDBOX/new.bin"; touch -d "@$PAST" "$SANDBOX/old.bin"
run_vl --pid "$P" --artifact "$SANDBOX/new.bin"
expect "a build newer than the process: MISMATCH" 1 "running code older than the last build"
run_vl --pid "$P" --artifact "$SANDBOX/old.bin"
expect "a build older than the process: LIVE" 0 "is older than the process"
mkdir -p "$SANDBOX/out/sub" "$SANDBOX/out/node_modules/x"
touch -d "@$PAST" "$SANDBOX/out/a.js"; touch -d "@$FUTURE" "$SANDBOX/out/sub/b.js"
run_vl --pid "$P" --artifact "$SANDBOX/out"
expect "a directory: its newest file decides (nested)" 1 "sub/b.js"
touch -d "@$PAST" "$SANDBOX/out/sub/b.js"; touch -d "@$FUTURE" "$SANDBOX/out/node_modules/x/c.js"
run_vl --pid "$P" --artifact "$SANDBOX/out"
expect "node_modules inside a build dir is not the build" 0 "is older than the process"
run_vl --pid "$P" --artifact "$SANDBOX/does-not-exist"
expect "a missing artifact: UNVERIFIED, exit 3" 3 "does not exist"
mkdir -p "$APP/dist"; touch -d "@$FUTURE" "$APP/dist/bundle.js"
run_vl --pid "$P"
expect "dist/ in the cwd is checked without --artifact" 1 "(auto-detected)"
rm -rf "$APP/dist"

# ─── Suite 6: environment ────────────────────────────────────────────
section "Environment of the running process"

run_vl --pid "$P" --env FOO
expect "a set key passes, value hidden" 0 "env FOO: set" "bar-secret-value"
run_vl --pid "$P" --env FOO --show-values
expect "--show-values prints the value" 0 "bar-secret-value"
run_vl --pid "$P" --env FOO=bar-secret-value
expect "KEY=VAL that matches passes" 0 "equals the expected value"
run_vl --pid "$P" --env FOO=other
expect "KEY=VAL that differs: MISMATCH, value hidden" 1 "differs from the expected value" "bar-secret-value"
run_vl --pid "$P" --env FOO=other --show-values
expect "  … and --show-values names both" 1 "set to 'bar-secret-value', expected 'other'"
run_vl --pid "$P" --env NOT_THERE_KEY
expect "an unset key: MISMATCH" 1 "env NOT_THERE_KEY: unset"
run_vl --pid "$P" --env EMPTYV,FOO
expect "a key set to the empty string counts as set" 0 "env EMPTYV: set"
GLOBD="$SANDBOX/globdir"; mkdir -p "$GLOBD"; : > "$GLOBD/FOO=bar-secret-value"
OUT=$(cd "$GLOBD" && bash "$VL" --pid "$P" --env 'FOO=*' 2>&1); RC=$?
expect "an expected value with '*' is literal, not a filename glob" 1 "differs from the expected value"

# ─── Suite 7: systemd (shim) ─────────────────────────────────────────
section "--unit through a systemctl shim"


export FAKE_MAINPID="$P" FAKE_WD="-$APP"
run_vl --unit web.service --expect-sha "$HEAD_SHA"
expect "active unit in its WorkingDirectory ('-' prefix stripped): LIVE" 0 "cwd matches the expected directory"
export FAKE_WD="$SANDBOX/other"
run_vl --unit web.service
expect "unit WorkingDirectory differs from the process cwd: MISMATCH" 1 "is not the expected directory"
export FAKE_WD="$APP" FAKE_ACTIVE=failed FAKE_SUB=failed
run_vl --unit web.service
expect "a failed unit: MISMATCH" 1 "unit is failed (failed), not active"
export FAKE_ACTIVE=active FAKE_SUB=running FAKE_MAINPID=0
run_vl --unit web.service
expect "MainPID 0: MISMATCH" 1 "has no main PID"
export FAKE_MAINPID="$P" FAKE_LOAD=not-found
run_vl --unit web.service
expect "a unit that does not exist: MISMATCH" 1 "is not loaded"
export FAKE_LOAD=loaded
: > "$SHIM_LOG"
run_vl --unit web.service --user
check "--user reaches systemctl" "$(grep -q -- '--user show' "$SHIM_LOG"; echo $?)" "$(cat "$SHIM_LOG")"

# ─── Suite 8: pm2 (shim) ─────────────────────────────────────────────
section "--pm2 through a pm2 shim"

pm2_json() {  # NAME STATUS PID — one pm2 jlist app, a secret in its env
  printf '{"name":"%s","pid":%s,"pm_id":%s,"pm2_env":{"status":"%s","pm_cwd":"%s","SECRET_TOKEN":"pm2-secret-xyz"}}' \
    "$1" "$3" "${4:-0}" "$2" "$APP"
}
export FAKE_PM2_JSON="$SANDBOX/pm2.json"
{ echo ">>>> In-memory PM2 is out-of-date"; echo "[$(pm2_json web online "$P")]"; } > "$FAKE_PM2_JSON"
run_vl --pm2 web --env FOO
expect "online pm2 app in pm_cwd: LIVE, no pm2_env leaked" 0 "cwd matches the expected directory" "pm2-secret-xyz"
echo "[$(pm2_json web online "$P" 0),$(pm2_json web stopped null 1)]" > "$FAKE_PM2_JSON"
run_vl --pm2 web
expect "one of two instances stopped: MISMATCH" 1 "pm2 id 1 is stopped, not online"
run_vl --pm2 api
expect "no pm2 app of that name: MISMATCH" 1 "no pm2 process is named api"
{ echo "[PM2] Spawning PM2 daemon with pm2_home=/x"; echo "[PM2][WARN] notice [1]"; echo "[$(pm2_json web online "$P")]"; } > "$FAKE_PM2_JSON"
run_vl --pm2 web
expect "pm2 notices starting with '[PM2]' before the list are skipped" 0 "cwd matches the expected directory"
echo "not json" > "$FAKE_PM2_JSON"
run_vl --pm2 web
expect "unreadable pm2 jlist: UNVERIFIED" 3 "did not return a JSON list"

fi  # HAVE_PROC

# ─── Suite 9: docker (shim) ──────────────────────────────────────────
section "--container through a docker shim"

docker_json() {  # STATUS IMAGE_ID REVISION_LABEL
  local labels='null'
  [[ -n "$3" ]] && labels="{\"org.opencontainers.image.revision\":\"$3\"}"
  printf '[{"State":{"Status":"%s","Pid":4242,"StartedAt":"2026-01-01T00:00:00.123456789Z"},"Image":"%s","Config":{"Image":"app:latest","Env":["PATH=/usr/bin","API_KEY=docker-secret-abc"],"Labels":%s}}]\n' \
    "$1" "$2" "$labels"
}
export FAKE_DOCKER_JSON="$SANDBOX/docker.json"
docker_json running sha256:aaa1 abcdef1234567 > "$FAKE_DOCKER_JSON"
export FAKE_IMAGE_ID=sha256:aaa1
run_vl --container app --expect-sha abcdef1 --env API_KEY
expect "container on the current image and revision: LIVE, no value leaked" 0 "runs the image app:latest points at now" "docker-secret-abc"
export FAKE_IMAGE_ID=sha256:bbb2
run_vl --container app
expect "image rebuilt, container not recreated: MISMATCH" 1 "was not recreated after the rebuild"
export FAKE_IMAGE_ID=sha256:aaa1
run_vl --container app --expect-sha 1111111
expect "revision label differs: MISMATCH" 1 "is not the expected commit 1111111"
run_vl --container app --env MISSING_KEY
expect "env from docker inspect, unset key: MISMATCH" 1 "env MISSING_KEY: unset"
# A day after the fixed container start, also on systems without GNU touch.
TZ=UTC0 touch -t 202601020000 "$SANDBOX/rebuilt.bin"
run_vl --container app --artifact "$SANDBOX/rebuilt.bin"
expect "a build newer than the container start: MISMATCH" 1 "running code older than the last build"
docker_json running sha256:aaa1 "" > "$FAKE_DOCKER_JSON"
run_vl --container app --expect-sha abcdef1
expect "no revision label: UNVERIFIED" 3 "no org.opencontainers.image.revision label"
docker_json exited sha256:aaa1 "" > "$FAKE_DOCKER_JSON"
run_vl --container app
expect "an exited container: MISMATCH" 1 "container is exited, not running"
rm -f "$FAKE_DOCKER_JSON"
run_vl --container app
expect "no such container: MISMATCH" 1 "no container named app"

# ─── Suite 10: mutations ─────────────────────────────────────────────
#
# Each entry edits ONE guard out of a copy of verify-live.sh, runs this suite
# against the copy, and requires it to go red. The first is the negative
# control: a no-op edit must leave the suite green, or red proves nothing.

if [[ -z "$VL_MUTANT" ]]; then
section "Mutations: removing each guard turns this suite red"

MUT_DIR="$SANDBOX/mutants"; mkdir -p "$MUT_DIR"
MUT_NAMES=(); MUT_FILES=(); MUT_EXPECT=()
NMUT=0

# mutation EXPECT NAME ANCHOR REPLACEMENT — literal text, exactly one match.
# EXPECT is green for the control, otherwise the first assertion that must
# fail. A timeout, crash or unrelated failure proves nothing about a guard.
mutation() {
  local out="$MUT_DIR/m$NMUT.sh"
  if ! VL_A="$3" VL_R="$4" awk '
      { buf = buf (NR > 1 ? "\n" : "") $0 }
      END {
        a = ENVIRON["VL_A"]; r = ENVIRON["VL_R"]; s = buf; out = ""; n = 0
        while ((i = index(s, a)) > 0) { out = out substr(s, 1, i - 1) r; s = substr(s, i + length(a)); n++ }
        if (n != 1) exit 3
        printf "%s\n", out s
      }' "$VL" > "$out"; then
    TESTS_RUN=$((TESTS_RUN + 1))
    fail "mutation '$2': its anchor no longer matches verify-live.sh exactly once"
    return 0
  fi
  MUT_NAMES[NMUT]="$2"; MUT_FILES[NMUT]="$out"; MUT_EXPECT[NMUT]="$1"
  NMUT=$((NMUT + 1))
}

mutation green "no-op control (a comment reworded)" \
  '# A rebuilt image does not reach' '# A rebuilt image  does not reach'
mutation "--pid without procfs says NOT SUPPORTED, exit 3" "the procfs NOT SUPPORTED gate" \
  'if [ ! -r "$PROC/self/stat" ]; then' 'if false; then'
mutation "connection refused: MISMATCH naming the curl failure, exit 1" "the URL transport-failure check" \
  'if [ "$rc" -ne 0 ]; then' 'if false; then'
mutation "HTTP 404: MISMATCH, exit 1" "the HTTP status check" \
  '[123]??) pass "GET' '*) pass "GET'
mutation "served body without the marker: MISMATCH, exit 1" "the marker check" \
  'if grep -qF -- "$MARKER" "$TMPD/body"; then' 'if true; then'
mutation "a missing artifact: UNVERIFIED, exit 3" "UNVERIFIED is not a pass" \
  'elif [ "$N_UNVERIFIED" -gt 0 ]; then' 'elif false; then'
mutation "nothing checkable (no git, no workdir): NOTHING CHECKED, exit 3" "NOTHING CHECKED is not a pass" \
  'elif [ "$N_PASS" -eq 0 ]; then' 'elif false; then'

if [[ -n "$HAVE_PROC" ]]; then
mutation "a pid that is not running: MISMATCH, exit 1" "the not-running pid check" \
  'if [ ! -d "$PROC/$pid" ]; then' 'if false; then'
mutation "a different directory: MISMATCH, exit 1" "the cwd comparison" \
  'if [ "$cwd" = "$wantp" ]; then' 'if true; then'
mutation "a symlink to the cwd counts as the cwd" "resolving --workdir to its physical path" \
  '&& pwd -P) || wantp=' '&& echo "$want_cwd") || wantp='
mutation "wrong commit: MISMATCH, exit 1" "the expected-commit comparison" \
  '"$SHA"*) pass "HEAD matches' '*) pass "HEAD matches'
mutation "checkout moved (reflog) after the process started: MISMATCH" "the reflog (checkout moved) time" \
  '[ "${moved:-0}" -gt "$newest" ] && newest=$moved' ':'
mutation "HEAD committed after the process started: MISMATCH" "the HEAD commit time" \
  'newest=${ct:-0};' 'newest=0;'
mutation "a build newer than the process: MISMATCH" "the build-newer-than-process check" \
  'if [ "$t" -gt $((start + SLACK)) ]; then' 'if false; then'
mutation "node_modules inside a build dir is not the build" "pruning node_modules from a build dir" \
  '\( -name .git -o -name node_modules \) -prune -o -type f -printf' '-type f -printf'
mutation "dist/ in the cwd is checked without --artifact" "auto-detecting dist/ in the cwd" \
  'for p in "$cwd/.next/BUILD_ID" "$cwd/dist" "$cwd/build"; do' 'for p in "$cwd/.next/BUILD_ID"; do'
mutation "executable replaced on disk: MISMATCH, exit 1" "the deleted-executable check" \
  '*" (deleted)") mismatch "pid $pid runs' '*" (never)") mismatch "pid $pid runs'
mutation "cwd deleted under the process: MISMATCH, exit 1" "the deleted-cwd check" \
  '*" (deleted)") mismatch "pid $pid: its cwd' '*" (never)") mismatch "pid $pid: its cwd'
mutation "an unset key: MISMATCH" "the unset-env check" \
  'if ! line=$(grep -m1 "^$key=" "$dump" 2>/dev/null); then' 'if ! line=$(grep -m1 "^$key=" "$dump" 2>/dev/null; true); then'
mutation "an expected value with '*' is literal, not a filename glob" "disabling pathname expansion (set -f)" \
  'set -f' ':'
mutation "pm2 notices starting with '[PM2]' before the list are skipped" "skipping pm2 notices that start with '['" \
  'pos = text.find("[", pos + 1)' 'break'
mutation "KEY=VAL that differs: MISMATCH, value hidden" "the env value comparison" \
  'if [ "$have" = "$want" ]; then' 'if true; then'
mutation "KEY=VAL that differs: MISMATCH, value hidden" "hiding a differing value without --show-values" \
  'elif [ -n "$SHOW_VALUES" ]; then' 'elif true; then'
mutation "a set key passes, value hidden" "hiding a set value without --show-values" \
  'if [ -n "$SHOW_VALUES" ]; then pass' 'if true; then pass'
mutation "a unit that does not exist: MISMATCH" "the unit not-found check" \
  'if [ "$load" = "not-found" ]; then' 'if false; then'
mutation "a failed unit: MISMATCH" "the unit active check" \
  'if [ "$active" = "active" ]; then' 'if true; then'
mutation "MainPID 0: MISMATCH" "the unit MainPID 0 check" \
  "case \"\$pid\" in ''|0|*[!0-9]*) mismatch \"unit has" "case \"\$pid\" in ''|*[!0-9]*) mismatch \"unit has"
mutation "active unit in its WorkingDirectory ('-' prefix stripped): LIVE" "stripping systemd's '-' WorkingDirectory prefix" \
  "sed 's/^[-!+]*//'" "sed 's/^//'"
mutation "one of two instances stopped: MISMATCH" "the pm2 online check" \
  'if [ "$status" != "online" ]; then' 'if false; then'
mutation "no pm2 app of that name: MISMATCH" "the pm2 no-such-name check" \
  'if [ -z "$rows" ]; then' 'if false; then'
fi

mutation "image rebuilt, container not recreated: MISMATCH" "the container image comparison" \
  'if [ "$latest" = "$image" ]; then' 'if true; then'
mutation "revision label differs: MISMATCH" "the image revision-label comparison" \
  '"$SHA"*) pass "image revision' '*) pass "image revision'
mutation "an exited container: MISMATCH" "the container running check" \
  'if [ "$status" = "running" ]; then' 'if true; then'
mutation "env from docker inspect, unset key: MISMATCH" "the container env check" \
  '[ -n "$ENVS" ] && check_env "$TMPD/cenv"' ':'

VL_JOBS=$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 2)
[[ "$VL_JOBS" =~ ^[0-9]+$ && "$VL_JOBS" -ge 1 ]] || VL_JOBS=2
[[ "$VL_JOBS" -gt 8 ]] && VL_JOBS=8
VL_SELF="$REPO_ROOT/tests/test-verify-live.sh"

# shellcheck source=lib/with-timeout.sh
. "$REPO_ROOT/tests/lib/with-timeout.sh"
# with_timeout, not timeout: macOS ships none, and there a mutant ran unbounded.
run_mutant() {
  VL_MUTANT=1 VL_SCRIPT="${MUT_FILES[$1]}" with_timeout 180 bash "$VL_SELF" > "$MUT_DIR/m$1.log" 2>&1
}

# shellcheck source=lib/mutant-dispatch.sh
. "$REPO_ROOT/tests/lib/mutant-dispatch.sh"
mutants_run "$NMUT" "$VL_JOBS"

VL_I=0
while [[ "$VL_I" -lt "$NMUT" ]]; do
  VL_RC="${MUT_RCS[$VL_I]}"
  VL_LOG="$MUT_DIR/m$VL_I.log"
  VL_FIRST=$(grep -m1 '✗' "$VL_LOG" 2>/dev/null)
  VL_FIRST=${VL_FIRST#*✗* }
  VL_FIRST=${VL_FIRST%$'\033[0m'}
  TESTS_RUN=$((TESTS_RUN + 1))
  if [[ "${MUT_EXPECT[$VL_I]}" == "green" ]]; then
    if [[ "$VL_RC" -eq 0 ]]; then
      pass "control: ${MUT_NAMES[$VL_I]} leaves the suite green"
    else
      fail "control: ${MUT_NAMES[$VL_I]} leaves the suite green" "rc=$VL_RC, $(tail -2 "$VL_LOG")"
    fi
  elif [[ "$VL_RC" -eq 1 && "$VL_FIRST" == "${MUT_EXPECT[$VL_I]}" ]]; then
    pass "without ${MUT_NAMES[$VL_I]}: red — $VL_FIRST"
  elif [[ "$VL_RC" -ne 0 ]]; then
    fail "without ${MUT_NAMES[$VL_I]}: expected '${MUT_EXPECT[$VL_I]}'" "rc=$VL_RC, $(tail -2 "$VL_LOG")"
  else
    fail "without ${MUT_NAMES[$VL_I]}: the suite stayed GREEN" "this guard is claimed and not checked"
  fi
  VL_I=$((VL_I + 1))
done
fi

# ─── Summary ─────────────────────────────────────────────────────────

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
if [[ $TESTS_FAILED -eq 0 ]]; then
  echo -e "  ${GREEN}ALL PASSED${NC} ($TESTS_PASSED/$TESTS_RUN)"
else
  echo -e "  ${RED}$TESTS_FAILED FAILED${NC} / $TESTS_PASSED passed / $TESTS_RUN total"
fi
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

exit "$TESTS_FAILED"
