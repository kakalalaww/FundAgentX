# Retrospective: fund agent workflow speed accuracy usefulness optimization

## Metadata

- date: 2026-05-14
- task: fund agent workflow speed accuracy usefulness optimization
- domain: tooling
- status: completed
- primary skill: task-retrospective-loop
- final route: workflow/core review -> shared analysis reuse -> fast mode wiring -> diagnostics/session summary -> docs and skill patch
- source dir: D:\fund-workspace

## Route Summary

### Route History

- Reviewed session_run, portfolio_workflow, reporting, and CLI to isolate duplicate analysis and low-signal output.
- Added session-level confirmed report reuse and analysis_mode propagation.
- Added fast mode to datasource/CLI/session and enriched advisor/session diagnostics.
- Rebuilt reporting/CLI cleanly where encoding noise made local patching brittle.

### Misjudgment Points

- Outer Measure-Command timing looked like fast mode had no benefit; the real signal needed to come from session_summary internal elapsed_ms and code-path inspection rather than shell wrapper time.

### Reroute Triggers Or First Confirmation Signal

- A duplicated market-state suggestion path was visible when expected_report reused confirmed_report without pending orders, which confirmed output accuracy still needed attention alongside speed.

## Effective Signals

- Passing preloaded_confirmed_report and preloaded_snapshots through advisor/session removed redundant confirmed-report analysis and made the remaining bottleneck boundaries obvious.
- tmp-review\\session-fast\\session_summary.json and tmp-review\\session-full\\session_summary.json with analysis_mode, elapsed_ms, snapshot_count, and action counts.

## Failed Paths And Cost

- Tried incremental patching against mojibake-heavy reporting.py and cli.py; that was slower and less reliable than rewriting those files cleanly once.

## Reflection

- For this repo, workflow speed and output usefulness are coupled: shaving repeated compute matters, but exposing why actions are blocked and what data is missing matters just as much for perceived quality.

## Self-Optimization Directions

- Prefer session/advisor as the canonical multi-output path, use internal timing artifacts over shell wrapper time for speed judgments, and keep a fast lane that skips low-value slow fetches.

## Skill Delta Candidates

- target skill: fund-portfolio-diagnosis / fund-daily-briefing / fund-rebalance-planner | change type: workflow routing note | proposed delta: when pending orders, targets, or multi-output work matter, route through advisor or session run first and allow --fast for intraday speed-sensitive passes | should patch now: yes

## Updates Applied This Round

- Added analysis_mode fast path, session summary diagnostics, advisor diagnostics, shared confirmed report reuse, CLI fast wiring, README/blueprint updates, and local skill routing notes.
