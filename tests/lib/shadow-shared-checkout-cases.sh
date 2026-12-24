# shellcheck shell=bash
# shadow-shared-checkout-cases.sh — the Bash side of edit-shadow-detector.sh in a
# main checkout that has linked worktrees. Sourced by test-correction-pairing.sh
# after its shadow mutants, and kept here because that file is at the 1500-line
# cap. Uses its $TMP_ROOT, $CP_SHADOW_DIR, $SHADOW_HOOK, $BSF, $BSID, bash_call,
# bash_recorded, mutant and assert_* helpers.
#
# Several sessions start in such a checkout and work in its worktrees. `git
# status` there cannot tell their writes from this session's, so the hook takes
# no snapshot; a linked worktree belongs to one session and is recorded.
section "edit-shadow-detector — a main checkout with linked worktrees"
SC="$TMP_ROOT/shared"; SCW="$TMP_ROOT/shared-wt"
mkdir -p "$SC/sub" && git -C "$SC" init -q
printf 'one\n' > "$SC/a.txt"; printf 'two\n' > "$SC/sub/b.txt"
git -C "$SC" add . && git -C "$SC" -c user.name=t -c user.email=t@t commit -qm init
# shellcheck disable=SC2034  # bash_call and bash_recorded read BR
sc_call() { local BR="$1"; rm -f "$BSF"; bash_call "$2" "$3" "$4"; bash_recorded; }  # <cwd> <hook> <id> <command>
sc_snaps() { find "$CP_SHADOW_DIR" -name 'pre-*.snap' | wc -l | tr -d ' '; }

assert_eq "$(sc_call "$SC" "$SHADOW_HOOK" s1 "printf 1 >> a.txt")" "a.txt " "before any worktree is linked, a Bash write in the checkout is recorded"
git -C "$SC" worktree add -q -b wt "$SCW" 2>/dev/null
assert_eq "$([[ -d "$SC/.git/worktrees" && -f "$SCW/.git" ]] && echo yes)" "yes" "fixture: one main checkout, one linked worktree"
assert_eq "$(sc_call "$SC" "$SHADOW_HOOK" s2 "printf 2 >> a.txt")" "" "with a linked worktree, a Bash write in the main checkout is not credited"
assert_eq "$(sc_call "$SC/sub" "$SHADOW_HOOK" s3 "printf 3 >> b.txt")" "" "nor from a subdirectory of it"
jq -nc --arg c "$SC" --arg s "$BSID" '{hook_event_name:"PreToolUse",tool_name:"Bash",tool_use_id:"s4",cwd:$c,session_id:$s,tool_input:{command:"x"}}' | bash "$SHADOW_HOOK"
assert_eq "$(sc_snaps)" "0" "no snapshot is taken there, so the Post run has nothing to compute"
assert_eq "$(sc_call "$SCW" "$SHADOW_HOOK" s5 "printf 5 >> a.txt")" "a.txt " "a Bash write in the linked worktree is still recorded"
rm -f "$BSF"; shadow_in "$SC/a.txt" "$BSID" | bash "$SHADOW_HOOK"
assert_eq "$(jq -r '.file' "$BSF")" "$SC/a.txt" "Edit|Write in the main checkout is still recorded"

_m="the shared-checkout guard"
if M=$(mutant "$SHADOW_HOOK" m-sshared.sh '[[ -d "$TOP/.git/worktrees" ]] && exit 0' ':'); then
  assert_eq "$(sc_call "$SC" "$M" m5 "printf m >> a.txt")" "a.txt " "mutant without $_m: a write in the shared checkout is credited again"
else anchor_lost "$_m"; fi
_m="the guard's main-checkout test"
if M=$(mutant "$SHADOW_HOOK" m-sshared-any.sh '[[ -d "$TOP/.git/worktrees" ]]' '[[ -e "$TOP/.git" ]]'); then
  assert_eq "$(sc_call "$SCW" "$M" m6 "printf m >> a.txt")" "" "mutant widening $_m: a write in a linked worktree is lost"
else anchor_lost "$_m"; fi

git -C "$SC" worktree remove --force "$SCW"
assert_eq "$(sc_call "$SC" "$SHADOW_HOOK" s6 "printf 6 >> a.txt")" "a.txt " "after the last worktree is removed, the checkout is recorded again"
rm -f "$BSF"
