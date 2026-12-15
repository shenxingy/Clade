#!/usr/bin/env bash
# identity-preflight.sh — refuse an unattended job that would authenticate as a person.
#
# Why this exists: across seven repositories on the author's machines, timers,
# collectors, experiment grids and deploys authenticated with a person's
# interactive login: a gcloud user account, Application Default Credentials of
# type "authorized_user", an ssh-agent forwarded from a laptop, or an agent
# socket scavenged from /tmp/ssh-*/agent.*. Each expiry or disconnect stopped
# the job until the owner happened to sign in again: one monitoring collector
# logged 3,331 "Reauthentication failed. cannot prompt during non-interactive
# execution" lines and was blind for about seven hours; a grid stopped at 217 of
# 700 runs; one blockers file asked for `gcloud auth login` nine times. Nothing
# checked the identity before launch. This does, in the job's own environment.
# (Figures: the author's project memories and blockers files, reviewed
# 2026-12-07; they describe those machines, not a general rate.)
#
# Usage:
#   identity-preflight.sh --unit NAME [--user]     an installed systemd unit or timer
#   identity-preflight.sh [--command-file F]... [--env-file F]... [--inherit]
#
#   --unit NAME       read the unit with `systemctl cat` (a .timer resolves to the
#                     unit it starts); its Environment=, EnvironmentFile=, User=,
#                     ExecStart scripts and, with --user, the user manager's
#                     environment make up the job's environment.
#   --user            NAME is a user unit (systemctl --user).
#   --command-file F  a script or unit file the job runs (repeatable). A unit
#                     file is parsed like --unit, so this works before install.
#   --env-file F      KEY=VALUE lines the job receives (repeatable).
#   --inherit         the job inherits THIS shell's environment (nohup, tmux,
#                     `systemd-run -E`). Without it this shell's credentials are
#                     not the job's, and SSH_AUTH_SOCK here is only a warning.
#   --skip CHECK      gcloud | adc | ssh | gh (repeatable); printed as SKIP.
#
# Exit: 0 when no check found a personal identity (WARN lines may print),
#       1 when one did (FAIL lines plus the service identity to use instead),
#       2 on a usage error or a unit that cannot be read.
#
# Bash 3.2 and a BSD userland: no associative arrays, no mapfile, no GNU-only
# flags. Read-only: it runs `gcloud config get-value`, `gcloud auth list` and
# `gh auth status`, and reads files; it changes nothing.

set -uo pipefail

# ─── Arguments ──────────────────────────────────────────────────────────────
UNIT=""
USER_MODE=0
INHERIT=0
SKIPS=" "
CMD_FILES=()
ENV_FILES=()

usage() { sed -n '17,36p' "$0" | sed 's/^# \{0,1\}//'; }
die_usage() { echo "identity-preflight: $1" >&2; usage >&2; exit 2; }

while [ $# -gt 0 ]; do
  case "$1" in
    --unit) [ $# -ge 2 ] || die_usage "--unit needs a name"; UNIT="$2"; shift 2 ;;
    --user) USER_MODE=1; shift ;;
    --command-file) [ $# -ge 2 ] || die_usage "--command-file needs a path"; CMD_FILES+=("$2"); shift 2 ;;
    --env-file) [ $# -ge 2 ] || die_usage "--env-file needs a path"; ENV_FILES+=("$2"); shift 2 ;;
    --inherit) INHERIT=1; shift ;;
    --skip)
      [ $# -ge 2 ] || die_usage "--skip needs a check name"
      case "$2" in gcloud|adc|ssh|gh) SKIPS="$SKIPS$2 " ;; *) die_usage "unknown check: $2" ;; esac
      shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) die_usage "unknown argument: $1" ;;
  esac
done

