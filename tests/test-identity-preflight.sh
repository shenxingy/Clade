#!/usr/bin/env bash
# test-identity-preflight.sh — Tests for configs/skills/compute/scripts/identity-preflight.sh
#
# The preflight refuses an unattended job whose credentials resolve to a person:
# a gcloud user account, ADC of type authorized_user, an ssh-agent socket in the
# job's environment or scavenged in its commands; it warns on a personal gh
# token. Every case runs against fake gcloud / gh / systemctl on a PATH this
# file builds itself, so the host's own tools and logins never leak in. The last
# section breaks each guard in a copy of the script and requires a case to go red.
#
# Usage:
#   bash tests/test-identity-preflight.sh        # Run all tests
#   bash tests/test-identity-preflight.sh -v     # Verbose mode

# shellcheck disable=SC2016  # fixtures write literal shell text into job scripts
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT="$REPO_ROOT/configs/skills/compute/scripts/identity-preflight.sh"

# ─── Test framework (mirrors tests/test-quiet-run.sh) ──────────────────
TESTS_RUN=0
TESTS_PASSED=0
TESTS_FAILED=0
VERBOSE="${1:-}"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
NC='\033[0m'

pass() { TESTS_PASSED=$((TESTS_PASSED + 1)); echo -e "  ${GREEN}✓${NC} $1"; }
fail() {
  TESTS_FAILED=$((TESTS_FAILED + 1))
  echo -e "  ${RED}✗${NC} $1"
  [[ -n "${2:-}" ]] && echo -e "    ${RED}→ $2${NC}"
  [[ "$VERBOSE" == "-v" ]] && printf '%s\n' "$OUT" | sed 's/^/      /'
  return 0
}
section() { echo ""; echo -e "${YELLOW}━━━ $1 ━━━${NC}"; }

assert_rc() {
  TESTS_RUN=$((TESTS_RUN + 1))
  if [[ "$RC" == "$1" ]]; then pass "$2"; else fail "$2" "expected exit $1, got $RC"; fi
}
assert_has() {
  TESTS_RUN=$((TESTS_RUN + 1))
  if grep -qE "$1" <<< "$OUT"; then pass "$2"; else fail "$2" "output does not match /$1/"; fi
}
assert_lacks() {
  TESTS_RUN=$((TESTS_RUN + 1))
  if grep -qE "$1" <<< "$OUT"; then fail "$2" "output matches /$1/"; else pass "$2"; fi
}

# ─── Sandbox ──────────────────────────────────────────────────────────
SANDBOX="$(mktemp -d "${TMPDIR:-/tmp}/test-identity-preflight.XXXXXX")"
trap 'rm -rf "$SANDBOX"' EXIT

# Only the utilities the script needs, so a host gcloud/gh/systemctl in
# /usr/bin cannot answer for a fake one (hosted runners ship gh and gcloud).
TOOLBIN="$SANDBOX/toolbin"
mkdir -p "$TOOLBIN"
for t in bash env sed awk grep cat mktemp rm head tail cut id tr dirname sort; do
  p="$(command -v "$t" 2>/dev/null)" && ln -s "$p" "$TOOLBIN/$t"
done
p="$(command -v getent 2>/dev/null)" && ln -s "$p" "$TOOLBIN/getent"

GCLOUD_BIN="$SANDBOX/gcloud-bin"; GH_BIN="$SANDBOX/gh-bin"; SYSD_BIN="$SANDBOX/systemctl-bin"
mkdir -p "$GCLOUD_BIN" "$GH_BIN" "$SYSD_BIN"

