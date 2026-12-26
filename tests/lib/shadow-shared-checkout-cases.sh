# shellcheck shell=bash
# shadow-shared-checkout-cases.sh — the Bash side of edit-shadow-detector.sh in a
# main checkout that has linked worktrees. Sourced by test-correction-pairing.sh
# after its shadow mutants, and kept here because that file is at the 1500-line
# cap. Uses its $TMP_ROOT, $CP_SHADOW_DIR, $SHADOW_HOOK, $BSF, $BSID, bash_call,
# bash_recorded, mutant and assert_* helpers.
#
# Several sessions start in such a checkout and work in its worktrees. `git
# status` there cannot tell their writes from this session's, so the hook takes
# no snapshot; a linked worktree is recorded.
section "edit-shadow-detector — a main checkout with linked worktrees"
SC="$TMP_ROOT/shared"; SCW="$TMP_ROOT/shared-wt"
mkdir -p "$SC/sub" && git -C "$SC" init -q
printf 'one\n' > "$SC/a.txt"; printf 'two\n' > "$SC/sub/b.txt"
git -C "$SC" add . && git -C "$SC" -c user.name=t -c user.email=t@t commit -qm init
# shellcheck disable=SC2034  # bash_call and bash_recorded read BR
sc_call() { local BR="$1"; rm -f "$BSF"; bash_call "$2" "$3" "$4"; bash_recorded; }  # <cwd> <hook> <id> <command>
sc_snaps() {  # <hook> <id> — a Pre run alone in the main checkout; prints how many snapshots it left for that id
  jq -nc --arg c "$SC" --arg s "$BSID" --arg i "$2" '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_use_id:$i,cwd:$c,session_id:$s,tool_input:{command:"x"}}' | bash "$1"
  find "$CP_SHADOW_DIR" -name "pre-*-$2.snap" | wc -l | tr -d ' '
}

assert_eq "$(sc_call "$SC" "$SHADOW_HOOK" s1 "printf 1 >> a.txt")" "a.txt " "before any worktree is linked, a Bash write in the checkout is recorded"
git -C "$SC" worktree add -q -b wt "$SCW" 2>/dev/null
assert_eq "$([[ -d "$SC/.git/worktrees" && -f "$SCW/.git" ]] && echo yes)" "yes" "fixture: one main checkout, one linked worktree"
assert_eq "$(sc_call "$SC" "$SHADOW_HOOK" s2 "printf 2 >> a.txt")" "" "with a linked worktree, a Bash write in the main checkout is not credited"
assert_eq "$(sc_call "$SC/sub" "$SHADOW_HOOK" s3 "printf 3 >> b.txt")" "" "nor from a subdirectory of it"
assert_eq "$(sc_snaps "$SHADOW_HOOK" s4)" "0" "no snapshot is taken there, so the Post run has nothing to compute"
assert_eq "$(sc_call "$SCW" "$SHADOW_HOOK" s5 "printf 5 >> a.txt")" "a.txt " "a Bash write in the linked worktree is still recorded"
rm -f "$BSF"; shadow_in "$SC/a.txt" "$BSID" | bash "$SHADOW_HOOK"
assert_eq "$(jq -r '.file' "$BSF")" "$SC/a.txt" "Edit|Write in the main checkout is still recorded"

# What the revert record says there: a write nobody observed is unknown, not "none".
sc_revert() {  # <hook> <cwd> <command that writes> — write, revert a.txt, print the record's two verdicts
  # shellcheck disable=SC2034  # read by bash_call
  local BR="$2"; rm -f "$BSF"
  correct_in "review ordinary sample" "$BSID" | bash "$CORRECTION_HOOK" >/dev/null
  [[ -z "$3" ]] || bash_call "$SHADOW_HOOK" "r$RANDOM" "$3"
  revert_in "git restore a.txt" "$BSID" | CLAUDE_PROJECT_DIR="$2" bash "$1"
  tail -n 1 "$HISTORY" | jq -c '[.worktree, .turn_shadow_hits, .repeat]'
}
assert_eq "$(sc_revert "$REVERT_HOOK" "$SC" "printf r >> a.txt")" "[\"$SC\",null,null]" "a revert in the shared checkout: hits and repeat are unknown, not 0 and false"
assert_eq "$(sc_revert "$REVERT_HOOK" "$SCW" "printf r >> a.txt")" "[\"$SCW\",1,false]" "a revert in the linked worktree: the Bash write is counted"
assert_eq "$(sc_revert "$REVERT_HOOK" "$SCW" "")" "[\"$SCW\",0,false]" "a revert there with no write before it: 0 and false are real observations"
# One session, both checkouts, its shadow kept in between: the worktree's a.txt ends in the same path, and must not stand in for the
# main checkout's, whose write nobody saw. reverted_files still lists it, as the loose evidence it is.
sc_both() {  # <hook> [edit] — Bash write in the worktree, then a write in the main checkout (by the Edit tool with "edit"), reverted there
  local BR="$SCW"; rm -f "$BSF"
  bash_call "$SHADOW_HOOK" "b$RANDOM" "printf b >> a.txt"
  if [[ "${2:-}" == edit ]]; then shadow_in "$SC/a.txt" "$BSID" | bash "$SHADOW_HOOK"
  else BR="$SC"; bash_call "$SHADOW_HOOK" "b$RANDOM" "printf b >> a.txt"; fi
  revert_in "git restore a.txt" "$BSID" | CLAUDE_PROJECT_DIR="$SC" bash "$1"
  tail -n 1 "$HISTORY" | jq -c '[.worktree, .repeat, (.reverted_files | length)]'
}
cp "$HISTORY" "$TMP_ROOT/history.kept"; : > "$HISTORY"
assert_eq "$(sc_both "$REVERT_HOOK")" "[\"$SC\",null,1]" "another checkout's a.txt does not decide repeat in the shared one: unknown, not false"
assert_eq "$(sc_revert "$REVERT_HOOK" "$SCW" "printf r >> a.txt")" "[\"$SCW\",1,false]" "control: the first revert of the worktree's own a.txt is no repeat"
assert_eq "$(sc_both "$REVERT_HOOK")" "[\"$SC\",null,1]" "nor does it with an earlier revert in the history: unknown, not true"
assert_eq "$(sc_both "$REVERT_HOOK" edit)" "[\"$SC\",true,2]" "control: an Edit the hook saw in the shared checkout decides repeat"
_m="the exact match for repeat in a shared checkout"
if M=$(mutant "$REVERT_HOOK" m-runexact.sh '_repeat_files="$_exact"' ':'); then
  sc_both "$M" >/dev/null   # its record names the worktree's a.txt as decisive, for the next one to match
  assert_eq "$(sc_both "$M")" "[\"$SC\",true,1]" "mutant without $_m: the worktree's a.txt makes it a repeat"
