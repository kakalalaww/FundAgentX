# Expert Feedback Execution Plan

Date: 2026-05-15

Purpose: turn the external expert feedback into an implementable upgrade plan for the fund workspace. The target is to move from a diagnostic report system to a decision-grade trading and portfolio discipline engine.

This document is a development plan, not investment advice. All rules below are local strategy rules for this workspace and must respect the user's aggressive profile: maintain high-conviction exposure when the thesis is intact, but make position discipline explicit.

## 1. Executive Summary

Current state:

- The system can produce rich market snapshots, per-fund attribution, primary/proxy signal matrices, cost-line status, target drift, pending-order structure, and QDII caveats.
- The system does not yet produce a single market regime variable, explicit trade environment rating, next-day action table, condition-based action triggers, or confidence-adjusted decision output.

Upgrade target:

- Every daily briefing and tail-close execution report must start with a decision summary.
- Every market snapshot must be classified into a trade environment state.
- Every held fund must receive one of: `hold`, `watch`, `add_allowed`, `add_blocked`, `trim_candidate`, `reduce_required`, `exit_candidate`.
- Every recommendation must include trigger conditions, invalidation conditions, evidence grade, and confidence level.
- Data failures must change confidence and allowed actions instead of being ignored or overblocking blindly.

Non-goals for the first version:

- No automatic broker execution.
- No mechanical stop-loss that ignores thesis state, liquidity, product class, and evidence quality.
- No overfit thresholds based only on one trading day.

## 2. Requirement Mapping

| Expert item | Upgrade area | Required artifact | Priority |
| --- | --- | --- | --- |
| 1 | Market environment rating | `MarketEnvironmentRating` model plus scoring engine | P0 |
| 2 | Market stage judgment | `MarketStage` classifier | P0 |
| 3 | Tradable window signals | `TradeWindowSignal` and trigger table | P0 |
| 4 | Post-cost-break observation | cost-line rule engine | P0 |
| 5 | Floating-profit protection | profit protection rule engine | P1 |
| 6 | Heavy theme stop-loss | concentration risk rule engine | P0 |
| 7 | Gold defense failure | defensive sleeve rule | P1 |
| 8 | Add conditions for电网/储能 | per-theme add triggers | P0 |
| 9 | DCA vs lump-sum cadence | cadence recommendation | P1 |
| 10 | Nasdaq QDII timing | QDII discount and overseas confirmation rule | P1 |
| 11 | Drift correction threshold | rebalance trigger rule | P0 |
| 12 | Rebalance timing | calendar/event rebalance policy | P1 |
| 13 | Cash reserve management | cash model and recommended cash reserve | P1 |
| 14 | Theme concentration cap | correlated sleeve exposure limit | P0 |
| 15 | Negative alpha detection | benchmark-relative performance monitor | P2 |
| 16 | Rotation momentum/reversal | RSI/streak/volume-share signals | P2 |
| 17 | Next-day action table | report output block | P0 |
| 18 | Price/NAV trigger conditions | conditional action table | P0 |
| 19 | QDII trading schedule constraints | QDII execution policy block | P1 |
| 20 | Data degradation decision | fallback and confidence policy | P0 |
| 21 | Report confidence score | `ReportConfidence` model | P0 |
| 22 | One-line decision summary | report output block | P0 |
| 23 | Decision tree scenarios | three-scenario action output | P0 |

## 3. Target Decision Architecture

The upgraded decision chain should be:

```text
local ledger / pending orders / targets
  -> primary and proxy market signals
  -> evidence quality and data confidence
  -> market environment rating
  -> market stage
  -> sleeve/fund rule evaluation
  -> portfolio-level risk gates
  -> per-fund action signals
  -> next-day action table
  -> three-scenario decision tree
```

The key design rule is separation of concerns:

- Market regime decides whether the system is allowed to add risk.
- Fund-level signals decide which sleeves are strong, weak, or blocked.
- Portfolio discipline decides whether position size is still acceptable.
- Data confidence decides how aggressive the action may be.

## 4. New Core Models

