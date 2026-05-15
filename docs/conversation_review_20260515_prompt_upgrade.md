# 2026-05-15 Conversation Review And Prompt Upgrade

## 1. Conclusion

The original prompt pack is no longer sufficient as the default execution baseline.

It was not entirely wrong, but it encoded four fragile habits:

1. treating tool failure as data failure
2. treating sector boards as enough evidence for index funds
3. analyzing only the dominant fund instead of every current holding
4. turning missing data into a mechanical no-trade block even when valid proxy evidence exists

The corrected baseline is now:

- unified execution entrypoint first
- per-fund primary/proxy matrix mandatory
- primary signal first, board only auxiliary
- accepted ETF proxy can downgrade primary failure to C-grade evidence
- Tushare intraday moneyflow must be time-labeled and may be lagged
- all current holdings must appear in no-trade order tables

## 2. What Went Wrong In The Conversation

### 2.1 Wrong Instrument Route

For `025832 天弘中证电网设备主题指数A`, the correct primary signal is:

- `931994 电网设备主题（中证电网设备主题指数）`

The incorrect route was:

- using `BK0457 电网设备` as if it were the primary signal

`BK0457` is useful, but it is an Eastmoney sector board. It cannot replace the fund's tracking index. The correct order is:

1. `931994`
2. `560390 电网设备ETF易方达` as execution proxy
3. `BK0457 电网设备` as sector confirmation

### 2.2 Tool Failure Was Treated As Fact Failure

Several data routes failed intermittently:

- Eastmoney `push2` and `clist`
- board constituent pages
- Tushare same-day moneyflow endpoints

The old behavior was to stop too early and report key fields missing. The corrected rule is:

- if the decision question is still answerable through another route, switch route
- try Web/WAP/push2/browser/equivalent public data
- if only lagged private data is available, label the lag date
- only block when both primary and accepted proxy routes fail

### 2.3 Over-Rigid Completeness Gates

Market breadth was previously treated as unavailable when Tencent fallback returned nearly full coverage such as `5516/5517`. That was too strict.

Corrected behavior:

- accept near-complete breadth above configured coverage threshold
- keep a warning
- do not turn a one-row gap into a hard no-data block

### 2.4 Tushare Time Semantics Were Misread

The endpoints below returned same-day empty frames during the session:

- `moneyflow_mkt_dc`
- `moneyflow_hsgt`
- `moneyflow_cnt_ths`
- `moneyflow_ind_ths`

That does not mean token failure. It usually means intraday data is not published yet through that endpoint.

Corrected behavior:

- call supported parameters correctly, such as `trade_date=YYYYMMDD`
- fallback to latest available trading day
- emit `*_lagged_to:YYYYMMDD`
- do not let lagged Tushare override live price/breadth

### 2.5 No-Trade Output Was Incomplete

The old execution output sometimes listed only the top few holdings. That is not acceptable for this workspace.

Corrected behavior:

- no-trade order table must cover every current holding
- current required holdings:
  - `025832`
  - `110020`
  - `000216`
  - `021033`
  - `270042`
  - `000834`

## 3. What We Upgraded

### 3.1 Execution Chain

Files changed:

- `fund_agent/theme_registry.py`
- `fund_agent/trade_execution.py`
- `fund_agent/market_snapshot.py`
- `fund_agent/board_watch.py`
- `fund_agent/cli.py`
- `scripts/trade-execution.ps1`

Key upgrades:

- added primary quote mapping for all current holdings
- added `931994` as `025832` primary signal
- added ETF proxies:
  - `560390`
  - `510310`
  - `518880`
  - `159566`
  - `159941`
  - `159513`
- added AkShare ETF proxy fallback through `.venv-akshare`
- fixed subprocess encoding and numeric parsing
- made proxy evidence affect block-stage logic
- added market snapshot reuse through `--market-snapshot`
- widened Eastmoney host fallback
- made breadth fallback tolerant to near-complete pages

### 3.2 Execution Contract

File:

- `docs/trade_execution_contract.md`

New contract points:

- every executable decision must resolve product to primary or tradable benchmark signal
- `BK` boards cannot replace known tracking indexes
- valid ETF proxy can downgrade primary failure to C-grade evidence
- hard missing-data block requires both primary and accepted proxy unavailable
- reports must include a per-fund primary/proxy matrix