if [ -z "$UNIT" ] && [ ${#CMD_FILES[@]} -eq 0 ] && [ ${#ENV_FILES[@]} -eq 0 ]; then
  die_usage "give --unit NAME, or at least one --command-file / --env-file"
fi
if [ -n "$UNIT" ] && [ ${#CMD_FILES[@]} -gt 0 ]; then
  die_usage "--unit and --command-file describe the same job; give one"
fi

WORK="$(mktemp -d "${TMPDIR:-/tmp}/identity-preflight.XXXXXX")" || { echo "identity-preflight: mktemp failed" >&2; exit 2; }
trap 'rm -rf "$WORK"' EXIT
JOB_ENV="$WORK/env"        # KEY=VALUE, later lines win
COMMANDS="$WORK/commands"  # every command text the job runs
: > "$JOB_ENV"; : > "$COMMANDS"
UNIT_USER=""
CMD_KNOWN=0

FAILS=0
WARNS=0
report() {  # report LEVEL CHECK MESSAGE
  printf '%-4s %-6s %s\n' "$1" "$2" "$3"
  case "$1" in FAIL) FAILS=$((FAILS + 1)) ;; WARN) WARNS=$((WARNS + 1)) ;; esac
}
skipped() { case "$SKIPS" in *" $1 "*) return 0 ;; esac; return 1; }

# ─── The job's environment ──────────────────────────────────────────────────
valid_key() { case "$1" in ''|[0-9]*|*[!A-Za-z0-9_]*) return 1 ;; esac; return 0; }

add_assignment() {  # add_assignment 'KEY=VALUE' (quotes already stripped)
  local key="${1%%=*}"
  [ "$key" != "$1" ] || return 0
  valid_key "$key" || return 0
  printf '%s\n' "$1" >> "$JOB_ENV"
}

ingest_env_file() {  # systemd EnvironmentFile / dotenv syntax
  local f="$1" line val key
  [ -r "$f" ] || { report WARN env "cannot read env file $f; its variables are not checked"; return 0; }
  while IFS= read -r line || [ -n "$line" ]; do
    line="${line#"${line%%[![:space:]]*}"}"
    case "$line" in ''|'#'*|';'*) continue ;; esac
    line="${line#export }"
    key="${line%%=*}"; val="${line#*=}"
    [ "$key" != "$line" ] || continue
    case "$val" in \"*\") val="${val#\"}"; val="${val%\"}" ;; \'*\') val="${val#\'}"; val="${val%\'}" ;; esac
    add_assignment "$key=$val"
  done < "$f"
}

job_env_get() {  # last value of KEY in the job's environment, empty if unset
  awk -v k="$1" 'index($0, k "=") == 1 { v = substr($0, length(k) + 2); found = 1 } END { if (found) print v }' "$JOB_ENV"
}
job_env_has() { grep -q "^$1=" "$JOB_ENV"; }

# Split one Environment= value into assignments: whitespace-separated, with
# double- or single-quoted words kept whole (systemd.exec quoting, simplified).
split_environment_value() {
  printf '%s\n' "$1" | awk '{
    s = $0; n = length(s); w = ""; q = ""; inword = 0
    for (i = 1; i <= n; i++) {
      c = substr(s, i, 1)
      if (q != "") { if (c == q) q = ""; else w = w c; continue }
      if (c == "\"" || c == "\047") { q = c; inword = 1; continue }
      if (c == " " || c == "\t") { if (inword) { print w; w = ""; inword = 0 } continue }
      w = w c; inword = 1
    }
    if (inword) print w
  }'
}

# A unit file or script the job runs: keep its text, and when it is a unit,
# read the directives that decide the job's identity.
ingest_text() {  # ingest_text FILE
  local f="$1" line val path tok n=0
  cat "$f" >> "$COMMANDS"; printf '\n' >> "$COMMANDS"
  CMD_KNOWN=1
  grep -Eq '^[[:space:]]*\[(Service|Unit|Timer)\]' "$f" || return 0
  while IFS= read -r line || [ -n "$line" ]; do
    line="${line#"${line%%[![:space:]]*}"}"
    case "$line" in
      Environment=*)
        val="${line#Environment=}"
        while IFS= read -r tok; do add_assignment "$tok"; done <<EOF