Add or extend models in `fund_agent/models.py`.

### 4.1 MarketEnvironmentRating

Fields:

- `state`: `risk_on`, `selective_attack`, `defensive_only`, `reduce_only`, `halt_new_risk`
- `label_cn`: `可进攻`, `可选择进攻`, `可防守`, `只减不增`, `全面停止`
- `score`: integer 0-100
- `liquidity_score`: 0-100
- `sentiment_score`: 0-100
- `trend_score`: 0-100
- `flow_score`: 0-100 or null when unreliable
- `confidence`: `high`, `medium`, `low`
- `reasons`: list of strings
- `blocked_actions`: list such as `new_equity_buy`, `theme_add`, `lump_sum_buy`
- `allowed_actions`: list such as `observe`, `trim_weak`, `defensive_small_buy`

Initial scoring:

| Component | Inputs | Positive | Negative |
| --- | --- | --- | --- |
| Liquidity | total amount vs 5d average | up day with moderate expansion | down day with large expansion |
| Sentiment | up/down count, limit-up/down count | advancers dominate, limit-down low | decliners dominate, limit-down rising |
| Trend | index vs MA5/MA10/MA20 | above MA5/MA10 with broad participation | below MA5 and MA10 with failed rebound |
| Flow | main net inflow, northbound when valid | main inflow and large order support | main outflow and large order outflow |

Important: high volume is not automatically positive. It is positive only when price and breadth confirm demand. High volume on broad decline is risk-release evidence.

### 4.2 MarketStage

Fields:

- `stage`: `uptrend_continuation`, `top_chop`, `risk_release_day_1`, `risk_release_mid`, `risk_release_late`, `stabilization_window`, `trend_reversal_down`, `oversold_rebound_window`
- `day_count`: integer or null
- `basis`: list of signals
- `next_confirmation_needed`: list of conditions

Initial stage rules:

- `risk_release_day_1`: broad index down, amount above 5d average by at least 15%, decliners materially exceed advancers, major themes sell off.
- `risk_release_mid`: 2-3 consecutive weak sessions with no reclaim of MA5 and continued weak breadth.
- `stabilization_window`: volume contracts to below 5d average or below previous day by at least 20%, index stops making new short-term low, decliners no longer dominate.
- `uptrend_continuation`: index above MA5/MA10, volume expansion on up day, strong breadth.
- `top_chop`: index near 20d high with repeated intraday reversals, high turnover, weak breadth divergence.

### 4.3 ReportConfidence

Fields:

- `level`: `high`, `medium`, `low`
- `evidence_grade`: existing A/B/C/D or aggregate grade
- `missing_fields`: list
- `degraded_sources`: list
- `decision_limit`: `normal`, `conservative_only`, `plan_only`
- `explanation`: string

Rules:

- A-grade primary signal plus normal breadth and no critical warnings: high confidence.
- Proxy-only primary or lagged moneyflow: medium confidence.
- Primary and proxy both unavailable, or conflicting data cannot be reconciled: low confidence and plan-only.
- Abnormal northbound magnitude must not be used as a hard execution switch.

### 4.4 ActionSignal

Fields:

- `fund_code`
- `fund_name`
- `action`: `no_action`, `hold`, `watch`, `add_allowed`, `add_blocked`, `trim_candidate`, `reduce_required`, `exit_candidate`
- `urgency`: `none`, `low`, `medium`, `high`
- `position_context`: current weight, target weight, drift, cost-line distance
- `trigger_conditions`: list
- `invalidation_conditions`: list
- `execution_constraints`: list
- `evidence_grade`
- `confidence`
- `rationale`

### 4.5 ScenarioAction

Fields:

- `scenario`: `bearish_follow_through`, `stabilization`, `bullish_reversal`
- `market_condition`
- `portfolio_action`
- `fund_actions`
- `do_not_do`

The report must always include three scenarios for the next trading day.

## 5. Market Environment Rules

### 5.1 Environment States

