---
name: fund-core-knowledge
description: Workspace-local baseline knowledge skill for public fund product types, legal roles, trading cutoffs, unknown-price mechanics, fees, screening, risk controls, compliance boundaries, and agent routing when users ask general fund questions beyond a single holding or trade.
---

# Fund Core Knowledge

Use this local skill when the user asks general fund questions that are broader than one position or one trade.

## Trigger

- What type of fund is this?
- ETF / LOF / OTC fund rule differences
- A share class vs C share class
- When does a buy or redemption count?
- Unknown-price rule, confirmation, or cash-arrival timing
- Fee structure, sales service fee, or redemption fee logic
- How to screen a fund or evaluate a manager
- General risk, suitability, or compliance questions
- Building or refining a fund agent knowledge base

## Workflow

1. Classify the question:
   - product and legal baseline
   - trading and fee rules
   - screening and manager review
   - risk, compliance, and agent routing
2. Read only the relevant reference file.
3. Separate:
   - stable regulatory baseline
   - product-specific details that must be confirmed in prospectus, fund contract, company notice, or channel rules
4. When the user moves from general knowledge to action:
   - tail-close execution -> `fund-tactical-allocation`
   - holdings cleanup -> `fund-ledger-maintenance`
   - portfolio review -> `fund-portfolio-diagnosis`
   - new-cash deployment -> `fund-rebalance-planner`

## Default Stance

- Do not promise an exact current buy-in price for OTC open-end funds.
- Treat `15:00`, confirmation timing, fee rates, minimum amounts, and conversion availability as product- or channel-sensitive unless the exact product file is in hand.
- Prefer stable rules plus verification steps over brittle one-number-fits-all tables.

## Output Rule

- When citing or recommending specific funds, always use `fund_code + fund_name`.
- Do not output code-only or name-only fund references.
- Example: `007300 华宝中证半导体ETF联接A`.

## References

- `references/legal-and-product-map.md`
- `references/trading-and-fee-baseline.md`
- `references/screening-and-risk-framework.md`
- `references/compliance-and-routing-matrix.md`
- `references/terms-and-formulas.md`
- `references/official-baseline-links.md`
