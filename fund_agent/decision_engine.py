from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .config import load_settings
from .models import (
    ActionSignal,
    BroadMarketSnapshot,
    CashProfile,
    FundSignalState,
    FundSnapshot,
    IndexQuote,
    LedgerPosition,
    MarketEnvironmentRating,
    MarketStage,
    PortfolioReport,
    PositionReport,
    PriceTrigger,
    QDIIMarketSnapshot,
    QuotePositionMetrics,
    ReportConfidence,
    ScenarioAction,
)
from .theme_registry import get_theme_registry_entry


DEFAULT_DECISION_RULES: dict[str, float] = {
    "amount_expansion_risk_pct": 15.0,
    "amount_contraction_stabilize_pct": -20.0,
    "target_drift_ignore_pct": 1.5,
    "target_drift_action_pct": 2.5,
    "cost_break_watch_pct": 2.0,
    "cost_break_reduce_pct": 4.0,
    "cost_break_observation_days": 2.0,
    "single_theme_watch_pct": 25.0,
    "single_fund_warning_pct": 40.0,
    "correlated_theme_cap_pct": 40.0,
    "gold_high_volume_down_vs_5d_pct": 50.0,
    "qdii_discount_watch_pct": 3.0,
}

ENVIRONMENT_LABELS = {
    "risk_on": "可进攻",
    "selective_attack": "可选择进攻",
    "defensive_only": "可防守",
    "reduce_only": "只减不增",
    "halt_new_risk": "全面停止",
}

STAGE_LABELS = {
    "uptrend_continuation": "上涨中继",
    "top_chop": "顶部震荡",
    "risk_release_day_1": "放量风险释放第1天",
    "risk_release_mid": "风险释放中段",
    "risk_release_late": "风险释放末段",
    "stabilization_window": "缩量企稳窗口",
    "trend_reversal_down": "趋势转弱",
    "oversold_rebound_window": "超跌反弹观察窗口",
    "mixed": "混合震荡",
}

CORRELATED_NEW_ENERGY_CODES = {"025832", "021033"}
NASDAQ_QDII_CODES = {"270042", "000834"}


@dataclass(frozen=True)
class DecisionContext:
    environment: MarketEnvironmentRating
    stage: MarketStage
    confidence: ReportConfidence
    cash_profile: CashProfile
    action_signals: tuple[ActionSignal, ...]
    scenarios: tuple[ScenarioAction, ...]


def load_decision_rules(settings: dict[str, Any] | None = None) -> dict[str, float]:
    resolved = settings or load_settings()
    configured = resolved.get("decision_engine", {}) if isinstance(resolved, dict) else {}
    rules = dict(DEFAULT_DECISION_RULES)
    for key, default in DEFAULT_DECISION_RULES.items():
        try:
            rules[key] = float(configured.get(key, default))
        except (TypeError, ValueError):
            rules[key] = default
    return rules


def evaluate_market_environment(
    snapshot: BroadMarketSnapshot,
    *,
    rules: dict[str, float] | None = None,
) -> MarketEnvironmentRating:
    rules = rules or load_decision_rules()
    liquidity_score, liquidity_reasons, liquidity_negative = _score_liquidity(snapshot, rules)
    sentiment_score, sentiment_reasons, sentiment_negative = _score_sentiment(snapshot)
    trend_score, trend_reasons, trend_negative = _score_trend(snapshot)
    flow_score, flow_reasons, flow_negative, flow_degraded = _score_flow(snapshot)

    components = [liquidity_score, sentiment_score, trend_score]
    if flow_score is not None:
        components.append(flow_score)
    score = int(round(sum(components) / len(components))) if components else 50
    negative_count = sum([liquidity_negative, sentiment_negative, trend_negative, flow_negative])
    critical_missing = _critical_market_missing(snapshot)

    if critical_missing:
        state = "halt_new_risk"
    elif negative_count >= 3 and score <= 45:
        state = "reduce_only"
    elif negative_count >= 2 and score <= 50:
        state = "defensive_only"
    elif score >= 68 and negative_count == 0:
        state = "risk_on"
    elif score >= 55 and negative_count <= 1:
        state = "selective_attack"
    elif score <= 40:
        state = "reduce_only"
    else:
        state = "defensive_only"

    if state == "risk_on":
        allowed = ("add_risk", "staged_buy", "trim_weak_if_needed")
        blocked = ()
    elif state == "selective_attack":
        allowed = ("add_leaders", "staged_buy", "observe")
        blocked = ("weak_theme_averaging", "large_lump_sum_buy")
    elif state == "defensive_only":
        allowed = ("observe", "defensive_small_buy", "trim_weak")
        blocked = ("new_theme_buy", "weak_theme_averaging", "large_lump_sum_buy")
    elif state == "reduce_only":
        allowed = ("observe", "trim_candidate_review", "risk_control")
        blocked = ("new_equity_buy", "new_theme_buy", "weak_theme_averaging", "lump_sum_equity_buy")
    else:
        allowed = ("plan_only", "risk_control")
        blocked = ("all_new_buy", "new_equity_buy", "new_theme_buy", "lump_sum_buy")

    confidence = "high"
    if flow_degraded or snapshot.warnings:
        confidence = "medium"
    if critical_missing:
        confidence = "low"

    reasons = tuple(liquidity_reasons + sentiment_reasons + trend_reasons + flow_reasons)
    return MarketEnvironmentRating(
        state=state,
        label_cn=ENVIRONMENT_LABELS[state],
        score=score,
        liquidity_score=liquidity_score,
        sentiment_score=sentiment_score,
        trend_score=trend_score,
        flow_score=flow_score,
        confidence=confidence,
        reasons=reasons,
        blocked_actions=blocked,
        allowed_actions=allowed,
    )