| State | Chinese label | Meaning | Allowed behavior |
| --- | --- | --- | --- |
| `risk_on` | 可进攻 | trend, breadth, and flow align positively | add risk, single or staged buys allowed |
| `selective_attack` | 可选择进攻 | index okay but breadth/theme mixed | only add leaders or underweight target sleeves |
| `defensive_only` | 可防守 | broad risk mixed, defensive sleeves still valid | defensive adds only, no weak-theme averaging |
| `reduce_only` | 只减不增 | risk release active, weak breadth or outflow | no new equity risk, trim weak or wait |
| `halt_new_risk` | 全面停止 | extreme selloff, data conflict, or broken discipline | no buys, only risk control |

### 5.2 Example Classification For 2026-05-15

Input:

- Shanghai -1.02%, Shenzhen -1.17%, CSI 300 -1.12%
- amount vs 5d average +22.38%
- advancers 1816, decliners 3584
- main net flow -1134.39 billion CNY
-电网设备 and黄金 both weak

Expected output:

- `state`: `reduce_only`
- `label_cn`: `只减不增`
- `stage`: `risk_release_day_1`
- `allowed_actions`: `observe`, `trim_candidate_review`, `defensive_recheck`
- `blocked_actions`: `new_theme_buy`, `weak_theme_averaging`, `lump_sum_equity_buy`
- `confidence`: medium or high depending on data-source quality; northbound warning should lower only flow confidence, not the whole market price/breadth conclusion.

## 6. Per-Fund Decision Rules

All fund-level rules must combine four dimensions:

1. thesis state
2. price/trend state
3. position size and drift
4. data confidence

### 6.1 Cost-Line Observation Rule

Purpose: turn cost-line break status into action.

Initial rule:

- If a fund is below cost by less than 2% and this is the first confirmed break: `watch`, no automatic sell.
- If below cost by 2%-4% and not recovered after 2 trading days: `trim_candidate`.
- If below cost by more than 4% and primary trend is below MA10 with weak theme flow: `reduce_required` for 1/4 to 1/3 of the sleeve.
- If the break is only intraday estimate and latest confirmed NAV is above cost: no confirmed stop action; label as `intraday_break_watch`.

Required fields:

- confirmed NAV
- estimated NAV
- cost NAV
- confirmed distance to cost
- estimated distance to cost
- consecutive break days
- reclaimed cost line flag

### 6.2 Floating-Profit Protection Rule

Purpose: protect main-theme gains without destroying aggressive exposure.

Initial rule:

- Track maximum estimated/confirmed profit since position entry or since last rebalance.
- If current profit retraces more than 50% from the local peak and primary signal is below MA10: `trim_candidate`.
- If a high-conviction theme remains above cost but falls to within 2% above cost after a major prior gain: `profit_protection_watch`.
- If the thesis remains valid and the theme is still above MA20: do not force sell solely due to one bad day.

Needed later:

- store local peak profit per fund in `tmp-review/state.db`
- or derive from quote history where possible

### 6.3 Heavy Theme Stop-Loss Rule

Purpose: avoid a single theme dragging the portfolio.

Workspace-adjusted rule:

- If a correlated theme sleeve weight exceeds 40%: no new money to that sleeve.
- If a single fund exceeds 40%: concentration warning.
- If a single theme sleeve exceeds 25%, leads portfolio losses for 2 consecutive sessions, and its primary signal is below MA10: `trim_candidate`.
- If the same sleeve is below MA20 and theme flow remains weak: `reduce_required`, target first reduction to the planned target band rather than a hard 20% unless the thesis is broken.

For current holdings:

- `025832 天弘中证电网设备主题指数A` and `021033 易方达储能电池ETF联接A` must be evaluated as a correlated new-energy/power-equipment sleeve.
- Do not treat them as independent diversification.

### 6.4 Defensive Sleeve Failure Rule For Gold

Purpose: decide when黄金 stops acting as a defensive sleeve.

Initial rule:

- If `518880 华安黄金ETF` is below MA20 and amount is more than 50% above 5d average on a down day: defensive status downgraded to `risk_asset_behavior`.
- If it reclaims MA20 within 1-2 trading days: keep as defensive sleeve.
- If it stays below MA20 for 2 consecutive sessions and continues underperforming broad defensive alternatives: block new money and consider rotating new defensive cash to money market or short-duration bond funds.

This rule must not automatically liquidate existing gold after one selloff.

### 6.5 Add Conditions For电网/储能

No add when market state is `reduce_only` or `halt_new_risk`.

试探加仓条件:

- market state at least `defensive_only`
- primary signal stops making a new intraday low
- same-day amount contracts to less than 80% of 5d average or less than 70%-80% of the previous panic day
- no expansion in limit-down count for the board/proxy universe
- fund is not already above target by more than 1.5%

主动加仓条件:

- market state `selective_attack` or `risk_on`
- primary signal reclaims MA5
- theme flow turns neutral or positive
- price is above prior day close or forms a reversal day
- evidence confidence is at least medium

### 6.6 Nasdaq QDII Rule

Purpose: prevent A-share ETF proxy discount from being misread as final NAV.

Rules:

- Domestic ETF discount alone is not a buy signal.
- If domestic proxy discount is greater than 3%, Nasdaq 100 futures/overnight market is stable or positive, and USD/CNY does not materially offset the move, label as `short_term_arbitrage_watch`.
- QDII OTC buy decision should be made with overseas market confirmation and known subscription cutoff constraints.
- If overseas data is unavailable, downgrade to medium/low confidence and block aggressive lump-sum buys.
- `270042 广发纳斯达克100ETF联接(QDII)A` and `000834 大成纳斯达克100ETF联接(QDII)A` remain an allowed dual-fund execution structure; evaluate combined Nasdaq exposure.

## 7. Portfolio-Level Discipline Rules

### 7.1 Drift Correction

Initial rule:

- If absolute target drift is less than or equal to 1.5%: no active rebalance unless strong thesis reason exists.
- If absolute target drift is more than 1.5% and market/trend confirms the sleeve: allow active correction.
- If overweight by more than 2.5% and sleeve trend is weak: mark `trim_candidate`.
- If underweight by more than 2.5% but market state is `reduce_only`: wait; do not fill underweight automatically.

### 7.2 Rebalance Timing

Event triggers:

- single fund exceeds 40%
- correlated theme sleeve exceeds 40%
- target drift exceeds 2.5%
- fund falls below cost and stays below after observation window
- market state changes from `risk_on/selective_attack` to `reduce_only/halt_new_risk`
- gold defensive sleeve downgraded for 2 sessions

Calendar triggers:

- weekly review for tactical sleeve
- monthly full rebalance review
- immediate review after any manual order that changes expected weight by more than 1.5%

### 7.3 Cash Reserve

Add cash fields to reports:

- available cash
- total planned capital
- pending buy total
- post-confirm cash
- recommended reserve ratio

Initial reserve rules:

- `risk_on`: 0%-10% cash reserve acceptable for aggressive profile
- `selective_attack`: 10%-20%
- `defensive_only`: 20%-30%
- `reduce_only`: 30%-50%
- `halt_new_risk`: 50%+ or no new deployment until reset

If available cash is unknown, report `cash_unknown` and do not pretend to know remaining buying power.

### 7.4 Negative Alpha Detection

P2 implementation:

- Compare each fund or proxy to its own benchmark, not always沪深300.
- Use 20-day and 60-day relative return.
- If fund/proxy underperforms benchmark by more than 5% over 20 days: `replacement_watch`.
- If underperformance persists for 60 days and no execution reason justifies the product: `replacement_candidate`.

## 8. Data Degradation And Confidence Policy

### 8.1 Decision Under Missing Data

| Data state | Confidence | Allowed actions |
| --- | --- | --- |
| primary and proxy available | high | normal rules |
| primary available, auxiliary missing | high/medium | normal or conservative |
| primary missing, accepted proxy available | medium | direction allowed, no aggressive new risk |
| primary/proxy conflict | low/medium | no new buy; observation or reduce-only if risk obvious |
| both primary and proxy unavailable | low | plan-only |
| moneyflow lagged but price/breadth live | medium | price/breadth lead; flow is context only |

