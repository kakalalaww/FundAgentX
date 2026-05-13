---
name: fund-rebalance-planner
description: Workspace-local workflow for staged deployment, drift analysis, and buy-first rebalancing plans.
---

# Fund Rebalance Planner

Use this local skill after diagnosis when the goal is to deploy new cash or design a disciplined rebalance.

## Trigger

- Need a buy plan for new cash
- Need drift analysis
- Need aggressive and balanced versions of the same rebalance idea

## Workflow

1. Confirm `target_weight` exists if using the built-in planner.
2. If pending orders, market state, or execution blocks matter, prefer running `advisor` or `session run` first so rebalance actions inherit the reconstructed state.
3. For speed-sensitive intraday planning, add `--fast`.
4. Default to buy-only mode first.
5. Interpret the result in this order:
   - largest overweight
   - largest underweight
   - sleeves that should not receive more money
   - cash deployment priority
4. When useful, present:
   - aggressive version
   - balanced version
5. If the user says "top up to <amount>" or similar, split the target explicitly:
   - total invested principal / cost basis
   - current portfolio market value / asset basis
   - default to principal / cost basis for execution planning unless the user clearly means asset value

## Output Rule

- Every rebalance action line must display fund as `fund_code + fund_name`.
- Do not output code-only or name-only fund references.
- Example: `007300 华宝中证半导体ETF联接A`.

## References

- `references/rebalance-rules.md`