# Fake gcloud: answers from the config dir the JOB's environment selects, so a
# case passes only when the script ran gcloud in the job's environment.
cat > "$GCLOUD_BIN/gcloud" <<'EOF'
#!/usr/bin/env bash
cfg="${CLOUDSDK_CONFIG:-$HOME/.config/gcloud}"
case "$1 $2" in
  "config get-value"|"config get")
    if [ -n "${CLOUDSDK_CORE_ACCOUNT:-}" ]; then echo "$CLOUDSDK_CORE_ACCOUNT"
    elif [ -f "$cfg/fake_account" ]; then cat "$cfg/fake_account"
    else echo "(unset)" >&2; fi ;;
  "auth list") [ -f "$cfg/fake_auth_list" ] && cat "$cfg/fake_auth_list" ;;
esac
exit 0
EOF
# Fake gh: prints $HOME/.fake_gh_status (or GH_TOKEN's prefix), like gh 2.x.
cat > "$GH_BIN/gh" <<'EOF'
#!/usr/bin/env bash
if [ -n "${GH_TOKEN:-}" ]; then
  echo "github.com"; echo "  ✓ Logged in to github.com account bot (GH_TOKEN)"
  echo "  - Token: ${GH_TOKEN%%_*}_************"; exit 0
fi
if [ -f "$HOME/.fake_gh_status" ]; then cat "$HOME/.fake_gh_status"; exit 0; fi
echo "You are not logged into any GitHub hosts." >&2; exit 1
EOF
# Fake systemctl: units are files under $FAKE_UNITS (user units under user/).
cat > "$SYSD_BIN/systemctl" <<'EOF'
#!/usr/bin/env bash
dir="$FAKE_UNITS"
if [ "$1" = "--user" ]; then dir="$FAKE_UNITS/user"; shift; fi
case "$1" in
  cat) [ -f "$dir/$2" ] || { echo "No files found for $2." >&2; exit 1; }
       echo "# $dir/$2"; cat "$dir/$2" ;;
  show-environment) [ -f "$dir/manager.env" ] && cat "$dir/manager.env" ;;
  *) exit 1 ;;
esac
EOF
chmod +x "$GCLOUD_BIN/gcloud" "$GH_BIN/gh" "$SYSD_BIN/systemctl"
FAKE_UNITS="$SANDBOX/units"; mkdir -p "$FAKE_UNITS/user"

H="$SANDBOX/home"   # the job's (and caller's) HOME