### 8.2 Report Confidence Block

Every report should include:

```text
Report confidence: High / Medium / Low
Decision limit: normal / conservative-only / plan-only
Reason: ...
Missing/degraded data: ...
```

### 8.3 Data Warnings Must Affect Decisions

Examples:

- Northbound abnormal magnitude: do not use northbound as execution switch.
- QDII IOPV missing: domestic proxy can show local pressure but cannot determine true NAV.
- Board constituents unavailable: use primary index and ETF proxy; do not claim board breadth.

## 9. Report Output Contract V2

Daily briefing and trade execution reports should start with these blocks.

### 9.1 Decision Summary

Required shape:

```text
## Decision Summary

- Today verdict: 只减不增 / 可防守 / ...
- Market stage: 放量风险释放第1天 / ...
- Portfolio action: no new equity buys; observe; trim candidates only if triggers fire.
- Highest-risk sleeve: ...
- Highest-confidence action: ...
- Do not do: ...
- Report confidence: ...
```

### 9.2 Next-Day Action Table

Required columns:

| Fund | Current signal | Action | Trigger | Invalidated by | Confidence |
| --- | --- | --- | --- | --- | --- |

Example:

| Fund | Current signal | Action | Trigger | Invalidated by | Confidence |
| --- | --- | --- | --- | --- | --- |
| `025832 天弘中证电网设备主题指数A` | risk-release, above cost, near target | add blocked / trim watch | if `931994` breaks MA10 with continued high volume, consider trim | if shrink-volume stabilization and reclaim MA5 | high |

### 9.3 Three-Scenario Decision Tree

Required scenarios:

1. Bearish follow-through
   - market condition
   - action
   - do-not-do
2. Stabilization
   - market condition
   - action
   - do-not-do
3. Bullish reversal
   - market condition
   - action
   - do-not-do

### 9.4 Conditional Trigger Table

Every actionable fund should have:

- price/index condition
- volume condition
- trend condition
- position condition
- time/cutoff condition
- confidence requirement

Avoid giving a trigger that cannot be observed from available data.

## 10. Implementation Plan

### Phase 0: Contract And Fixture Design

Files:

- `docs/trade_execution_contract.md`
- `docs/expert_feedback_execution_plan.md`
- new fixtures in `tests/fixtures/` if the project adopts fixtures

Tasks:

- Add V2 decision contract section.
- Define expected classification for at least 3 synthetic market days:
  - risk-on up day
  -放量风险释放 day
  -缩量企稳 day

Acceptance:

- The contract names all new states and allowed actions.
- Test cases have explicit expected outputs.

### Phase 1: Market Environment Engine

Files:

- `fund_agent/models.py`
- `fund_agent/market_snapshot.py`
- `tests/test_market_snapshot.py`

Tasks:

- Add `MarketEnvironmentRating`, `MarketStage`, and `ReportConfidence`.
- Implement scoring from existing market snapshot fields.
- Add data-warning to confidence conversion.
- Add CLI JSON output fields.

Acceptance:

- 2026-05-15 style fixture classifies as `reduce_only` and `risk_release_day_1`.
- Risk-on fixture classifies as `risk_on` or `selective_attack`.
- Missing primary/proxy fixture downgrades confidence.

### Phase 2: Fund-Level Rule Engine

Files:

- `fund_agent/trade_execution.py`
- `fund_agent/briefing.py`
- `fund_agent/models.py`
- `tests/test_trade_execution.py`
- `tests/test_briefing.py`

Tasks:

- Add `ActionSignal`.
- Implement cost-line observation rules.
- Implement heavy theme stop-loss rules.
- Implement add-block/add-allow rules for电网 and储能.
- Implement gold defensive status downgrade.
- Implement QDII discount watch rule.

Acceptance:

- First confirmed cost-line break produces `watch`, not automatic sell.
- Consecutive break plus weak trend produces `trim_candidate`.
- `reduce_only` market blocks weak-theme adds.
- QDII domestic discount without overseas confirmation does not produce `add_allowed`.

