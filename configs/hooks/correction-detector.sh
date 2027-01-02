#!/usr/bin/env bash
# correction-detector.sh — Detect user corrections and build a learning history
# exists-for: no incident recorded (added 2026-02-18 in 5e9103b); need: capture explicit corrections into corrections/history.jsonl and stats.json so rules can be learned from them · retire-when: an ablation shows correction-mined rules give no lift, and verify-task-completed.sh, /audit and radar no longer read what it writes
# Triggered by UserPromptSubmit
# Reads JSON from stdin: {"prompt": "user's message", ...}
# If a correction is detected, logs it, updates correction-stats.json, and reminds Claude to extract rules.

LIBDIR="$(cd "$(dirname "$0")" && pwd)/lib"

INPUT=$(cat)
PROMPT=$(echo "$INPUT" | jq -r '.prompt // empty')

if [[ -z "$PROMPT" ]]; then
  exit 0
fi

# Prompts starting with markup are harness-injected (<task-notification>) or
# pasted HTML dumps — not user corrections; they pollute the rule pipeline
if [[ "$PROMPT" == \<* ]]; then
  exit 0
fi

# A dispatched worker has no human in it. run-tasks.sh, run-tasks-parallel.sh,
# loop-runner.sh and orchestrator/worker.py export CLADE_WORKER_TASK_ID and pipe
# the task brief into `claude -p`, and that brief fires UserPromptSubmit like any
# prompt. A brief reads like a correction — "fix any clear …", "instead of",
# "不要" — so it was being persisted as an EXPLICIT correction, once per
# attempt: measured 2026-09-21, 13 of the fortnight's 72 explicit records were
# `/loop` briefs under .worktrees-*/task-N, three of them the same brief on
# three retries, and each one charged a rule miss to whichever rule shared the
# most words with it.
# Same marker mailbox-drain.sh and context-warning-drain.sh already gate on.
if [[ -n "${CLADE_WORKER_TASK_ID:-}" ]]; then
  exit 0
fi

# Mark ordinary prompts as well as corrections, before keyword filtering.
source "$LIBDIR/correction-pair.sh" 2>/dev/null || true
if declare -f cp_mark_prompt >/dev/null; then
  cp_mark_prompt "$INPUT" 2>/dev/null || true
fi

# ─── Match what the user typed, not what they pasted ─────────────────
# Matching runs on SCAN, not PROMPT. Claude Code wraps pasted text in
# <pasted_content …>…</pasted_content>, and a pasted web page or review brings
# its own "Go back to filtering menu", "actually" and "不对" — none of it the
# user talking. "要不要" (whether) contains 不要 and is a question, not a
# correction. Measured on one machine, 230 explicit records over 19 projects:
# 7 fired on 要不要 alone, and in one project 25 of 83 fired on text the user
# pasted or quoted rather than typed. Only the tagged part of that is visible
# here; untagged quotes are left to the judgement the notice below asks for.
_strip_pasted() {
  local s="$1" out=""
  while [[ "$s" == *"<pasted_content"* ]]; do
    out+="${s%%<pasted_content*}"
    s="${s#*<pasted_content}"
    if [[ "$s" == *"</pasted_content>"* ]]; then
      s="${s#*</pasted_content>}"
    else
      s=""   # unterminated: everything after the tag is still the paste
    fi
  done
  printf '%s' "$out$s"
}
SCAN="$(_strip_pasted "$PROMPT")"
SCAN="${SCAN//要不要/}"

# ─── A tag question asks; it does not reject ─────────────────────────
# 对不对 ("right or not?") closes a statement the user wants confirmed, and it
# carries 不对 inside it, so every confirmation question fired as a correction.
# Measured on a hand-labelled set: 364 messages the owner typed in a Workflow
# run's lead session within 6 h after the run ended (one owner, 2026-09-22 →
# 10-22, mostly Chinese dictation), 37 of them labelled a rejection — the result
# is wrong or the goal was misread (R, 16) or a delivered artifact has a concrete
# flaw (D, 21). Replayed through this hook as of 2026-10-22, it fired on 32 and
# 13 were R/D: precision 41%, recall 35%. 9 of the 19 false fires were a 对不对
# tag. Stripping it leaves 23 fires, 13 R/D: precision 57%, recall unchanged.
# That gain holds outside the set. The owner typed 849 main-thread messages on
# the same machine 2026-08-26 → 10-23; on the 490 of them not in the labelled
# set (unlabelled), the strip silenced 5 fires and all 5 were tag questions.
# (The records the installed hooks actually wrote for the labelled messages,
# older versions included, scored 33% and 41%.)
#
# The strip ignores word boundaries, so a real 不对 that sits beside another 对
# is split off first, or the strip would delete it with the tag:
#  - after a word ending in 对 — 绝对不对 (absolutely wrong), 比对不对 (the
#    comparison is wrong) — a space goes between the word and 不对;
#  - when 不对 follows 不对 — 不对不对 ("no, no"), or a tag running straight
#    into a rejection in unpunctuated dictation (…对不对不对是两个…) — a space
#    goes between them, repeated until no adjacent pair is left.
# Of the 849 messages, none holds a 对-word or a tag right before 不对 and one
# holds 不对不对, so this changes no measured result; it keeps what the hook
# caught before the strip. Bash string ops are builtins, so none of it adds a
# process to the sync path.
#
# Only 对不对 needs a rule. The other tags — 是不是, 对吧, 对吗, 是吗, a trailing
# "right?" — hold no trigger, so they can only ride along with a trigger in the
# statement they confirm, and that statement can itself be the rejection ("不对，
# 我们只要第二版，对吧？"). In the 849 messages above, 24 sentences end in one of
# them and none holds a trigger, so nothing is dropped for them.
# Left firing on purpose: a bare trailing 不对 used as a tag. The same position
# holds real rejections ("…这样显示就不对"); in the labelled set, sentence-final
# 不对 was a tag once and a rejection four times.
for _w in 绝对 比对 核对 校对 相对 针对 配对; do SCAN="${SCAN//${_w}不对/${_w} 不对}"; done
while [[ "$SCAN" == *不对不对* ]]; do SCAN="${SCAN//不对不对/不对 不对}"; done
SCAN="${SCAN//对不对/}"

