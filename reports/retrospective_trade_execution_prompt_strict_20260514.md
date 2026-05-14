# Retrospective: fund trade execution prompt strict run 20260514

## Metadata

- date: 2026-05-14
- task: fund trade execution prompt strict run 20260514
- domain: fund-workspace
- status: completed
- primary skill: fund-tactical-allocation
- final route: workspace-map -> doctor -> prompt/交易执行prompt.md -> trade-execution unified entry -> advisor consistency check
- source dir: D:\fund-workspace

## Route Summary

### Route History

- route history not recorded

### Misjudgment Points

- The unified trade-execution output was initially treated as directly reusable even though some evidence timestamps reflected actual fetch time rather than simulated decision time.

### Reroute Triggers Or First Confirmation Signal

- Reviewing trade_execution.py and market_snapshot.py showed evidence items use snapshot.generated_at or signal as_of, which can drift from --simulate-time 14:52.

## Effective Signals

- The first decisive signal was the unified entry returning no-trade under broad market weakness plus dominant-theme weakness, while pending orders already existed.
- fund_agent\\trade_execution.py::_build_evidence_items and fund_agent\\market_snapshot.py::_merge_market_and_hsgt_signal

## Failed Paths And Cost

- First trade-execution run passed both --ledger and --db and failed with exactly-one-source constraint, costing one rerun.

## Reflection

- For this workspace, same-day execution answers need a second pass that separates decision timestamp from fetch timestamp before quoting evidence back to the user.

## Self-Optimization Directions

- Add a time-discipline check to the local tail-close workflow so simulated execution answers downgrade if evidence times exceed the simulated decision window.

## Skill Delta Candidates

- target skill: fund-tactical-allocation; change type: checklist/ref guard; proposed delta: before reusing trade-execution output, verify every quoted evidence time is either simulated decision time or clearly marked as post-close confirmation; should patch now: defer until implementation choice is settled between skill note and code fix.

## Updates Applied This Round

- none applied yet
