#!/usr/bin/env bash
# with-timeout.sh — a command timeout that a stock Mac has.
#
# Sourced by suites that bound a command's run time. timeout(1) is GNU
# coreutils, and Homebrew's coreutils names it gtimeout; macOS ships neither,
# so a suite that calls a bare `timeout` fails there before it tests anything
# (measured on macOS 26: tests/test-ensure-dev-server.sh and
# tests/test-worktree-env.sh, which failed 16 of its 41 cases that way).
#
#   with_timeout [-k DUR | --kill-after=DUR] [-s SIG | --signal=SIG]
#                [--foreground] [--preserve-status] DUR CMD [ARG...]
#
# Uses timeout or gtimeout when one is on PATH. Otherwise perl, which macOS
# ships, stands in for GNU timeout's observable contract, so a suite reads the
# same result on every host:
#   - DUR is seconds, fractional, with an optional s/m/h/d suffix; 0 disables.
#   - On expiry CMD gets SIG (default TERM), and so does the rest of the
#     process group the stand-in leads (unless --foreground), so a runner's
#     workers die with it and a `$(...)` waiting on their stdout returns.
#   - -k sends KILL that long after the first signal if CMD is still alive.
#   - A timed-out CMD exits 124 (137 once KILL was needed), never 142; any
#     other exit is CMD's own, 128+N for a CMD killed by signal N.
#   - An unrunnable CMD exits 127 (not found) or 126, as timeout(1)'s does.
#   - TERM, INT, HUP or QUIT sent to the stand-in are passed on to CMD.
with_timeout() {
  if command -v timeout >/dev/null 2>&1; then timeout "$@"
  elif command -v gtimeout >/dev/null 2>&1; then gtimeout "$@"
  else _with_timeout_perl "$@"
  fi
}

# The perl stand-in. orchestrator/tests/test_with_timeout.py runs with_timeout
# on a PATH with neither timeout nor gtimeout, so every host exercises it.
_with_timeout_perl() {
  perl -MPOSIX -MTime::HiRes -e '
    use strict; use warnings;
    my %unit = (s => 1, m => 60, h => 3600, d => 86400);
    sub dur {
      my $d = shift;
      die "with_timeout: missing duration\n" unless defined $d;
      $d =~ /^(\d+(?:\.\d*)?|\.\d+)([smhd]?)$/
        or die "with_timeout: invalid duration \x27$d\x27\n";
      return $1 * ($2 eq "" ? 1 : $unit{$2});
    }
    my ($sig, $kill_after, $fg, $preserve) = ("TERM", 0, 0, 0);
    while (@ARGV && $ARGV[0] =~ /^-./) {
      my $o = shift @ARGV;
      last if $o eq "--";
      if    ($o =~ /^--kill-after=(.*)$/s)          { $kill_after = dur($1) }
      elsif ($o eq "-k" || $o eq "--kill-after")    { $kill_after = dur(shift @ARGV) }
      elsif ($o =~ /^-k(.+)$/s)                     { $kill_after = dur($1) }
      elsif ($o =~ /^--signal=(.*)$/s)              { $sig = $1 }
      elsif ($o eq "-s" || $o eq "--signal")        { $sig = shift @ARGV }
      elsif ($o =~ /^-s(.+)$/s)                     { $sig = $1 }
      elsif ($o eq "--foreground")                  { $fg = 1 }
      elsif ($o eq "--preserve-status")             { $preserve = 1 }
      else { print STDERR "with_timeout: unsupported option $o\n"; exit 125 }
    }
    my $secs = eval { dur(shift @ARGV) };
    if (!defined $secs) { print STDERR $@; exit 125 }
    if (!@ARGV) { print STDERR "with_timeout: missing command\n"; exit 125 }
    $sig =~ s/^SIG//i; $sig = uc $sig;

    setpgrp(0, 0) unless $fg;
    my $pid = fork;
    if (!defined $pid) { print STDERR "with_timeout: fork: $!\n"; exit 125 }
    if (!$pid) {
      { no warnings "exec"; exec { $ARGV[0] } @ARGV };
      my $code = $!{ENOENT} ? 127 : 126;
      print STDERR "with_timeout: $ARGV[0]: $!\n";
      POSIX::_exit($code);
    }

    # Signal CMD, then (unless --foreground) the group it shares with us,
    # ignoring the signal here so the stand-in lives to report the result.
    sub send_all {
      my $s = shift;
      kill $s, $pid;
      return if $fg;
      if ($s eq "KILL" || $s eq "9") { kill "KILL", -$$; return }
      local $SIG{$s} = "IGNORE";
      kill $s, -$$;
    }
    my ($timed_out, $killed) = (0, 0);
    $SIG{ALRM} = sub {
      if (!$timed_out) {
        $timed_out = 1;
        send_all($sig);
        Time::HiRes::alarm($kill_after) if $kill_after > 0;
      } else {
        $killed = 1;
        send_all("KILL");
      }
    };
    for my $s (qw(TERM INT HUP QUIT)) {
      $SIG{$s} = sub { send_all($s) };
    }
    Time::HiRes::alarm($secs) if $secs > 0;

    my $status;
    while (1) {
      my $r = waitpid($pid, 0);
      if ($r == $pid) { $status = $?; last }
      next if $r == -1 && $!{EINTR};
      print STDERR "with_timeout: waitpid: $!\n"; exit 125;
    }
    Time::HiRes::alarm(0);
    my $rc = ($status & 127) ? 128 + ($status & 127) : $status >> 8;
    exit 137 if $killed;
    exit 124 if $timed_out && !$preserve;
    exit $rc;
  ' -- "$@"
}