# Correction patterns (Chinese + English)
# Bare 应该 is out. In spoken Chinese it mostly means "probably" (应该是14,
# 应该是我起的头) and it was the ONLY trigger for 80 of the 230 records — 35% of
# everything this hook ever fired on. The forms aimed at the assistant stay:
# 你应该 (you should have) and 不应该 (shouldn't).
#
# Everything after 不应该 was added for rejections the earlier list missed on
# the labelled set above, and is measured only there. 不太对 (not quite right;
# 不对 needs the two characters side by side), 不满意, 没懂, 打不开 and 说的太多
# are the only trigger in 6 labelled rejections, which lifts the replay to 29
# fires, 19 R/D: precision 66%, recall 51%. That gain is IN-SAMPLE — each of
# the 6 was read off the message it now matches. Across the 490 messages
# outside the set the phrasings added 1 fire (不太对, in a request to tidy stale
# docs, not a rejection) and caught no rejection. 理解错, 做多了 and 四不像
# appear only in labelled rejections that already fire on another word, and
# 说得太多 (the 得 spelling of 说的太多) appears nowhere: those four are
# unmeasured, kept because each names a rejection outright. Still missed:
# complaints with no rejection word at all ("the button should stay in one
# place", "this page is too large").
PATTERNS=(
  '不要|别用|错了|改回|不对|别这样|重新|撤回|你应该|不应该|不太对|理解错|没懂|不满意|打不开|做多了|四不像|说的太多|说得太多'
  '(^|[^a-zA-Z])(wrong|revert|undo|rollback|actually|instead|should have|shouldn'\''t have|go back|put back|change back|not what I)($|[^a-zA-Z])'
  '(^|[^a-zA-Z])(no,? *(use|do|make|try|put))($|[^a-zA-Z])'
)

MATCHED=false
MATCHED_TERM=""
for i in "${!PATTERNS[@]}"; do
  MATCHED_TERM=$(printf '%s' "$SCAN" | grep -oiE "${PATTERNS[$i]}" 2>/dev/null | head -n 1)
  if [[ -n "$MATCHED_TERM" ]]; then
    MATCHED=true
    # The English patterns capture one boundary character on each side.
    if (( i > 0 )); then
      MATCHED_TERM=$(printf '%s' "$MATCHED_TERM" | sed -E 's/^[^A-Za-z]+//; s/[^A-Za-z]+$//')
    fi
    break
  fi
done

# ─── Closed decisions ────────────────────────────────────────────────
# "不要再提…", "别再问", "我说过了", "又在问", "don't mention X", "I already told
# you", "it's paused": the owner is closing a question, not only correcting an
# answer. The rule pipeline below turns that into a procedure, the wrong artifact
# for a scoped fact ("never name vendor X in this app"), and the fact stayed in
# one repository's memory: measured 2026-12-07 over the author's memory stores,
# 14 re-raised decisions across 8 repositories. So such a prompt also appends
# one line to the decisions-of-record ledger that session-context.sh loads in
# every later session (further down). A closed decision is a correction even
# when none of PATTERNS fires (别再问 and 我说过 hold no trigger word), so it
# opens the gate too.
# What closes nothing: 我说过 with no particle or punctuation after it ("我说过的
# 那个文件", the file I mentioned, refers back); 提交 (commit) inside 不要再提 or 又提,
# deleted from the text matched; and a bare 暂停/"paused", which is as often a
# status ("训练暂停了", the training paused) as a decision, so a project or
# workstream has to be what is paused.
DECISION_PATTERN='不要再提|别再提|不要再问|别再问|不用再问|不要再提醒|别再提醒|(不要|别|再)一直提醒|我(之前|早就|已经)?(跟你)?说过(了|啊|吧|，|,|。|[.]|!|！| |$)|早就说过|说过多少次|又(在)?(问|提)|已经暂停|(这个|这块|那个|项目|工作)(先|已经)?暂停|(^|[^a-zA-Z])((do not|don'\''t|never|stop) (mention|mentioning|asking|ask (me )?(again|about)|bring(ing)? (it|this|that) up|raising)|I (already|have already|'\''ve already) told you|I told you (already|before)|(project|workstream|work) (is|was) paused|(it|this|that)('\''s| is) paused)($|[^a-zA-Z])'
DECISION_TERM=$(printf '%s' "${SCAN//提交/}" | grep -oiE "$DECISION_PATTERN" 2>/dev/null | head -n 1 \
  | sed -E 's/^[[:punct:][:space:]]+//; s/[[:punct:][:space:]]+$//')
if [[ -n "$DECISION_TERM" ]] && ! $MATCHED; then
  MATCHED=true
  MATCHED_TERM="$DECISION_TERM"
fi

