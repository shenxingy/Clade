# TODO review on 2026-12-14

Back to the [open work](../../TODO.md). The original entries below preserve
the hypotheses and dates from the list before review. For the original
wording of all 131 items, run `git show 1abc2590:TODO.md`. Three entries
were answered or implemented and two duplicates were consolidated.
The remaining 126 include the still-open primary entries for both duplicates.

## Answered or implemented

- [x] 🟡 **Convergence is not proven, and round 6 says why.** Rounds 1-5 audited
      the tree and found 61, 25, 34, - and 23; 43% of the last were siblings of
      earlier fixes, which the sibling gate now catches mechanically. Round 6
      changed the question and audited the SEVEN SCRIPTS WRITTEN THAT DAY, with
      every finding independently refuted before counting. It confirmed 34.
      New code carries defects at a rate manual review does not catch, and five
      of the 34 were self-tests that could not fail — the exact class the day
      was spent gating. Both structural answers are now in place
      (`check-sibling-facts.py`, `test_self_tests_can_fire.py`). What is NOT
      established is whether a second pass over the same scope, after fixes,
      returns near zero. Run it before claiming convergence.
  **Review outcome.** The requested same-scope second pass was run. Commit e0c97e51 records
  30 confirmed findings out of 34 reported across the same seven scripts.
  The result was negative. No convergence claim follows from this review.

- [x] Run `artifact-lint.py` in the publish path as a non-blocking WARN so a
      page learns its findings at publish time, not in an audit.
  **Review outcome.** #467 runs the advisory lint on internal HTML after the release checks
  pass. Both installed paths emitted a warning without changing the verdict.
  Hub rollout and the separate page template are still open.

- [x] 🔵 **`docs/who-to-learn-from.md` is a month past its quarterly review.** It
  was last reviewed 2026-07-15. Candidates from this pass:
  - Jane Street's `agent_skills` (9.6k stars);
  - Modern Web Guidance (skills from the Chrome, Edge, Firefox and MDN teams);
  - NVIDIA OpenShell (now a CNCF project);
  - Pi, which runs through the 2026-11-04 HN setup thread beside Claude Code and
    Codex.
  **Review outcome.** a284daab reviewed the four named candidates against their primary
  sources. The [index](../who-to-learn-from.md) separates opportunities
  to study from comparisons that have actually run.

## Duplicate entries

These remain open under their primary entries. They do not count as delivered work.

### Resolve the plugin-root CLAUDE.md warning

- **Evidence** 🔵 **Local `claude plugin validate . --strict` fails under Claude Code
  2.1.319** on every checkout, including clean `main`: a new warning that
  root `CLAUDE.md` is not loaded as plugin context, and `--strict` makes it an
  error. `check-cc-plugin-components.sh` also resolves 0 agents locally. The
  hosted job passed on #220 and #221, so it is version skew. Decide whether to
  pin the CLI in the workflow, or move root `CLAUDE.md` out of the plugin's view.

### Move the Workflow-script rules behind progressive disclosure

- **Owner** Workflow scripts (2,947 chars), also tracked as "Move the
        Workflow-script rules behind progressive disclosure" (§ 2026-11-14
        harness-weight research): one rules file read before writing a
        script, plus the preflight warnings.