def evaluate_market_stage(
    snapshot: BroadMarketSnapshot,
    environment: MarketEnvironmentRating | None = None,
    *,
    rules: dict[str, float] | None = None,
) -> MarketStage:
    rules = rules or load_decision_rules()
    amount_vs_5d = snapshot.amount_vs_5d_pct
    breadth = snapshot.breadth
    major_negative = _major_negative_ratio(snapshot) >= 0.67
    broad_down = _broad_index_pct(snapshot) is not None and (_broad_index_pct(snapshot) or 0.0) < 0
    decliners_dominate = bool(breadth and breadth.down_count > breadth.up_count * 1.5)
    advancers_dominate = bool(breadth and breadth.up_count > breadth.down_count * 1.2)
    high_volume_down = (
        amount_vs_5d is not None
        and amount_vs_5d >= rules["amount_expansion_risk_pct"]
        and broad_down
        and decliners_dominate
    )
    contraction = amount_vs_5d is not None and amount_vs_5d <= rules["amount_contraction_stabilize_pct"]

    basis: list[str] = []
    needed: list[str] = []
    if amount_vs_5d is not None:
        basis.append(f"两市成交额较5日均额{amount_vs_5d:.2f}%")
    if breadth is not None:
        basis.append(f"上涨{breadth.up_count}家/下跌{breadth.down_count}家/跌停{breadth.limit_down_count}家")
    if environment is not None:
        basis.append(f"交易环境={environment.label_cn}")

    if high_volume_down:
        stage = "risk_release_day_1"
        day_count = 1
        needed.extend(("次日成交额收缩", "指数不再创新低", "下跌家数显著收敛"))
    elif environment is not None and environment.state == "reduce_only" and major_negative:
        stage = "risk_release_mid"
        day_count = None
        needed.extend(("重回MA5", "主题资金不再净流出", "跌停数不继续扩大"))
    elif contraction and not decliners_dominate:
        stage = "stabilization_window"
        day_count = None
        needed.extend(("放量反包确认", "主线重回MA5", "主力资金回流"))
    elif environment is not None and environment.state in {"risk_on", "selective_attack"} and advancers_dominate:
        stage = "uptrend_continuation"
        day_count = None
        needed.extend(("避免放量滞涨", "观察是否高位缩圈"))
    elif environment is not None and environment.state == "defensive_only":
        stage = "top_chop" if amount_vs_5d is not None and amount_vs_5d > 10 else "mixed"
        day_count = None
        needed.extend(("等待方向选择", "确认主线强弱"))
    else:
        stage = "mixed"
        day_count = None
        needed.extend(("补齐趋势/量能/广度确认",))

    return MarketStage(
        stage=stage,
        label_cn=STAGE_LABELS[stage],
        day_count=day_count,
        basis=tuple(basis),
        next_confirmation_needed=tuple(needed),
    )


def evaluate_report_confidence(
    *,
    evidence_grades: list[str] | tuple[str, ...] = (),
    market_snapshot: BroadMarketSnapshot | None = None,
    missing_fields: list[str] | tuple[str, ...] = (),
    degraded_sources: list[str] | tuple[str, ...] = (),
) -> ReportConfidence:
    missing = list(missing_fields)
    degraded = list(degraded_sources)
    if market_snapshot is not None:
        degraded.extend(market_snapshot.warnings)
        if market_snapshot.breadth is None:
            missing.append("market_breadth")
        if market_snapshot.total_amount_yuan is None or market_snapshot.amount_vs_5d_pct is None:
            missing.append("market_amount_vs_5d")
        if market_snapshot.market_flow is None:
            degraded.append("market_flow_unavailable")

    grade = aggregate_evidence_grade(evidence_grades)
    if grade == "D" or missing:
        level = "low"
        decision_limit = "plan_only"
    elif grade == "C" or degraded:
        level = "medium"
        decision_limit = "conservative_only"
    else:
        level = "high"
        decision_limit = "normal"
    explanation = _confidence_explanation(level, grade, missing, degraded)
    return ReportConfidence(
        level=level,
        evidence_grade=grade,
        missing_fields=tuple(dict.fromkeys(missing)),
        degraded_sources=tuple(dict.fromkeys(degraded)),
        decision_limit=decision_limit,
        explanation=explanation,
    )


def aggregate_evidence_grade(grades: list[str] | tuple[str, ...]) -> str:
    clean = []
    for grade in grades:
        if not grade:
            continue
        clean.append(str(grade)[0].upper())
    if not clean:
        return "B"
    order = {"A": 0, "B": 1, "C": 2, "D": 3}
    worst = max(clean, key=lambda item: order.get(item, 1))
    return worst if worst in order else "B"