# A relay is still a prompt boundary. Route it before the keyword exit so
# questions and answers survive too. Require the complete first line on the
# original prompt: stripping a paste or a question can expose a quoted label.
# Wire format: [relay] from=ID to=ID kind=KIND private=0[ task=ID]\nBODY
# For older senders the private file lists reserved literal "ID:" prefixes,
# one per line. No regexes, substrings, or sender names shipped with the hook.
_cd_is_relay() {
  local head="${1%%$'\n'*}" id='[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,63}' header tag file
  head="${head#"${head%%[![:blank:]]*}"}"
  header="^\\[relay\\] from=($id) to=($id) kind=(order|question|answer|refusal|correction|result|auto) private=([01])( task=($id))?$"
  if [[ "$1" == *$'\n'* && "$head" =~ $header ]]; then
    CD_FROM=${BASH_REMATCH[1]} CD_TO=${BASH_REMATCH[2]} CD_KIND=${BASH_REMATCH[3]}
    CD_PRIVATE=${BASH_REMATCH[4]} CD_TASK=${BASH_REMATCH[6]}
    CD_BODY="${1#*$'\n'}"
    return 0
  fi
  [[ "$head" =~ ^($id):[[:blank:]] ]] || return 1
  tag="${BASH_REMATCH[1]}:"
  file="${CLADE_RELAY_PATTERNS_FILE:-$HOME/.local/state/clade/relay-patterns}"
  [[ -f "$file" ]] || return 1
  # Only a private list can reserve a prefix. Validate the descriptor we
  # read, and leave the prompt on the owner path on any error.
  python3 -I - "$file" "$tag" 2>/dev/null <<'PY' || return 1
import os, stat, sys

fd = os.open(sys.argv[1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
info = os.fstat(fd)
if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1):
    sys.exit(1)
labels = os.fdopen(fd, "rb").read(65537)
sys.exit(0 if len(labels) <= 65536 and sys.argv[2].encode() in labels.splitlines() else 1)
PY
  # Legacy senders have no explicit disclosure bit. Retain metadata only.
  CD_FROM=${tag%:} CD_TO=${CLADE_RELAY_TO:-} CD_KIND=auto CD_PRIVATE=1 CD_TASK=""
  [[ "$CD_TO" =~ ^$id$ ]] || CD_TO=""
  CD_BODY="${1#*"$tag"?}"
}

CD_AGENT=false
if _cd_is_relay "$PROMPT"; then
  CD_AGENT=true
elif ! $MATCHED; then
  exit 0
fi

# ─── Redact secrets BEFORE any disk write ─────────────────────────────
# Everything below persists the prompt: history.jsonl and, further down,
# cross-project-rules.jsonl. On installs where ~/.claude/corrections is a
# symlink into a shared mount those files are group-readable at 0664, so a
# credential pasted into a correction ("no, that's wrong, the key is …") used
# to land there verbatim and stay. The MODEL still sees the prompt unmasked —
# it is the user's own message, already in the transcript — only the persisted
# copy is masked.
#
# Placed AFTER the correction gate on purpose: this is a sync UserPromptSubmit
# hook, and spawning python3 on every prompt (~31ms) would tax the common path
# that exits above without writing anything.
#
# Redact THEN bound (cp_bound_prompt runs later, on PROMPT_SAFE): clipping
# first can cut a token below its length threshold — `sk-` plus 15 of 20
# required chars stops matching — and persist a partial credential.
#
# The helpers live here rather than in lib/correction-pair.sh so a missing or
# stale lib cannot silently restore the unmasked write path.

# Fallback DETECTION ERE (POSIX, no \b — mirrors configs/scripts/checks.sh
# SECRET_ERE plus the sk-/sk_ shapes redact.py knows). Open-ended {N,} counts
# so a longer token still matches. Used only when python3 or redact.py is
# unavailable.
# The SAME string appears in configs/scripts/checks.sh as SECRET_ERE, and
# tests/test-checks.sh asserts they are byte-identical. Two divergent copies is
# what the 2026-09-02 review found: this one had no leading boundary (so
# `task_<32 alnum>` false-positived) and was missing four shapes redact.py
# masks, while checks.sh had the boundary and was missing others. A fallback
# detector that disagrees with the real one is a fallback nobody can reason
# about, so the copies are now pinned equal by a test rather than by intent.
CD_SECRET_ERE='-----BEGIN [A-Z ]*PRIVATE KEY-----|AKIA[0-9A-Z]{16,}|gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{22,}|sk-ant-[A-Za-z0-9_-]{40,}|(^|[^A-Za-z0-9_-])sk-(proj-)?[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{35,}|xox[baprs]-[A-Za-z0-9-]{10,}|(^|[^A-Za-z0-9_])(sk|rk|pk)_(live|test)_[A-Za-z0-9]{20,}|(^|[^A-Za-z0-9_])(sk|rk|ak)_[A-Za-z0-9]{32,}|eyJ[A-Za-z0-9_=-]{10,}[.]eyJ[A-Za-z0-9_=-]{10,}[.][A-Za-z0-9_=-]{10,}|(^|[^A-Za-z0-9_])[A-Z_]*(API_?KEY|SECRET|PASSWORD|PASSWD|TOKEN|AUTH)[A-Z_]*[[:space:]:=]+["'"'"']?[^[:space:]"'"'"']{12,}'

# Sibling copy first. The same relative path resolves in BOTH layouts:
# in-repo configs/hooks/../scripts, installed ~/.claude/hooks/../scripts.
_cd_redact_py() {
  local sib
  sib="$(cd "$(dirname "$0")/../scripts" 2>/dev/null && pwd)"
  if [[ -n "$sib" && -f "$sib/redact.py" ]]; then
    printf '%s' "$sib/redact.py"
  elif [[ -f "$HOME/.claude/scripts/redact.py" ]]; then
    printf '%s' "$HOME/.claude/scripts/redact.py"
  fi
}

# _cd_redact_prompt <text> — echo text with credentials masked. Never fails
# open: a redact.py that raises on import (a malformed pattern does) exits
# non-zero, so control falls through to the degraded path below rather than
# returning the raw text.
_cd_redact_prompt() {
  local text="$1" py masked rc
  py="$(_cd_redact_py)"
  if [[ -n "$py" ]] && command -v python3 >/dev/null 2>&1; then
    if masked=$(printf '%s' "$text" | python3 "$py" 2>/dev/null); then
      printf '%s' "$masked"
      return 0
    fi
  fi
  # Degraded path: DETECT and withhold, never substitute. The PEM pattern
  # matches only the `-----BEGIN … PRIVATE KEY-----` line, and sed sees one line
  # at a time, so a sed replacement would leave the key body on disk — and a
  # partial credential is still a credential. (Until the quantifiers became
  # open-ended {N,}, a substitution also kept a long token's tail.) Dropping the
  # text of one correction is cheaper than persisting any part of a key.
  printf '%s' "$text" | grep -qE -e "$CD_SECRET_ERE" 2>/dev/null
  rc=$?
  if [[ $rc -eq 0 ]]; then
    printf '[prompt withheld: secret detected, redactor unavailable]'
  elif [[ $rc -ge 2 ]]; then
    printf '[prompt withheld: redactor unavailable]'   # grep itself errored
  else
    printf '%s' "$text"
  fi
}

# ─── Session link, resolved from the INPUT before the record is written ──
# A corrected session is a ready-made eval ("Sessions where an engineer corrected
# or reverted the agent are ready-made evals", Migdal, Quesma, 2026-10-01), but
# only while its transcript can be found, and Claude Code deletes transcripts
# after 30 days. No record linked to one: none of the 1,636 records in the
# author's history.jsonl on 2026-11-05 carried a session field, because the id
# was resolved only for the private-session check further down, after the
# append. Every day without the link lost a day of corrected sessions for good.
#
# One jq call, here, and the private-session check reuses it. The write path
# spawns one process fewer than the `jq | tr` pair it replaces, and the common
# path (a prompt that is not a correction, which exited above) spawns nothing.
#
# session_id keeps that check's character set plus Kimi's session_ underscore:
# [A-Za-z0-9_-], everything else deleted. transcript_path is kept only as a string of at most 1024
# characters with no control character (C0, DEL, C1). Anything else is DROPPED,
# not trimmed: a trimmed path names a file that does not exist. Unknown is null
# in the record. revert-detector.sh carries the same filter, and
# tests/test-correction-pairing.sh feeds both hooks the same inputs.
_CD_TAB=$'\t'
_CD_LINK=$(printf '%s' "$INPUT" | jq -r '
  [ (.session_id // "" | tostring | explode
       | map(select((. >= 48 and . <= 57) or (. >= 65 and . <= 90) or (. >= 97 and . <= 122) or . == 45 or . == 95))
       | implode),
    (.transcript_path // ""
       | if type == "string" and length <= 1024
            and (explode | all(. >= 32 and . != 127 and (. < 128 or . > 159)))
         then . else "" end) ]
  | join("\t")' 2>/dev/null)
[[ "$_CD_LINK" == *"$_CD_TAB"* ]] || _CD_LINK="$_CD_TAB"
_CD_SID="${_CD_LINK%%"$_CD_TAB"*}"
_CD_TRANSCRIPT="${_CD_LINK#*"$_CD_TAB"}"

# Observations for orchestration only. Never publish an agent message as
# owner feedback, even if the local store is unavailable. Do not include
# text in a diagnostic or expose it on a command line.
if $CD_AGENT; then
  if [[ -f "${CLAUDE_PROJECT_DIR:-$PWD}/.claude/conversation-mode" ]] \
    || [[ -n "$_CD_SID" && -f "$HOME/.claude/private-sessions/$_CD_SID" ]]; then
    CD_PRIVATE=1
  fi
  CD_KIND_SOURCE=declared
  if [[ "$CD_KIND" == auto ]]; then
    CD_KIND_SOURCE=inferred
    case "$CD_BODY" in
      *'?'|*'？') CD_KIND=question ;;
      [Nn]o,\ *|[Cc]annot\ *|[Rr]efused*|不能*|拒绝*) CD_KIND=refusal ;;
      [Yy]es*|[Aa]nswer:*|可以*|是的*) CD_KIND=answer ;;
      [Rr]esult:*|[Dd]one*|完成*) CD_KIND=result ;;
      *) if $MATCHED; then CD_KIND=correction; else CD_KIND=order; fi ;;
    esac
  fi
  [[ "$CD_PRIVATE" == 1 ]] && CD_BODY=""
  # Redact identifiers too. No unredacted body is passed to the writer.
  printf -v CD_FIELDS '%s\n%s\n%s\n%s\n%s' "$CD_FROM" "$CD_TO" "$CD_TASK" "$_CD_SID" "$CD_BODY"
  CD_SAFE=$(_cd_redact_prompt "$CD_FIELDS")
  if ! printf '%s' "$CD_SAFE" | python3 -I - "$CD_KIND" "$CD_KIND_SOURCE" "$CD_PRIVATE" 3<&0 2>/dev/null <<'PY'