reset_home() {
  rm -rf "$H"; mkdir -p "$H/.config/gcloud" "$H/.ssh" "$H/.clade/private/secrets"
  rm -f "$FAKE_UNITS"/*.service "$FAKE_UNITS"/*.timer "$FAKE_UNITS"/user/*
}
user_adc() { printf '{\n  "client_id": "x.apps.googleusercontent.com",\n  "type": "authorized_user"\n}\n' > "$1"; }
sa_key()   { printf '{\n  "type": "service_account",\n  "client_email": "job@proj.iam.gserviceaccount.com"\n}\n' > "$1"; }

# run_pf [VAR=VALUE ...] -- ARGS: a clean environment, PATH of fakes + tools.
# BINS selects which fakes are installed (default: gcloud gh systemctl).
SCRIPT_UNDER_TEST="$SCRIPT"
run_pf() {
  local vars=() bins="${BINS:-gcloud gh systemctl}" path="" b
  while [[ $# -gt 0 && "$1" != "--" ]]; do vars+=("$1"); shift; done
  shift
  for b in $bins; do
    case "$b" in gcloud) path="$path$GCLOUD_BIN:" ;; gh) path="$path$GH_BIN:" ;; systemctl) path="$path$SYSD_BIN:" ;; esac
  done
  OUT="$(env -i PATH="$path$TOOLBIN" HOME="$H" TMPDIR="$SANDBOX" FAKE_UNITS="$FAKE_UNITS" \
        ${vars[@]+"${vars[@]}"} bash "$SCRIPT_UNDER_TEST" "$@" 2>&1)"
  RC=$?
}

echo "identity-preflight tests"
[[ -f "$SCRIPT" ]] || { echo "missing: $SCRIPT"; exit 1; }

# ─── gcloud active account ────────────────────────────────────────────
case_gcloud_user() {
  reset_home; echo "person@example.com" > "$H/.config/gcloud/fake_account"
  echo "#!/bin/sh" > "$SANDBOX/job.sh"
  run_pf -- --command-file "$SANDBOX/job.sh"
}
section "gcloud account"
case_gcloud_user
assert_rc 1 "a person's gcloud account refuses the job"
assert_has '^FAIL gcloud .*person@example.com' "names the account"
assert_has 'REFUSE' "summary says REFUSE"

reset_home; echo "person@example.com" > "$H/.config/gcloud/fake_account"
printf 'person@example.com\njob@proj.iam.gserviceaccount.com\n' > "$H/.config/gcloud/fake_auth_list"
sa_key "$H/.clade/private/secrets/gcp-job.json"
echo "#!/bin/sh" > "$SANDBOX/job.sh"
run_pf -- --command-file "$SANDBOX/job.sh"
assert_has 'CLOUDSDK_CORE_ACCOUNT=job@proj.iam.gserviceaccount.com' "suggests the credentialed service account"
assert_has "GOOGLE_APPLICATION_CREDENTIALS=$H/.clade/private/secrets/gcp-job.json" "prints the service-account key path"
assert_lacks 'CLOUDSDK_CORE_ACCOUNT=person@' "does not suggest the person's account"

reset_home; echo "job@proj.iam.gserviceaccount.com" > "$H/.config/gcloud/fake_account"
run_pf -- --command-file "$SANDBOX/job.sh"
assert_rc 0 "a service account passes"
assert_has '^PASS gcloud .*service account' "reports the service account"

reset_home; echo "person@example.com" > "$H/.config/gcloud/fake_account"
printf 'CLOUDSDK_CORE_ACCOUNT=job@proj.iam.gserviceaccount.com\n' > "$SANDBOX/job.env"
run_pf -- --env-file "$SANDBOX/job.env"
assert_rc 0 "the job's CLOUDSDK_CORE_ACCOUNT overrides the person's config"

reset_home; mkdir -p "$SANDBOX/jobcfg"; echo "job@proj.iam.gserviceaccount.com" > "$SANDBOX/jobcfg/fake_account"
echo "person@example.com" > "$H/.config/gcloud/fake_account"
printf 'export CLOUDSDK_CONFIG="%s"\n' "$SANDBOX/jobcfg" > "$SANDBOX/job.env"
run_pf -- --env-file "$SANDBOX/job.env"
assert_rc 0 "gcloud runs under the job's CLOUDSDK_CONFIG, not the caller's"

reset_home; echo "job@proj.iam.gserviceaccount.com" > "$H/.config/gcloud/fake_account"
run_pf CLOUDSDK_CORE_ACCOUNT=person@example.com -- --command-file "$SANDBOX/job.sh"
assert_rc 0 "this shell's CLOUDSDK_CORE_ACCOUNT does not reach gcloud without --inherit"
run_pf CLOUDSDK_CORE_ACCOUNT=person@example.com -- --command-file "$SANDBOX/job.sh" --inherit
assert_rc 1 "with --inherit, this shell's CLOUDSDK_CORE_ACCOUNT refuses"

reset_home; user_adc "$SANDBOX/override.json"
printf 'CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE=%s\n' "$SANDBOX/override.json" > "$SANDBOX/job.env"
run_pf -- --env-file "$SANDBOX/job.env"
assert_rc 1 "a user credential in CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE refuses"

reset_home; echo "person@example.com" > "$H/.config/gcloud/fake_account"
BINS="gh systemctl" run_pf -- --command-file "$SANDBOX/job.sh"
assert_rc 0 "no gcloud installed: nothing to refuse"
assert_has '^SKIP gcloud .*not installed' "says gcloud was not checked"

run_pf -- --command-file "$SANDBOX/job.sh" --skip gcloud
assert_has '^SKIP gcloud .*--skip' "--skip gcloud is printed as SKIP"

# ─── Application Default Credentials ──────────────────────────────────
case_adc_user() {
  reset_home; user_adc "$H/.config/gcloud/application_default_credentials.json"
  echo "#!/bin/sh" > "$SANDBOX/job.sh"
  run_pf -- --command-file "$SANDBOX/job.sh"
}
section "Application Default Credentials"
case_adc_user
assert_rc 1 "ADC of type authorized_user refuses"
assert_has '^FAIL adc .*authorized_user' "names the credential type"
assert_has 'none found on this host' "with no service account, says how to create one"

reset_home; user_adc "$H/.config/gcloud/application_default_credentials.json"
sa_key "$SANDBOX/sa.json"
printf 'GOOGLE_APPLICATION_CREDENTIALS=%s\n' "$SANDBOX/sa.json" > "$SANDBOX/job.env"
run_pf -- --env-file "$SANDBOX/job.env"
assert_rc 0 "the job's GOOGLE_APPLICATION_CREDENTIALS (a service account) wins over the user ADC"
assert_has "^PASS adc .*service_account" "reports the service-account key"

reset_home; user_adc "$SANDBOX/user.json"
printf '#!/bin/sh\n' > "$SANDBOX/job.sh"
run_pf GOOGLE_APPLICATION_CREDENTIALS="$SANDBOX/user.json" -- --command-file "$SANDBOX/job.sh"
assert_rc 0 "this shell's GOOGLE_APPLICATION_CREDENTIALS is not the job's without --inherit"
run_pf GOOGLE_APPLICATION_CREDENTIALS="$SANDBOX/user.json" -- --command-file "$SANDBOX/job.sh" --inherit
assert_rc 1 "with --inherit, this shell's user ADC refuses"

reset_home
printf 'GOOGLE_APPLICATION_CREDENTIALS=%s\n' "$SANDBOX/missing.json" > "$SANDBOX/job.env"
run_pf -- --env-file "$SANDBOX/job.env"
assert_rc 0 "a missing credential file is not a person's identity"
assert_has '^WARN adc .*does not exist' "but it is a warning"

# ─── ssh-agent ────────────────────────────────────────────────────────
case_ssh_env() {
  reset_home; printf 'SSH_AUTH_SOCK=/tmp/ssh-abc/agent.123\n' > "$SANDBOX/job.env"
  run_pf -- --env-file "$SANDBOX/job.env"
}
case_ssh_scavenge() {
  reset_home
  printf '#!/bin/sh\nfor s in /tmp/ssh-*/agent.*; do export SSH_AUTH_SOCK=$s; done\nrsync -a src host:dst\n' > "$SANDBOX/job.sh"
  run_pf -- --command-file "$SANDBOX/job.sh"
}
section "ssh-agent"
case_ssh_env
assert_rc 1 "SSH_AUTH_SOCK in the job's environment refuses"
assert_has '^FAIL ssh .*SSH_AUTH_SOCK=/tmp/ssh-abc' "names the socket"
case_ssh_scavenge
assert_rc 1 "a command that scavenges /tmp/ssh-*/agent.* refuses"
assert_has '^FAIL ssh .*scavenged' "says the socket was scavenged"