else anchor_lost "$_m"; fi
# The other way round: `git restore a.txt` at the root while only sub/a.txt was edited lists sub/a.txt in reverted_files, loosely.
# That record must not make the first restore of sub/a.txt itself a repeat.
sc_name() {  # <hook> <checkout> <path> — revert that path while sub/a.txt is the one edited file; prints the record's verdict
  rm -f "$BSF"; shadow_in "$2/sub/a.txt" "$BSID" | bash "$SHADOW_HOOK"
  revert_in "git restore $3" "$BSID" | CLAUDE_PROJECT_DIR="$2" bash "$1"
  tail -n 1 "$HISTORY" | jq -c '[.repeat, (.reverted_files | length), (.repeat_files | length)]'
}
sc_later() { : > "$HISTORY"; sc_name "$1" "$SC" a.txt >/dev/null; sc_name "$1" "$SC" sub/a.txt; }  # <hook> — the root's a.txt, then sub/a.txt
: > "$HISTORY"
assert_eq "$(sc_name "$REVERT_HOOK" "$SC" a.txt)" "[null,1,0]" "the root's a.txt restored: sub/a.txt is loose evidence, and no file decided repeat"
assert_eq "$(sc_name "$REVERT_HOOK" "$SC" sub/a.txt)" "[false,1,1]" "the first restore of sub/a.txt after it is no repeat"
assert_eq "$(sc_name "$REVERT_HOOK" "$SC" sub/a.txt)" "[true,1,1]" "control: the second one is"
jq -c 'del(.repeat_files)' "$HISTORY" > "$TMP_ROOT/history.old" && cp "$TMP_ROOT/history.old" "$HISTORY"
assert_eq "$(sc_name "$REVERT_HOOK" "$SC" sub/a.txt)" "[true,1,1]" "control: records written before repeat_files still count by reverted_files"
: > "$HISTORY"; sc_name "$REVERT_HOOK" "$SCW" a.txt >/dev/null
assert_eq "$(sc_name "$REVERT_HOOK" "$SCW" a.txt)" "[true,1,1]" "control: in a linked worktree a loose match decides repeat, on both sides"
_m="repeat_files on the reading side"
if M=$(mutant "$REVERT_HOOK" m-rfread.sh '((.repeat_files // .reverted_files) // [])[]' '(.reverted_files // [])[]'); then
  assert_eq "$(sc_later "$M")" "[true,1,1]" "mutant without $_m: a repeat that never happened"
else anchor_lost "$_m"; fi
_m="repeat_files on the writing side"
if M=$(mutant "$REVERT_HOOK" m-rfwrite.sh 'repeat_files:$repeat_files, ' ''); then
  assert_eq "$(sc_later "$M")" "[true,1,0]" "mutant without $_m: a repeat that never happened"
else anchor_lost "$_m"; fi
cp "$TMP_ROOT/history.kept" "$HISTORY"

_m="the unknown-not-zero rule"
if M=$(mutant "$REVERT_HOOK" m-runobs.sh 'cp_shared_checkout "$WORKTREE"; then _unobserved=true' 'false; then _unobserved=true'); then
  assert_eq "$(sc_revert "$M" "$SC" "printf r >> a.txt")" "[\"$SC\",0,false]" "mutant without $_m: an unobserved write reads as none"
else anchor_lost "$_m"; fi

_m="the shared-checkout guard"
if M=$(mutant "$SHADOW_HOOK" m-sshared.sh 'cp_shared_checkout "$TOP" && exit 0' ':'); then
  assert_eq "$(sc_call "$SC" "$M" m5 "printf m >> a.txt")" "a.txt " "mutant without $_m: a write in the shared checkout is credited again"
  assert_eq "$(sc_snaps "$M" m5b)" "1" "mutant without $_m: the snapshot is taken again"
else anchor_lost "$_m"; fi
_m="the guard's main-checkout test"
if M=$(mutant "$SHADOW_HOOK" m-sshared-any.sh 'cp_shared_checkout "$TOP"' '[[ -e "$TOP/.git" ]]'); then
  assert_eq "$(sc_call "$SCW" "$M" m6 "printf m >> a.txt")" "" "mutant widening $_m: a write in a linked worktree is lost"
else anchor_lost "$_m"; fi

git -C "$SC" worktree remove --force "$SCW"
rm -f "$CP_SHADOW_DIR"/pre-*-m5b.snap
assert_eq "$(sc_call "$SC" "$SHADOW_HOOK" s6 "printf 6 >> a.txt")" "a.txt " "after the last worktree is removed, the checkout is recorded again"
rm -f "$BSF"
