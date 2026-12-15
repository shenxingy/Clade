---
paths: "**/gate.*, **/gate-*, **/gate_*, **/*-gate.*, **/*_gate.*, **/*-gate-*, **/*_gate_*, **/mainline*gate*, **/verify.*, **/scripts/verify*, **/scripts/check-*, **/scripts/check_*, **/*preflight*, **/*-mutations.*, **/*_mutations.*, **/run-tests*, **/run_tests*, **/ci-local*, **/ci_local*, **/.github/workflows/*.yml, **/.github/workflows/*.yaml"
---
**A gate that passes by not running is worse than no gate: its green gets cited as proof.** Seen in several repos: a `--check` name nobody had defined ran nothing and printed "all checks green"; a release sealed empty while printing OK over zero rows.
- Exit non-zero when zero tests or rows were collected, and when a required tool or reference corpus is missing. Never fall back to "nothing to do".
- An unknown check, stage or filter name exits 2 and names the valid ones. It never selects nothing.
- Keep a list of required stages and fail when any of them did not run, whatever the others printed.
- Print what ran over what should have (`ran N/M checks, K skipped`), never a bare "OK".
- A mutation harness first runs the UNMUTATED test, in a separate copy with `PYTHONDONTWRITEBYTECODE=1`, and aborts if that baseline is red: against a red baseline every mutation reads as caught.
- A local preflight prints `SKIP <job>: <reason>` for every CI job it does not run, so "skipped" and "passed" never look alike.