reset_home; : > "$H/.ssh/id_ed25519"
printf '#!/bin/sh\nexport SSH_AUTH_SOCK="$(ls /tmp/ssh-*/agent.* | head -1)"\n' > "$SANDBOX/job.sh"
run_pf -- --command-file "$SANDBOX/job.sh"
assert_has "IdentityAgent=none .*-i $H/.ssh/id_ed25519" "prints the host-local key to use instead"

reset_home; printf '#!/bin/sh\nSSH_AUTH_SOCK= ssh -i ~/.ssh/id_ed25519 host true\n' > "$SANDBOX/job.sh"
run_pf -- --command-file "$SANDBOX/job.sh"
assert_rc 0 "SSH_AUTH_SOCK= (agent turned off) is not a scavenge"

reset_home; printf '#!/bin/sh\ntrue\n' > "$SANDBOX/job.sh"
run_pf SSH_AUTH_SOCK=/tmp/ssh-live/agent.9 -- --command-file "$SANDBOX/job.sh"
assert_rc 0 "this shell's agent without --inherit is only a warning"
assert_has '^WARN ssh .*--inherit' "the warning names --inherit"
run_pf SSH_AUTH_SOCK=/tmp/ssh-live/agent.9 -- --command-file "$SANDBOX/job.sh" --inherit
assert_rc 1 "with --inherit, this shell's agent refuses"