$(split_environment_value "$val")
EOF
        ;;
      EnvironmentFile=*)
        path="${line#EnvironmentFile=}"; path="${path#-}"
        path="$(printf '%s' "$path" | sed "s|%h|$(job_home_raw)|g")"
        [ -e "$path" ] && ingest_env_file "$path"
        ;;
      User=*) UNIT_USER="${line#User=}" ;;
      Exec*=*)
        # Scripts an Exec line names run as the job too: scan their text.
        val="${line#*=}"
        set -f   # split the Exec line on whitespace without expanding globs
        for tok in $val; do
          tok="${tok#[-@:+!]}"; tok="${tok#[-@:+!]}"
          case "$tok" in /*) ;; *) continue ;; esac
          [ -f "$tok" ] && [ -r "$tok" ] || continue
          grep -Iq . "$tok" 2>/dev/null || continue   # binaries carry no commands
          n=$((n + 1)); [ "$n" -le 20 ] || break
          cat "$tok" >> "$COMMANDS"; printf '\n' >> "$COMMANDS"
        done
        set +f
        ;;
    esac
  done < "$f"
}

job_home_raw() {  # HOME of the account the job runs as
  local h u
  h="$(job_env_get HOME)"
  if [ -n "$h" ]; then printf '%s' "$h"; return; fi
  u="$UNIT_USER"
  if [ -n "$u" ] && [ "$USER_MODE" -eq 0 ] && [ "$u" != "$(id -un 2>/dev/null)" ]; then
    case "$u" in *[!A-Za-z0-9._-]*) ;; *)
      h="$( (getent passwd "$u" 2>/dev/null || true) | cut -d: -f6)"
      [ -n "$h" ] || h="$(dscl . -read "/Users/$u" NFSHomeDirectory 2>/dev/null | awk '{print $2}')"
      ;; esac
    if [ -n "$h" ]; then printf '%s' "$h"; return; fi
  fi
  printf '%s' "$HOME"
}

SYSTEMCTL=(systemctl)
[ "$USER_MODE" -eq 1 ] && SYSTEMCTL=(systemctl --user)

if [ -n "$UNIT" ]; then
  command -v systemctl >/dev/null 2>&1 || { echo "identity-preflight: systemctl not found; use --command-file with the unit file" >&2; exit 2; }
  if [ "$USER_MODE" -eq 1 ]; then
    # Every user unit inherits the user manager's environment, including an
    # SSH_AUTH_SOCK someone ran `systemctl --user import-environment` with.
    while IFS= read -r line; do add_assignment "$line"; done <<EOF
$("${SYSTEMCTL[@]}" show-environment 2>/dev/null)
EOF
  fi
  "${SYSTEMCTL[@]}" cat "$UNIT" > "$WORK/unit" 2>/dev/null || { echo "identity-preflight: cannot read unit $UNIT (${SYSTEMCTL[*]} cat failed)" >&2; exit 2; }
  case "$UNIT" in
    *.timer)
      target="$(sed -n 's/^[[:space:]]*Unit=//p' "$WORK/unit" | tail -1)"
      [ -n "$target" ] || target="${UNIT%.timer}.service"
      cat "$WORK/unit" >> "$COMMANDS"
      "${SYSTEMCTL[@]}" cat "$target" > "$WORK/unit" 2>/dev/null || { echo "identity-preflight: timer $UNIT starts $target, which cannot be read" >&2; exit 2; }
      ;;
  esac
  ingest_text "$WORK/unit"
fi
for f in ${CMD_FILES[@]+"${CMD_FILES[@]}"}; do
  [ -r "$f" ] || { echo "identity-preflight: cannot read command file $f" >&2; exit 2; }
  ingest_text "$f"
done
for f in ${ENV_FILES[@]+"${ENV_FILES[@]}"}; do ingest_env_file "$f"; done

JOB_HOME="$(job_home_raw)"
# A unit's User= home this account cannot enter makes every file test below
# read "absent", which would print PASS for checks that never looked.
if [ -d "$JOB_HOME" ] && { [ ! -r "$JOB_HOME" ] || [ ! -x "$JOB_HOME" ]; }; then
  report WARN home "cannot read $JOB_HOME (the job's HOME); its gcloud, ADC and ssh files are NOT checked — run this as that account or root"
fi

# Credential variables the job does NOT get from this shell unless it inherits it.
CRED_VARS="CLOUDSDK_CONFIG CLOUDSDK_CORE_ACCOUNT CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE CLOUDSDK_AUTH_ACCESS_TOKEN_FILE GOOGLE_APPLICATION_CREDENTIALS GH_TOKEN GITHUB_TOKEN GH_CONFIG_DIR XDG_CONFIG_HOME SSH_AUTH_SOCK"

in_job_env() {  # run a command with the job's credentials, not this shell's
  local args=() v line
  if [ "$INHERIT" -eq 0 ]; then
    for v in $CRED_VARS; do args+=(-u "$v"); done
  fi
  args+=("HOME=$JOB_HOME")
  while IFS= read -r line; do
    case "$line" in PATH=*|HOME=*|'') continue ;; esac
    args+=("$line")
  done < "$JOB_ENV"
  env "${args[@]}" "$@"
}

# Effective value of VAR for the job: its own environment, else this shell's
# when it inherits this shell.
eff() {
  local v
  if job_env_has "$1"; then job_env_get "$1"; return; fi
  if [ "$INHERIT" -eq 1 ]; then eval "v=\${$1:-}"; printf '%s' "$v"; fi
}

cred_type() {  # the "type" of a Google credential JSON; authorized_user wins if nested
  if grep -Eq '"type"[[:space:]]*:[[:space:]]*"authorized_user"' "$1" 2>/dev/null; then echo authorized_user; return; fi
  sed -n 's/.*"type"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$1" 2>/dev/null | head -1
}

# ─── Checks ─────────────────────────────────────────────────────────────────
NEED_SA=0
NEED_KEY=0

check_gcloud() {
  local override acct t
  if skipped gcloud; then report SKIP gcloud "skipped by --skip"; return; fi
  override="$(eff CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE)"
  if [ -n "$override" ] && [ -f "$override" ]; then
    t="$(cred_type "$override")"
    if [ "$t" = authorized_user ]; then  # guard:gcloud-override
      report FAIL gcloud "CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE=$override is a user credential (authorized_user)"; NEED_SA=1
    else
      report PASS gcloud "credential override $override is ${t:-of unknown type}"
    fi
    return
  fi
  if ! command -v gcloud >/dev/null 2>&1; then report SKIP gcloud "gcloud not installed"; return; fi
  acct="$(in_job_env gcloud config get-value account 2>/dev/null | tail -1)"
  if [ -z "$acct" ] || [ "$acct" = "(unset)" ]; then
    report PASS gcloud "no active gcloud account for this job"
  elif [ "${acct%.gserviceaccount.com}" = "$acct" ]; then  # guard:gcloud-account
    report FAIL gcloud "active account $acct is a person's login; it expires and cannot reauthenticate unattended"; NEED_SA=1
  else
    report PASS gcloud "active account $acct is a service account"
  fi
}

check_adc() {
  local f t gac cfg
  if skipped adc; then report SKIP adc "skipped by --skip"; return; fi
  gac="$(eff GOOGLE_APPLICATION_CREDENTIALS)"
  cfg="$(eff CLOUDSDK_CONFIG)"
  if [ -n "$gac" ]; then f="$gac"
  elif [ -n "$cfg" ]; then f="$cfg/application_default_credentials.json"
  else f="$JOB_HOME/.config/gcloud/application_default_credentials.json"
  fi
  if [ ! -f "$f" ]; then
    if [ -n "$gac" ]; then report WARN adc "GOOGLE_APPLICATION_CREDENTIALS=$gac does not exist for this job"
    else report PASS adc "no Application Default Credentials file"; fi
    return
  fi
  t="$(cred_type "$f")"
  if [ "$t" = authorized_user ]; then  # guard:adc-user
    report FAIL adc "$f has \"type\": \"authorized_user\" (gcloud auth application-default login): a person's token"; NEED_SA=1
  else
    report PASS adc "$f is ${t:-of unknown type}"
  fi
}

check_ssh() {
  local sock
  if skipped ssh; then report SKIP ssh "skipped by --skip"; return; fi
  sock="$(eff SSH_AUTH_SOCK)"
  if [ -n "$sock" ]; then  # guard:ssh-env
    report FAIL ssh "the job gets SSH_AUTH_SOCK=$sock: an agent that dies when its login session ends"; NEED_KEY=1
  elif [ "$INHERIT" -eq 0 ] && [ -n "${SSH_AUTH_SOCK:-}" ]; then
    report WARN ssh "this shell has SSH_AUTH_SOCK; a job started from it with nohup/tmux inherits it (pass --inherit to check that case)"
  fi
  # A non-empty SSH_AUTH_SOCK= assignment; `SSH_AUTH_SOCK= ssh` turns the agent off.
  if grep -Eq "/tmp/ssh-[^[:space:]]*/agent|SSH_AUTH_SOCK=[\"']?[^[:space:];\"']" "$COMMANDS"; then  # guard:ssh-scavenge
    report FAIL ssh "the job's commands point SSH_AUTH_SOCK at an agent socket (/tmp/ssh-*/agent.*): a scavenged login session"; NEED_KEY=1
  fi
  [ "$NEED_KEY" -eq 1 ] || report PASS ssh "no ssh-agent socket reaches the job"
}

