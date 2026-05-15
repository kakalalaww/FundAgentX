---
name: fund-ledger-maintenance
description: Workspace-local workflow for creating, normalizing, validating, and repairing the fund holdings ledger used by this repo.
---

# Fund Ledger Maintenance

Use this local skill whenever holdings come from screenshots, exports, or manual notes and must be normalized into a stable ledger before further analysis.

## Trigger

- New screenshot set or manual holding update
- CSV import with missing fields
- Need to distinguish confirmed holdings from pending orders

## Workflow

1. Before trusting an existing holdings CSV as the latest truth, scan `holdings_screenshots/` by date.
   - If a newer screenshot folder exists than the newest ledger snapshot, treat the screenshots as the fresher source.
   - Prefer per-fund asset-detail pages over overview screenshots whenever both exist.
2. Start from `data/holdings.template.csv` when no ledger exists.
3. Reconstruct or normalize fields in this order:
   - `fund_code`
   - `shares` or `cost_nav`
   - `cost_amount`
   - `fund_name`
   - `note`
4. When both overview screenshots and per-fund asset-detail screenshots exist:
   - treat the asset-detail page as the source of truth for `shares`, `cost_nav`, `held amount`, and `pending amount`
   - use the overview page only as a portfolio-level cross-check for total assets and fund presence
5. If screenshots mix held and pending capital, split them explicitly.
   - If the screenshot set is from the app `交易记录` page rather than asset-detail holding pages:
     - do not mutate the confirmed `held` ledger directly
     - treat rows marked `交易进行中` or `份额待确认` as pending orders first
     - write a latest `pending_orders_*.csv` truth snapshot for portfolio workflows
     - when detail pages reveal order ids, order timestamps, or shown confirm dates, also archive them into a `transactions_*.csv` draft with `status=pending`
     - only promote those records into confirmed holdings after a later holding-detail or confirmed-transaction screenshot proves shares landed
6. Validate with:
   - `python -m fund_agent validate-ledger --ledger <path>`
7. Route to:
   - `fund-portfolio-diagnosis`
   - `fund-rebalance-planner`
   - `fund-daily-briefing`
8. If the user provides same-day OTC fund order amounts before confirmation:
   - first determine whether the order was submitted before or after the 15:00 Asia/Shanghai OTC cutoff
   - if the submission time is unknown, record the order as pending with `cutoff_time_unknown` in the note and do not describe it as a same-day tail-close execution
   - if submitted after 15:00, treat it as a next-trading-day effective order path, not as today's tail-close order
   - keep the confirmed ledger unchanged
   - record the new orders in a separate pending-orders file
   - when useful, create a clearly labeled post-confirm estimated ledger using the latest available estimated NAV as a temporary share proxy

## References

- `references/ledger-schema.md`
