# Ledger Schema

Required fields:

- `fund_code`
- `shares` or `cost_nav`
- `cost_amount`

Optional fields:

- `platform`
- `fund_name`
- `buy_date`
- `target_weight`
- `manual_category`
- `note`

Rules:

- Distinguish confirmed holdings from pending orders.
- `cost_amount + cost_nav` can backfill `shares`.
- `shares + cost_nav` can backfill `cost_amount`.
- Keep screenshot reconstruction notes in `note`.