check_gh() {
  local out tok
  if skipped gh; then report SKIP gh "skipped by --skip"; return; fi
  # `gh` as a word or as the last part of a path (ExecStart=/usr/bin/gh api ...).
  if [ "$CMD_KNOWN" -eq 1 ] && ! grep -Eq '(^|[^[:alnum:]_.-])gh[[:space:]]' "$COMMANDS"; then
    report PASS gh "the job's commands do not run gh"; return
  fi
  if ! command -v gh >/dev/null 2>&1; then report SKIP gh "gh not installed"; return; fi
  out="$(in_job_env gh auth status 2>&1)"
  # gh masks everything after the token's LAST underscore, and a fine-grained
  # PAT has one inside its body (github_pat_<22>_<59>), so match the prefix on
  # the whole masked word rather than cutting at the first underscore.
  tok="$(printf '%s\n' "$out" | sed -n 's/.*Token:[[:space:]]*\([^[:space:]]*\).*/\1/p' | head -1)"
  case "$tok" in
    github_pat_*) tok=github_pat_ ;;
    *_*) tok="${tok%%_*}_" ;;
  esac
  case "$tok" in
    gho_|ghp_|github_pat_|ghu_)  # guard:gh-user
      report WARN gh "gh is logged in with a personal token ($tok…); a timer using it acts as that person and stops when the token is revoked — prefer a GitHub App installation token or a machine account's token in GH_TOKEN" ;;
    ghs_) report PASS gh "gh uses a GitHub App installation token" ;;
    '') report PASS gh "gh is not logged in for this job" ;;
    *) report PASS gh "gh token type $tok" ;;
  esac
}

