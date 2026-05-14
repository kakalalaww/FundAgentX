# Retrospective: tushare capability probe

## Metadata

- date: 2026-05-14
- task: tushare capability probe
- domain: tooling
- status: completed
- primary skill: task-retrospective-loop
- final route: workspace scan -> live endpoint probe -> CLI probe command -> tests
- source dir: D:\fund-workspace

## Route Summary

### Route History

- Scanned current Tushare wiring and found only market_snapshot used trade_cal/daily.
- Ran live probes against the active private endpoint instead of relying on doc assumptions.
- Added fund_agent/tushare_probe.py and CLI command to make capability discovery repeatable.

### Misjudgment Points

- Initial assumption was that repo wiring already reflected most useful Tushare coverage; in practice integration was shallow.

### Reroute Triggers Or First Confirmation Signal

- Live probe results mattered more than static docs because token permission and private proxy behavior determine usable coverage.

## Effective Signals

- python -m fund_agent tushare-probe --json returned 23/24 interfaces usable at 2026-05-14 16:17:59 Asia/Shanghai.
- D:\fund-workspace\fund_agent\tushare_probe.py

## Failed Paths And Cost

- Repeated web doc searching gave interface names but not the decisive answer about current token permissions.

## Reflection

- For premium connectors, practical capability mapping should be live-probe-first and docs-second.

## Self-Optimization Directions

- Keep a one-command probe for every premium connector so execution chains do not depend on stale assumptions.

## Skill Delta Candidates

- target skill: workspace finance connector workflow; change type: checklist; proposed delta: require live permission probe before planning around premium data sources; should patch now: no local skill file in workspace currently owns this checklist.

## Updates Applied This Round

- Added CLI command python -m fund_agent tushare-probe with categorized live capability output.
- Added tests in D:\fund-workspace\tests\test_tushare_probe.py.
