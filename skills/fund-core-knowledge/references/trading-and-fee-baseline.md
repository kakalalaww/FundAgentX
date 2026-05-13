# Trading And Fee Baseline

## Unknown-Price Principle

For OTC open-end funds, do not promise an exact current transaction price.

Use this baseline:

- subscription and redemption are typically processed using the NAV of the effective application day
- the exact NAV is calculated after the market close
- anything said intraday is an estimate or proxy, not a guaranteed execution price

## Time Cutoff Logic

The most important operational divider is whether the application entered during the product's valid trading window.

Practical default:

- applications inside the valid window are usually treated as that trading day
- applications outside the valid window roll to the next open processing day

For retail-facing OTC channels, `15:00` is a common and highly relevant reference point, but always confirm:

- fund contract
- prospectus or product summary
- sales platform rule

## Confirmation And Payment

Use a two-step mindset:

- trade acceptance and share confirmation are not the same thing
- redemption application and cash arrival are not the same thing

Stable baseline:

- managers confirm effective subscription or redemption after receiving the application
- redemption cash is paid after the valid redemption is accepted

Do not hardcode cash-arrival days without the product file or channel rule in hand. QDII and special products can be materially slower.

## Amount In, Shares Out

Operationally separate:

- amount-based subscription
- share-based redemption

Explain with principles:

- subscribe by money
- redeem by shares
- final amount depends on effective NAV and fees

## Conversion

Treat fund conversion as a product- and company-specific service, not a universal right.

Check all of these before recommending conversion:

- same fund company requirement
- target share class eligibility
- trading window and cutoff
- whether the specific product supports conversion
- fee-difference treatment
- any minimum holding, minimum balance, or channel restriction

## Large Purchase And Redemption Constraints

Do not assume every fund takes unlimited same-day capital.

Always check:

- single-account purchase cap
- temporary purchase suspension
- redemption suspension or delayed handling
- giant-redemption clauses

Stable regulatory anchor:

- a net redemption exceeding 10% of total fund shares in one open day is the classic giant-redemption threshold under the operational rules

## Dividends

Use dividends as a cash-flow setting, not alpha.

- cash dividend:
  - better for explicit cash needs
- dividend reinvestment:
  - better for compounding if the investment thesis remains intact

## Fee Logic

Do not memorize one obsolete fee table and reuse it everywhere.

Instead split fees into:

- front-end purchase fees
- redemption fees
- management fee
- custody fee
- sales service fee when applicable

## 2026 Fee-Regime Changes To Remember

The 2026 sales-fee rule update matters operationally:

- lower investor cost is a policy direction
- redemption-fee arrangements were simplified
- redemption fees are to be fully included in fund assets
- for non-money-market funds, fund shares held more than one year are no longer charged sales service fees

For exact rate levels, always defer to:

- current prospectus
- fund legal documents
- manager announcement
- sales channel display