# ─── systemd units ────────────────────────────────────────────────────
case_user_manager_sock() {
  reset_home
  printf '[Service]\nExecStart=/bin/true\n' > "$FAKE_UNITS/user/collect.service"
  printf 'HOME=%s\nSSH_AUTH_SOCK=/tmp/ssh-x/agent.1\n' "$H" > "$FAKE_UNITS/user/manager.env"
  run_pf -- --unit collect.service --user
}
section "systemd units"
case_user_manager_sock
assert_rc 1 "a user unit inherits the manager's SSH_AUTH_SOCK and refuses"

reset_home
user_adc "$SANDBOX/person-adc.json"
printf '#!/bin/sh\ngsutil cp out gs://bucket/\n' > "$SANDBOX/grid.sh"
printf 'GOOGLE_APPLICATION_CREDENTIALS=%s\n' "$SANDBOX/person-adc.json" > "$SANDBOX/grid.env"
printf '[Timer]\nOnCalendar=hourly\nUnit=grid-run.service\n' > "$FAKE_UNITS/grid.timer"
printf '[Service]\nEnvironmentFile=-%s\nExecStart=/bin/sh %s\n' "$SANDBOX/grid.env" "$SANDBOX/grid.sh" > "$FAKE_UNITS/grid-run.service"
run_pf -- --unit grid.timer
assert_rc 1 "a timer resolves to its Unit= and reads its EnvironmentFile"
assert_has "^FAIL adc .*person-adc.json" "the EnvironmentFile's user ADC is named"

reset_home
printf '#!/bin/sh\nexport SSH_AUTH_SOCK=$(ls /tmp/ssh-*/agent.*)\n' > "$SANDBOX/deploy.sh"
printf '[Service]\nExecStart=-%s --flag\n' "$SANDBOX/deploy.sh" > "$FAKE_UNITS/deploy.service"
run_pf -- --unit deploy.service
assert_rc 1 "a script named by ExecStart is scanned"

reset_home
sa_key "$SANDBOX/sa.json"
printf '[Service]\nEnvironment="GOOGLE_APPLICATION_CREDENTIALS=%s" CLOUDSDK_CORE_ACCOUNT=job@proj.iam.gserviceaccount.com\nExecStart=/bin/true\n' "$SANDBOX/sa.json" > "$FAKE_UNITS/ok.service"
echo "person@example.com" > "$H/.config/gcloud/fake_account"
user_adc "$H/.config/gcloud/application_default_credentials.json"
run_pf -- --unit ok.service
assert_rc 0 "a unit whose Environment= names a service account passes"

printf '[Service]\nEnvironment="GOOGLE_APPLICATION_CREDENTIALS=%s" CLOUDSDK_CORE_ACCOUNT=job@proj.iam.gserviceaccount.com\nExecStart=/bin/true\n' "$SANDBOX/sa.json" > "$SANDBOX/ok.service"
run_pf -- --command-file "$SANDBOX/ok.service"
assert_rc 0 "the same unit file passes before install (--command-file)"

reset_home
run_pf -- --unit missing.service
assert_rc 2 "an unreadable unit is a usage error, not a pass"
printf '[Timer]\nOnCalendar=hourly\n' > "$FAKE_UNITS/orphan.timer"
run_pf -- --unit orphan.timer
assert_rc 2 "a timer whose service cannot be read is a usage error"