def build_decision_context(
    *,
    positions: list[LedgerPosition],
    confirmed_report: PortfolioReport,
    snapshots: dict[str, FundSnapshot],
    market_snapshot: BroadMarketSnapshot | None,
    primary_quotes: dict[str, IndexQuote] | None = None,
    proxy_quotes: dict[str, IndexQuote] | None = None,
    quote_metrics: dict[str, QuotePositionMetrics] | None = None,
    qdii_market: QDIIMarketSnapshot | None = None,
    target_by_code: dict[str, Any] | None = None,
    evidence_grades: dict[str, str] | None = None,
    pending_buy_total: float = 0.0,
    total_plan_amount: float | None = None,
    available_cash: float | None = None,
    signal_states: dict[str, FundSignalState] | None = None,
) -> DecisionContext:
    if market_snapshot is None:
        environment = MarketEnvironmentRating(
            state="halt_new_risk",
            label_cn=ENVIRONMENT_LABELS["halt_new_risk"],
            score=0,
            liquidity_score=0,
            sentiment_score=0,
            trend_score=0,
            flow_score=None,
            confidence="low",
            reasons=("market_snapshot_missing",),
            blocked_actions=("all_new_buy",),
            allowed_actions=("plan_only",),
        )
        stage = MarketStage(
            stage="mixed",
            label_cn=STAGE_LABELS["mixed"],
            basis=("market_snapshot_missing",),
            next_confirmation_needed=("补齐市场快照",),
        )
    else:
        environment = market_snapshot.environment or evaluate_market_environment(market_snapshot)
        stage = market_snapshot.stage or evaluate_market_stage(market_snapshot, environment)

    cash_profile = build_cash_profile(
        environment=environment,
        total_plan_amount=total_plan_amount,
        available_cash=available_cash,
        pending_buy_total=pending_buy_total,
    )
    grades = list((evidence_grades or {}).values())
    confidence = evaluate_report_confidence(
        evidence_grades=grades,
        market_snapshot=market_snapshot,
        degraded_sources=[] if not cash_profile.warning else [cash_profile.warning],
    )
    action_signals = tuple(
        build_action_signal(
            report=report,
            snapshot=snapshots.get(report.fund_code),
            environment=environment,
            stage=stage,
            primary_quote=(primary_quotes or {}).get(report.fund_code),
            proxy_quote=(proxy_quotes or {}).get(report.fund_code),
            metrics=(quote_metrics or {}).get(report.fund_code),
            qdii_market=qdii_market,
            target_weight=_target_weight((target_by_code or {}).get(report.fund_code)),
            evidence_grade=(evidence_grades or {}).get(report.fund_code, "B"),
            correlated_theme_weight=_correlated_theme_weight(confirmed_report.positions),
            signal_state=(signal_states or {}).get(report.fund_code),
        )
        for report in confirmed_report.positions
    )
    scenarios = build_scenario_actions(action_signals, environment, stage)
    return DecisionContext(
        environment=environment,
        stage=stage,
        confidence=confidence,
        cash_profile=cash_profile,
        action_signals=action_signals,
        scenarios=scenarios,
    )


def build_cash_profile(
    *,
    environment: MarketEnvironmentRating,
    total_plan_amount: float | None = None,
    available_cash: float | None = None,
    pending_buy_total: float = 0.0,
) -> CashProfile:
    reserve_pct = _recommended_cash_reserve_pct(environment.state)
    expected_cash = None
    reserve_amount = None
    deployment_budget = None
    cash_usage_pct = None
    warning = ""
    source = "input"
    if available_cash is not None:
        expected_cash = max(0.0, available_cash - max(pending_buy_total, 0.0))
    if total_plan_amount is not None:
        reserve_amount = max(total_plan_amount, 0.0) * reserve_pct
        if expected_cash is not None:
            deployment_budget = max(0.0, expected_cash - reserve_amount)
            cash_usage_pct = (total_plan_amount - expected_cash) / total_plan_amount * 100.0 if total_plan_amount > 0 else None
    missing = []
    if total_plan_amount is None:
        missing.append("total_plan_amount")
    if available_cash is None:
        missing.append("available_cash")
    if missing:
        source = "unknown"
        warning = "cash_unknown:" + ",".join(missing)
    return CashProfile(
        total_plan_amount=total_plan_amount,
        available_cash=available_cash,
        pending_buy_total=pending_buy_total,
        expected_cash=expected_cash,
        recommended_reserve_pct=reserve_pct,
        recommended_reserve_amount=reserve_amount,
        deployment_budget=deployment_budget,
        cash_usage_pct=cash_usage_pct,
        source=source,
        warning=warning,
    )


