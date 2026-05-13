# Retrospective: raise single-fund threshold to 40 percent

## Metadata

- date: 2026-05-13
- task: raise single-fund threshold to 40 percent
- domain: fund-workspace
- status: completed
- primary skill: fund-portfolio-diagnosis
- final route: threshold scan -> config patch -> prompt patch -> runtime verify
- source dir: D:\fund-workspace

## Route Summary

### Route History

- route history not recorded

### Misjudgment Points

- The workspace still encoded a 35% single-fund warning threshold while the user's current discipline has moved wider.

### Reroute Triggers Or First Confirmation Signal

- first route-confirmation signal not explicitly recorded

## Effective Signals

- Searching config and runtime code exposed both the settings value and the analyzer fallback default.
- D:\fund-workspace\config\fund_agent.settings.json and D:\fund-workspace\fund_agent\analysis.py

## Failed Paths And Cost

- Only patching prompt text would have left the generated analyzer warnings on the old threshold.

## Reflection

- For risk-rule changes, patch both human-facing prompts and machine-facing config/runtime defaults in the same round.

## Self-Optimization Directions

- Treat thresholds as a cross-layer setting: config, code fallback, workspace prompts, and AGENTS instructions must stay aligned.

## Skill Delta Candidates

- target=fund-ledger-maintenance,fund-portfolio-diagnosis; change_type=workflow-note; proposed_delta=when user changes a portfolio rule, scan both prompts and runtime config for drift before closing; should_patch_now=no

## Updates Applied This Round

- none applied yet
