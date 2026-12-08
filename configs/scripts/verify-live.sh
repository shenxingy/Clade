#!/usr/bin/env bash
# verify-live.sh — prove what a RUNNING process loaded, not what the repo says.
#
# Why: across many repositories the most common way "deployed" was reported
# for work no user ever saw was a proxy standing in for the live system — a
# commit, a merge, a build, a "deploy success" line or a code default. The
# recurring shapes: a fix edited into a stale copy of the app while the
# service ran from another directory; a checkout pulled and built but the
# process never restarted; a process-manager reload that kept the old
# environment; `docker compose up -d` reusing the old container after the
# image was rebuilt; an env override beating the code default. Each was
# visible in /proc or `docker inspect` in one command, and none was looked at.
#
# This script looks. It is READ-ONLY: it reads /proc, `systemctl show`,
# `pm2 jlist`, `docker inspect`, `git rev-parse` and one HTTP GET. It never
# restarts, reloads or writes anything.
#
# Usage (one target, or --url alone):
#   verify-live.sh --unit NAME [--user]     systemd unit (--user: a user unit)
#   verify-live.sh --pm2 NAME               every pm2 process with that name
#   verify-live.sh --container NAME         a docker container
#   verify-live.sh --pid N                  any process
# Options:
#   --workdir DIR       expected working directory (default: the unit's
#                       WorkingDirectory, or pm2's pm_cwd)
#   --expect-sha SHA    the commit that should be live (7-40 hex; prefix match)
#                       against `git rev-parse HEAD` in the process's cwd, or a
#                       container image's org.opencontainers.image.revision label
#   --artifact PATH     build output (file or dir; repeatable) that must be
#                       older than the process. Default, when the cwd has them:
#                       .next/BUILD_ID, dist/, build/
#   --env KEY[=VAL],... env keys that must be set (or equal VAL) in the
#                       process's environment; repeatable
#   --show-values       print env values (default: names and set/unset only)
#   --url URL           GET it (no-cache); fail on a transport error or >= 400
#   --marker TEXT       the served body must contain TEXT (needs --url)
#   --timeout SEC       curl timeout (default 10)
#
# Output: one PASS / MISMATCH / UNVERIFIED / info line per check, then a
# verdict line.
# Exit: 0 every check that ran matched (and at least one ran)
#       1 at least one MISMATCH
#       2 usage error
#       3 UNVERIFIED (a requested check could not be read — permissions, no
#         git checkout, missing tool) or NOT SUPPORTED (no Linux /proc), so
#         "could not look" never reads as "looked and it was fine".
#
# Linux only for --unit/--pm2/--pid (it reads /proc); --container and --url
# work wherever docker and curl do. Elsewhere it prints NOT SUPPORTED.
# VERIFY_LIVE_PROC overrides the procfs root (tests only).

set -u
# No pathname expansion: --env values are split on commas unquoted, and a
# value such as KEY=* must stay literal rather than match a file named KEY=x.
set -f

PROC="${VERIFY_LIVE_PROC:-/proc}"
# Process start is derived from boot time (whole seconds) plus clock ticks, so
# it can read up to ~1 s early; a build within this many seconds of the start
# is not called newer.
SLACK=2

UNIT="" USER_UNIT="" PM2="" CONTAINER="" PID="" WORKDIR="" SHA=""
ARTIFACTS="" ENVS="" SHOW_VALUES="" URL="" MARKER="" TIMEOUT=10

usage() { sed -n '2,/^set -u/p' "$0" | sed -n '/^# Usage/,/^# VERIFY_LIVE_PROC/p' | sed 's/^# \{0,1\}//'; }
die_usage() { echo "verify-live: $1" >&2; echo "Run with --help for usage." >&2; exit 2; }

need_arg() { [ $# -ge 2 ] && [ -n "$2" ] || die_usage "$1 needs a value"; }

while [ $# -gt 0 ]; do
  case "$1" in
    --unit) need_arg "$@"; UNIT="$2"; shift 2 ;;
    --user) USER_UNIT=1; shift ;;
    --pm2) need_arg "$@"; PM2="$2"; shift 2 ;;
    --container) need_arg "$@"; CONTAINER="$2"; shift 2 ;;
    --pid) need_arg "$@"; PID="$2"; shift 2 ;;
    --workdir) need_arg "$@"; WORKDIR="$2"; shift 2 ;;
    --expect-sha) need_arg "$@"; SHA="$2"; shift 2 ;;
    --artifact) need_arg "$@"; ARTIFACTS="$ARTIFACTS$2
