# Retrospective: tushare tactical signal integration

## Metadata

- date: 2026-05-14
- task: tushare tactical signal integration
- domain: tooling
- status: completed
- primary skill: fund-tactical-allocation
- final route: capability probe -> same-day availability check -> theme registry -> market_snapshot integration -> board_watch integration -> reporting
- source dir: D:\fund-workspace

## Route Summary

### Route History

- Confirmed same-day usable Tushare layers before coding execution integration.
- Mapped held funds to themes, concept codes, and proxy ETFs through a local registry.
- Integrated market and theme flow signals into market_snapshot, theme-board, briefing, advisor, and session outputs.

### Misjudgment Points

- Initial plan treated northbound, stock moneyflow, and ETF daily data as equally usable same-day signals; live checks showed they were not stable for today's date.

### Reroute Triggers Or First Confirmation Signal

- Live same-day probes showed moneyflow_mkt_dc and concept/industry flow were available on 2026-05-14, while moneyflow_hsgt, moneyflow_ths, and fund_daily were not reliably same-day.

## Effective Signals

- python live probe for 20260514 endpoints proved which Tushare interfaces were hard-signal grade for tail-close decisions.
- D:\fund-workspace\fund_agent\market_snapshot.py and D:\fund-workspace\fund_agent\theme_registry.py

## Failed Paths And Cost

- Assuming documentation-level availability was enough would have polluted execution logic with stale or empty same-day fields.

## Reflection

- Premium market connectors need same-day availability grading, not just capability discovery.

## Self-Optimization Directions

- Separate hard execution signals from soft enrichments and carry timestamps plus degradation warnings into reports.

## Skill Delta Candidates

- target skill: fund-tactical-allocation; change type: workflow-note; proposed delta: before wiring a premium data field into same-day execution rules, force a same-day availability probe and classify it as hard signal or soft context; should patch now: no local patch this round.

## Updates Applied This Round

- Added theme registry and tactical signal models.
- Integrated Tushare same-day market and theme flow into market_snapshot, theme-board, briefing, advisor, and session outputs.
- Added/updated tests covering new tactical signal rendering and serialization.