import datetime, fcntl, json, os, stat, sys
from pathlib import Path

# Like compact_reminder.py, honor a private ancestor and profile markers
# when the hook runs in a subdirectory or under a different client.
def private_scope(session):
    try:
        projects = {Path.cwd().resolve()}
        if os.environ.get("CLAUDE_PROJECT_DIR"):
            projects.add(Path(os.environ["CLAUDE_PROJECT_DIR"]).resolve())
        ancestors = {p for project in projects for p in (project, *project.parents)}
        if any((p / ".claude/conversation-mode").exists() for p in ancestors):
            return True
        home = Path.home()
        configs = [home / ".claude", *(home / ".claude-profiles").glob("*")]
        if os.environ.get("CLAUDE_CONFIG_DIR"):
            configs.append(Path(os.environ["CLAUDE_CONFIG_DIR"]))
        for config in configs:
            if session and (config / "private-sessions" / session).exists():
                return True
            listing = config / "private-projects"
            if listing.exists() or listing.is_symlink():
                if not listing.is_file():
                    return True
                for line in listing.read_text(encoding="utf-8").splitlines():
                    path = Path(line.strip())
                    if path.is_absolute() and path.resolve() in ancestors:
                        return True
    except (OSError, UnicodeError, RuntimeError, ValueError):
        return True
    return False

fields = os.fdopen(3, encoding="utf-8").read().split("\n", 4)
sender, recipient, task, sid, body = (fields + [""] * 5)[:5]
private = sys.argv[3] == "1" or private_scope(sid)
row = dict(type="agent_message", timestamp=datetime.datetime.now(datetime.timezone.utc).isoformat(),
           to=recipient or None, task=task or None, session_id=sid or None,
           kind=sys.argv[1], kind_source=sys.argv[2], private=private,
           text=None if private else body[:4096] or None)
row["from"] = sender or None

# Open relative to each verified directory. A symlink, FIFO or shared file
# must never redirect a private append to another destination.
os.umask(0o077)
directory = os.open(os.environ["HOME"], os.O_RDONLY | os.O_DIRECTORY)
for name in (".local", "state", "clade", "orchestration"):
    try:
        os.mkdir(name, 0o700, dir_fd=directory)
    except FileExistsError:
        pass
    directory = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
info = os.fstat(directory)
if info.st_uid != os.getuid() or info.st_mode & 0o077:
    sys.exit(1)
fd = os.open("messages.jsonl", os.O_APPEND | os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
             0o600, dir_fd=directory)
info = os.fstat(fd)
if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) != 0o600):
    sys.exit(1)
fcntl.flock(fd, fcntl.LOCK_EX)
data = (json.dumps(row, ensure_ascii=False) + "\n").encode()
if os.write(fd, data) != len(data):
    sys.exit(1)
PY
  then
    echo "correction-detector: cannot append private agent message" >&2
  fi
  exit 0
