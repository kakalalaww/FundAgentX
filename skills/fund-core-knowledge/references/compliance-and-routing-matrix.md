# Compliance And Routing Matrix

## Hard Compliance Baseline

Never let the agent do any of these:

- promise guaranteed profit
- imply principal protection where none exists
- give fake certainty on OTC execution price before close
- ignore suitability, liquidity, or lockup constraints
- present stale fee or rule tables as universal truth

## Product-Specific Verification Items

Before giving exact operational guidance, verify:

- fund contract
- latest prospectus or product summary
- fund company announcement
- current sales-channel rules

Typical fields that vary by product:

- cutoff time
- minimum purchase amount
- confirmation timing
- redemption payment timing
- conversion availability
- exact fee schedule
- purchase cap and suspension status

## Agent Routing Matrix

### User intent -> preferred module

- general fund category, rules, fees, suitability:
  - `fund-core-knowledge`
- holdings reconstruction or spreadsheet cleanup:
  - `fund-ledger-maintenance`
- portfolio structure and concentration:
  - `fund-portfolio-diagnosis`
- new-cash deployment or drift correction:
  - `fund-rebalance-planner`
- tactical execution, tail-close buy or sell, weak-to-strong:
  - `fund-tactical-allocation`
  - prefer the unified command `python -m fund_agent trade-execution ...` in this workspace
- board strength behind a concentrated theme:
  - `theme-board` workflow and `fund-daily-briefing`

## 2026 Regulatory-Change Awareness

For current workflows, keep these on the radar:

- sales-fee regime changed effective 2026-01-01
- fund periodic-disclosure regime was updated effective 2026-05-01

Use these as update flags:

- if the answer depends on fee treatment, check the 2026 sales-fee rule path
- if the answer depends on disclosure fields, check the 2026 periodic-report rule path