### Phase 3: Portfolio Discipline And Cash

Files:

- `fund_agent/briefing.py`
- `fund_agent/session_run.py`
- `fund_agent/trade_execution.py`
- `fund_agent/models.py`
- `tests/test_briefing.py`
- `tests/test_trade_execution.py`

Tasks:

- Add target drift correction rules.
- Add correlated sleeve concentration rules.
- Add cash reserve model.
- Add unknown-cash handling.
- Add monthly/event rebalance trigger output.

Acceptance:

- Correlated `025832 + 021033` sleeve is evaluated as one exposure.
- Underweight sleeves are not automatically filled in `reduce_only`.
- Unknown cash is labeled and does not create false buying power.

### Phase 4: Report Output V2

Files:

- `fund_agent/briefing.py`
- `fund_agent/trade_execution.py`
- `prompt/综合分析核心prompt.md`
- `prompt/交易执行prompt.md`
- `skills/fund-daily-briefing/SKILL.md`
- `skills/fund-tactical-allocation/SKILL.md`

Tasks:

- Add `Decision Summary`.
- Add `Next-Day Action Table`.
- Add `Three-Scenario Decision Tree`.
- Add `Report Confidence`.
- Ensure all recommendation lines use `fund_code + fund_name`.

Acceptance:

- Daily briefing starts with decision summary.
- Every held fund appears in next-day action table.
- Report includes explicit `do_not_do`.
- Low-confidence report never outputs aggressive buy.

### Phase 5: Advanced Signals

Files:

- `fund_agent/quote_history.py`
- `fund_agent/market_snapshot.py`
- new or existing tests

Tasks:

- Add RSI or simpler momentum state.
- Add consecutive up/down days.
- Add 20-day relative alpha monitor.
- Add board/ETF volume-share trend if reliable.

Acceptance:

- Trend state distinguishes continuation, reversal, and oversold rebound watch.
- Negative alpha detection compares to correct benchmark/proxy.

## 11. Test Matrix

### 11.1 Market Regime Tests

| Scenario | Expected environment | Expected stage |
| --- | --- | --- |
| broad up, volume moderate expansion, advancers dominate | `risk_on` | `uptrend_continuation` |
| index down, volume +20%, decliners dominate, main outflow | `reduce_only` | `risk_release_day_1` |
| second weak day, below MA5, flow weak | `reduce_only` | `risk_release_mid` |
| volume contracts, no new low, breadth neutral | `defensive_only` | `stabilization_window` |
| primary/proxy missing | no aggressive state | confidence `low` |

### 11.2 Fund Action Tests

| Scenario | Expected action |
| --- | --- |
| first confirmed cost break, mild gap | `watch` |
| cost break >2% for 2 sessions plus weak trend | `trim_candidate` |
| heavy theme >25% and 2-day loss leader | `trim_candidate` |
| heavy theme >40% correlated exposure | add blocked |
| gold below MA20 with high-volume down day | defensive downgrade |
| QDII discount >3% but overseas data missing | `watch`, not `add_allowed` |
| underweight sleeve in `reduce_only` market | wait, no auto-fill |

### 11.3 Report Tests

Required assertions:

- `Decision Summary` appears before market snapshot.
- `Next-Day Action Table` includes all current holdings.
- `Three-Scenario Decision Tree` includes bearish, stabilization, and bullish reversal.
- `Report Confidence` appears.
- `Do not do` appears.
- Every actionable line includes trigger and invalidation conditions.

## 12. Configuration And Thresholds

Add a strategy rules config section, likely in `config/fund_agent.settings.json`.

Suggested shape:

```json
{
  "decision_engine": {
    "amount_expansion_risk_pct": 15,
    "amount_contraction_stabilize_pct": -20,
    "target_drift_ignore_pct": 1.5,
    "target_drift_action_pct": 2.5,
    "cost_break_watch_pct": 2.0,
    "cost_break_reduce_pct": 4.0,
    "cost_break_observation_days": 2,
    "single_theme_watch_pct": 25.0,
    "single_fund_warning_pct": 40.0,
    "correlated_theme_cap_pct": 40.0,
    "gold_high_volume_down_vs_5d_pct": 50.0,
    "qdii_discount_watch_pct": 3.0
  }
}
```

