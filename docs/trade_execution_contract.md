# Trade Execution Contract

This contract prevents tail-close decisions from drifting across threads.

## 1. Instrument Primary Signal

Every executable decision must resolve the held product to its primary tradable or benchmark signal before using auxiliary boards.

- Passive index or thematic feeder:
  - primary: tracking index quote
  - secondary: fund estimate, ETF proxy, sector or concept board
- Active fund:
  - primary: fund estimate plus known top holdings
  - secondary: style board and representative holdings
- QDII:
  - primary: overseas benchmark/proxy and local fund trading constraints
  - secondary: same-day A-share context only when it affects cash allocation

Current hard mapping:

| Fund | Primary signal | Signal type | Auxiliary signal |
| --- | --- | --- |
| `025832 天弘中证电网设备主题指数A` | `931994 电网设备主题（中证电网设备主题指数）` | tracking index | `560390 电网设备ETF易方达`, `BK0457 电网设备` |
| `110020 易方达沪深300ETF联接A` | `000300 沪深300指数` | tracking index | `510310 沪深300ETF易方达` |
| `000216 华安黄金ETF联接A` | `518880 华安黄金ETF` | target ETF | gold spot/futures only as context |
| `021033 易方达储能电池ETF联接A` | `159566 储能电池ETF易方达` | target ETF | 国证新能源电池指数, 电力设备/储能/电池 boards |
| `270042 广发纳斯达克100ETF联接(QDII)A` | `159941 纳指ETF广发` | proxy ETF during A-share hours | Nasdaq 100 index and overnight US market |
| `000834 大成纳斯达克100ETF联接(QDII)A` | `159513 纳斯达克100ETF大成` | proxy ETF during A-share hours | Nasdaq 100 index and overnight US market |

Rule: `BK` boards, concept boards, industry names, and narrative theme names cannot replace a known tracking index. If tracking-index quote is missing, report that as missing primary data instead of silently switching to the board.

If a high-correlation ETF proxy is available, it may downgrade the evidence from primary to proxy evidence instead of forcing a hard missing-data block. This is especially important during Eastmoney `push2` or WAP quote instability. The report must still label the primary signal as missing and label the ETF row as `proxy` or `场内代理`; the proxy can support a weak/strong direction call, but it cannot justify aggressive new risk by itself.

Every tail-close execution report must include a per-fund primary/proxy matrix for the current holdings. The current mandatory matrix is:

| Fund | Required matrix row |
| --- | --- |
| `025832 天弘中证电网设备主题指数A` | `931994 电网设备主题` primary, `560390` proxy, `BK0457` auxiliary only |
| `110020 易方达沪深300ETF联接A` | `000300` primary, `510310` proxy |
| `000216 华安黄金ETF联接A` | `518880` target/proxy |
| `021033 易方达储能电池ETF联接A` | `159566` target/proxy |
| `270042 广发纳斯达克100ETF联接(QDII)A` | `159941` domestic execution proxy |
| `000834 大成纳斯达克100ETF联接(QDII)A` | `159513` domestic execution proxy |

For QDII products, domestic ETF proxies are execution-time proxies, not final NAV truth. Reports must label them as proxies when US-market realtime data is unavailable.

## 2. Data Fallback Discipline

Realtime source failure is not a decision by itself.

Tools are preferred routes, not the only truth. If the preferred tool fails, keep the decision question fixed and switch evidence routes. Only block for missing data after all reasonable routes for the primary signal fail.

Fallback order:

1. local ledger, pending orders, target profiles
2. stable structured quote APIs
3. same source's Web/WAP/push2/push2delay page
4. browser/manual Web verification
5. T-1 or lagged premium data, explicitly labeled as lagged

If a structured endpoint fails but the public Web page can answer the same primary-signal question, use the Web path and record the source.

## 2.1 Evidence Quality Grades

Use evidence grade to prevent both overblocking and overtrading.

| Grade | Meaning | Allowed decision use |
| --- | --- | --- |
| A | Primary realtime signal is available; auxiliary fields are mostly complete | Can execute if all other discipline checks pass |
| B | Primary realtime signal is available; some auxiliary fields are missing or proxied | Can execute only conservatively; must disclose missing auxiliaries |
| C | Primary signal is proxied or key flow data is lagged | Can support direction, no aggressive new risk; if the proxy confirms weakness, do not overblock as `missing_key_data` |
| D | Primary signal is unavailable across reasonable routes | Plan only; no same-day execution |

Hard blockers are limited to:

- time window invalid after 15:00 for same-day OTC execution
- primary signal and accepted proxy signal both unavailable across reasonable routes
- amount, product, or user intent ambiguous
- position/risk discipline would be violated by the action
- data conflict cannot be reconciled before the execution window closes

## 3. Tushare Time Semantics

Do not treat Tushare moneyflow endpoints as guaranteed intraday data.

For `moneyflow_mkt_dc`, `moneyflow_hsgt`, `moneyflow_cnt_ths`, and `moneyflow_ind_ths`:

- same-day empty frames mean data is not yet published, not token failure
- fallback to the latest available trading day is allowed
- every fallback must carry `*_lagged_to:YYYYMMDD`
- lagged moneyflow can support background context, but cannot override live Eastmoney/Tencent price and breadth

## 4. Market Breadth Completeness

Near-complete market breadth is usable if coverage is above the configured threshold and the missing rows cannot plausibly change the conclusion.

Example: `5516/5517` Tencent rows should be accepted with a warning, not converted into `missing_key_data`.

## 5. Manual Order Capture

When the user reports a same-day OTC fund order:

1. Ask or infer whether the order was submitted before 15:00 Asia/Shanghai.
2. If before 15:00, record as same-day pending order.
3. If after 15:00, record as next-trading-day effective pending order.
4. If unknown, record pending with `cutoff_time_unknown`; do not call it a tail-close execution.
5. Never mutate confirmed holdings until shares or confirmed NAV are known.

## 6. Required Regression Checks

Before trusting a new execution-chain change:

```powershell
python -m pytest tests\test_trade_execution.py tests\test_market_snapshot.py tests\test_board_watch.py -q
python -m fund_agent trade-execution --simulate-time 14:52 --new-cash 2000 --fast
```

For `025832`, the execution report must include `931994 电网设备主题` in the core evidence chain.

If `931994` is unreachable but `560390` is available, the execution report must still include the missing `931994` row plus the usable `560390` proxy row, and the block stage should reflect the market/theme condition rather than pure `missing_key_data`.