def build_action_signal(
    *,
    report: PositionReport,
    snapshot: FundSnapshot | None,
    environment: MarketEnvironmentRating,
    stage: MarketStage,
    primary_quote: IndexQuote | None = None,
    proxy_quote: IndexQuote | None = None,
    metrics: QuotePositionMetrics | None = None,
    qdii_market: QDIIMarketSnapshot | None = None,
    target_weight: float | None = None,
    evidence_grade: str = "B",
    correlated_theme_weight: float = 0.0,
    signal_state: FundSignalState | None = None,
    rules: dict[str, float] | None = None,
) -> ActionSignal:
    rules = rules or load_decision_rules()
    code = report.fund_code
    current_signal: list[str] = []
    triggers: list[str] = []
    invalidations: list[str] = []
    constraints: list[str] = []
    rationale: list[str] = []

    estimated_nav = snapshot.estimated_nav if snapshot is not None else report.current_nav
    nav_for_distance = estimated_nav if estimated_nav is not None else report.current_nav
    cost_distance = _distance_pct(nav_for_distance, report.cost_nav)
    target_drift = report.weight - target_weight if target_weight is not None else None
    trend_below_ma10 = metrics is not None and metrics.distance_to_ma10_pct is not None and metrics.distance_to_ma10_pct < 0
    trend_below_ma20 = metrics is not None and metrics.distance_to_ma20_pct is not None and metrics.distance_to_ma20_pct < 0
    trend_reclaim_ma5 = metrics is not None and metrics.distance_to_ma5_pct is not None and metrics.distance_to_ma5_pct >= 0
    primary_pct = _quote_pct(primary_quote, proxy_quote, snapshot)
    volume_vs_5d = metrics.amount_vs_5d_pct if metrics is not None else None
    action = "hold"
    urgency = "none"
    qdii_window = ""

    if environment.state in {"reduce_only", "halt_new_risk"}:
        constraints.append(f"市场环境为{environment.label_cn}，禁止新增权益/主题风险")
        if code in {"025832", "021033", "110020"}:
            action = "add_blocked"
            urgency = "medium"
    elif environment.state == "defensive_only" and code in {"025832", "021033"}:
        action = "add_blocked"
        urgency = "low"
        constraints.append("防守环境下不做弱主题摊平")

    if target_drift is not None:
        drift_pct = target_drift * 100
        if drift_pct >= rules["target_drift_action_pct"]:
            current_signal.append(f"相对目标超配{drift_pct:.2f}%")
            if action in {"hold", "watch"}:
                action = "trim_candidate"
                urgency = "medium"
        elif drift_pct <= -rules["target_drift_action_pct"]:
            current_signal.append(f"相对目标低配{abs(drift_pct):.2f}%")
            if environment.state in {"risk_on", "selective_attack"} and action == "hold":
                action = "add_allowed"
                urgency = "low"
            else:
                constraints.append("低配不等于可买，需等待市场环境放行")

    if cost_distance is not None and cost_distance < 0:
        current_signal.append(f"低于成本线{abs(cost_distance):.2f}%")
        if signal_state is not None and signal_state.consecutive_cost_break_days > 0:
            current_signal.append(f"连续跌破成本{signal_state.consecutive_cost_break_days}日")
        if abs(cost_distance) < rules["cost_break_watch_pct"]:
            if action == "hold":
                action = "watch"
            urgency = max_urgency(urgency, "low")
            rationale.append("首次或轻微跌破成本线，先观察不机械止损")
        elif abs(cost_distance) < rules["cost_break_reduce_pct"]:
            action = "trim_candidate" if action != "reduce_required" else action
            urgency = max_urgency(urgency, "medium")
            triggers.append("若连续2个确认净值日未收回成本线，减仓1/4进入候选")
        elif trend_below_ma10:
            action = "reduce_required"
            urgency = "high"
            triggers.append("跌破成本线超过4%且主口径低于MA10，减仓1/4到1/3")
        if (
            signal_state is not None
            and signal_state.consecutive_cost_break_days >= int(rules["cost_break_observation_days"])
            and abs(cost_distance) >= rules["cost_break_watch_pct"]
        ):
            action = "trim_candidate" if action != "reduce_required" else action
            urgency = max_urgency(urgency, "medium")
            triggers.append(f"已连续跌破成本线{signal_state.consecutive_cost_break_days}日，若当日未收回则减仓1/4")

    if signal_state is not None and signal_state.peak_pnl_pct is not None:
        current_pnl_pct = report.pnl_pct * 100.0
        if signal_state.peak_pnl_pct > 4.0 and current_pnl_pct <= signal_state.peak_pnl_pct * 0.5:
            current_signal.append(f"浮盈从峰值{signal_state.peak_pnl_pct:.2f}%回撤超50%")
            if action in {"hold", "watch", "add_allowed"}:
                action = "trim_candidate"
                urgency = max_urgency(urgency, "medium")
            triggers.append("浮盈回吐超过峰值50%，若不能快速收回MA5则启动被动止盈")

    if code in CORRELATED_NEW_ENERGY_CODES:
        if correlated_theme_weight * 100 >= rules["correlated_theme_cap_pct"]:
            constraints.append(f"电网+储能相关产业链权重{correlated_theme_weight * 100:.2f}%，达到/超过上限")
            if action in {"hold", "watch", "add_allowed"}:
                action = "add_blocked"
                urgency = max_urgency(urgency, "medium")
        if report.weight * 100 >= rules["single_theme_watch_pct"] and (primary_pct is not None and primary_pct < 0):
            current_signal.append("重仓主题当日走弱")
            if signal_state is not None and signal_state.consecutive_loss_leader_days > 0:
                current_signal.append(f"连续领跌{signal_state.consecutive_loss_leader_days}日")
            if trend_below_ma10 and action not in {"reduce_required", "trim_candidate"}:
                action = "trim_candidate"
                urgency = max_urgency(urgency, "medium")
            if signal_state is not None and signal_state.consecutive_loss_leader_days >= 2:
                action = "reduce_required"
                urgency = "high"
                triggers.append("单一主题权重超过25%且连续2日领跌，强制降至20%以内")
        triggers.append("试探加仓需主口径不再创新低、成交额较恐慌日收缩、且市场至少回到可防守")
        triggers.append("主动加仓需主口径站回MA5、主题资金转中性/流入、证据置信度至少中")
        invalidations.append("若继续放量下跌并跌破MA10，取消加仓并进入减仓观察")

    if code == "000216":
        if trend_below_ma20 and volume_vs_5d is not None and volume_vs_5d >= rules["gold_high_volume_down_vs_5d_pct"] and (primary_pct or 0.0) < 0:
            current_signal.append("黄金防守属性降级：跌破MA20且放量下跌")
            if action == "hold":
                action = "watch"
            urgency = max_urgency(urgency, "medium")
            constraints.append("防守仓位暂不继续加钱，等1-2日是否收回MA20")
            triggers.append("若连续2日不能收回MA20，新增防守资金转向货币/短债候选")
        else:
            triggers.append("若重新收回MA20且量能正常，恢复防守仓位观察")

    if code in NASDAQ_QDII_CODES:
        discount = qdii_market.etf_discount_pct_by_fund.get(code) if qdii_market is not None else None
        nasdaq_pct = qdii_market.nasdaq100_pct_change if qdii_market is not None else None
        fx_pct = _first_not_none(
            qdii_market.usdcnh_pct_change if qdii_market is not None else None,
            qdii_market.usdcny_mid_pct_change if qdii_market is not None else None,
        )
        qdii_window = "A股时段代理只观察；买入等级需海外盘/纳指期货确认后生成"
        constraints.append("QDII按海外基准、汇率、折溢价和申购截止综合判断，A股代理不是最终NAV")
        constraints.append("A股时段代理只观察，不能单独给买入等级")
        if discount is not None and discount <= -rules["qdii_discount_watch_pct"]:
            current_signal.append(f"A股代理折价{discount:.2f}%")
            if nasdaq_pct is not None and nasdaq_pct >= 0 and (fx_pct is None or fx_pct > -0.3):
                if environment.state in {"risk_on", "selective_attack", "defensive_only"}:
                    action = "watch" if action == "hold" else action
                    triggers.append("若A股收盘后纳指期货/隔夜纳指维持稳定，可列入短期折价观察")
                else:
                    constraints.append("市场只减不增，折价只做观察不触发买入")
            else:
                constraints.append("缺海外确认或海外盘不稳，折价不构成买点")
        if action == "add_allowed":
            action = "watch"
            urgency = max_urgency(urgency, "low")
            constraints.append("QDII新增买入需等待海外确认窗口，当前仅观察")

    if action == "hold" and environment.state in {"risk_on", "selective_attack"} and target_drift is not None and target_drift < -0.015 and trend_reclaim_ma5:
        action = "add_allowed"
        urgency = "low"
        triggers.append("低配且主口径站回MA5，可按分批节奏补齐")

    if metrics is not None and metrics.momentum_state:
        current_signal.append(f"动量={metrics.momentum_state}")
        if metrics.momentum_state in {"trend_weakening", "below_medium_trend"} and action == "hold":
            action = "watch"
            urgency = max_urgency(urgency, "low")
        if metrics.momentum_state == "oversold_watch":
            triggers.append("超跌只作为观察窗口，需放量反包或缩量不创新低后再行动")
        if metrics.relative_alpha_20d_pct is not None:
            current_signal.append(f"20日相对alpha={metrics.relative_alpha_20d_pct:+.2f}%")
            if metrics.relative_alpha_20d_pct <= -5.0 and action == "hold":
                action = "watch"
                urgency = max_urgency(urgency, "low")
                triggers.append("20日相对主基准跑输超过5%，列入置换观察")

    if action in {"hold", "watch"}:
        triggers.append("维持观察，等待缩量止跌或重回MA5")
    invalidations.append("若关键主口径和代理同时不可得，暂停该标的买卖决策")

    confidence = "high"
    if evidence_grade.startswith("C"):
        confidence = "medium"
    elif evidence_grade.startswith("D"):
        confidence = "low"
    if environment.state == "halt_new_risk":
        confidence = "low"

    return ActionSignal(
        fund_code=code,
        fund_name=report.fund_name,
        action=action,
        urgency=urgency,
        current_signal="；".join(current_signal) or _default_current_signal(environment, primary_pct, metrics),
        trigger_conditions=tuple(dict.fromkeys(triggers)),
        invalidation_conditions=tuple(dict.fromkeys(invalidations)),
        execution_constraints=tuple(dict.fromkeys(constraints)),
        price_triggers=build_price_triggers(report=report, metrics=metrics, signal_state=signal_state, action=action),
        trade_cadence=recommend_trade_cadence(environment=environment, stage=stage, action=action),
        qdii_execution_window=qdii_window,
        evidence_grade=evidence_grade,
        confidence=confidence,
        rationale="；".join(rationale) or _action_rationale(action, environment, stage),
        current_weight=report.weight,
        target_weight=target_weight,
        target_drift=target_drift,
        cost_line_distance_pct=cost_distance,
        persistent_state=signal_state,
    )


