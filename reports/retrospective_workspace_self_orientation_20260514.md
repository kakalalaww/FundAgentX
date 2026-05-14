# Retrospective: fund workspace self-orientation hardening

## Metadata

- date: 2026-05-14
- task: fund workspace self-orientation hardening
- domain: tooling
- status: completed
- primary skill: task-retrospective-loop
- final route: workspace inventory -> capability map module -> doctor integration -> workspace docs -> tests
- source dir: D:\fund-workspace

## Route Summary

### Route History

- Read CLI/doctor/config/scripts/skills inventory
- Separated active execution-gate Tushare endpoints from probe-only endpoints
- Added canonical workspace-map command and persistent docs

### Misjudgment Points

- Doctor health checks alone were enough to prevent new-thread drift.

### Reroute Triggers Or First Confirmation Signal

- User requirement was durability across new threads, which needs machine-readable routing plus workspace-level docs, not just runtime checks.

## Effective Signals

- Inventory showed the real gap was self-description and routing, not missing one more market endpoint.
- fund_agent/workspace_map.py plus WORKSPACE_MAP.md

## Failed Paths And Cost

- Continuing to improve individual fetchers without exposing a canonical capability map would still let new threads improvise the wrong chain.

## Reflection

- For local-first agents, self-orientation is a first-class feature. Tool discovery, data-source priority, and route discipline must be explicit and queryable.

## Self-Optimization Directions

- Always add a fixed self-introspection entrypoint before scaling connector count or decision logic complexity.

## Skill Delta Candidates

- Workspace finance agents should expose a canonical workspace-map command that lists tools, routes, data layers, and active-vs-probe-only premium endpoints.

## Updates Applied This Round

- Added workspace-map CLI/script, embedded workspace_map in doctor output, added WORKSPACE_MAP.md, and added AGENTS startup rule.