# ─── gh ───────────────────────────────────────────────────────────────
case_gh_user() {
  reset_home
  printf 'github.com\n  ✓ Logged in to github.com account someone (keyring)\n  - Token: gho_************\n' > "$H/.fake_gh_status"
  printf '#!/bin/sh\ngh pr list --json number\n' > "$SANDBOX/job.sh"
  run_pf -- --command-file "$SANDBOX/job.sh"
}
section "gh"
case_gh_user
assert_rc 0 "a personal gh token is a warning, not a refusal"
assert_has '^WARN gh .*gho_' "names the token kind"

printf '#!/bin/sh\ntrue\n' > "$SANDBOX/job.sh"
run_pf -- --command-file "$SANDBOX/job.sh"
assert_lacks '^WARN gh' "a job that never runs gh is not warned"

# gh masks after the LAST underscore, and a fine-grained PAT carries one in its
# body: the displayed word is github_pat_<22 chars>_****, not github_pat_****.
reset_home
printf 'github.com\n  ✓ Logged in to github.com account someone (keyring)\n  - Token: github_pat_11ABCDEFG0123456789xyz_************\n' > "$H/.fake_gh_status"
printf '#!/bin/sh\ngh pr list\n' > "$SANDBOX/job.sh"
run_pf -- --command-file "$SANDBOX/job.sh"
assert_has '^WARN gh .*github_pat_' "a fine-grained PAT, masked as gh masks it, is a personal token"

# A unit that runs gh by absolute path still runs gh.
reset_home
printf 'github.com\n  - Token: gho_************\n' > "$H/.fake_gh_status"
printf '[Service]\nExecStart=/usr/local/bin/gh api /rate_limit\n' > "$SANDBOX/ghpath.service"
run_pf -- --command-file "$SANDBOX/ghpath.service"
assert_has '^WARN gh .*gho_' "ExecStart=/usr/local/bin/gh is detected as running gh"

reset_home
printf '#!/bin/sh\ngh api /rate_limit\n' > "$SANDBOX/job.sh"
printf 'GH_TOKEN=ghs_abcdef\n' > "$SANDBOX/job.env"
run_pf -- --command-file "$SANDBOX/job.sh" --env-file "$SANDBOX/job.env"
assert_has '^PASS gh .*installation token' "an app installation token in GH_TOKEN passes"

# ─── Clean job and usage ──────────────────────────────────────────────
section "clean job and usage"
reset_home; printf '#!/bin/sh\npython3 train.py\n' > "$SANDBOX/job.sh"
run_pf -- --command-file "$SANDBOX/job.sh"
assert_rc 0 "a job with no personal identity passes"
assert_has 'identity-preflight: OK' "summary says OK"
run_pf --
assert_rc 2 "no job described is a usage error"
run_pf -- --skip nope --command-file "$SANDBOX/job.sh"
assert_rc 2 "an unknown --skip is a usage error"
run_pf -- --unit a.service --command-file "$SANDBOX/job.sh"
assert_rc 2 "--unit with --command-file is a usage error"
run_pf -- --command-file "$SANDBOX/nope.sh"
assert_rc 2 "an unreadable command file is a usage error"
run_pf -- --help
assert_has 'Usage:' "--help prints usage"

# A job HOME this account cannot enter (another account's User=) must not read
# as "no credential files": every file test there is blind.
if [[ "$(id -u)" != 0 ]]; then
  reset_home; mkdir -p "$SANDBOX/lockedhome"; chmod 000 "$SANDBOX/lockedhome"
  printf 'HOME=%s\n' "$SANDBOX/lockedhome" > "$SANDBOX/job.env"
  printf '#!/bin/sh\ntrue\n' > "$SANDBOX/job.sh"
  run_pf -- --command-file "$SANDBOX/job.sh" --env-file "$SANDBOX/job.env"
  chmod 755 "$SANDBOX/lockedhome"
  assert_has '^WARN home .*NOT checked' "an unreadable job HOME is a warning, not a silent pass"