# ─── What to use instead ────────────────────────────────────────────────────
suggest_service_account() {
  local found=0 a d f cfg
  echo ""
  echo "Use a service identity instead:"
  if command -v gcloud >/dev/null 2>&1; then
    while IFS= read -r a; do
      case "$a" in *.gserviceaccount.com)
        echo "  credentialed service account on this host: $a"
        echo "    -> set CLOUDSDK_CORE_ACCOUNT=$a in the unit (Environment=)"
        found=1 ;;
      esac
    done <<EOF
$(in_job_env gcloud auth list --format='value(account)' 2>/dev/null)
EOF
  fi
  cfg="$(eff CLOUDSDK_CONFIG)"
  for d in "${cfg:-$JOB_HOME/.config/gcloud}" "$JOB_HOME/.clade/private/secrets" "$JOB_HOME/.config/gcloud/keys"; do
    [ -d "$d" ] || continue
    for f in "$d"/*.json; do
      [ -f "$f" ] || continue
      [ "$(cred_type "$f")" = service_account ] || continue
      echo "  service-account key: $f"
      echo "    -> set GOOGLE_APPLICATION_CREDENTIALS=$f, and for gcloud a CLOUDSDK_CONFIG of the job's own"
      echo "       after: gcloud auth activate-service-account --key-file=$f"
      found=1
    done
  done
  if [ "$found" -eq 0 ]; then
    echo "  none found on this host. Create a least-privilege service account for this job;"
    echo "  on a cloud VM prefer its attached service account (no key file); otherwise store"
    echo "  the key mode 600 outside any synced or public directory and point"
    echo "  GOOGLE_APPLICATION_CREDENTIALS at it."
  fi
}

suggest_host_key() {
  local k
  echo ""
  echo "Use a host-local key instead of an agent:"
  for k in id_ed25519 id_ecdsa id_rsa; do
    if [ -f "$JOB_HOME/.ssh/$k" ]; then
      echo "  ssh -o IdentityAgent=none -o IdentitiesOnly=yes -i $JOB_HOME/.ssh/$k ..."
      echo "  (or set IdentityAgent none for that host in ~/.ssh/config), and unset SSH_AUTH_SOCK in the unit"
      return
    fi
  done
  echo "  none at $JOB_HOME/.ssh/id_*; create one for the account the job runs as"
  echo "  (ssh-keygen -t ed25519), or a deploy key scoped to the one repository it needs."
}

check_gcloud
check_adc
check_ssh
check_gh

[ "$NEED_SA" -eq 1 ] && suggest_service_account
[ "$NEED_KEY" -eq 1 ] && suggest_host_key

echo ""
if [ "$FAILS" -gt 0 ]; then
  echo "identity-preflight: REFUSE — $FAILS check(s) found a person's identity; fix before enabling the unit"
  exit 1
fi
echo "identity-preflight: OK — no person's identity found ($WARNS warning(s))"
exit 0