def build_scenario_actions(
    action_signals: tuple[ActionSignal, ...],
    environment: MarketEnvironmentRating,
    stage: MarketStage,
) -> tuple[ScenarioAction, ...]:
    focus = _highest_risk_fund(action_signals)
    focus_name = f"{focus.fund_code} {focus.fund_name}" if focus else "主仓主题"
    return (
        ScenarioAction(
            scenario="bearish_follow_through",
            label_cn="放量续跌",
            market_condition="指数继续下跌、成交额维持高位、下跌家数继续占优，主线跌破或远离MA10",
            portfolio_action=f"停止全部新增买入；{focus_name} 进入减仓候选或执行风险控制",
            fund_actions=tuple(_scenario_fund_actions(action_signals, bearish=True)),
            do_not_do=("不摊平弱主题", "不因目标低配自动补仓", "不把QDII折价单独当买点"),
        ),
        ScenarioAction(
            scenario="stabilization",
            label_cn="缩量企稳",
            market_condition="成交额较恐慌日明显收缩、指数不创新低、下跌家数收敛",
            portfolio_action="不急于加仓，保留观察；只把试探买点加入候选，不做大额单笔",
            fund_actions=tuple(_scenario_fund_actions(action_signals, stabilization=True)),
            do_not_do=("不在未站回MA5前扩大主题仓位", "不提前假设风险释放结束"),
        ),
        ScenarioAction(
            scenario="bullish_reversal",
            label_cn="放量反包",
            market_condition="指数和主线重新站回MA5，广度转正，主题资金不再流出",
            portfolio_action="允许分批恢复进攻，但先补强势/低配/目标内袖子",
            fund_actions=tuple(_scenario_fund_actions(action_signals, bullish=True)),
            do_not_do=("不突破相关主题上限", "不忽略待确认订单后的权重"),
        ),
    )