"; shift 2 ;;
    --env) need_arg "$@"; ENVS="$ENVS,$2"; shift 2 ;;
    --show-values) SHOW_VALUES=1; shift ;;
    --url) need_arg "$@"; URL="$2"; shift 2 ;;
    --marker) need_arg "$@"; MARKER="$2"; shift 2 ;;
    --timeout) need_arg "$@"; TIMEOUT="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) die_usage "unknown argument: $1" ;;
  esac
done

# ─── Argument validation ─────────────────────────────────────────────
NTARGET=0
for t in "$UNIT" "$PM2" "$CONTAINER" "$PID"; do [ -n "$t" ] && NTARGET=$((NTARGET + 1)); done
[ "$NTARGET" -le 1 ] || die_usage "give one of --unit, --pm2, --container, --pid"
[ "$NTARGET" -eq 1 ] || [ -n "$URL" ] || die_usage "nothing to verify: give a target (--unit/--pm2/--container/--pid) or --url"
[ -z "$USER_UNIT" ] || [ -n "$UNIT" ] || die_usage "--user only applies to --unit"
[ -z "$MARKER" ] || [ -n "$URL" ] || die_usage "--marker needs --url"
case "$PID" in ''|*[!0-9]*) [ -z "$PID" ] || die_usage "--pid must be a number" ;; esac
case "$TIMEOUT" in ''|*[!0-9]*) die_usage "--timeout must be a whole number of seconds" ;; esac
if [ -n "$SHA" ]; then
  case "$SHA" in *[!0-9a-fA-F]*) die_usage "--expect-sha must be hex" ;; esac
  [ "${#SHA}" -ge 7 ] && [ "${#SHA}" -le 40 ] || die_usage "--expect-sha must be 7-40 hex characters"
  SHA=$(printf '%s' "$SHA" | tr 'A-F' 'a-f')
fi
for n in "$UNIT" "$PM2" "$CONTAINER"; do
  case "$n" in -*) die_usage "a target name cannot start with '-': $n" ;; esac
done
OLDIFS=$IFS; IFS=,
for kv in $ENVS; do
  [ -z "$kv" ] && continue
  case "${kv%%=*}" in
    [A-Za-z_]*) case "${kv%%=*}" in *[!A-Za-z0-9_]*) die_usage "bad env key: ${kv%%=*}" ;; esac ;;
    *) die_usage "bad env key: ${kv%%=*}" ;;
  esac
done
IFS=$OLDIFS
[ -z "$ENVS" ] || [ "$NTARGET" -eq 1 ] || die_usage "--env needs a target"
[ -z "$ARTIFACTS" ] || [ "$NTARGET" -eq 1 ] || die_usage "--artifact needs a target"
[ -z "$SHA" ] || [ "$NTARGET" -eq 1 ] || die_usage "--expect-sha needs a target"

# ─── Reporting ───────────────────────────────────────────────────────
N_PASS=0 N_MISMATCH=0 N_UNVERIFIED=0
pass()       { N_PASS=$((N_PASS + 1));             printf '  PASS        %s\n' "$*"; }
mismatch()   { N_MISMATCH=$((N_MISMATCH + 1));     printf '  MISMATCH    %s\n' "$*"; }
unverified() { N_UNVERIFIED=$((N_UNVERIFIED + 1)); printf '  UNVERIFIED  %s\n' "$*"; }
info()       {                                     printf '  info        %s\n' "$*"; }

TMPD=""
# shellcheck disable=SC2329  # the EXIT trap calls it
cleanup() { [ -n "$TMPD" ] && rm -rf "$TMPD"; }
trap cleanup EXIT
TMPD=$(mktemp -d "${TMPDIR:-/tmp}/verify-live.XXXXXX") || { echo "verify-live: cannot create a temp dir" >&2; exit 3; }

fmt_time() { date -d "@$1" '+%Y-%m-%d %H:%M:%S %Z' 2>/dev/null || date -r "$1" '+%Y-%m-%d %H:%M:%S %Z' 2>/dev/null || echo "@$1"; }
mtime() { stat -c %Y "$1" 2>/dev/null || stat -f %m "$1" 2>/dev/null; }

# ─── Shared checks ───────────────────────────────────────────────────

