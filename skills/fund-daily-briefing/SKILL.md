---
name: fund-daily-briefing
description: Workspace-local workflow for daily or intraday fund briefings from the local ledger, including theme-board drilldown for concentrated positions.
---

# Fund Daily Briefing

Use this local skill when the goal is a short operational briefing for the current holdings.

## Trigger

- Daily check-in
- Intraday observation
- Quick briefing before adding new cash
- Weekend lookback plus next-week action view

## Workflow

1. Use the latest validated ledger.
2. Run:
   - `python -m fund_agent briefing --ledger <path>`
3. If the same holdings set also needs advisor or rebalance output, prefer:
   - `python -m fund_agent session run --ledger <path> --pending-orders <path> --targets <path>`
4. If the real goal is same-day tail-close execution rather than a generic briefing, switch immediately to:
   - `python -m fund_agent trade-execution --ledger <path> --pending-orders <path> --targets <path> --simulate-time 14:52 --fast`
5. For speed-sensitive intraday use, add:
   - `--fast`
6. If the user asks about a theme, board, 成交量, 量能, or intraday strength behind a concentrated position, run:
   - `python -m fund_agent theme-board --board <BK code or exact Eastmoney board name> --fund-code <fund code>`
   - Prefer the fixed `BK` code once it has been resolved in this workspace.
7. If the user asks how the portfolio has behaved recently or what to do next week, add:
   - broad market week and 1-month context from the private Tushare index layer
   - latest fund week and 1-month performance for the held codes
8. If intraday index quotes are needed and Eastmoney push/quote endpoints are unstable in this runtime:
   - fall back to Sina `hq.sinajs.cn` or Tencent `qt.gtimg.cn`
   - prefer index symbols instead of Chinese board names in shell probes to avoid Windows console encoding noise
   - decode Sina quote payloads as `gbk`
9. Separate:
   - confirmed positions
   - pending orders
   - noteworthy PnL moves
   - board strength versus fund tracking result when a theme-board drilldown was requested
10. Keep the output short and actionable.

## References

- `../_shared/references/theme-board-drilldown.md`
