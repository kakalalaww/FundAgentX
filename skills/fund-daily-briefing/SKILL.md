---
name: fund-daily-briefing
description: Workspace-local workflow for enhanced daily or intraday fund briefings from the local ledger, including confirmed/pending/expected structure, primary tracking matrix, cost-line checks, risk exposure, trend/volume position, QDII caveats, and theme drilldown.
---

# Fund Daily Briefing

Use this local skill when the goal is an operational briefing for the current holdings. In this workspace the briefing must be decision-grade, not just a thin fund-estimate table.

## Trigger

- Daily check-in
- Intraday observation
- Quick briefing before adding new cash
- Question such as "we bought these, how much did we lose today?"
- Cost-line or manual add-on review
- Weekend lookback plus next-week action view

## Workflow

1. New thread startup must first run:
   - `python -m fund_agent workspace-map --json`
   - `python -m fund_agent doctor --json`
2. Use the latest validated ledger, latest pending orders, and latest target profiles unless the user provides explicit paths.
3. Run the default enhanced briefing:
   - `python -m fund_agent briefing --fast`
   This command auto-resolves the latest `holdings_*_held.csv`, `pending_orders_*.csv`, and `targets.generated.csv`.
4. If explicit paths are needed, run:
   - `python -m fund_agent briefing --ledger <path> --pending-orders <path> --targets <path> --fast`
5. If the same holdings set also needs advisor or rebalance output, prefer:
   - `python -m fund_agent session run --fast`
   or, with explicit paths:
   - `python -m fund_agent session run --ledger <path> --pending-orders <path> --targets <path> --fast`
6. If the real goal is same-day tail-close execution rather than a generic briefing, switch immediately to:
   - `python -m fund_agent trade-execution --ledger <path> --pending-orders <path> --targets <path> --simulate-time 14:52 --fast`
7. Before summarizing to the user, verify the generated briefing contains these mandatory sections:
   - `决策摘要`: one-line verdict, environment rating, stage, portfolio action, highest-risk sleeve, do-not-do list, report confidence.
   - `现金与部署预算`: total planned capital, available cash, pending-order cash lock, recommended reserve ratio, deployable budget.
   - `明日动作表`: every held fund, current signal, action, trade cadence, concrete price trigger, execution constraint, invalidation, confidence.
   - `三情景决策树`: bearish follow-through, stabilization, bullish reversal.
   - `报告置信度`: high/medium/low, evidence grade, decision limit, missing/degraded data.
   - `组合层总览`: confirmed total cost/value, pending buy total, expected cost/value, daily portfolio PnL, daily portfolio return, daily PnL as confirmed cost percentage.
   - `今日损益归因`: every held fund, estimated daily return, estimated daily PnL, net contribution, loss-only contribution, current weight, cost-line status.
   - `主口径与趋势量能矩阵`: every held fund's primary quote, proxy quote, primary return/amount, MA5/MA10/MA20 distance, 20-day high/low distance, 20-day move rank, amount vs 5-day average, evidence grade.
   - `成本线与仓位纪律`: confirmed NAV / estimated NAV / cost NAV, confirmed distance to cost line, estimated distance to cost line, break status, current weight, target weight, drift, whether the fund should receive new money.
   - `已确认 vs 待确认 vs 确认后结构`: confirmed position, pending orders, post-confirmation expected structure and target drift.
   - `风险暴露拆分`: A-share equity, theme growth/new-energy chain, broad index, gold/commodity defense, Nasdaq/QDII USD assets, plus correlation note for `025832` and `021033`.
   - `QDII 专项`: `270042` and `000834` proxy ETFs plus overnight Nasdaq 100, USD/CNH or USD/CNY midpoint, ETF IOPV, ETF premium/discount, and proxy-vs-real-NAV caveat.
8. Confirm that the current holdings primary matrix is present and exact:
   - `025832 -> 931994 电网设备主题 + 560390`
   - `110020 -> 000300 + 510310`
   - `000216 -> 518880`
   - `021033 -> 159566`
   - `270042 -> 159941`
   - `000834 -> 159513`
9. If the user asks about a theme, board, 成交量, 量能, or intraday strength behind a concentrated position, run theme board drilldown only as auxiliary evidence:
   - `python -m fund_agent theme-board --board <BK code or exact Eastmoney board name> --fund-code <fund code>`
   - For `025832`, `BK0457` is auxiliary only; the primary is always `931994`.
10. If intraday index quotes are needed and Eastmoney push/quote endpoints are unstable:
   - try same-source Web/WAP/push2/push2delay first
   - then browser or web-page verification
   - then accepted ETF proxy
   - then T-1/private lagged data with explicit lag date
11. Separate:
   - confirmed positions
   - pending orders
   - expected post-confirmation structure
   - daily PnL drivers
   - primary-tracking evidence versus board/proxy evidence
12. Keep the user-facing answer short and actionable, but do not omit the mandatory evidence categories.

## Hard Rules

- Do not answer a current-holdings performance question from fund estimate rows alone.
- Do not treat a briefing as decision-grade unless it includes environment rating, stage, action table, scenario tree, and confidence.
- Low-confidence data can only produce conservative or plan-only output.
- Missing cash inputs must be marked as `cash_unknown`; do not treat underweight sleeves as buyable without available-cash and reserve-budget context.
- Persist signal state in `state.db` when available: peak floating profit, consecutive cost-line break days, and consecutive loss-leading days must affect next-day action signals.
- Action tables must include concrete MA/cost-line price triggers when quote history exists.
- Do not use `BK0457`, `电力设备`, `智能电网`, or any concept/industry board as the primary for `025832`; the primary is `931994 电网设备主题`.
- Board or concept data is auxiliary evidence only.
- Cost-line language must distinguish confirmed NAV and intraday estimate. Do not call a position "confirmed below cost" when only the intraday estimate is below cost.
- Cost-line break status must identify confirmed first break, confirmed consecutive break, intraday estimated first break, intraday estimated re-break, or near-cost-line chop when the data supports it.
- If QDII overnight index, FX, IOPV, or premium/discount data is unavailable, list it as a required supplemental check instead of pretending the A-share proxy is final NAV.
- QDII A-share proxy during A-share hours is observe-only; buy grade requires overseas-market confirmation.
- If a mandatory section is absent from the generated report, treat that as a tooling defect to fix before presenting the report as complete.

## References

- `../_shared/references/theme-board-drilldown.md`