Thresholds must remain configurable because this workspace intentionally accepts aggressive concentration.

## 13. Operational Examples

### 13.1 2026-05-15 Expected V2 Summary

```text
Decision Summary
- Today verdict: 只减不增
- Market stage: 放量风险释放第1天
- Portfolio action: do not add A-share equity/theme risk; observe whether next session contracts volume and stops making new lows.
- Highest-risk sleeve: 025832 + 021033 new-energy/power-equipment sleeve.
- Highest-confidence action: block new money to 025832 until 931994/560390 stabilize.
- Do not do: do not average down weak themes on the first high-volume selloff day.
- Report confidence: medium-high; northbound data warning lowers flow confidence but price/breadth/volume evidence is usable.
```

### 13.2 Next-Day Scenario Example

| Scenario | Condition | Action |
| --- | --- | --- |
| Bearish follow-through | broad index down again, amount remains high, `931994` breaks MA10 | block all buys; mark `025832` trim candidate |
| Stabilization | amount contracts, no new low, breadth improves | no trade; keep observation, prepare small test only after MA5 reclaim |
| Bullish reversal | index and `931994` reclaim MA5 with positive breadth | allow staged add only if target drift and concentration allow |

## 14. Prompt And Skill Updates

Update these after code support exists:

- `prompt/综合分析核心prompt.md`
  - require decision summary, confidence, action table, scenario tree
- `prompt/交易执行prompt.md`
  - require environment state and allowed-action gate before orders
- `prompt/新建仓方向筛选prompt.md`
  - require market environment gate and cash reserve
- `skills/fund-daily-briefing/SKILL.md`
  - add V2 mandatory sections
- `skills/fund-tactical-allocation/SKILL.md`
  - add environment state and trigger-based execution rule
- `skills/fund-rebalance-planner/SKILL.md`
  - add drift threshold and event-triggered review

Do not update prompts to demand fields before the code can produce them, unless the prompt explicitly labels them as manual synthesis.

## 15. Backward Compatibility

Existing outputs remain valid if they include:

- market snapshot
- portfolio overview
- attribution
- primary/proxy matrix
- cost-line discipline
- expected structure
- risk exposure
- QDII caveats

But after V2, a report is not decision-grade unless it also includes:

- decision summary
- environment rating
- market stage
- report confidence
- next-day action table
- scenario tree
- conditional triggers

## 16. Development Order Recommendation

Recommended first implementation batch:

1. `MarketEnvironmentRating`
2. `MarketStage`
3. `ReportConfidence`
4. briefing `Decision Summary`
5. briefing `Next-Day Action Table`
6. tests for 2026-05-15 `reduce_only/risk_release_day_1`

Reason:

- These solve the largest decision gap with the smallest blast radius.
- They can be tested from existing snapshot fields.
- They improve both briefing and trade execution without needing new data connectors.

Recommended second batch:

1. fund-level `ActionSignal`
2. cost-line observation
3. concentration stop rules
4. QDII discount watch rule
5. three-scenario decision tree

Recommended third batch:

1. cash reserve model
2. negative alpha monitor
3. RSI/streak/volume-share rotation classification
4. state persistence for floating-profit peak tracking

## 17. Acceptance Definition

The expert feedback is considered implemented when:

- `python -m fund_agent briefing --fast` starts with a decision summary.
- The briefing classifies the market environment and stage.
- The report states whether new buying is allowed.
- Every held fund has a next-day action row.
- The action row has trigger and invalidation conditions.
- Low-confidence data blocks aggressive actions.
- QDII recommendations separate domestic proxy, overseas benchmark, FX, and cutoff constraints.
- Tests cover at least one risk-release day, one stabilization day, and one risk-on day.
- `python -m pytest` passes.