else
  echo "  - skipped: unreadable-HOME case (running as root, which can read any mode)"
fi

# ─── Mutations: each guard, removed, must turn a case red ─────────────
# A guard line carries `# guard:NAME`; the mutant makes its condition false.
# Each case_* above returns exit 1 on the real script; on its mutant it must
# not. The no-op control mutates nothing and must keep exit 1.
section "mutations"
mutate() {  # mutate NAME SED_EXPR -> path of a mutated copy
  local m="$SANDBOX/mutant-$1.sh"
  sed "/# guard:$1/$2" "$SCRIPT" > "$m"
  if cmp -s "$m" "$SCRIPT" && [[ "$1" != none ]]; then echo ""; return; fi
  echo "$m"
}
check_mutant() {  # check_mutant NAME SED_EXPR CASE
  local m; m="$(mutate "$1" "$2")"
  TESTS_RUN=$((TESTS_RUN + 1))
  if [[ -z "$m" ]]; then fail "mutant $1: anchor not found in the script"; return; fi
  SCRIPT_UNDER_TEST="$m"; "$3"; SCRIPT_UNDER_TEST="$SCRIPT"
  # Exit 0 with an OK summary, not just "not 1": a mutant that no longer
  # parses (or a missing script) must not count as the guard being observed.
  if [[ "$RC" == 0 ]] && grep -q 'identity-preflight: OK' <<< "$OUT"; then pass "removing guard $1 lets $3 through"
  else fail "removing guard $1 did not let $3 through cleanly (exit $RC)"; fi
}
COND='s/if .*; then/if false; then/'
check_mutant gcloud-account "$COND" case_gcloud_user
check_mutant adc-user "$COND" case_adc_user
check_mutant ssh-env "$COND" case_ssh_env
check_mutant ssh-scavenge "$COND" case_ssh_scavenge
check_mutant ssh-env "$COND" case_user_manager_sock
case_override_user() {
  reset_home; user_adc "$SANDBOX/override.json"
  printf 'CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE=%s\n' "$SANDBOX/override.json" > "$SANDBOX/job.env"
  run_pf -- --env-file "$SANDBOX/job.env"
}
check_mutant gcloud-override "$COND" case_override_user

# gh is warn-only, so its mutant must remove the WARN line.
m="$(mutate gh-user 's/gho_|ghp_|github_pat_|ghu_)/NEVER_)/')"
TESTS_RUN=$((TESTS_RUN + 1))
SCRIPT_UNDER_TEST="${m:-$SCRIPT}"; case_gh_user; SCRIPT_UNDER_TEST="$SCRIPT"
if [[ -n "$m" && "$RC" == 0 ]] && grep -q 'identity-preflight: OK' <<< "$OUT" && ! grep -q '^WARN gh' <<< "$OUT"; then pass "removing guard gh-user drops the warning"
else fail "removing guard gh-user kept the warning (or its anchor is gone)"; fi

# Control: an unmutated copy keeps refusing.
m="$SANDBOX/mutant-none.sh"; cp "$SCRIPT" "$m"
TESTS_RUN=$((TESTS_RUN + 1))
SCRIPT_UNDER_TEST="$m"; case_ssh_env; SCRIPT_UNDER_TEST="$SCRIPT"
if [[ "$RC" == 1 ]]; then pass "control: an unmutated copy still refuses"; else fail "control: an unmutated copy exited $RC"; fi

# ─── Summary ──────────────────────────────────────────────────────────
echo ""
echo "Ran $TESTS_RUN, passed $TESTS_PASSED, failed $TESTS_FAILED"
[[ "$TESTS_FAILED" -eq 0 ]]
