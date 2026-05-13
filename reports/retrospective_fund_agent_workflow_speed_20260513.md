# Retrospective: fund agent workflow and speed optimization

## Metadata

- date: 2026-05-13
- task: fund agent workflow and speed optimization
- domain: tooling
- status: completed
- primary skill: task-retrospective-loop
- final route: workflow gap review -> unified advisor implementation -> data-fetch profiling -> concurrency/cache optimization
- source dir: D:\fund-workspace

## Route Summary

### Route History

- Added unified advisor workflow spanning ledger/db source selection and pending-order merge.
- Normalized CLI and PowerShell scripts around a single source-selection model.
- Measured runtime and traced slowness to serial Eastmoney detail/top-holdings fetches.
- Added parallel snapshot fetch plus local TTL cache for slow-changing detail payloads.

### Misjudgment Points

- Initial focus was mainly feature closure; the larger user pain was actually repeated serial network work during every analysis command.

### Reroute Triggers Or First Confirmation Signal

- Measure-Command showed 2s+ runtime even on small portfolios, which pointed to the datasource layer rather than report rendering.

## Effective Signals

- Switching from per-command serial fetch loops to EastmoneyClient.fetch_snapshots plus cached detail/top-holdings reads cut runtime by roughly half.
- Measured runtime drop: diagnose about 2638ms -> 1194ms, advisor about 2134ms -> 1103ms.

## Failed Paths And Cost

- Attempting to validate rebalance on tmp-review\\db\\ledger.sqlite produced a target_weight error; that surfaced a data-coverage gap, not a runtime bug.

## Reflection

- For this repo, workflow completeness and perceived speed are tightly coupled; a stronger unified entrypoint helps, but datasource strategy dominates user experience.

## Self-Optimization Directions

- Keep performance work focused on request fan-out, cache TTL selection, and eliminating duplicate network fetches across adjacent commands.

## Skill Delta Candidates

- target skill: fund-daily-briefing / fund-portfolio-diagnosis | change type: workflow note | proposed delta: recommend advisor or shared snapshot fetch path before chaining diagnose/briefing on the same holdings set, and explicitly treat Eastmoney detail/top-holdings as cacheable within one session | should patch now: no, because repo code now enforces most of the gain and skill text can be updated in a later doc pass.

## Updates Applied This Round

- Added advisor workflow, pending-order ingestion, sqlite-or-csv source abstraction, pytest path fix, datasource parallel fetch, local cache TTL config, and unified scripts.
