#!/usr/bin/env bash
# lib/clade-git.sh — run git from a hook without running the repository's own
# core.fsmonitor helper.
#
# Why. A hook runs git in whatever directory a session opens, before the agent
# has read anything there. `core.fsmonitor` in that repository's .git/config
# names a program, and `git status`, `git diff` against the work tree,
# `git ls-files` and `git add` run it to ask which files changed (measured on
# git 2.43; rev-parse, log, show, cat-file and for-each-ref do not): code
# execution outside any agent sandbox, from SessionStart hooks before the first
# prompt (GitSpawn, Manifold Security, disclosed 2026-09-02; vendors patched
# their own background git calls). A clone never carries .git/config; a
# repository that arrives as an archive or on a shared drive does.
#
# `-c core.fsmonitor=false` overrides the repository's value for that one
# command. A user who relies on a real fsmonitor daemon loses nothing but its
# speed-up inside hooks: git falls back to a plain scan.
#
# Not covered, and named so nobody reads this as a sandbox: a clean/smudge
# filter (filter.<driver>.*, with a matching .gitattributes) still runs when
# `git status` re-reads a racily changed file; the `git fetch` / `git pull` in
# session-context.sh still use the repository's remote, ssh and hook settings;
# scripts a hook starts (scripts/commit-archeology.sh, memory-staleness.py)
# call git themselves, read-only subcommands that do not consult fsmonitor.
#
# Every consumer sources this file and then carries the same one-line
# definition as a fallback, so a hook copied without lib/ still never runs bare
# git:
#
#   source "<lib dir>/clade-git.sh" 2>/dev/null
#   declare -F clade_git >/dev/null || clade_git() { command git -c core.fsmonitor=false "$@"; }
#
# Under `set -e`, wrap the source in set +e / set -e (bash 3.2 exits on a
# failed source even inside || or if). Where a function cannot be used — under
# `timeout`, which runs a program — write `git -c core.fsmonitor=false`.
# orchestrator/tests/test_hook_git_fsmonitor.py fails on a bare git call in
# configs/hooks and on a fallback that differs from the definition below.

clade_git() { command git -c core.fsmonitor=false "$@"; }
