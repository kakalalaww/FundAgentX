---
name: fund-tactical-allocation
description: Workspace-local workflow for aggressive fund configuration, concentrated theme rotation, tail-close decision making, and post-close review when funds are used as tactical allocation and harvesting tools rather than passive long-hold products.
---

# Fund Tactical Allocation

Use this local skill when the user is discussing aggressive fund configuration, tail-close execution, weak-to-strong rotation, logic-based exits, or whether a specific fund is the right vehicle for a tactical trade.

## Trigger

- Tail-close buy or sell decision
- Fund used as a tactical trading carrier
- Weak-to-strong switch between funds
- Product-fit question such as ETF / LOF / active fund / OTC index fund
- Turning a trading idea into a reusable execution checklist or review template

## Workflow

1. Classify the product first:
   - exchange-traded ETF / LOF
   - OTC passive index or themed feeder
   - active equity fund
2. Do not use one execution logic for all three product classes.
3. If the question turns on exact product rules, execution cutoffs, or fee logic, cross-read `../fund-core-knowledge/SKILL.md`.
4. Read `references/system-playbook.md` for the full tactical framework.
5. For same-day tail-close execution, read `references/tail-close-decision-manual.md`.
6. For a live or simulated same-day tail-close decision in this workspace, prefer:
   - `python -m fund_agent trade-execution --simulate-time 14:52 --new-cash 2000 --fast`
   - or `.\scripts\trade-execution.ps1 -SimulateTime 14:52 -NewCash 2000 -Fast`
7. Only fall back to separate `briefing` + `theme-board` + manual synthesis when the unified entrypoint cannot run cleanly.
8. For this workspace, cross-check `D:\fund-workspace\docs\trade_execution_contract.md` before treating data as missing. Tool failure is not fact failure; accepted ETF proxies can downgrade primary-source failure to lower-grade evidence.
9. For a live or simulated decision, fill `references/tail-close-checklist.md`.
10. After the close, use `references/post-close-review-template.md`.
11. Treat the decision engine state as the hard action gate:
   - `可进攻`: staged risk add is allowed when fund-level triggers also pass.
   - `可选择进攻`: only leaders or disciplined underweight sleeves can receive new money.
   - `可防守`: no weak-theme averaging; defensive or observe-only actions dominate.
   - `只减不增`: block new equity/theme risk; only observation or trim candidates.
   - `全面停止`: plan-only or risk-control output.
12. Every actionable idea must include trigger, invalidation, evidence grade, and confidence.
13. The action gate must also carry:
   - `trade_cadence`: 停止 / 网格 / 周定投 / 单笔分批.
   - concrete MA5/MA10/MA20/cost-line price triggers when available.
   - persisted state from `state.db` for floating-profit peak, consecutive cost-line breaks, and consecutive loss-leading days.
14. For Nasdaq QDII sleeves, A-share proxy ETF discount is only an observation during A-share hours. Upgrade to buy consideration only after overseas Nasdaq/futures and FX confirmation.

## Default Stance

- Funds are configuration tools first and only sometimes trading tools.
- Aggressive concentration is acceptable when the thesis is intact and the vehicle fits the job.
- Active funds are slower information instruments than exchange-traded products; do not overstate intraday precision.
- `No trade` is a valid and often preferred output when the edge is weak.
- `Low confidence` is not a style preference; it is an execution constraint that blocks aggressive actions.

## Output Rule

- In tactical trade ideas, always write each fund as `fund_code + fund_name`.
- Do not output code-only or name-only fund references.
- Example: `007300 华宝中证半导体ETF联接A`.

## References

- `references/system-playbook.md`
- `references/tail-close-decision-manual.md`
- `references/tail-close-checklist.md`
- `references/post-close-review-template.md`
