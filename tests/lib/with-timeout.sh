#!/usr/bin/env bash
# with-timeout.sh — a command timeout that a stock Mac has.
#
# Sourced by suites that bound a command's run time. timeout(1) is GNU
# coreutils, and Homebrew's coreutils names it gtimeout; macOS ships neither,
# so a suite that calls a bare `timeout` fails there before it tests anything
# (measured on macOS 26: tests/test-ensure-dev-server.sh and
# tests/test-worktree-env.sh).
#
#   with_timeout SECS CMD [ARG...]
#
# Uses timeout or gtimeout when one is on PATH. Otherwise perl, which macOS
# ships, sets an alarm and execs CMD, so CMD itself is killed after SECS
# seconds; the subprocesses it started are not, and a killed CMD exits 142
# (SIGALRM), not timeout's 124.
with_timeout() {
  if command -v timeout >/dev/null 2>&1; then timeout "$@"
  elif command -v gtimeout >/dev/null 2>&1; then gtimeout "$@"
  else perl -e 'alarm shift @ARGV; exec @ARGV or die "exec: $!\n"' "$@"
  fi
}