fi

PROMPT_SAFE="$(_cd_redact_prompt "$PROMPT")"
# Fail closed. If the redactor produced nothing at all, the record keeps its
# timestamp/project/type (the counting signal) but no text — never the raw
# prompt, which is exactly the leak this block exists to stop.
[[ -z "$PROMPT_SAFE" ]] && PROMPT_SAFE="[prompt withheld: redactor unavailable]"

# Log to correction history
CORRECTIONS_DIR="$HOME/.claude/corrections"
mkdir -p "$CORRECTIONS_DIR"

HISTORY_FILE="$CORRECTIONS_DIR/history.jsonl"
TIMESTAMP=$(date -u +%Y-%m-%dT%H:%M:%SZ)
PROJECT="${CLAUDE_PROJECT_DIR:-$(pwd)}"

# `repo` — the main worktree of the repository PROJECT is in — written beside
# `project`, so a reader can count one repository once however many checkouts
# and subdirectories it was corrected from (lib/repo-key.sh). Additive: a
# reader of `project` sees what it always did. One git call, and only here,
# past the gate: a prompt that is not a correction never reaches this line.
REPO="$PROJECT"
if source "$LIBDIR/repo-key.sh" 2>/dev/null && declare -f cp_repo_key >/dev/null 2>&1; then
  REPO=$(cp_repo_key "$PROJECT")
  REPO="${REPO:-$PROJECT}"
fi

# ─── Domain, computed BEFORE the record is written ────────────────────
# This used to run after the append, so `domain` was never a field of a history
# record — 0 of 983. session-scorecard.sh selects `.domain` from this file to
# decide which rules had a correction in their area this session, so every
# record classified as `unknown`, the domain match never fired, and
# `record_rule_hit` fired for every rule on every run. Rule-effectiveness
# counts were noise measuring nothing.
#
# The detection was also nested inside the stats-file branch, so a machine
# without stats.json computed no domain at all. It is unconditional now: the
# history record needs it whether or not the counter file exists.
#
# ── The second half: the INPUT, not the vocabulary ──
# Moving the call fixed the field's ABSENCE, not its VALUE. Every record written
# since still read `unknown` — 37 of 37 on this machine, 2026-09-02 → 2026-09-08
# — because detect_domain's default input was `git diff … HEAD`, and
# UserPromptSubmit is precisely when that is empty: the user says "that's wrong"
# after the work has been committed.
#
# WHAT `domain` MEANS, now decided rather than inherited: the area of the work
# being rejected. A correction rejects what CLAUDE did, so the primary evidence
# is the session edit shadow — the files Claude wrote — which is the only record
# of that work surviving a commit. The working tree and the last commit remain
# below it inside domain-detect.sh, for sessions with no shadow (no session_id,
# no scratch root, another machine).
#
# The redefinition propagates into stats.json and every rule-miss count, which
# is why this was filed as a decision rather than patched. It costs nothing to
# adopt: there is no domain series to invalidate, only a broken one to start —
# every record carrying the field reads `unknown`, and stats.json's `unknown`
# bucket holds 554 of its 616 counts.
DOMAIN_FILES=""
if declare -f cp_recent_files >/dev/null 2>&1; then
  # The same eight files the concrete-signal block lists further down, so the
  # domain and the evidence shown to the model describe the same work. The
  # shadow stores ABSOLUTE paths; strip the project prefix so the classifier
  # sees the shape git emits and no directory ABOVE the project can decide the
  # domain (a checkout under ~/auth-svc/ would otherwise read as `security`).
  DOMAIN_FILES=$(cp_recent_files "$(cp_session_key "$INPUT")" 8 2>/dev/null \
    | while IFS= read -r _dp; do
        [[ -n "$_dp" ]] || continue
        printf '%s\n' "${_dp#"${PROJECT%/}/"}"
      done)
fi
if [[ -d "$PROJECT" ]]; then
  source "$LIBDIR/domain-detect.sh" 2>/dev/null
  pushd "$PROJECT" >/dev/null 2>&1 && detect_domain "$DOMAIN_FILES" 2>/dev/null; popd >/dev/null 2>&1
fi
# An explicit list never cascades, so a shadow that classifies to nothing (only
# .md files, say) must not end the search — retry against the repository.
if [[ "${DOMAIN:-unknown}" == "unknown" && -n "$DOMAIN_FILES" && -d "$PROJECT" ]]; then
  pushd "$PROJECT" >/dev/null 2>&1 && detect_domain 2>/dev/null; popd >/dev/null 2>&1
fi
DOMAIN="${DOMAIN:-unknown}"

# jq filter, not a shell string — the $-names are jq variables bound by the
# --arg flags below. One filter for both write paths, so they cannot drift.
# shellcheck disable=SC2016
CD_RECORD='{timestamp: $ts, prompt: $prompt, project: $project, repo: $repo, domain: $domain, type: $type,
            session_id: ($sid | if . == "" then null else . end),
            transcript_path: ($tp | if . == "" then null else . end)}'

if declare -f cp_append_history >/dev/null 2>&1; then
  cp_append_history "$HISTORY_FILE" \
    --arg ts "$TIMESTAMP" \
    --arg prompt "$(cp_bound_prompt "$PROMPT_SAFE")" \
    --arg project "$PROJECT" \
    --arg repo "$REPO" \
    --arg domain "$DOMAIN" \
    --arg type "explicit" \
    --arg sid "$_CD_SID" \
    --arg tp "$_CD_TRANSCRIPT" \
    "$CD_RECORD"
else
  jq -nc \
    --arg ts "$TIMESTAMP" \
    --arg prompt "$PROMPT_SAFE" \
    --arg project "$PROJECT" \
    --arg repo "$REPO" \
    --arg domain "$DOMAIN" \
    --arg type "explicit" \
    --arg sid "$_CD_SID" \
    --arg tp "$_CD_TRANSCRIPT" \
    "$CD_RECORD" >> "$HISTORY_FILE"
fi

