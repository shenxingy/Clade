#!/usr/bin/env bash
# pre-tool-guardian.sh's gate-exit rule: a commit, push or merge must not run
# on a gate whose exit status was thrown away on the way to it. Sourced by that
# hook, which calls gd_gate_exit_check. It reads the hook's COMMAND and answers
# through its gd_deny, which exits. A reason quotes GD_CMD, the hook's clipped
# copy of the command, never COMMAND itself.
#
# Unlike rm-guard.sh and force-push-walk.sh, the hook fails OPEN without this
# file: a missing or stale copy runs the command unchecked, which is how every
# command ran before the rule existed. Failing closed would need a pre-filter
# in the hook for every command that commits, and the hook gets one source
# line and one call for this rule.
#
# ─── Why ──────────────────────────────────────────────────────────────
# Three shapes, each of which pushed or merged red code in this author's
# repositories after prose rules against it already existed:
#   pytest … | tail -1 && committer …      tail's 0 is the pipeline's status:
#                                          committed and pushed a failing test
#                                          (2026-10-15)
#   delivery.py ready … | python3 -c 'print(…)' && gh pr merge …
#                                          the printer's 0 merged a PR the
#                                          gate had refused (2026-10-17)
#   gate ; commit                          the commit runs whatever the gate
#                                          said (twice on 2026-08-29; a later
#                                          audit's success hiding earlier
#                                          failures, 2026-11-16)
# A masked failure turns the gate into a rubber stamp at exactly the moment it
# should stop a merge, and a prose rule ("never chain a gate behind echo", "use
# PIPESTATUS") reached none of those sessions.
#
# ─── What it refuses ──────────────────────────────────────────────────
# A command whose statements, read as the shell reads them, contain a GATE
# followed later by a DELIVERY, where either
#   pipe  the gate's output is piped into anything (tail, head, grep, cut, tee,
#         python3 -c, xcpretty, …) with no `set -o pipefail` / `setopt
#         pipefail` before it, and the delivery is reached through `&&` (or
#         `;` under set -e), so it is gated on the LAST command's status; or
#   sep   a `;` or a new line lies between them (without set -e), so the
#         delivery runs whatever the gate said.
# Reading output only (`pytest -q | tail -5`, nothing after) is allowed, and so
# is everything that consults the status before the delivery:
# `pytest > log; rc=$?; tail log; [ $rc -eq 0 ] && committer …`,
# `… | tail; [ "${PIPESTATUS[0]}" = 0 ] && …`, `pytest || exit 1; committer …`,
# `if pytest; then committer …; fi`. A statement that names $?, PIPESTATUS or
# zsh's pipestatus ends the walk unless it is an echo/printf, the classic way
# to lose the status rather than read it.
#
# Gates: pytest (also `python -m pytest`, `uv run pytest`, a venv's pytest),
# npm/pnpm/yarn/bun test (and `run test*`), make test*/check, ci-local.py,
# gate*.sh / gate*.py, xcodebuild test, cargo test/nextest, go test,
# delivery.py ready. Deliveries: committer, git commit, git push, gh pr merge,
# land-pr.py. Each is matched at command position (after assignments,
# redirections and wrappers such as env, timeout, nice, sudo, `uv run`, npx),
# so `grep pytest log` is no gate and `git commit -m "pytest | tail; push"` is
# one delivery with a string argument.
#
# ─── What it does not see ─────────────────────────────────────────────
# A string another shell runs (bash -c '…', ssh host '…', eval) and a script
# file's own body; a status lost inside a wrapper script (rc read after a
# `$(date)`, a script ending on its summary echo); `||` after a gate (it ends
# the walk: `|| exit 1` is the right way to write it, `|| true` the wrong one);
# a gate run in the background with `&`. Those still rest on prose
# (configs/rules/shell-scripts.md) and on reading recorded rc lines.
#
# Prints: nothing, or pipe<TAB>gate<TAB>filter<TAB>delivery,
#         or sep<TAB>gate<TAB>delivery.
# A single-quoted literal like the hook's GD_WAIT_AWK, so the program carries
# no single quote; awk spells it "\047". Portable across mawk, BWK awk (macOS)
# and gawk: no gawk extensions, and every scan is a character loop, because
# index(substr(text, i), …) copies the rest of the text and turns a long
# heredoc into quadratic work.
# shellcheck disable=SC2016  # awk source: its $fields are awk's, not the shell's
GD_GATE_AWK='
function bn(w) { sub(/.*\//, "", w); return w }
function flush() { if (INTOK) { NW++; W[NW] = TOK; INTOK = 0; TOK = "" } }
function tstart() { if (!INTOK) { INTOK = 1; TOK = "" } }
# first_arg(j, n) — the first word from j on that is not an option, skipping
# the value of the options that take one; FA is its index.
function first_arg(j, n,   a) {
  for (; j <= n; j++) {
    a = W[j]
    if (index(VALOPT, " " a " ") > 0) { j++; continue }
    if (a ~ /^-/ || a ~ /^[A-Za-z_][A-Za-z0-9_]*=/) continue
    FA = j
    return a
  }
  FA = n + 1
  return ""
}
# headpos(k, n) — the index of the command word, past assignments,
# redirections and the wrappers that run the rest in the foreground.
function headpos(k, n,   w, b) {
  while (k <= n) {
    w = W[k]
    if (w ~ /^[A-Za-z_][A-Za-z0-9_]*\+?=/) { k++; continue }
    if (w ~ /^[0-9]*(<|>|>>|<>|>&|<&|&>|&>>|>\|)$/) { k += 2; continue }
    if (w ~ /^[0-9]*[<>]/ || w ~ /^&>/) { k++; continue }
    b = bn(w)
    if (b == "env") {
      for (k++; k <= n && (W[k] ~ /^-/ || W[k] ~ /^[A-Za-z_][A-Za-z0-9_]*=/); k++)
        if (W[k] == "-u" || W[k] == "-C" || W[k] == "-S" || W[k] == "--unset" || W[k] == "--chdir") k++
      continue
    }
    if (b == "timeout") {
      for (k++; k <= n && W[k] ~ /^-/; k++)
        if (W[k] == "-s" || W[k] == "-k" || W[k] == "--signal" || W[k] == "--kill-after") k++
      k++
      continue
    }
    if (b == "nice" || b == "sudo" || b == "ionice" || b == "stdbuf") {
      for (k++; k <= n && W[k] ~ /^-/; k++)
        if (W[k] ~ /^-[nugCDhprtUcioe]$/) k++
      continue
    }
    if (b == "nohup" || b == "time" || b == "command" || b == "builtin" || b == "exec" || b == "caffeinate" || b == "xvfb-run" || b == "chronic" || b == "unbuffer" || b == "npx" || b == "bunx" || b == "pnpx") {
      for (k++; k <= n && W[k] ~ /^-/; k++) ;
      continue
    }
    if ((b == "uv" || b == "poetry" || b == "pdm" || b == "pipenv" || b == "hatch" || b == "rye" || b == "pixi") && W[k + 1] == "run") {
      for (k += 2; k <= n && W[k] ~ /^-/; k++) ;
      continue
    }
    if ((b == "pnpm" || b == "yarn") && (W[k + 1] == "exec" || W[k + 1] == "dlx")) { k += 2; continue }
    break
  }
  return k
}
# classify(k, n) — sets HG (a gate name) or HV (a delivery name) for the
# command at word k, and HB to its basename.
function classify(k, n,   w, b, j, a, t) {
  HG = ""; HV = ""; HB = ""
  if (k > n) return
  b = bn(W[k]); HB = b
  if (b == "pytest" || b == "py.test") { HG = "pytest"; return }
  if (b ~ /^gate[^\/]*\.(sh|py)$/ || b == "ci-local.py") { HG = b; return }
  if (b == "delivery.py") { if (first_arg(k + 1, n) == "ready") HG = "delivery.py ready"; return }
  if (b ~ /^committer(\.sh)?$/) { HV = "committer"; return }
  if (b == "land-pr.py") { HV = "land-pr.py"; return }
  if (b ~ /^python[0-9.]*$/ || b == "pypy3") {
    for (j = k + 1; j <= n; j++) {
      a = W[j]
      if (a == "-m") { if (W[j + 1] == "pytest") HG = "python -m pytest"; return }
      if (a == "-c") return
      if (a ~ /^-/) continue
      t = bn(a)
      if (t == "ci-local.py" || t ~ /^gate[^\/]*\.(sh|py)$/) HG = t
      else if (t == "delivery.py" && first_arg(j + 1, n) == "ready") HG = "delivery.py ready"
      else if (t == "land-pr.py") HV = "land-pr.py"
      return
    }
    return
  }
  if (b ~ /^(bash|sh|zsh|dash|ksh)$/) {
    for (j = k + 1; j <= n; j++) {
      a = W[j]
      if (a == "-c" || a ~ /^-[A-Za-z]*c[A-Za-z]*$/) return
      if (a == "-o" || a == "+o" || a == "-O" || a == "+O") { j++; continue }
      if (a ~ /^[-+]/) continue
      t = bn(a)
      if (t ~ /^gate[^\/]*\.sh$/ || t == "ci-local.sh") HG = t
      else if (t ~ /^committer(\.sh)?$/) HV = "committer"
      return
    }
    return
  }
  if (b == "npm" || b == "pnpm" || b == "yarn" || b == "bun") {
    a = first_arg(k + 1, n)
    if (a == "test" || a == "t" || a == "tst") HG = b " test"
    else if ((a == "run" || a == "run-script") && first_arg(FA + 1, n) ~ /^test/) HG = b " run test"
    return
  }
  if (b == "make" || b == "gmake") {
    for (j = k + 1; j <= n; j++) if (W[j] ~ /^(test|tests|check)([-_:].*)?$/) { HG = b " " W[j]; return }
    return
  }
  if (b == "xcodebuild") {
    for (j = k + 1; j <= n; j++) if (W[j] == "test" || W[j] == "test-without-building") { HG = "xcodebuild test"; return }
    return
  }
  if (b == "cargo") { a = first_arg(k + 1, n); if (a == "test" || a == "nextest") HG = "cargo " a; return }
  if (b == "go") { if (first_arg(k + 1, n) == "test") HG = "go test"; return }
  if (b == "git") {
    for (j = k + 1; j <= n; j++) {
      a = W[j]
      if (a == "-C" || a == "-c" || a == "--git-dir" || a == "--work-tree" || a == "--namespace" || a == "--config-env") { j++; continue }
      if (a ~ /^-/) continue
      if (a == "commit" || a == "push") HV = "git " a
      return
    }
    return
  }
  if (b == "gh") {
    for (j = k + 1; j <= n; j++) {
      a = W[j]
      if (a == "-R" || a == "--repo") { j++; continue }
      if (a ~ /^-/) continue
      if (a == "pr" && first_arg(j + 1, n) == "merge") HV = "gh pr merge"
      return
    }
  }
}
# set_opts(k, n) — `set` / `setopt` / `unsetopt` turning pipefail or errexit
# on or off for every later statement.
function set_opts(k, n,   b, j, a, v) {
  b = bn(W[k])
  if (b == "set") {
    for (j = k + 1; j <= n; j++) {
      a = W[j]
      if (a ~ /^[-+][A-Za-z]*o$/ && j < n) {
        v = (substr(a, 1, 1) == "-")
        if (W[j + 1] == "pipefail") PF = v
        else if (W[j + 1] == "errexit") EE = v
      }
      if (a ~ /^[-+][A-Za-z]+$/ && index(a, "e") > 0) EE = (substr(a, 1, 1) == "-")
    }
  } else if (b == "setopt" || b == "unsetopt") {
    for (j = k + 1; j <= n; j++) {
      a = tolower(W[j]); gsub(/_/, "", a)
      v = (b == "setopt")
      if (a ~ /^no/) { v = !v; a = substr(a, 3) }
      if (a == "pipefail") PF = v
      else if (a == "errexit") EE = v
    }
  }
}
# stage_done — one simple command of a pipeline ends.
function stage_done(   k, n, w, j) {
  flush()
  n = NW; k = 1
  if (NSTG == 0) {
    for (; k <= n; k++) {
      w = W[k]
      if (w == "then" || w == "do" || w == "else" || w == "elif") { if (KWC == "") KWC = w; continue }
      if (w == "!") { NEG = 1; continue }
      if (w == "if" || w == "while" || w == "until" || w == "time" || w == "fi" || w == "done" || w == "esac" || w == "{" || w == "}") continue
      break
    }
  }
  NW = 0
  if (k > n) return
  NSTG++
  for (j = k; j <= n; j++)
    if (W[j] ~ /\$\?|\$\{\?\}|PIPESTATUS|pipestatus/) STATUSREF = 1
  k = headpos(k, n)
  HB = (k <= n) ? bn(W[k]) : ""
  # rc=$? has no command word at all, and still reads the status.
  if (NSTG == 1 && STATUSREF && HB != "echo" && HB != "printf" && HB != "print") CONS = 1
  if (k > n) return
  set_opts(k, n)
  classify(k, n)
  if (HG != "" && !SGATE) { SGATE = NSTG; SGNAME = HG }
  if (HV != "" && SVERB == "") SVERB = HV
  LASTH = HB
}
function stmt_end(sep) {
  stage_done()
  if (NSTG == 0) {
    # Only keywords, braces or nothing: a `}` or `fi` takes the separator
    # after it, and a new line adds none (`&&` then a line break is still &&).
    if (KWC != "") PENDKW = KWC
    if (NS > 0 && sep != "\n" && sep != "") SEP[NS] = sep
  } else {
    NS++
    GATE[NS] = (NEG ? 0 : SGATE); GNAME[NS] = SGNAME; NST[NS] = NSTG; LAST[NS] = LASTH
    VERB[NS] = SVERB; KW[NS] = (KWC != "") ? KWC : PENDKW; PENDKW = ""
    CONSULT[NS] = CONS; PFS[NS] = PF; EES[NS] = EE; SEP[NS] = sep
  }
  NSTG = 0; KWC = ""; NEG = 0; SGATE = 0; SGNAME = ""; SVERB = ""; CONS = 0; STATUSREF = 0; LASTH = ""
}
# skipto(text, i, n, cl, esc) — the index just past the first `cl`; with
# esc a backslash escapes the next character (not inside plain single quotes).
function skipto(text, i, n, cl, esc,   c) {
  for (; i <= n; i++) {
    c = substr(text, i, 1)
    if (c == "\\" && esc) { i++; continue }
    if (c == cl) return i + 1
  }
  return n + 1
}
# skipnest(text, i, n, op, cl) — past the `cl` that balances an
# already-open `op`, quotes inside skipped.
function skipnest(text, i, n, op, cl,   c, d) {
  d = 1
  for (; i <= n; i++) {
    c = substr(text, i, 1)
    if (c == "\\") { i++; continue }
    if (c == "\047") { i = skipto(text, i + 1, n, "\047", 0) - 1; continue }
    if (c == "\"") { i = skipto(text, i + 1, n, "\"", 1) - 1; continue }
    if (c == op) d++
    else if (c == cl) { d--; if (d == 0) return i + 1 }
  }
  return n + 1
}
function walk(text,   n, i, c, nc, j, e, h, line, strip, qc, word) {
  n = length(text); i = 1
  while (i <= n) {
    c = substr(text, i, 1); nc = substr(text, i + 1, 1)
    if (c == "\047") { tstart(); e = skipto(text, i + 1, n, "\047", 0); TOK = TOK substr(text, i + 1, e - i - 2); i = e; continue }
    # A quoted string joins the word whole, in one append: one per character
    # made a 150 KB commit message quadratic. (Its backslashes stay; no word
    # this rule matches on contains one.)
    if (c == "\"") { tstart(); e = skipto(text, i + 1, n, "\"", 1); TOK = TOK substr(text, i + 1, e - i - 2); i = e; continue }
    # $( … ) and backticks run their statements: they are read as part of
    # the command (X=$(pytest | tail -1) && committer … loses the status).
    if (c == "`" || c == "(" || c == ")") { flush(); i++; continue }
    if (c == "\\") {
      if (nc == "\n") { i += 2; continue }
      tstart(); TOK = TOK nc; i += 2; continue
    }
    if (c == "$" && nc == "\047") { tstart(); e = skipto(text, i + 2, n, "\047", 1); TOK = TOK substr(text, i + 2, e - i - 3); i = e; continue }
    # Arithmetic is no command, and its << is a shift, not a heredoc.
    if ((c == "$" && nc == "(" && substr(text, i + 2, 1) == "(") || (c == "(" && nc == "(" && !INTOK)) {
      tstart(); j = (c == "$") ? i + 3 : i + 2
      e = skipnest(text, j, n, "(", ")")
      if (substr(text, e, 1) == ")") e++
      TOK = TOK substr(text, i, e - i); i = e; continue
    }
    if (c == " " || c == "\t" || c == "\r") { flush(); i++; continue }
    if (c == "#" && !INTOK) { while (i <= n && substr(text, i, 1) != "\n") i++; continue }
    if (c == "\n") {
      flush()
      # A line break right after a pipe continues the pipeline (after && or ||
      # it makes an empty statement, which stmt_end drops).
      if (NW == 0 && NSTG > 0) { i++ } else { stmt_end("\n"); i++ }
      for (h = 1; h <= HDN; h++) {
        while (i <= n) {
          for (e = i; e <= n && substr(text, e, 1) != "\n"; e++) ;
          line = substr(text, i, e - i); i = e + 1
          if (HDS[h]) sub(/^\t+/, "", line)
          if (line == HDD[h]) break
        }
      }
      HDN = 0
      continue
    }
    if (c == ";") { stmt_end(";"); i += (nc == ";" || nc == "&") ? 2 : 1; continue }
    if (c == "|") {
      if (nc == "|") { stmt_end("||"); i += 2; continue }
      stage_done(); i += (nc == "&") ? 2 : 1; continue
    }
    if (c == "&") {
      if (nc == "&") { stmt_end("&&"); i += 2; continue }
      if (nc == ">" || (INTOK && TOK ~ /[<>]$/)) { tstart(); TOK = TOK c; i++; continue }
      stmt_end("&"); i++; continue
    }
    # A heredoc body is data. (A here-string <<< lands here too, harmlessly:
    # its third < ends an empty delimiter, and starts a plain redirection.)
    if (c == "<" && nc == "<") {
      flush(); j = i + 2; strip = 0
      if (substr(text, j, 1) == "-") { strip = 1; j++ }
      while (substr(text, j, 1) == " " || substr(text, j, 1) == "\t") j++
      qc = substr(text, j, 1); word = ""
      if (qc == "\047" || qc == "\"") {
        e = skipto(text, j + 1, n, qc, qc == "\""); word = substr(text, j + 1, e - j - 2); j = e
      } else {
        if (qc == "\\") j++
        while (j <= n && substr(text, j, 1) !~ /[ \t\n;&|<>()]/) { word = word substr(text, j, 1); j++ }
      }
      if (word != "") { HDN++; HDD[HDN] = word; HDS[HDN] = strip }
      i = j; continue
    }
    if (c == "<" || c == ">") {
      if (INTOK && TOK !~ /^[0-9]+$/ && TOK !~ /[<>&]$/) flush()
      tstart(); TOK = TOK c; i++; continue
    }
    tstart(); TOK = TOK c; i++
  }
  stmt_end("")
}
{ cmd = (NR == 1) ? $0 : cmd RS $0 }
END {
  VALOPT = " -C --prefix --filter -F --dir --cwd -w --workspace -f --file --makefile -j --jobs --manifest-path -p --package -R --repo "
  walk(cmd)
  for (i = 1; i <= NS; i++) {
    if (!GATE[i]) continue
    masked = (GATE[i] < NST[i] && !PFS[i])
    lost = 0; anded = 0
    for (j = i + 1; j <= NS; j++) {
      s = SEP[j - 1]
      if (KW[j] == "then" || KW[j] == "do") s = "&&"
      else if (KW[j] == "else" || KW[j] == "elif") break
      if (s == "&&") anded = 1
      else if (s == ";" || s == "\n") { if (!EES[j - 1] || anded) lost = 1 }
      else break
      if (CONSULT[j]) break
      if (VERB[j] != "") {
        if (lost) { printf "sep\t%s\t%s\n", GNAME[i], VERB[j]; exit }
        if (masked) { printf "pipe\t%s\t%s\t%s\n", GNAME[i], LAST[i], VERB[j]; exit }
        break
      }
    }
  }
}'

# gd_gate_exit_check — refuse a gate whose exit status cannot reach the
# commit, push or merge after it. Two fork-free tests first: a command with no
# delivery word or no gate word (most of them) never starts awk.
gd_gate_exit_check() {
  local found kind gate a b tab
  case "$COMMAND" in *commit*|*push*|*merge*|*land-pr*) ;; *) return 0 ;; esac
  case "$COMMAND" in *test*|*ci-local*|*gate*|*ready*|*check*) ;; *) return 0 ;; esac
  found=$(printf '%s' "$COMMAND" | LC_ALL=C awk 'BEGIN { RS = "\001" } '"$GD_GATE_AWK" 2>/dev/null || true)
  [[ -n "$found" ]] || return 0
  tab=$'\t'
  kind=${found%%"$tab"*}; found=${found#*"$tab"}
  gate=${found%%"$tab"*}; found=${found#*"$tab"}
  a=${found%%"$tab"*}; b=${found#*"$tab"}
  if [[ "$kind" == pipe ]]; then
    gd_deny "A gate's exit status is lost before a commit, push or merge: '$gate' is piped into '$a', and without 'set -o pipefail' a pipeline exits with its LAST command's status, so '$b' runs even when the gate failed. Run the gate on its own and read its result first; or drop the pipe ('$gate … > gate.log 2>&1 && $b …', then read gate.log); or put 'set -o pipefail' (zsh: 'setopt pipefail') at the start of the command. Command: $GD_CMD"
  fi
  gd_deny "A gate and a commit, push or merge are joined by ';' or a line break: '$a' runs whether or not '$gate' passed. Join them with '&&' (and no pipe after the gate), or run the gate as its own call and '$a' once it is green. Command: $GD_CMD"
}
