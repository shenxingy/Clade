#!/usr/bin/env bash
# auto-audit.sh — Programmatic rule promotion, archival, and cross-project aggregation
# exists-for: no incident recorded (added 2026-04-13 in 13ce001); need: date-based promotion, dedup and archival of corrections/rules.md without waiting for a manual /audit · retire-when: the ablation in TODO.md 'Promoted rules have no half-life' shows promoted rules buy nothing, or nothing writes corrections/rules.md any more
#
# Called from session-context.sh when:
#   1. .last-audit > 7 days old
#   2. rules.md has 10+ rules
#
# This is the deterministic complement to /audit (LLM skill).
# /audit handles: clustering, contradiction resolution, trend analysis
# auto-audit handles: date-based promotion, dedup, archival, cross-project
#
# Usage: source auto-audit.sh && run_auto_audit [scope]
#   scope: "global" (default) or path to project dir

LIBDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib"
source "$LIBDIR/rule-utils.sh" 2>/dev/null
source "$LIBDIR/rule-effectiveness.sh" 2>/dev/null

run_auto_audit() {
  local scope="${1:-global}"
  local RULES_FILE CLAUDE_TARGET ARCHIVE_FILE LAST_AUDIT_FILE

  if [[ "$scope" == "global" ]]; then
    RULES_FILE="$HOME/.claude/corrections/rules.md"
    CLAUDE_TARGET="$HOME/.claude/CLAUDE.md"
    ARCHIVE_FILE="$HOME/.claude/corrections/rules-archive.md"
    LAST_AUDIT_FILE="$HOME/.claude/corrections/.last-audit"
  else
    source "$LIBDIR/private-rules.sh" 2>/dev/null || return 0
    RULES_FILE=$(clade_project_rules "$scope" 2>/dev/null) || return 0
    CLAUDE_TARGET="$scope/CLAUDE.md"  # read-only duplicate check
    ARCHIVE_FILE="${RULES_FILE%/*}/rules-archive.md"
    LAST_AUDIT_FILE="${RULES_FILE%/*}/.last-audit"
  fi

  [[ -f "$RULES_FILE" ]] || return 0
  # /audit's archive of promoted text it rewrote or moved; it sits beside the
  # rules store in both scopes. A missing file matches nothing.
  local PROMOTED_ARCHIVE
  PROMOTED_ARCHIVE="$(dirname "$RULES_FILE")/promoted-archive.md"

  # Check preconditions
  count_rules "$RULES_FILE"
  [[ "$RULE_COUNT" -lt 10 ]] && return 0

  # Timer gates PROMOTE/ARCHIVE/cross-project (mutating, churn-prone). REDUNDANT
  # dedup is idempotent cleanup and runs every session regardless — so duplicates
  # leaked by the LLM /audit skill (which promotes to CLAUDE.md but may skip its
  # remove-from-rules.md step) get garbage-collected on the next session instead
  # of lingering up to 7 days until the next promote pass.
  local timer_elapsed=1
  if [[ -f "$LAST_AUDIT_FILE" ]]; then
    local audit_mtime now age_days
    audit_mtime=$(stat -c %Y "$LAST_AUDIT_FILE" 2>/dev/null || stat -f %m "$LAST_AUDIT_FILE" 2>/dev/null || echo 0)
    now=$(date +%s)
    age_days=$(( (now - audit_mtime) / 86400 ))
    [[ "$age_days" -lt 7 ]] && timer_elapsed=0
  fi

  # Parse all rules
  parse_rules "$RULES_FILE"
  local total=${#RULE_DATES[@]}
  [[ "$total" -eq 0 ]] && return 0

  local promoted=0
  local redundant=0
  local archived=0
  local withheld=0
  local over_budget=0
  local no_target=0
  local lines_to_remove=()
  local promoted_names=()
  local archived_names=()
  local withheld_names=()
  local over_budget_names=()

  mkdir -p "$(dirname "$ARCHIVE_FILE")"

  # ─── Process each rule ───────────────────────────────────────────
  local i
  for (( i=0; i<total; i++ )); do
    local age
    age=$(rule_age_days "${RULE_DATES[$i]}")
    local text="${RULE_TEXTS[$i]}"
    local line="${RULE_LINES[$i]}"
    local domain="${RULE_DOMAINS[$i]}"

    # REDUNDANT: already in CLAUDE.md, or already promoted and then archived
    # verbatim by /audit (rewritten into a path rule or prose). Checking
    # CLAUDE.md alone re-appended such a rule word for word once it aged in.
    if rule_exists_in_file "$text" "$CLAUDE_TARGET" \
       || rule_exists_in_file "$text" "$PROMOTED_ARCHIVE"; then
      lines_to_remove+=("$line")
      redundant=$((redundant + 1))
      continue
    fi

    # PROMOTE: 14+ days old AND a root cause that earns permanent context.
    #
    # Age alone used to be the whole test, so survival WAS promotion: nothing
    # ever had to prove it mattered. The result is measurable — 28 of 42
    # auto-promoted rules in the global CLAUDE.md were `edge-case`, the weakest
    # class, holding two thirds of a budget that loads into every session.
    #
    # Below-threshold rules are REFUSED, not warned about, and not silently
    # dropped either: they stay in rules.md where `/audit` can promote them
    # deliberately, and the refusal count is reported.
    # Archive runs FIRST so withholding cannot pin a rule in rules.md forever:
    # a rule that never earns promotion must still age out at 60 days.
    if [[ "$timer_elapsed" -eq 1 && "$age" -ge 60 ]] \
       && ! rule_earns_promotion "${RULE_ROOT_CAUSES[$i]}"; then
      echo "$line [archived $(date +%Y-%m-%d)]" >> "$ARCHIVE_FILE"
      lines_to_remove+=("$line")
      archived=$((archived + 1))
      archived_names+=("${domain}: ${text:0:40}")
      continue
    fi

    if [[ "$timer_elapsed" -eq 1 && "$age" -ge 14 ]] \
       && ! rule_earns_promotion "${RULE_ROOT_CAUSES[$i]}"; then
      withheld=$((withheld + 1))
      withheld_names+=("${RULE_ROOT_CAUSES[$i]}: ${text:0:48}")
      continue
    fi

    if [[ "$timer_elapsed" -eq 1 && "$age" -ge 14 ]]; then
      local entry="$line [auto-promoted $(date +%Y-%m-%d)]"
      # No target: keep the rule. The old branch wrote nowhere and still
      # removed the line from rules.md, so a project without a CLAUDE.md
      # lost every rule it "promoted".
      if [[ "$scope" != global || ! -f "$CLAUDE_TARGET" ]]; then
        no_target=$((no_target + 1))
        continue
      fi
      # Over budget: keep the rule in rules.md and name it — /audit
      # consolidates the target, then promotes (see claude_md_budget).
      if ! promotion_fits "$CLAUDE_TARGET" "$entry"; then
        over_budget=$((over_budget + 1))
        over_budget_names+=("${domain}: ${text:0:48}")
        continue
      fi
      append_to_section "$CLAUDE_TARGET" "## Auto-Promoted Rules" "$entry"
      lines_to_remove+=("$line")
      promoted=$((promoted + 1))
      promoted_names+=("${domain}: ${text:0:60}")
      continue
    fi

    # ARCHIVE: 60+ days old and not promoted (only on 7-day cadence)
    if [[ "$timer_elapsed" -eq 1 && "$age" -ge 60 ]]; then
      echo "$line [archived $(date +%Y-%m-%d)]" >> "$ARCHIVE_FILE"
      lines_to_remove+=("$line")
      archived=$((archived + 1))
      archived_names+=("${domain}: ${text:0:40}")
      continue
    fi
  done

  # ─── Remove processed lines from rules.md ────────────────────────
  if [[ ${#lines_to_remove[@]} -gt 0 ]]; then
    local tmp
    tmp=$(mktemp)
    cp "$RULES_FILE" "$tmp"
    for line in "${lines_to_remove[@]}"; do
      # `--` ends option parsing: every rule line starts with "- ", so without it
      # grep reads the leading dash as a flag, errors out (hidden by 2>/dev/null),
      # the old `&&` short-circuited, and NOTHING was ever removed (the root cause
      # of rules.md accumulating already-promoted duplicates). Exit 0 (some lines
      # kept) and 1 (all lines matched → empty output) both apply; only a real
      # grep error (exit 2) skips the swap.
      grep -vF -- "$line" "$tmp" > "${tmp}.new" 2>/dev/null
      if [[ $? -le 1 ]]; then mv "${tmp}.new" "$tmp"; else rm -f "${tmp}.new"; fi
    done
    mv "$tmp" "$RULES_FILE"
  fi

  # ─── Cross-project aggregation ───────────────────────────────────
  local cross_promoted=0
  local cross_withheld=0
  local cross_withheld_names=()
  local CROSS_FILE="$HOME/.claude/corrections/cross-project-rules.jsonl"
  if [[ "$scope" == global && "$timer_elapsed" -eq 1 ]] && [[ -f "$CROSS_FILE" ]] && command -v jq &>/dev/null; then
    # Find rule_hashes appearing in 2+ DISTINCT projects. Counting raw
    # occurrences let same-project repeats qualify (a prompt pasted twice in
    # one repo promoted verbatim into global CLAUDE.md — the 2026-06 noise).
    #
    # A project is a REPOSITORY, not a directory: three worktrees or a
    # subdirectory of one repository used to count as three projects, so one
    # repo's repeat passed the cross-project bar. Records carry `repo` since
    # 2026-12 (lib/repo-key.sh); an older record's `project` is mapped at read
    # time, never rewritten. Mapping only merges directories, so it is done
    # just for the hashes that already pass on the unmapped keys, at most 20
    # directories: each is a git call, some sit on a network mount, and this
    # runs inside SessionStart's 10 s. A directory past the cap keeps its raw
    # key, which can only over-count, as every record did before.
    local multi_project_hashes _xmap='{}' _xcand
    _xcand=$(jq -rR 'fromjson? | "\(.rule_hash)\t\(.repo // .project)"' "$CROSS_FILE" 2>/dev/null \
      | sort -u | cut -f1 | uniq -c | awk '$1 >= 2 {print $2}')
    if [[ -n "$_xcand" ]] && source "$LIBDIR/repo-key.sh" 2>/dev/null \
       && declare -f cp_repo_map >/dev/null 2>&1; then
      _xmap=$(jq -rR --arg c "$_xcand" '($c | split("\n")) as $cand
          | fromjson? | select((.repo // "") == "" and (.rule_hash as $h | $cand | index([$h])))
          | .project // empty' "$CROSS_FILE" 2>/dev/null | sort -u | cp_repo_map 20)
    fi
    multi_project_hashes=$(jq -rR --argjson map "${_xmap:-"{}"}" 'fromjson?
        | "\(.rule_hash)\t\(if (.repo // "") != "" then .repo
                            else ($map[.project // ""].repo // .project) end)"' \
        "$CROSS_FILE" 2>/dev/null \
      | sort -u | cut -f1 | uniq -c | sort -rn \
      | awk '$1 >= 2 {print $2}')

    local global_claude="$HOME/.claude/CLAUDE.md"
    for hash in $multi_project_hashes; do
      # Get the rule text for this hash
      local rule_text
      rule_text=$(jq -r --arg h "$hash" 'select(.rule_hash == $h) | .rule_text' "$CROSS_FILE" 2>/dev/null | head -1)
      [[ -z "$rule_text" ]] && continue

      # `rule_text` is a 120-char excerpt of the RAW USER PROMPT, written by
      # correction-detector.sh. It is NOT an extracted rule and never was --
      # the field name has always oversold it. Until 2026-08-20 it was appended
      # verbatim to the global CLAUDE.md, which is how four oracle-subagent
      # prompts became standing instructions in every project on this machine:
      #   "You are a spec compliance checker. Does this diff correctly ..."
      #   "You are a code quality reviewer. Does this diff introduce bugs ..."
      #   "[Reviewing chunk: 1/2]"   "[Reviewing chunk: 2/2]"
      # They qualified because a review subagent runs in more than one project,
      # so the 2-distinct-projects test is exactly what they pass. The old
      # guard only rejected text starting with "<", which none of them do.
      #
      # What a repeated excerpt actually means is "this DOMAIN keeps recurring
      # across projects" -- a signal worth surfacing to a human, never text
      # worth appending. Anything written here lands in every turn of every
      # project, so the bar is the documented rule shape and nothing softer:
      #   [YYYY-MM-DD] <domain> (<root-cause>): <do this> instead of <not this>
      # A raw prompt excerpt cannot match it, which is the point.
      if ! printf '%s' "$rule_text" \
        | grep -qE '^\[[0-9]{4}-[0-9]{2}-[0-9]{2}\] [a-z0-9-]+ \([a-z-]+\):'; then
        cross_withheld_names+=("${rule_text:0:56}")
        cross_withheld=$((cross_withheld + 1))
        continue
      fi

      # Skip if already in global CLAUDE.md, or promoted earlier and archived
      # verbatim by /audit: the jsonl keeps the excerpt, so the next pass
      # would append it again once /audit had moved it out.
      if rule_exists_in_file "$rule_text" "$global_claude" \
         || rule_exists_in_file "$rule_text" "$HOME/.claude/corrections/promoted-archive.md"; then
        continue
      fi

      # Promote to global CLAUDE.md — inside its section, within budget.
      [[ -f "$global_claude" ]] || continue
      local xentry="- $rule_text [cross-project $(date +%Y-%m-%d)]"
      if ! promotion_fits "$global_claude" "$xentry"; then
        over_budget=$((over_budget + 1))
        over_budget_names+=("cross-project: ${rule_text:0:48}")
        continue
      fi
      append_to_section "$global_claude" "## Cross-Project Rules" "$xentry"
      cross_promoted=$((cross_promoted + 1))
    done
  fi

  # ─── Effectiveness warnings ──────────────────────────────────────
  local ineffective_warnings=""
  local ineffective_hashes
  ineffective_hashes=$(get_ineffective_rules 2>/dev/null)
  if [[ -n "$ineffective_hashes" ]]; then
    # Match hashes to current rules
    parse_rules "$RULES_FILE"
    for hash in $ineffective_hashes; do
      for (( i=0; i<${#RULE_TEXTS[@]}; i++ )); do
        local rh
        rh=$(rule_hash "${RULE_TEXTS[$i]}")
        if [[ "$rh" == "$hash" ]]; then
          ineffective_warnings="${ineffective_warnings}  - [INEFFECTIVE] ${RULE_DOMAINS[$i]}: ${RULE_TEXTS[$i]:0:60}\n"
        fi
      done
    done
  fi

  # ─── Structural escalation (3+ hits → REQUIRED hook conversion) ──
  # Nth-strike doctrine: a rule that had to hold the line 3+ times is
  # load-bearing — prose is the wrong enforcement layer. Not an advisory:
  # the session is expected to act on it (convert to hook, retire prose).
  local hook_suggestions=""
  local effective_hashes
  effective_hashes=$(get_effective_rules 2>/dev/null)
  if [[ -n "$effective_hashes" ]]; then
    for hash in $effective_hashes; do
      local data
      data=$(jq -r --arg h "$hash" '.[$h] | "\(.hits)+\(.misses)"' "$EFFECTIVENESS_FILE" 2>/dev/null)
      local hits="${data%%+*}"
      if [[ "${hits:-0}" -ge 3 ]]; then
        hook_suggestions="${hook_suggestions}  - [REQUIRED] Rule hash $hash: ${hits} hits — 3rd strike. Run /generate-hook to convert it to a hook, then retire the prose rule to retired-rules.md with a pointer to the hook.\n"
      fi
    done
  fi

  # ─── Touch last-audit ───────────────────────────────────────────
  # Only when the promote/archive pass actually ran — dedup-only sessions must
  # NOT reset the timer, or the 7-day promotion cadence would never elapse.
  [[ "$timer_elapsed" -eq 1 ]] && touch "$LAST_AUDIT_FILE"

  # ─── Build summary ──────────────────────────────────────────────
  local summary=""
  local changes=$((promoted + redundant + archived + cross_promoted + cross_withheld + withheld + over_budget + no_target))

  if [[ "$changes" -gt 0 ]]; then
    summary="Auto-audit completed: "
    [[ "$promoted" -gt 0 ]] && summary="${summary}${promoted} promoted, "
    [[ "$redundant" -gt 0 ]] && summary="${summary}${redundant} redundant removed, "
    [[ "$archived" -gt 0 ]] && summary="${summary}${archived} archived, "
    [[ "$withheld" -gt 0 ]] && summary="${summary}${withheld} withheld (low-severity), "
    [[ "$over_budget" -gt 0 ]] && summary="${summary}${over_budget} withheld (over the $(claude_md_budget)-byte CLAUDE.md budget), "
    if [[ "$no_target" -gt 0 ]]; then
      if [[ "$scope" != global && -f "$CLAUDE_TARGET" ]]; then
        summary="${summary}${no_target} private rules awaiting explicit /audit review, "
      else
        summary="${summary}${no_target} kept in rules.md (no ${CLAUDE_TARGET}), "
      fi
    fi
    [[ "$cross_promoted" -gt 0 ]] && summary="${summary}${cross_promoted} cross-project promoted, "
    [[ "$cross_withheld" -gt 0 ]] && summary="${summary}${cross_withheld} cross-project withheld (not rule-shaped), "
    summary="${summary%%, }"

    for name in "${promoted_names[@]}"; do
      summary="${summary}\n  → Promoted: ${name}"
    done
    # Named, not just counted: a silent refusal is indistinguishable from a
    # rule that was never written, and nobody audits what they cannot see.
    if [[ "$withheld" -gt 0 ]]; then
      summary="${summary}\n  Withheld from CLAUDE.md — promote deliberately via /audit if one earns it:"
      for name in "${withheld_names[@]}"; do
        summary="${summary}\n  → ${name}"
      done
    fi
    if [[ "$over_budget" -gt 0 ]]; then
      summary="${summary}\n  Over the CLAUDE.md budget — run /audit to consolidate (one-liners, path-scoped rules, archive the full text), then these promote:"
      for name in "${over_budget_names[@]}"; do
        summary="${summary}\n  → ${name}"
      done
    fi
    # Same reasoning as above: name what was refused. These are prompt excerpts
    # that recur across projects, not rules. If one describes a real lesson,
    # write it as a rule by hand — do not relax the shape gate to let it in.
    if [[ "$cross_withheld" -gt 0 ]]; then
      summary="${summary}\n  Cross-project excerpts withheld (not rule-shaped):"
      for name in "${cross_withheld_names[@]}"; do
        summary="${summary}\n  → ${name}"
      done
    fi
  else
    summary="Auto-audit: no changes needed (${total} rules checked)"
  fi

  if [[ -n "$ineffective_warnings" ]]; then
    summary="${summary}\nIneffective rules (miss rate >60%):\n${ineffective_warnings}"
  fi

  if [[ -n "$hook_suggestions" ]]; then
    summary="${summary}\nREQUIRED — escalate to structural enforcement (act on this now, not later):\n${hook_suggestions}"
  fi

  AUDIT_SUMMARY="$summary"
}