# ─── Auto-increment domain stats ──────────────────────────────────────
# Per-host, and outside corrections/, which may be a git sync store: two hosts
# rewriting one JSON object is a conflict no merge rule can settle. It was among
# the files that stopped one host syncing for 33 days and another for 14
# (2026-11-07, 2026-12-15).
STATS_FILE="$HOME/.claude/correction-stats.json"
LEGACY_STATS_FILE="$CORRECTIONS_DIR/stats.json"
# Every domain detect_domain can return, and nothing else. Four were missing —
# devops, security, cli and mobile — so their increments landed on a key nothing
# had seeded. jq's `// 0` hid it, but a fresh stats.json then advertised a
# smaller vocabulary than the classifier has, and `cli` is the single most
# likely domain for a shell-heavy repository. Pinned by tests/test-correction-
# pairing.sh, which reads the vocabulary out of lib/domain-detect.sh.
_STATS_SEED='{"frontend":0,"backend":0,"schema":0,"ml":0,"ios":0,"android":0,"mobile":0,"systems":0,"devops":0,"security":0,"cli":0,"academic":0,"unknown":0}'
# Initialize on first run, carrying over the counts kept at the old path. That
# file is read and left alone: deleting a tracked file here would conflict on a
# host that still writes it.
if [[ ! -f "$STATS_FILE" ]] && command -v jq &>/dev/null; then
  if jq -e 'type == "object"' "$LEGACY_STATS_FILE" >/dev/null 2>&1; then
    cp "$LEGACY_STATS_FILE" "$STATS_FILE"
  else
    printf '%s\n' "$_STATS_SEED" > "$STATS_FILE"
  fi
fi
# SELF-HEAL. The increment below is `jq ... file > tmp && mv || rm -f tmp`, which
# fails silently when the file is not valid JSON — and it was: the real file on
# the author's machine held two nested sets of unresolved `<<<<<<< Updated
# upstream` / `>>>>>>> Stashed changes` conflict markers, so every increment had
# been a no-op for an unknown length of time and nobody could tell, because a
# counter that stops counting looks exactly like a quiet week. Keep the backup
# out of corrections/, which may be a sync store: its conflict markers otherwise
# refuse every later push. It may be the only copy, so it goes to the per-user
# state dir, which survives a reboot; the runtime root (tmpfs or /tmp, cleared at
# boot) is the fallback. A dir that resolves inside corrections/ (an
# XDG_STATE_HOME pointed there) is skipped like an unusable one; neither usable
# means no backup, never a fallback into the synced directory. Resolve it only
# on this rare corrupt path.
if [[ -f "$STATS_FILE" ]] && command -v jq &>/dev/null \
   && ! jq -e . "$STATS_FILE" >/dev/null 2>&1; then
  if source "$LIBDIR/runtime-dir.sh" 2>/dev/null; then
    _CD_SYNC_P=$(cd "$CORRECTIONS_DIR" 2>/dev/null && pwd -P)
    for _CD_HELPER in clade_persistent_state_dir clade_state_dir; do
      _CD_CORRUPT_DIR=$("$_CD_HELPER" corrupt-backups 2>/dev/null) || continue
      _CD_BACKUP_P=$(cd "$_CD_CORRUPT_DIR" 2>/dev/null && pwd -P)
      case "$_CD_BACKUP_P/" in
        "/"|"$_CD_SYNC_P"/*) continue ;;
      esac
      # The pid keeps two repairs in one second from overwriting each other's
      # backup; the timestamp alone did (cp -f), and a backup may be the only copy.
      cp -f "$STATS_FILE" \
        "$_CD_BACKUP_P/${STATS_FILE##*/}.corrupt.$(date -u +%Y%m%dT%H%M%SZ).$$" 2>/dev/null || true
      break
    done
  fi
  unset _CD_HELPER _CD_CORRUPT_DIR _CD_SYNC_P _CD_BACKUP_P
  printf '%s\n' "$_STATS_SEED" > "$STATS_FILE"
fi
if [[ -f "$STATS_FILE" ]] && command -v jq &>/dev/null; then
  # Atomically increment the counter for the domain resolved above.
  TMP_STATS=$(mktemp)
  jq --arg d "$DOMAIN" '.[$d] = ((.[$d] // 0) + 1)' "$STATS_FILE" > "$TMP_STATS" 2>/dev/null \
    && mv "$TMP_STATS" "$STATS_FILE" \
    || rm -f "$TMP_STATS"
fi

# The personal file is shared by worktrees. Never fall back to a synced
# global file when a project exists but its private directory is unsafe.
RULES_PATH="$HOME/.claude/corrections/rules.md"
RULES_LIMIT=50
PERSONAL_RULES=""
if [[ "$PROJECT" != "$HOME" && ( -e "$REPO/.git" || -f "$REPO/CLAUDE.md" || -d "$REPO/.claude/corrections" ) ]]; then
  source "$LIBDIR/private-rules.sh" 2>/dev/null
  PERSONAL_RULES=$(clade_project_rules "$PROJECT" create 2>/dev/null)
  RULES_PATH="${PERSONAL_RULES:-no file (skip saving this rule)}"
  RULES_LIMIT=100
fi

# ─── Effectiveness tracking: check if existing rules should have prevented this ───
source "$LIBDIR/rule-effectiveness.sh" 2>/dev/null || true
source "$LIBDIR/rule-utils.sh" 2>/dev/null || true