def recommend_trade_cadence(
    *,
    environment: MarketEnvironmentRating,
    stage: MarketStage,
    action: str,
) -> str:
    if action in {"reduce_required", "trim_candidate"}:
        return "单笔分批"
    if environment.state in {"halt_new_risk", "reduce_only"}:
        return "停止"
    if action == "add_blocked":
        return "停止"
    if environment.state == "defensive_only":
        return "网格" if stage.stage == "stabilization_window" else "停止"
    if environment.state == "selective_attack":
        return "单笔分批" if action == "add_allowed" else "网格"
    if environment.state == "risk_on":
        return "单笔分批" if action == "add_allowed" else "周定投"
    return "停止"


def build_price_triggers(
    *,
    report: PositionReport,
    metrics: QuotePositionMetrics | None,
    signal_state: FundSignalState | None = None,
    action: str = "hold",
) -> tuple[PriceTrigger, ...]:
    triggers: list[PriceTrigger] = []
    if metrics is not None:
        if metrics.ma5 is not None:
            triggers.append(
                PriceTrigger(
                    label="站回MA5",
                    trigger_type="trend_reclaim",
                    operator=">=",
                    price=metrics.ma5,
                    reference=f"{metrics.symbol} {metrics.name}",
                    action="允许从观察转为试探" if action in {"watch", "add_blocked"} else "确认持有",
                    note="主口径收盘或尾盘有效站回MA5",
                )
            )
        if metrics.ma10 is not None:
            triggers.append(
                PriceTrigger(
                    label="跌破MA10",
                    trigger_type="risk_break",
                    operator="<",
                    price=metrics.ma10,
                    reference=f"{metrics.symbol} {metrics.name}",
                    action="取消加仓/进入减仓观察",
                    note="主题或宽基主口径跌破MA10",
                )
            )
        if metrics.ma20 is not None:
            triggers.append(
                PriceTrigger(
                    label="收回MA20",
                    trigger_type="medium_trend_repair",
                    operator=">=",
                    price=metrics.ma20,
                    reference=f"{metrics.symbol} {metrics.name}",
                    action="恢复中期趋势观察",
                    note="黄金/防守资产尤其看MA20",
                )
            )
    triggers.append(
        PriceTrigger(
            label="成本线",
            trigger_type="cost_line",
            operator=">=",
            price=report.cost_nav,
            reference=f"{report.fund_code} {report.fund_name}",
            action="未收回则继续风险控制",
            note="基金净值/估算净值相对持仓成本线",
        )
    )
    if signal_state is not None and signal_state.peak_pnl_pct is not None and signal_state.peak_pnl_pct > 0:
        protected_pnl_pct = signal_state.peak_pnl_pct * 0.5
        protected_nav = report.cost_nav * (1.0 + protected_pnl_pct / 100.0)
        triggers.append(
            PriceTrigger(
                label="浮盈保护线",
                trigger_type="profit_protection",
                operator="<=",
                price=protected_nav,
                reference=f"{report.fund_code} {report.fund_name}",
                action="触发被动止盈观察",
                note=f"峰值浮盈{signal_state.peak_pnl_pct:.2f}%回吐50%的净值线",
            )
        )
    return tuple(triggers)