# check_env DUMPFILE — DUMPFILE holds KEY=VALUE lines (the process's env).
check_env() {
  local dump="$1" kv key want line have
  OLDIFS=$IFS; IFS=,
  for kv in $ENVS; do
    IFS=$OLDIFS
    [ -z "$kv" ] && continue
    key="${kv%%=*}"
    if ! line=$(grep -m1 "^$key=" "$dump" 2>/dev/null); then
      mismatch "env $key: unset in the running process"
      continue
    fi
    have="${line#"$key="}"
    case "$kv" in
      *=*)
        want="${kv#*=}"
        if [ "$have" = "$want" ]; then
          pass "env $key: set, equals the expected value"
        elif [ -n "$SHOW_VALUES" ]; then
          mismatch "env $key: set to '$have', expected '$want'"
        else
          mismatch "env $key: set, but differs from the expected value (--show-values prints it)"
        fi ;;
      *)
        if [ -n "$SHOW_VALUES" ]; then pass "env $key: set = '$have'"; else pass "env $key: set"; fi ;;
    esac
  done
  IFS=$OLDIFS
}

# newest_in PATH — prints "<epoch> <file>" for the newest regular file.
# GNU find prints mtimes itself; a BSD find hands batches to BSD stat.
newest_in() {
  if [ -d "$1" ]; then
    if find /dev/null -maxdepth 0 -printf '' >/dev/null 2>&1; then
      find "$1" \( -name .git -o -name node_modules \) -prune -o -type f -printf '%T@ %p\n' 2>/dev/null
    else
      find "$1" \( -name .git -o -name node_modules \) -prune -o -type f -exec stat -f '%m %N' {} + 2>/dev/null
    fi | sort -n | tail -1 | sed 's/^\([0-9]*\)[.0-9]* /\1 /'
  elif [ -e "$1" ]; then
    printf '%s %s\n' "$(mtime "$1")" "$1"
  fi
}

# check_artifacts START CWD — build outputs must not be newer than START.
check_artifacts() {
  local start="$1" cwd="$2" list p found t f auto=""
  list="$ARTIFACTS"
  if [ -z "$list" ] && [ -n "$cwd" ]; then
    for p in "$cwd/.next/BUILD_ID" "$cwd/dist" "$cwd/build"; do
      [ -e "$p" ] && list="$list$p
"
    done
    auto=" (auto-detected)"
  fi
  if [ -z "$list" ]; then
    info "build output: none found in the cwd; pass --artifact PATH to compare one"
    return
  fi
  while IFS= read -r p; do
    [ -z "$p" ] && continue
    if [ ! -e "$p" ]; then unverified "artifact $p does not exist"; continue; fi
    found=$(newest_in "$p")
    if [ -z "$found" ]; then info "artifact $p holds no files"; continue; fi
    t="${found%% *}"; f="${found#* }"
    case "$t" in ''|*[!0-9]*) unverified "cannot read the modification time of $p"; continue ;; esac
    if [ "$t" -gt $((start + SLACK)) ]; then
      mismatch "running code older than the last build: $f$auto changed $(fmt_time "$t"), after the process started — restart or reload it"
    else
      pass "build output $p$auto is older than the process ($(fmt_time "$t"))"
    fi
  done <<EOF
$list
EOF
}

# proc_start PID — epoch seconds the process started (from /proc).
proc_start() {
  local stat rest btime ticks hz
  stat=$(cat "$PROC/$1/stat" 2>/dev/null) || return 1
  rest="${stat##*) }"
  # shellcheck disable=SC2086  # split the fields on purpose
  set -- $rest
  [ $# -ge 20 ] || return 1
  ticks="${20}"
  btime=$(awk '$1 == "btime" { print $2 }' "$PROC/stat" 2>/dev/null)
  hz=$(getconf CLK_TCK 2>/dev/null) || hz=100
  case "$btime$ticks$hz" in ''|*[!0-9]*) return 1 ;; esac
  echo $((btime + ticks / hz))
}