# Check if a rule already exists for this domain → rule miss (only the best match)
# Only record one miss per correction to avoid inflating miss rates for busy domains
_candidates=()
for rf in "$HOME/.claude/corrections/rules.md" "$PERSONAL_RULES" "$PROJECT/.claude/corrections/rules.md"; do
  [[ -f "$rf" && "$DOMAIN" != unknown ]] || continue
  parse_rules "$rf" 2>/dev/null || continue
  for (( _i=0; _i<${#RULE_CATEGORIES[@]}; _i++ )); do
    if [[ "${RULE_CATEGORIES[$_i]}" == "$DOMAIN" ]]; then
      _candidates+=("${RULE_TEXTS[$_i]}")
    fi
  done
done
if (( ${#_candidates[@]} )); then
  # Score all candidates together. Never put the owner's prompt on argv.
  _best=$(printf '%s\0' "$PROMPT" "${_candidates[@]}" | rule_best_overlap 2>/dev/null)
  if [[ "$_best" =~ ^[0-9]+$ ]]; then
    _hash=$(rule_hash "${_candidates[$_best]}" 2>/dev/null)
    [[ -n "$_hash" ]] && record_rule_miss "$_hash" 2>/dev/null
  fi
fi

# ─── Conversation-mode projects ──────────────────────────────────────
# A repository that is a conversation rather than a codebase declares it with
# .claude/conversation-mode (see session-context.sh). There a slip is fixed in
# the reply, lessons go where the project's own CLAUDE.md says, and the
# engineering notice below — root causes for "what is wrong with the code",
# a rule line for rules.md — does not apply. Measured on one such repository:
# every correction became a rule, 103 of them were promoted into the context
# loaded by every chat, and 13 recorded that an earlier rule had not prevented
# the same mistake. The cross-project log is skipped too: it lives in the sync
# store, which has its own remote, and conversation text does not belong there.
# A session can be private wherever it was started: a personal-mode skill marks
# it by touching ~/.claude/private-sessions/<session_id>. _CD_SID was resolved
# above, before the history append, with this check's character set.
if [[ -f "$PROJECT/.claude/conversation-mode" ]] \
   || { [[ -n "$_CD_SID" ]] && [[ -f "$HOME/.claude/private-sessions/$_CD_SID" ]]; }; then
  CONTEXT="A possible correction was detected in the prompt above (keyword: '${MATCHED_TERM}'). This project is in conversation mode. Keyword matching is often wrong: a question, a hedge, or text the user quoted or pasted is not a correction, so first decide whether the user is telling you that something you said or did was wrong. If not, ignore this note. If so, fix it in your reply in one plain sentence and carry on, with no apology paragraph. Record it only if the same kind of mistake has happened before, or it had real consequences (a wrong fact saved to a file, money, health, a decision made on it), and then only where this project's CLAUDE.md says lessons are kept. Do not append to .claude/corrections/rules.md, and write nothing about this conversation under ~/.claude: that directory syncs to a remote."
  jq -n --arg ctx "$CONTEXT" \
    '{"hookSpecificOutput":{"hookEventName":"UserPromptSubmit","additionalContext":$ctx}}'
  exit 0
fi

# ─── Decisions of record: append the closed decision ─────────────────
# One line, `date | scope | decision | never-mention terms`, to the private
# ledger session-context.sh reads (format documented there). Below the
# conversation-mode exit, so a private conversation never reaches it, and it
# persists PROMPT_SAFE only: redacted, pasted content stripped, one line, 200
# characters at most, `|` (the field separator) replaced. The scope is this
# project, never `global`: a keyword match is a guess, and the notice asks the
# model to widen, fix or delete the line. A file past 64 KiB takes no more, and
# a line already recorded for this scope is not added twice.
DECISIONS_FILE="${CLADE_DECISIONS_FILE:-$HOME/.claude/decisions-of-record.md}"
DECISION_NOTE=""
# _cd_append_decision <ledger> <scope> <text> — echo the line it appended;
# exit 2 when that line is already there, 1 when nothing could be written.
_cd_append_decision() {
  local f="$1" scope="$2" text="$3" line size
  mkdir -p "$(dirname "$f")" 2>/dev/null || return 1
  [[ -f "$f" ]] && size=$(wc -c < "$f" 2>/dev/null | tr -d ' ')
  [[ "${size:-0}" -lt 65536 ]] || return 1
  grep -qF -- " | ${scope} | ${text} |" "$f" 2>/dev/null && return 2
  if [[ ! -e "$f" ]]; then
    ( umask 077
      printf '%s\n' \
        '# Decisions of record: questions the owner has closed. One per line:' \
        '#   YYYY-MM-DD | scope | decision | never-mention terms' \
        '# scope is `global` or comma-separated path globs (~ is $HOME). session-context.sh' \
        '# injects the lines whose scope matches the session directory; correction-detector.sh' \
        '# appends "(auto, unreviewed)" lines for review. Private: keep it out of every repository.' \
        > "$f" ) 2>/dev/null || return 1
  fi
  line="$(date +%Y-%m-%d) | ${scope} | ${text} |"
  if command -v flock >/dev/null 2>&1; then
    { flock -x 9 2>/dev/null; printf '%s\n' "$line" >&9; } 9>>"$f" 2>/dev/null || return 1
  else
    printf '%s\n' "$line" >> "$f" 2>/dev/null || return 1
  fi
  printf '%s' "$line"
}
if [[ -n "$DECISION_TERM" && "$PROMPT_SAFE" != "[prompt withheld"* ]]; then
  _dtext="$(_strip_pasted "$PROMPT_SAFE")"
  _dtext="${_dtext//$'\n'/ }"; _dtext="${_dtext//$'\r'/ }"; _dtext="${_dtext//$'\t'/ }"
  _dtext="${_dtext//|//}"
  _dtext=$(printf '%s' "$_dtext" | tr -s ' ')
  _dtext="${_dtext#"${_dtext%%[! ]*}"}"; _dtext="${_dtext%"${_dtext##*[! ]}"}"
  [[ ${#_dtext} -gt 200 ]] && _dtext="${_dtext:0:200}…"
  _dscope="${PROJECT%/}"
  [[ "$_dscope" == "$HOME" ]] && _dscope="~"
  # A literal ~ on purpose: session-context.sh expands it, so the line reads the
  # same on every machine whatever its home path.
  # shellcheck disable=SC2088
  [[ "$_dscope" == "$HOME/"* ]] && _dscope="~/${_dscope#"$HOME/"}"
  # `|` splits fields and `,` splits globs; `?` still matches the comma.
  _dscope="${_dscope//|//}"; _dscope="${_dscope//,/?}"
  if [[ -n "$_dtext" ]]; then
    _dline=$(_cd_append_decision "$DECISIONS_FILE" "$_dscope" "(auto, unreviewed) ${_dtext}")
    case $? in
      0) DECISION_NOTE="This reads as a decision the owner is closing (keyword: '${DECISION_TERM}'), so one line was appended to ${DECISIONS_FILE}, scoped to this project:
  ${_dline}
session-context.sh shows it to every later session whose directory that scope matches. If the owner is not closing a question, delete the line. If they are, rewrite it in place: the decision in one sentence, the widest scope it holds for (\`global\` or path globs), the terms never to mention, and without \"(auto, unreviewed)\"." ;;
      2) DECISION_NOTE="This reads as a decision the owner is closing (keyword: '${DECISION_TERM}'), and the same line is already in ${DECISIONS_FILE} for this project: the owner had to say it again. Read that file before answering." ;;
    esac
  fi
fi

# ─── Cross-project rule tracking ──────────────────────────────────────
# Log to cross-project-rules.jsonl so auto-audit can detect multi-project patterns
CROSS_FILE="$HOME/.claude/corrections/cross-project-rules.jsonl"

# Remind Claude to extract a rule with root-cause analysis
CONTEXT="A possible correction was detected in the prompt above (keyword: '${MATCHED_TERM}'). Keyword matching is often wrong: a question, a hedge, or text the user quoted or pasted is not a correction. First decide whether the user is rejecting something you did or said. If not, ignore this note entirely. If so, after addressing the user's request:
1. Extract the lesson (what was wrong, what's correct)
2. Identify the root cause — which category does this fall into?
   Defect classes (what is wrong with the code):
   - settings-disconnect: defined but not wired/called/loaded
   - edge-case: untested input, OS, or state (empty, first-run, null)
   - async-race: stale closure, TOCTOU, zombie process, missing lock
   - security: unsanitized input, leaked secrets, missing auth
   - deploy-gap: source ≠ deployed, config ≠ loaded, defined ≠ called
   Collaboration classes (what broke between you and the developer):
   - inaccurate-self-reporting: claimed done/passing/verified from partial or
     unchecked evidence — a truncated log, a suite not run, an unread output
   - constraint-violation: ignored an instruction that was actually given —
     asked to confirm first, to stay in scope, to not touch something
   - premature-action: acted before gathering enough project state
   - scope-overreach: turned a bounded request into a broader intervention
   Configuration class (what the system failed to learn):
   - standing-preference: the user is supplying the same context AGAIN because
     nothing retained it. The tell is a repeat, not a defect — each individual
     answer may have been correct. If you find yourself reading a long brief
     that feels familiar, or the user says any of \"I keep telling you\",
     \"every time\", \"还是\", \"又\", treat it as this class even though nothing
     is broken. It is the only class whose evidence is a count.
3. Append a rule to $RULES_PATH in this format only if a destination is available:
   - [YYYY-MM-DD] ${DOMAIN}__<topic> (<root-cause>): <what to check or do>
   Keep the detected prefix ${DOMAIN}__ and use a short topic with letters, digits or hyphens.
   Example: - [2026-02-25] ${DOMAIN}__imports (settings-disconnect): Use @/ path aliases and verify tsconfig paths are set — not bare relative paths that break on move
3b. EXCEPT for standing-preference, where a rule line is the wrong artifact.
   Keep a personal pointer in the same private rules file. Propose a skill or
   CLAUDE.md change for explicit /audit review in a separate branch and PR.
   Do not edit tracked instructions automatically.
4. In one sentence: how could you have caught this BEFORE the user pointed it out? (e.g., 'I should have checked cross-platform compat when using shell builtins')
5. Keep rules.md under $RULES_LIMIT RULE lines — retire the least useful rules
   when over. The header block at the top of the file (the format spec and the
   root-cause list) is NOT a rule and does NOT count toward the limit — never
   delete it. It was trimmed away once, and it is the only in-file statement of
   the format that auto-audit.sh requires before it will promote anything."

# ─── Concrete signal: the actual change that was rejected (the labeled pair) ──
# Gate: we only reach here on an EXPLICIT correction. Silent reverts/edits stay
# data-only in their async hooks; here we ground the rule in the real files behind
# "that's wrong" (from revert-detector's reverted_files + the edit-shadow log),
# not only the user's words. Empty → nothing appended (no noise).
if command -v jq &>/dev/null; then
  _recent_files=""
  declare -f cp_recent_files >/dev/null 2>&1 && _recent_files=$(cp_recent_files "$(cp_session_key "$INPUT")" 8)
  _reverted=""
  [[ -f "$HISTORY_FILE" ]] && _reverted=$(tail -n 200 "$HISTORY_FILE" 2>/dev/null \
    | jq -r --arg proj "$PROJECT" 'select(.type=="implicit-revert" and .project==$proj) | (.reverted_files // [])[], (.session_files // [])[]' 2>/dev/null)
  _combined=$(printf '%s\n%s\n' "$_reverted" "$_recent_files" | awk 'NF' | sort -u | head -10)
  if [[ -n "$_combined" ]]; then
    _bullets=$(while IFS= read -r _p; do [[ -n "$_p" ]] && printf '  - %s\n' "$_p"; done <<< "$_combined")
    CONTEXT="${CONTEXT}

Concrete signal — files behind this correction (base the rule on the real diff, not only the words):
${_bullets}Inspect what was rejected with: git diff -- <file> (or git log -p -1 -- <file>). The lesson is the (what-Claude-did → what's-correct) delta on these files."
  fi
fi

[[ -n "$DECISION_NOTE" ]] && CONTEXT="${CONTEXT}

${DECISION_NOTE}"

# Write cross-project marker for auto-audit aggregation
if [[ -n "$CROSS_FILE" ]] && command -v jq &>/dev/null; then
  RULE_TEXT_PREVIEW=$(echo "$PROMPT_SAFE" | head -c 120)
  CROSS_HASH=$(echo -n "${DOMAIN}:${RULE_TEXT_PREVIEW}" | { command -v sha256sum >/dev/null 2>&1 && sha256sum || shasum -a 256; } 2>/dev/null | cut -c1-8)
  jq -nc \
    --arg ts "$TIMESTAMP" \
    --arg domain "$DOMAIN" \
    --arg text "$RULE_TEXT_PREVIEW" \
    --arg project "$PROJECT" \
    --arg repo "$REPO" \
    --arg hash "$CROSS_HASH" \
    '{timestamp:$ts, domain:$domain, rule_text:$text, project:$project, repo:$repo, rule_hash:$hash}' >> "$CROSS_FILE" 2>/dev/null
fi

jq -n --arg ctx "$CONTEXT" \
  '{"hookSpecificOutput":{"hookEventName":"UserPromptSubmit","additionalContext":$ctx}}'

exit 0