def extend_suggestions_with_market_state(
    report: PortfolioReport,
    market_state,
) -> list[str]:
    suggestions = list(report.suggestions)
    if market_state is None:
        return suggestions

    if getattr(market_state, "market_phase", "") == "risk_on":
        suggestions.append("当前市场偏风险偏好，可保留高景气主线敞口，但新资金仍需遵守仓位纪律。")
    elif getattr(market_state, "market_phase", "") == "risk_off":
        suggestions.append("当前市场偏风险收缩，新资金优先控制回撤，不宜无差别扩张高波动主题。")

    if getattr(market_state, "rotation_mode", "") == "high_low_switch":
        suggestions.append("当前更像高低切环境，旧主线若已高位拥挤，新增资金应谨慎追高。")
    elif getattr(market_state, "rotation_mode", "") == "trend_continuation":
        suggestions.append("当前主线延续特征更强，可继续保留高 conviction 方向，但避免超配进一步失控。")

    primary_theme = getattr(market_state, "primary_theme", "")
    if primary_theme:
        suggestions.append(f"当前主线主题关注 `{primary_theme}`，组合建议应围绕主线有效性而非单纯均衡。")
    return suggestions


def _score_liquidity(snapshot: BroadMarketSnapshot, rules: dict[str, float]) -> tuple[int, list[str], bool]:
    amount_vs_5d = snapshot.amount_vs_5d_pct
    broad_pct = _broad_index_pct(snapshot)
    if amount_vs_5d is None:
        return 45, ["两市成交额5日比较缺失"], True
    if amount_vs_5d >= rules["amount_expansion_risk_pct"] and broad_pct is not None and broad_pct < 0:
        return 25, [f"放量下跌：成交额较5日均额{amount_vs_5d:.2f}%"], True
    if amount_vs_5d >= 10 and broad_pct is not None and broad_pct > 0:
        return 78, [f"放量上涨：成交额较5日均额{amount_vs_5d:.2f}%"], False
    if amount_vs_5d <= rules["amount_contraction_stabilize_pct"]:
        return 55, [f"缩量：成交额较5日均额{amount_vs_5d:.2f}%"], False
    return 58, [f"量能中性：成交额较5日均额{amount_vs_5d:.2f}%"], False


def _score_sentiment(snapshot: BroadMarketSnapshot) -> tuple[int, list[str], bool]:
    breadth = snapshot.breadth
    if breadth is None or not breadth.total_count:
        return 45, ["市场广度缺失"], True
    down_ratio = breadth.down_count / breadth.total_count
    up_ratio = breadth.up_count / breadth.total_count
    if breadth.down_count > breadth.up_count * 1.5:
        return 28, [f"跌多涨少：上涨{breadth.up_count}家/下跌{breadth.down_count}家"], True
    if breadth.up_count > breadth.down_count * 1.2:
        return 72, [f"涨多跌少：上涨{breadth.up_count}家/下跌{breadth.down_count}家"], False
    if breadth.limit_down_count >= 80:
        return 25, [f"跌停扩散：跌停{breadth.limit_down_count}家"], True
    if up_ratio > down_ratio:
        return 62, [f"广度略偏强：上涨占比{up_ratio:.2%}"], False
    return 50, [f"广度中性偏弱：下跌占比{down_ratio:.2%}"], False


def _score_trend(snapshot: BroadMarketSnapshot) -> tuple[int, list[str], bool]:
    quotes = [quote for quote in snapshot.indices.values() if quote.pct_change is not None]
    if not quotes:
        return 45, ["指数涨跌缺失"], True
    negative = sum(1 for quote in quotes if (quote.pct_change or 0.0) < 0)
    positive = sum(1 for quote in quotes if (quote.pct_change or 0.0) > 0)
    avg_pct = sum(float(quote.pct_change or 0.0) for quote in quotes) / len(quotes)
    if negative >= max(4, int(len(quotes) * 0.67)):
        return 30, [f"主要指数普跌：{negative}/{len(quotes)}个指数下跌，均值{avg_pct:.2f}%"], True
    if positive >= max(4, int(len(quotes) * 0.67)):
        return 72, [f"主要指数普涨：{positive}/{len(quotes)}个指数上涨，均值{avg_pct:.2f}%"], False
    return 52, [f"指数分化：均值{avg_pct:.2f}%"], False


def _score_flow(snapshot: BroadMarketSnapshot) -> tuple[int | None, list[str], bool, bool]:
    signal = snapshot.market_flow
    if signal is None:
        return None, ["主力资金缺失"], False, True
    if _has_suspicious_hsgt(snapshot):
        degraded = True
    else:
        degraded = False
    net_amount = signal.metrics.get("net_amount")
    if isinstance(net_amount, (int, float)):
        if net_amount < -5e10:
            return 25, [f"主力净流出{net_amount / 1e8:.2f}亿"], True, degraded
        if net_amount > 5e10:
            return 75, [f"主力净流入{net_amount / 1e8:.2f}亿"], False, degraded
    if signal.signal.startswith("risk_off"):
        return 30, [f"资金信号{signal.signal}"], True, degraded
    if signal.signal.startswith("risk_on"):
        return 72, [f"资金信号{signal.signal}"], False, degraded
    return 50, [f"资金信号{signal.signal}"], False, degraded


def _critical_market_missing(snapshot: BroadMarketSnapshot) -> bool:
    return (
        not snapshot.indices
        or snapshot.breadth is None
        or snapshot.total_amount_yuan is None
        or snapshot.amount_vs_5d_pct is None
    )


def _major_negative_ratio(snapshot: BroadMarketSnapshot) -> float:
    quotes = [quote for quote in snapshot.indices.values() if quote.pct_change is not None]
    if not quotes:
        return 0.0
    return sum(1 for quote in quotes if (quote.pct_change or 0.0) < 0) / len(quotes)