# check_pid PID EXPECTED_CWD — every /proc-based check for one process.
check_pid() {
  local pid="$1" want_cwd="$2" start exe cwd top head ct logp moved newest wantp
  if [ ! -d "$PROC/$pid" ]; then
    mismatch "pid $pid is not running"
    return
  fi
  start=$(proc_start "$pid") || start=""
  if [ -n "$start" ]; then
    info "pid $pid started $(fmt_time "$start")"
  else
    unverified "pid $pid: cannot read its start time from $PROC/$pid/stat"
  fi

  exe=$(readlink "$PROC/$pid/exe" 2>/dev/null) || exe=""
  case "$exe" in
    *" (deleted)") mismatch "pid $pid runs an executable replaced on disk after it started: $exe" ;;
    "") : ;;
    *) info "executable $exe" ;;
  esac

  cwd=$(readlink "$PROC/$pid/cwd" 2>/dev/null) || cwd=""
  if [ -z "$cwd" ]; then
    unverified "pid $pid: cannot read its cwd (run as the process owner or root)"
  else
    case "$cwd" in
      *" (deleted)") mismatch "pid $pid: its cwd was deleted after it started (a release directory swapped under it): $cwd"
                     cwd="" ;;
      *) info "cwd $cwd" ;;
    esac
  fi

  if [ -n "$want_cwd" ] && [ -n "$cwd" ]; then
    wantp=$(cd "$want_cwd" 2>/dev/null && pwd -P) || wantp="$want_cwd"
    if [ "$cwd" = "$wantp" ]; then
      pass "cwd matches the expected directory $want_cwd"
    else
      mismatch "cwd $cwd is not the expected directory $want_cwd — the process loads a different copy"
    fi
  fi

  # Loaded commit, and whether the checkout changed after the process started.
  if [ -n "$cwd" ] && top=$(git -C "$cwd" rev-parse --show-toplevel 2>/dev/null); then
    head=$(git -C "$cwd" rev-parse HEAD 2>/dev/null) || head=""
    info "git HEAD ${head:-?} in $top"
    if [ -n "$SHA" ]; then
      case "$head" in
        "$SHA"*) pass "HEAD matches the expected commit $SHA" ;;
        *) mismatch "HEAD ${head:-?} is not the expected commit $SHA" ;;
      esac
    fi
    if [ -n "$start" ]; then
      ct=$(git -C "$cwd" log -1 --format=%ct 2>/dev/null) || ct=0
      logp=$(git -C "$cwd" rev-parse --git-path logs/HEAD 2>/dev/null) || logp=""
      case "$logp" in /*|"") : ;; *) logp="$cwd/$logp" ;; esac
      moved=0; [ -n "$logp" ] && [ -f "$logp" ] && moved=$(mtime "$logp")
      newest=${ct:-0}; [ "${moved:-0}" -gt "$newest" ] && newest=$moved
      if [ "$newest" -gt $((start + SLACK)) ]; then
        mismatch "the checkout changed at $(fmt_time "$newest"), after the process started — it is running code older than HEAD (restart it)"
      else
        pass "the process started after the checkout last changed ($(fmt_time "$newest"))"
      fi
    fi
  elif [ -n "$SHA" ]; then
    unverified "cwd ${cwd:-?} is not a readable git checkout; cannot compare --expect-sha"
  elif [ -n "$cwd" ]; then
    info "cwd is not a git checkout; loaded commit not checked"
  fi

  [ -n "$start" ] && check_artifacts "$start" "$cwd"

  if [ -n "$ENVS" ]; then
    if tr '\0' '\n' < "$PROC/$pid/environ" > "$TMPD/env.$pid" 2>/dev/null; then
      check_env "$TMPD/env.$pid"
    else
      unverified "pid $pid: cannot read its environment (run as the process owner or root)"
    fi
  fi
}

require_proc() {
  if [ ! -r "$PROC/self/stat" ]; then
    echo "verify-live: NOT SUPPORTED — $1 reads $PROC (Linux procfs), which this system does not have. Nothing was verified."
    exit 3
  fi
}

# ─── Targets ─────────────────────────────────────────────────────────

verify_unit() {
  local scope="" out load active sub pid wd
  [ -n "$USER_UNIT" ] && scope="--user"
  echo "verify-live: systemd unit $UNIT${scope:+ (user)}"
  require_proc "--unit"
  command -v systemctl >/dev/null 2>&1 || { unverified "systemctl is not installed"; return; }
  # shellcheck disable=SC2086  # $scope is empty or one flag
  out=$(systemctl $scope show -p LoadState -p ActiveState -p SubState -p MainPID -p WorkingDirectory -- "$UNIT" 2>&1) \
    || { unverified "systemctl show failed: $out"; return; }
  load=$(printf '%s\n' "$out" | sed -n 's/^LoadState=//p')
  active=$(printf '%s\n' "$out" | sed -n 's/^ActiveState=//p')
  sub=$(printf '%s\n' "$out" | sed -n 's/^SubState=//p')
  pid=$(printf '%s\n' "$out" | sed -n 's/^MainPID=//p')
  wd=$(printf '%s\n' "$out" | sed -n 's/^WorkingDirectory=//p' | sed 's/^[-!+]*//')
  if [ "$load" = "not-found" ]; then mismatch "unit $UNIT is not loaded (not found)"; return; fi
  if [ "$active" = "active" ]; then pass "unit is active (${sub:-?})"; else mismatch "unit is ${active:-?} (${sub:-?}), not active"; fi
  case "$pid" in ''|0|*[!0-9]*) mismatch "unit has no main PID (not running, or a oneshot)"; return ;; esac
  info "main PID $pid"
  [ -n "$WORKDIR" ] && wd="$WORKDIR"
  case "$wd" in
    "~"*) info "WorkingDirectory is $wd (home-relative); pass --workdir to compare"; wd="" ;;
    "") info "unit sets no WorkingDirectory; pass --workdir to compare the cwd" ;;
  esac
  check_pid "$pid" "$wd"
}

