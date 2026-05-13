---
name: fund-portfolio-diagnosis
description: Workspace-local workflow for diagnosing concentration, style exposure, overlap, portfolio structure, and concentrated-theme board context from the local fund ledger.
---

# Fund Portfolio Diagnosis

Use this local skill for portfolio review after the ledger is validated.

## Trigger

- Concentration review
- Portfolio risk scan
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
   - single-fund concentration
   - category concentration
   - manager exposure
   - stock overlap
   - confirmed vs pending structure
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

## Output Rule

- When mentioning any fund in recommendations or analysis conclusions, always use `fund_code + fund_name` in one phrase.
- Do not output code-only or name-only fund references.
- Example: `007300 华宝中证半导体ETF联接A`.

## References

- `references/risk-checklist.md`
- `../_shared/references/theme-board-drilldown.md`
