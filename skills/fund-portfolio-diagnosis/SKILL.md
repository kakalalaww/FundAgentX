---
name: fund-portfolio-diagnosis
description: Workspace-local workflow for diagnosing concentration, style exposure, overlap, portfolio structure, cost-line status, target drift, confirmed/pending/expected structure, primary tracking matrix, and concentrated-theme board context from the local fund ledger.
---

# Fund Portfolio Diagnosis

Use this local skill for portfolio review after the ledger is validated.

## Trigger

- Concentration review
- Portfolio risk scan
- Cost-line and add-on decision review
- Confirmed vs pending vs expected structure review
- Screenshot-derived holdings ready for analysis
- Single-theme overweight review
- Weekend or weekly positioning report

## Workflow

1. Validate the ledger.
2. Run:
   - `python -m fund_agent diagnose --ledger <path>`
3. If target profiles, pending orders, or execution constraints matter, prefer:
   - `python -m fund_agent advisor --ledger <path> --pending-orders <path> --targets <path>`
4. If you need multiple outputs from the same holdings set, prefer:
   - `python -m fund_agent session run --ledger <path> --pending-orders <path> --targets <path>`
5. For intraday speed-sensitive review, add:
   - `--fast`
3. Read the generated report under `reports/`.
4. If both a confirmed ledger and a post-confirm ledger are available, compare both instead of analyzing only one snapshot.
5. For a weekly or next-week action report, also pull:
   - broad market week and 1-month context from the private Tushare index layer
   - latest fund week and 1-month performance for the held codes
   - theme-board structure for any dominant concentrated theme
6. Prioritize:
   - total pnl and estimated value
   - today's estimated portfolio PnL and PnL as cost percentage when intraday snapshots are available
   - single-fund concentration
   - category concentration
   - current weight vs target weight drift
   - confirmed vs pending vs expected post-confirmation structure
   - cost NAV, current NAV, distance to cost line, and whether a cost-line break is confirmed or only intraday estimated
   - per-fund contribution to total daily loss
   - risk exposure split: A-share equity, theme growth/new-energy chain, broad index, gold/commodity defense, Nasdaq/QDII USD assets
   - correlation note for `025832` and `021033`; they are both linked to new-energy/power-equipment risk and cannot be treated as independent diversification
   - manager exposure
   - stock overlap
   - operationally justified duplicate products versus true accidental overlap
7. If a dominant position is theme-heavy and the user asks whether today's move is real board strength or internal rotation, run:
   - `python -m fund_agent theme-board --board <BK code or exact Eastmoney board name> --fund-code <fund code>`
8. Interpret the portfolio using the workspace investor profile:
   - maintain aggressive exposure while improving structure
   - if `270042 广发纳斯达克100ETF联接(QDII)A` and `000834 大成纳斯达克100ETF联接(QDII)A` coexist, treat them as an allowed dual-instrument Nasdaq sleeve unless the user explicitly asks to simplify products
9. When giving an execution view for next week, separate clearly:
   - thesis intact or broken
   - position size disciplined or stretched
   - no-trade / add / switch / trim triggers

## Primary Matrix Rule

Portfolio diagnosis must not rely on fund estimates alone. For the current holdings, use this matrix:

- `025832 天弘中证电网设备主题指数A`: primary `931994 电网设备主题`; proxy `560390`; `BK0457` only auxiliary.
- `110020 易方达沪深300ETF联接A`: primary `000300`; proxy `510310`.
- `000216 华安黄金ETF联接A`: primary/proxy `518880`.
- `021033 易方达储能电池ETF联接A`: primary/proxy `159566`.
- `270042 广发纳斯达克100ETF联接(QDII)A`: A-share proxy `159941`; supplement with overnight Nasdaq 100, USD/CNY, premium/discount when available.
- `000834 大成纳斯达克100ETF联接(QDII)A`: A-share proxy `159513`; supplement with overnight Nasdaq 100, USD/CNY, premium/discount when available.

If any primary data path fails, try same-source Web/WAP/push2, browser/web probe, accepted proxy ETF, and lagged private data before declaring the field unavailable.

## Output Rule

- When mentioning any fund in recommendations or analysis conclusions, always use `fund_code + fund_name` in one phrase.
- Do not output code-only or name-only fund references.
- Example: `007300 华宝中证半导体ETF联接A`.

## References

- `references/risk-checklist.md`
- `../_shared/references/theme-board-drilldown.md`