### 3.3 Prompt Pack

Prompts upgraded:

- `prompt/交易执行prompt.md`
- `prompt/综合分析核心prompt.md`
- `prompt/近期市场阶段分析prompt.md`
- `prompt/轮动与高低切判断prompt.md`
- `prompt/资金叙事主线识别prompt.md`
- `prompt/政策主题扫描prompt.md`
- `prompt/新建仓方向筛选prompt.md`
- `prompt/观察池优先级更新prompt.md`
- `prompt/周复盘与下周计划prompt.md`

Core prompt changes:

- new-thread startup discipline
- unified entrypoint preference
- per-fund primary/proxy matrix
- A/B/C/D evidence grades
- route fallback discipline
- explicit `025832 -> 931994 电网设备主题 -> 560390/BK0457` priority
- no-trade table must cover all holdings
- C-grade proxy evidence can support direction but not aggressive risk

## 4. Current Evidence Matrix

| Fund | Primary | Proxy / Auxiliary | Required handling |
| --- | --- | --- | --- |
| `025832 天弘中证电网设备主题指数A` | `931994 电网设备主题（中证电网设备主题指数）` | `560390 电网设备ETF易方达`, `BK0457 电网设备` | `931994` first; `560390` C-grade proxy; `BK0457` auxiliary |
| `110020 易方达沪深300ETF联接A` | `000300 沪深300指数` | `510310 沪深300ETF易方达` | wide-index primary first |
| `000216 华安黄金ETF联接A` | `518880 华安黄金ETF` | gold spot/futures context | ETF execution proxy first |
| `021033 易方达储能电池ETF联接A` | `159566 储能电池ETF易方达` | battery/storage/electrical equipment boards | ETF first |
| `270042 广发纳斯达克100ETF联接(QDII)A` | `159941 纳指ETF广发` | Nasdaq 100 overnight index | domestic ETF is execution proxy |
| `000834 大成纳斯达克100ETF联接(QDII)A` | `159513 纳斯达克100ETF大成` | Nasdaq 100 overnight index | evaluate with `270042` combined exposure |

## 5. Prompt Compatibility Judgment

### Still Usable

The old prompts are still usable for:

- report structure
- concise action output
- aggressive-but-disciplined portfolio stance
- concentration threshold framing
- no-trade as a legitimate result

### No Longer Safe As Baseline

The old prompts are not safe for:

- live or simulated tail-close execution
- current-holding analysis
- topic rotation analysis involving held funds
- missing-data decisions
- new-thread execution without workspace self-orientation

The reason is simple: they did not force enough instrument-specific data routing.

## 6. New Operating Rules

### 6.1 Before Any New Thread Execution

Run or read:

```powershell
python -m fund_agent workspace-map --json
python -m fund_agent doctor --json
```

For tail-close:

```powershell
python -m fund_agent trade-execution --simulate-time 14:52 --new-cash 2000 --fast
```

### 6.2 Before Declaring Missing Data

Check:

1. local ledger / pending orders / targets
2. structured quote APIs
3. same-source Web/WAP/push2
4. browser or equivalent public route
5. accepted ETF proxy
6. lagged private source with explicit lag label

### 6.3 Before Giving Any Trade Instruction

The answer must know:

- what time it is relative to 15:00
- all current holdings
- pending orders and remaining monthly cash
- per-fund primary/proxy matrix
- whether evidence is A/B/C/D
- why today is better than waiting

## 7. Verification Commands

Run these after execution-chain or prompt changes:

```powershell
python -m compileall fund_agent
python -m pytest tests\test_trade_execution.py tests\test_theme_registry.py tests\test_workspace_map.py -q
python -m fund_agent trade-execution --simulate-time 14:52 --new-cash 2000 --fast
```

Expected behavior after the upgrade:

- no-trade table lists all six current holdings
- evidence chain includes per-fund primary/proxy matrix
- `025832` references `931994`
- if `931994` fails but `560390` is available, result should not stay at pure `missing_key_data`
- proxy evidence is labeled as proxy and does not justify aggressive new risk by itself
