# Theme Board Drilldown

Use this workflow when the user asks about a concentrated theme, industry board, board成交量/量能, intraday strength, or whether a held theme fund is being driven by core weights or by smaller high-beta names.

## Entry

Start from one of these anchors:

- latest validated ledger
- explicit fund code
- explicit Eastmoney board name or BK code

## Default Command

Prefer the local base-runtime command first:

```powershell
python -m fund_agent theme-board --board BK0457 --fund-code 025832
```

PowerShell wrapper:

```powershell
.\scripts\theme-board.ps1 -Board BK0457 -FundCode 025832
```

Notes:

- Prefer a fixed `BK` code once resolved. Follow-up threads should reuse the code instead of relying on fuzzy name matching.
- Example mapping already validated in this workspace:
  - `电网设备 -> BK0457`
  - `025832 -> 天弘中证电网设备主题指数A`

## Minimum Output

Always include:

- today pct change
- today amount, volume, turnover, amplitude
- amount / volume / turnover versus 5-day and 10-day averages
- breadth: up / down / flat, limit-up / limit-down
- top amount names
- top movers and worst movers

If a fund is provided, also include:

- matched top-holding weight inside the board
- approximate weighted contribution from matched top holdings
- whether the fund and the board are moving together

## Interpretation Rules

- Board green but fund red:
  - often means smaller high-beta names are active while the fund's heavier core weights are weak.
- Board amount up but breadth near balanced:
  - treat as continuation with internal rotation, not a clean broad breakout.
- Strong board print with weak core weights:
  - do not over-read it as full trend confirmation for the fund.
- If core names are weak while涨停 mostly comes from弹性小票:
  - classify as speculative internal spread rather than heavyweight leadership.

## Reliability Rules

- Eastmoney board APIs can intermittently fail.
- If exact board name lookup drifts, reuse the validated `BK` code.
- If board data fails once, retry with the local `theme-board` command before escalating.
- If board feed remains unstable, fall back to:
  - `python -m fund_agent fund --code <fund_code>`
  - `python -m fund_agent diagnose --ledger <path>`
  - and state explicitly that board-level feed was unstable.

## Current Workspace Reality

- This workflow currently relies on Eastmoney public endpoints in the base runtime.
- `TUSHARE_TOKEN`, `IFIND_*`, and `XTICK_TOKEN` are not yet wired in as live backups for board drilldown.