verify_pm2() {
  local rows n pid status cwd id want
  echo "verify-live: pm2 process $PM2"
  require_proc "--pm2"
  command -v pm2 >/dev/null 2>&1 || { unverified "pm2 is not installed"; return; }
  command -v python3 >/dev/null 2>&1 || { unverified "python3 is needed to read pm2 jlist"; return; }
  pm2 jlist > "$TMPD/pm2.json" 2>/dev/null || { unverified "pm2 jlist failed"; return; }
  rows=$(python3 - "$PM2" "$TMPD/pm2.json" <<'PY'
import json, sys
name, path = sys.argv[1], sys.argv[2]
text = open(path, encoding="utf-8", errors="replace").read()
# pm2 can print notices before the list, some of them starting with "[PM2]",
# so decode from each "[" in turn until one yields a JSON list.
apps, dec, pos = None, json.JSONDecoder(), text.find("[")
while pos >= 0:
    try:
        apps = dec.raw_decode(text, pos)[0]
    except ValueError:
        apps = None
    if isinstance(apps, list) and all(isinstance(a, dict) for a in apps):
        break
    apps = None
    pos = text.find("[", pos + 1)
if not isinstance(apps, list):
    print("ERROR")
    sys.exit(0)
for app in apps:
    if not isinstance(app, dict) or app.get("name") != name:
        continue
    env = app.get("pm2_env") or {}
    fields = [app.get("pid") or 0, env.get("status") or "?", env.get("pm_cwd") or "", app.get("pm_id")]
    print("\t".join(str(f).replace("\t", " ").replace("\n", " ") for f in fields))
PY
)
  if [ "$rows" = "ERROR" ]; then unverified "pm2 jlist did not return a JSON list"; return; fi
  if [ -z "$rows" ]; then mismatch "no pm2 process is named $PM2"; return; fi
  n=$(printf '%s\n' "$rows" | wc -l | tr -d ' ')
  info "$n pm2 process(es) named $PM2"
  while IFS="$(printf '\t')" read -r pid status cwd id; do
    echo "  -- pm2 id $id"
    if [ "$status" != "online" ]; then mismatch "pm2 id $id is $status, not online"; continue; fi
    pass "pm2 id $id is online"
    case "$pid" in ''|0|*[!0-9]*) mismatch "pm2 id $id has no pid"; continue ;; esac
    want="$cwd"; [ -n "$WORKDIR" ] && want="$WORKDIR"
    check_pid "$pid" "$want"
  done <<EOF
$rows
EOF
}