def _broad_index_pct(snapshot: BroadMarketSnapshot) -> float | None:
    preferred = snapshot.indices.get("沪深300") or snapshot.indices.get("上证")
    if preferred is not None and preferred.pct_change is not None:
        return preferred.pct_change
    values = [quote.pct_change for quote in snapshot.indices.values() if quote.pct_change is not None]
    if not values:
        return None
    return sum(values) / len(values)


def _has_suspicious_hsgt(snapshot: BroadMarketSnapshot) -> bool:
    if snapshot.market_flow is None:
        return False
    metrics = snapshot.market_flow.metrics
    north = metrics.get("hsgt_north_money")
    south = metrics.get("hsgt_south_money")
    return any(isinstance(value, (int, float)) and abs(float(value)) > 10000 for value in (north, south))


def _confidence_explanation(level: str, grade: str, missing: list[str], degraded: list[str]) -> str:
    if level == "high":
        return f"核心主口径和市场数据可用，综合证据等级{grade}。"
    if level == "medium":
        return f"存在代理/降级数据，综合证据等级{grade}；只允许保守动作。"
    return f"关键数据缺失或证据等级{grade}，只输出计划不放行激进动作。缺失={','.join(missing) or '无'}；降级={','.join(degraded) or '无'}。"


def _target_weight(profile: Any) -> float | None:
    if profile is None:
        return None
    if hasattr(profile, "aggressive_weight"):
        return profile.aggressive_weight if profile.aggressive_weight is not None else profile.balanced_weight
    if isinstance(profile, (int, float)):
        return float(profile)
    return None


def _correlated_theme_weight(reports: list[PositionReport]) -> float:
    return sum(item.weight for item in reports if item.fund_code in CORRELATED_NEW_ENERGY_CODES)


def _distance_pct(value: float | None, base: float | None) -> float | None:
    if value is None or base in (None, 0.0):
        return None
    return (value / base - 1.0) * 100.0


def _quote_pct(primary_quote: IndexQuote | None, proxy_quote: IndexQuote | None, snapshot: FundSnapshot | None) -> float | None:
    if primary_quote is not None and primary_quote.pct_change is not None:
        return primary_quote.pct_change
    if proxy_quote is not None and proxy_quote.pct_change is not None:
        return proxy_quote.pct_change
    if snapshot is not None:
        return snapshot.estimated_change_pct
    return None


def _first_not_none(*values: float | None) -> float | None:
    for value in values:
        if value is not None:
            return value
    return None


def _recommended_cash_reserve_pct(environment_state: str) -> float:
    mapping = {
        "risk_on": 0.08,
        "selective_attack": 0.15,
        "defensive_only": 0.25,
        "reduce_only": 0.40,
        "halt_new_risk": 0.55,
    }
    return mapping.get(environment_state, 0.30)


def max_urgency(left: str, right: str) -> str:
    order = {"none": 0, "low": 1, "medium": 2, "high": 3}
    return left if order.get(left, 0) >= order.get(right, 0) else right


def _default_current_signal(
    environment: MarketEnvironmentRating,
    primary_pct: float | None,
    metrics: QuotePositionMetrics | None,
) -> str:
    parts = [f"市场{environment.label_cn}"]
    if primary_pct is not None:
        parts.append(f"主口径涨跌{primary_pct:.2f}%")
    if metrics is not None and metrics.distance_to_ma5_pct is not None:
        parts.append(f"距MA5 {metrics.distance_to_ma5_pct:.2f}%")
    return "；".join(parts)


def _action_rationale(action: str, environment: MarketEnvironmentRating, stage: MarketStage) -> str:
    if action == "add_blocked":
        return f"{environment.label_cn}/{stage.label_cn}下禁止新增弱势风险"
    if action == "trim_candidate":
        return "位置或趋势触发减仓观察，但需满足确认条件"
    if action == "reduce_required":
        return "成本线、趋势和仓位纪律同时转弱"
    if action == "add_allowed":
        return "环境和趋势允许分批补齐，不代表单笔重仓"
    if action == "watch":
        return "信号不足以交易，进入观察窗口"
    return "未触发主动交易条件"


def _highest_risk_fund(signals: tuple[ActionSignal, ...]) -> ActionSignal | None:
    order = {"reduce_required": 5, "trim_candidate": 4, "add_blocked": 3, "watch": 2, "hold": 1, "add_allowed": 1}
    if not signals:
        return None
    return sorted(signals, key=lambda item: (order.get(item.action, 0), item.current_weight or 0.0), reverse=True)[0]


def _scenario_fund_actions(
    signals: tuple[ActionSignal, ...],
    *,
    bearish: bool = False,
    stabilization: bool = False,
    bullish: bool = False,
) -> list[str]:
    rows: list[str] = []
    for signal in signals:
        name = f"{signal.fund_code} {signal.fund_name}"
        if bearish and signal.action in {"trim_candidate", "reduce_required", "add_blocked"}:
            rows.append(f"{name}: {signal.action}")
        elif stabilization and signal.action in {"watch", "add_blocked", "trim_candidate"}:
            rows.append(f"{name}: 观察，不追买")
        elif bullish and signal.action in {"add_allowed", "hold", "watch"}:
            rows.append(f"{name}: 满足触发条件后分批")
    return rows[:6]