verify_container() {
  local fields status pid started image ref rev latest start
  echo "verify-live: container $CONTAINER"
  command -v docker >/dev/null 2>&1 || { unverified "docker is not installed"; return; }
  command -v python3 >/dev/null 2>&1 || { unverified "python3 is needed to read docker inspect"; return; }
  if ! docker inspect -- "$CONTAINER" > "$TMPD/inspect.json" 2>"$TMPD/inspect.err"; then
    mismatch "no container named $CONTAINER ($(head -1 "$TMPD/inspect.err"))"
    return
  fi
  fields=$(python3 - "$TMPD/inspect.json" "$TMPD/cenv" <<'PY'
import json, sys
from datetime import datetime, timezone
try:
    d = json.load(open(sys.argv[1], encoding="utf-8"))[0]
except (ValueError, IndexError, KeyError, TypeError):
    print("ERROR")
    sys.exit(0)
state, cfg = d.get("State") or {}, d.get("Config") or {}
with open(sys.argv[2], "w", encoding="utf-8") as fh:
    for kv in cfg.get("Env") or []:
        fh.write(kv.replace("\n", " ") + "\n")
labels = cfg.get("Labels") or {}
started = state.get("StartedAt") or ""
epoch = ""
if started.endswith("Z"):  # RFC 3339 UTC; the fraction (nanoseconds) is dropped
    try:
        when = datetime.strptime(started[:19], "%Y-%m-%dT%H:%M:%S")
        epoch = int(when.replace(tzinfo=timezone.utc).timestamp())
    except ValueError:
        pass
out = [state.get("Status") or "?", state.get("Pid") or 0, started, epoch,
       d.get("Image") or "", cfg.get("Image") or "",
       labels.get("org.opencontainers.image.revision") or ""]
print("\t".join(str(f).replace("\t", " ") for f in out))
PY
)
  if [ "$fields" = "ERROR" ]; then unverified "docker inspect returned unreadable JSON"; return; fi
  IFS="$(printf '\t')" read -r status pid started start image ref rev <<EOF
$fields
EOF
  if [ "$status" = "running" ]; then pass "container is running (pid $pid, started $started)"; else mismatch "container is $status, not running"; fi
  info "image $ref = ${image#sha256:}"

  # A rebuilt image does not reach a container until it is recreated.
  if [ -n "$ref" ]; then
    if latest=$(docker image inspect --format '{{.Id}}' -- "$ref" 2>/dev/null) && [ -n "$latest" ]; then
      if [ "$latest" = "$image" ]; then
        pass "container runs the image $ref points at now"
      else
        mismatch "container runs image ${image#sha256:}, but $ref now points at ${latest#sha256:} — it was not recreated after the rebuild (docker compose up -d --force-recreate)"
      fi
    else
      unverified "cannot resolve the image reference $ref locally"
    fi
  fi

  if [ -n "$SHA" ]; then
    if [ -z "$rev" ]; then
      unverified "image has no org.opencontainers.image.revision label; cannot compare --expect-sha"
    else
      case "$(printf '%s' "$rev" | tr 'A-F' 'a-f')" in
        "$SHA"*) pass "image revision label matches the expected commit $SHA" ;;
        *) mismatch "image revision label $rev is not the expected commit $SHA" ;;
      esac
    fi
  fi

  if [ -n "$ARTIFACTS" ]; then
    case "$start" in
      ''|*[!0-9]*) unverified "cannot parse the container start time $started" ;;
      *) check_artifacts "$start" "" ;;
    esac
  fi

  [ -n "$ENVS" ] && check_env "$TMPD/cenv"
}

verify_url() {
  local code rc
  echo "verify-live: URL $URL"
  command -v curl >/dev/null 2>&1 || { unverified "curl is not installed"; return; }
  code=$(curl -sS -L --max-redirs 5 --max-time "$TIMEOUT" -H 'Cache-Control: no-cache' \
              -o "$TMPD/body" -w '%{http_code}' -- "$URL" 2>"$TMPD/curl.err")
  rc=$?
  if [ "$rc" -ne 0 ]; then
    mismatch "GET $URL failed (curl exit $rc: $(head -1 "$TMPD/curl.err"))"
    return
  fi
  case "$code" in
    [123]??) pass "GET $URL answered HTTP $code" ;;
    *) mismatch "GET $URL answered HTTP $code" ;;
  esac
  if [ -n "$MARKER" ]; then
    if grep -qF -- "$MARKER" "$TMPD/body"; then
      pass "served body contains the marker"
    else
      mismatch "served body does not contain the marker — the change is not live at $URL"
    fi
  fi
}

# ─── Main ────────────────────────────────────────────────────────────

if [ -n "$UNIT" ]; then verify_unit
elif [ -n "$PM2" ]; then verify_pm2
elif [ -n "$CONTAINER" ]; then verify_container
elif [ -n "$PID" ]; then
  echo "verify-live: pid $PID"
  require_proc "--pid"
  check_pid "$PID" "$WORKDIR"
fi
[ -n "$URL" ] && verify_url

if [ "$N_MISMATCH" -gt 0 ]; then
  echo "verdict: MISMATCH — $N_MISMATCH check(s) show the live system is not what was shipped ($N_PASS passed, $N_UNVERIFIED unverified)"
  exit 1
elif [ "$N_UNVERIFIED" -gt 0 ]; then
  echo "verdict: UNVERIFIED — $N_UNVERIFIED check(s) could not be read; this is not a pass ($N_PASS passed)"
  exit 3
elif [ "$N_PASS" -eq 0 ]; then
  echo "verdict: NOTHING CHECKED — no check produced a result; this is not a pass"
  exit 3
fi
echo "verdict: LIVE — all $N_PASS check(s) passed"
exit 0
