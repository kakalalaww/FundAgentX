from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .analysis import PortfolioAnalyzer
from .decision_engine import DecisionContext, build_decision_context
from .ledger_db import load_signal_states_from_db, update_signal_states_from_reports
from .models import (
    ActionSignal,
    BroadMarketSnapshot,
    CashProfile,
    FundSignalState,
    FundSnapshot,
    LedgerPosition,
    PendingOrder,
    QDIIMarketSnapshot,
    QuotePositionMetrics,
    TargetProfile,
)
from .portfolio_workflow import positions_with_pending_orders
from .qdii_market import collect_qdii_market_snapshot
from .quote_history import collect_quote_position_metrics
from .theme_registry import get_theme_registry_entry


def build_briefing_enhancement(
    positions: list[LedgerPosition],
    snapshots: dict[str, FundSnapshot],
    *,
    pending_orders: list[PendingOrder] | tuple[PendingOrder, ...] = (),
    target_profiles: list[TargetProfile] | tuple[TargetProfile, ...] = (),
    total_plan_amount: float | None = None,
    available_cash: float | None = None,
    state_db_path: str | None = None,
) -> BriefingEnhancement:
    expected_positions = positions_with_pending_orders(positions, list(pending_orders), snapshots) if pending_orders else list(positions)
    confirmed_report = PortfolioAnalyzer().analyze(positions, snapshots, ledger_path="briefing_enhancement")
    warnings: list[str] = []

    try:
        from .trade_execution import _collect_primary_quotes, _collect_proxy_etf_quotes

        primary_quotes, primary_warnings = _collect_primary_quotes(confirmed_report.positions)
        proxy_quotes, proxy_warnings = _collect_proxy_etf_quotes(confirmed_report.positions)
        warnings.extend(primary_warnings)
        warnings.extend(proxy_warnings)
    except Exception as exc:  # pragma: no cover - defensive fallback for optional live quote path
        primary_quotes = {}
        proxy_quotes = {}
        warnings.append(f"briefing_quote_matrix_unavailable:{_compact_error(exc)}")

    quote_metrics, metric_warnings = collect_quote_position_metrics([item.fund_code for item in positions])
    warnings.extend(metric_warnings)
    qdii_market = collect_qdii_market_snapshot([item.fund_code for item in positions])
    warnings.extend(qdii_market.warnings)
    signal_states: dict[str, FundSignalState] = {}
    if state_db_path:
        try:
            signal_states = load_signal_states_from_db(state_db_path)
        except Exception as exc:  # pragma: no cover - sqlite state must never block briefing
            warnings.append(f"signal_state_unavailable:{_compact_error(exc)}")
    return BriefingEnhancement(
        pending_orders=tuple(pending_orders),
        target_profiles=tuple(target_profiles),
        expected_positions=tuple(expected_positions),
        total_plan_amount=total_plan_amount,
        available_cash=available_cash,
        state_db_path=state_db_path,
        signal_states=signal_states,
        primary_quotes=primary_quotes,
        proxy_quotes=proxy_quotes,
        quote_metrics=quote_metrics,
        qdii_market=qdii_market,
        warnings=tuple(warnings),
    )


@dataclass(frozen=True)
class BriefingEnhancement:
    pending_orders: tuple[PendingOrder, ...] = ()
    target_profiles: tuple[TargetProfile, ...] = ()
    expected_positions: tuple[LedgerPosition, ...] = ()
    total_plan_amount: float | None = None
    available_cash: float | None = None
    state_db_path: str | None = None
    signal_states: dict[str, FundSignalState] | None = None
    primary_quotes: dict[str, object] | None = None
    proxy_quotes: dict[str, object] | None = None
    quote_metrics: dict[str, QuotePositionMetrics] | None = None
    qdii_market: QDIIMarketSnapshot | None = None
    warnings: tuple[str, ...] = ()


def render_daily_briefing(
    positions: list[LedgerPosition],
    snapshots: dict[str, FundSnapshot],
    *,
    source_name: str,
    market_snapshot: BroadMarketSnapshot | None = None,
    enhancement: BriefingEnhancement | None = None,
) -> str:
    enhancement = enhancement or BriefingEnhancement()
    confirmed_report = PortfolioAnalyzer().analyze(positions, snapshots, ledger_path="briefing")
    expected_positions = list(enhancement.expected_positions) or (
        positions_with_pending_orders(positions, list(enhancement.pending_orders), snapshots)
        if enhancement.pending_orders
        else positions
    )
    expected_report = PortfolioAnalyzer().analyze(expected_positions, snapshots, ledger_path="briefing_expected")
    target_by_code = {item.fund_code: item for item in enhancement.target_profiles}
    primary_quotes = enhancement.primary_quotes or {}
    proxy_quotes = enhancement.proxy_quotes or {}
    quote_metrics = enhancement.quote_metrics or {}
    pending_buy_total = sum(item.pending_buy_amount for item in enhancement.pending_orders)

    rows = []
    for position in positions:
        snapshot = snapshots[position.fund_code]
        rows.append((position, snapshot))

    rows.sort(
        key=lambda item: abs(item[1].estimated_change_pct) if item[1].estimated_change_pct is not None else 0.0,
        reverse=True,
    )

    daily_pnl = _build_daily_pnl(positions, snapshots)
    daily_pnl_by_code = {str(item["fund_code"]): float(item["daily_pnl"]) for item in daily_pnl}
    total_daily_pnl = sum(item["daily_pnl"] for item in daily_pnl)
    total_cost = sum(item.cost_amount for item in positions)
    confirmed_cost = confirmed_report.total_cost
    confirmed_value = confirmed_report.total_value
    expected_cost = expected_report.total_cost
    expected_value = expected_report.total_value
    previous_value = confirmed_value - total_daily_pnl
    evidence_grades = _evidence_grades_for_reports(confirmed_report.positions, primary_quotes, proxy_quotes)
    decision_context = build_decision_context(
        positions=positions,
        confirmed_report=confirmed_report,
        snapshots=snapshots,
        market_snapshot=market_snapshot,
        primary_quotes=primary_quotes,
        proxy_quotes=proxy_quotes,
        quote_metrics=quote_metrics,
        qdii_market=enhancement.qdii_market,
        target_by_code=target_by_code,
        evidence_grades=evidence_grades,
        pending_buy_total=pending_buy_total,
        total_plan_amount=enhancement.total_plan_amount,
        available_cash=enhancement.available_cash,
        signal_states=enhancement.signal_states or {},
    )
    if enhancement.state_db_path:
        try:
            update_signal_states_from_reports(
                confirmed_report.positions,
                daily_pnl_by_code=daily_pnl_by_code,
                confirmed_nav_by_code={
                    code: snapshot.latest_nav
                    for code, snapshot in snapshots.items()
                },
                db_path=enhancement.state_db_path,
                as_of=datetime.now(),
            )
        except Exception as exc:  # pragma: no cover - state persistence is best-effort for reports
            enhancement = BriefingEnhancement(
                pending_orders=enhancement.pending_orders,
                target_profiles=enhancement.target_profiles,
                expected_positions=enhancement.expected_positions,
                total_plan_amount=enhancement.total_plan_amount,
                available_cash=enhancement.available_cash,
                state_db_path=enhancement.state_db_path,
                signal_states=enhancement.signal_states,
                primary_quotes=enhancement.primary_quotes,
                proxy_quotes=enhancement.proxy_quotes,
                quote_metrics=enhancement.quote_metrics,
                qdii_market=enhancement.qdii_market,
                warnings=tuple(list(enhancement.warnings) + [f"signal_state_write_failed:{_compact_error(exc)}"]),
            )

    lines: list[str] = []
    lines.append("# 基金每日简报")
    lines.append("")
    lines.append(f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"- 数据来源：`{source_name}`")
    lines.append("- 简报等级：决策增强版，包含环境评级、阶段判断、动作表、情景树、组合归因、主口径矩阵、成本线、仓位纪律、风险暴露、趋势量能。")
    lines.append("")
    _append_decision_summary(lines, decision_context, confirmed_report, total_daily_pnl, daily_pnl)
    _append_cash_profile(lines, decision_context.cash_profile)
    _append_next_day_action_table(lines, decision_context.action_signals)
    _append_scenario_tree(lines, decision_context)
    _append_report_confidence(lines, decision_context)
    if market_snapshot is not None:
        _append_market_snapshot(lines, market_snapshot)

    lines.append("## 组合层总览")
    lines.append("")
    lines.append(f"- 已确认总成本：{confirmed_cost:.2f} 元")
    lines.append(f"- 已确认估算市值：{confirmed_value:.2f} 元")
    lines.append(f"- 待确认买入：{pending_buy_total:.2f} 元，笔数 {len(enhancement.pending_orders)}")
    lines.append(f"- 确认后预估总成本：{expected_cost:.2f} 元")
    lines.append(f"- 确认后预估总市值：{expected_value:.2f} 元")
    lines.append(f"- 今日组合估算盈亏：{total_daily_pnl:+.2f} 元，占已确认成本 {_fmt_pct((total_daily_pnl / total_cost * 100) if total_cost else None)}")
    lines.append(f"- 今日组合估算涨跌幅：{_fmt_pct((total_daily_pnl / previous_value * 100) if previous_value else None)}")
    lines.append(f"- 估算总浮盈亏：{confirmed_report.total_pnl_amount:+.2f} 元，收益率 {_fmt_pct(confirmed_report.total_pnl_pct * 100)}")
    lines.append("")

    lines.append("## 今日损益归因")
    lines.append("")
    lines.append("| 基金代码 | 基金名称 | 今日估算涨跌 | 今日估算盈亏 | 净损益贡献 | 亏损贡献 | 当前权重 | 成本线状态 |")
    lines.append("| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |")
    contribution_base = abs(total_daily_pnl) if total_daily_pnl else sum(abs(item["daily_pnl"]) for item in daily_pnl)
    loss_base = sum(abs(item["daily_pnl"]) for item in daily_pnl if item["daily_pnl"] < 0)
    for item in sorted(daily_pnl, key=lambda row: abs(row["daily_pnl"]), reverse=True):
        report = next((row for row in confirmed_report.positions if row.fund_code == item["fund_code"]), None)
        contribution = item["daily_pnl"] / contribution_base * 100 if contribution_base else None
        loss_contribution = abs(item["daily_pnl"]) / loss_base * 100 if item["daily_pnl"] < 0 and loss_base else None
        lines.append(
            "| "
            f"{item['fund_code']} | {item['fund_name']} | {_fmt_pct(item['estimated_change_pct'])} | "
            f"{item['daily_pnl']:+.2f} | {_fmt_pct(contribution)} | {_fmt_pct(loss_contribution)} | "
            f"{_fmt_pct(report.weight * 100 if report else None)} | {_cost_line_status(report)} |"
        )
    lines.append("")

    lines.append("## 主口径与趋势量能矩阵")
    lines.append("")
    lines.append("| 基金 | 主口径 | 主口径表现 | 场内代理 | 趋势位置 | 20日位置 | 量能解释 | 证据等级 |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for report in confirmed_report.positions:
        entry = get_theme_registry_entry(report.fund_code)
        if entry is None:
            continue
        primary_quote = primary_quotes.get(report.fund_code)
        proxy_quote = proxy_quotes.get(report.fund_code)
        metrics = quote_metrics.get(report.fund_code)
        primary_name = entry.primary_quote_name or entry.tracking_index_name or entry.theme_name
        primary_code = entry.primary_quote_code or entry.tracking_index_code or "--"
        proxy_code = _normalize_code(entry.proxy_etf_code)
        proxy_text = "无"
        if proxy_code:
            proxy_text = f"{entry.proxy_etf_name or proxy_code}({proxy_code})"
            if proxy_quote is not None:
                proxy_text += f" {_fmt_pct(getattr(proxy_quote, 'pct_change', None))} / {_fmt_amount_yi(getattr(proxy_quote, 'amount_yuan', None))}"
        primary_text = "缺失"
        if primary_quote is not None:
            primary_text = f"{_fmt_pct(getattr(primary_quote, 'pct_change', None))} / {_fmt_amount_yi(getattr(primary_quote, 'amount_yuan', None))}"
        grade = evidence_grades.get(report.fund_code) or _evidence_grade(entry, primary_quote, proxy_quote, report.fund_type)
        lines.append(
            "| "
            f"{report.fund_code} {report.fund_name} | {primary_name}({primary_code}) | {primary_text} | {proxy_text} | "
            f"{_trend_position(metrics)} | {_twenty_day_position(metrics)} | {_volume_position(metrics)} | {grade} |"
        )
    lines.append("")

    lines.append("## 成本线与仓位纪律")
    lines.append("")
    lines.append("| 基金 | 确认净值/估算净值/成本净值 | 确认距成本线 | 估算距成本线 | 成本线状态 | 当前权重 | 目标权重 | 偏离目标 | 新资金结论 |")
    lines.append("| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | --- |")
    for report in confirmed_report.positions:
        target_weight = _target_weight(target_by_code.get(report.fund_code))
        drift = report.weight - target_weight if target_weight is not None else None
        snapshot = snapshots.get(report.fund_code)
        confirmed_nav = snapshot.latest_nav if snapshot is not None else report.current_nav
        estimated_nav = snapshot.estimated_nav if snapshot is not None else None
        lines.append(
            "| "
            f"{report.fund_code} {report.fund_name} | {_fmt_float(confirmed_nav)} / {_fmt_float(estimated_nav)} / {_fmt_float(report.cost_nav)} | "
            f"{_fmt_pct(_distance_pct(confirmed_nav, report.cost_nav))} | {_fmt_pct(_distance_pct(estimated_nav, report.cost_nav))} | "
            f"{_cost_break_shape(report, snapshot)} | "
            f"{_fmt_pct(report.weight * 100)} | {_fmt_pct(target_weight * 100 if target_weight is not None else None)} | "
            f"{_fmt_pct(drift * 100 if drift is not None else None)} | {_new_cash_view(report, target_weight)} |"
        )
    lines.append("")

    lines.append("## 已确认 vs 待确认 vs 确认后结构")
    lines.append("")
    lines.append("| 基金 | 已确认市值 | 已确认权重 | 待确认买入 | 确认后市值 | 确认后权重 | 确认后偏离目标 |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
    pending_by_code = _pending_by_code(enhancement.pending_orders)
    confirmed_by_code = {item.fund_code: item for item in confirmed_report.positions}
    expected_by_code = {item.fund_code: item for item in expected_report.positions}
    ordered_codes = [item.fund_code for item in confirmed_report.positions]
    ordered_codes.extend(code for code in expected_by_code if code not in confirmed_by_code)
    for fund_code in ordered_codes:
        report = confirmed_by_code.get(fund_code)
        expected = expected_by_code.get(fund_code)
        display = report or expected
        if display is None:
            continue
        target_weight = _target_weight(target_by_code.get(fund_code))
        expected_weight = (expected.weight if expected else report.weight if report else 0.0)
        expected_drift = expected_weight - target_weight if target_weight is not None else None
        lines.append(
            "| "
            f"{display.fund_code} {display.fund_name} | "
            f"{report.current_value if report else 0.0:.2f} | {_fmt_pct(report.weight * 100 if report else 0.0)} | "
            f"{pending_by_code.get(fund_code, 0.0):.2f} | "
            f"{expected.current_value if expected else report.current_value if report else 0.0:.2f} | "
            f"{_fmt_pct(expected_weight * 100)} | {_fmt_pct(expected_drift * 100 if expected_drift is not None else None)} |"
        )
    lines.append("")

    lines.append("## 风险暴露拆分")
    lines.append("")
    exposure = _risk_exposure(confirmed_report.positions)
    lines.append("- " + "；".join(f"{name} {_fmt_pct(weight * 100)}" for name, weight in exposure.items()))
    lines.append("- 相关性提示：`025832 天弘中证电网设备主题指数A` 与 `021033 易方达储能电池ETF联接A` 同属新能源/电力设备链，不能视为完全独立分散。")
    lines.append("- QDII 提示：`270042` 与 `000834` 合并看纳指美元资产敞口，A 股时段 ETF 代理不是最终 NAV 真值。")
    lines.append("")

    lines.append("## QDII 专项")
    lines.append("")
    qdii_market = enhancement.qdii_market
    lines.append(
        "- 纳指100："
        f"{_fmt_float(qdii_market.nasdaq100_latest if qdii_market else None)} / "
        f"{_fmt_pct(qdii_market.nasdaq100_pct_change if qdii_market else None)}；"
        "美元离岸人民币："
        f"{_fmt_float(qdii_market.usdcnh_latest if qdii_market else None)} / "
        f"{_fmt_pct(qdii_market.usdcnh_pct_change if qdii_market else None)}；"
        "美元人民币中间价："
        f"{_fmt_float(qdii_market.usdcny_mid_latest if qdii_market else None)} / "
        f"{_fmt_pct(qdii_market.usdcny_mid_pct_change if qdii_market else None)}"
    )
    lines.append("")
    lines.append("| 基金 | A股时段代理 | 代理表现 | IOPV/折溢价 | 真实NAV偏离判断 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for report in confirmed_report.positions:
        if "QDII" not in report.fund_type.upper() and report.fund_code not in {"270042", "000834"}:
            continue
        proxy_quote = proxy_quotes.get(report.fund_code)
        entry = get_theme_registry_entry(report.fund_code)
        proxy_name = entry.proxy_etf_name if entry is not None else "场内代理"
        proxy_code = _normalize_code(entry.proxy_etf_code if entry is not None else None) or "--"
        iopv = qdii_market.etf_iopv_by_fund.get(report.fund_code) if qdii_market else None
        discount = qdii_market.etf_discount_pct_by_fund.get(report.fund_code) if qdii_market else None
        lines.append(
            "| "
            f"{report.fund_code} {report.fund_name} | {proxy_name}({proxy_code}) | "
            f"{_fmt_pct(getattr(proxy_quote, 'pct_change', None))} / {_fmt_amount_yi(getattr(proxy_quote, 'amount_yuan', None))} | "
            f"{_fmt_float(iopv)} / {_fmt_pct(discount)} | {_qdii_proxy_caveat(qdii_market, report.fund_code)} |"
        )
    lines.append("")

    lines.append("## 快照")
    lines.append("")
    lines.append("| 基金代码 | 基金名称 | 类型 | 估算涨跌 | 估算净值 | 最新净值日 | 近1月 | 近1年 | 经理 | 预警 |")
    lines.append("| --- | --- | --- | ---: | ---: | --- | ---: | ---: | --- | --- |")

    for _, snapshot in rows:
        manager_text = " / ".join(snapshot.managers) if snapshot.managers else "未知"
        one_month = snapshot.period_returns.get("1m")
        one_year = snapshot.period_returns.get("1y")
        lines.append(
            "| "
            f"{snapshot.code} | {snapshot.name} | {snapshot.fund_type} | "
            f"{_fmt_pct(snapshot.estimated_change_pct)} | {_fmt_float(snapshot.active_nav)} | "
            f"{snapshot.latest_nav_date.isoformat()} | {_fmt_pct(one_month)} | {_fmt_pct(one_year)} | "
            f"{manager_text} | {', '.join(_build_alerts(snapshot)) or '正常'} |"
        )

    lines.append("")
    lines.append("## 重点观察")
    lines.append("")
    for _, snapshot in rows[: min(5, len(rows))]:
        top_holdings = ", ".join(
            f"{item.stock_name} {item.nav_weight_pct:.2f}%"
            for item in snapshot.top_holdings[:3]
        ) or "暂无持仓明细"
        lines.append(
            f"- {snapshot.name}({snapshot.code})："
            f"估算涨跌 {_fmt_pct(snapshot.estimated_change_pct)}，"
            f"近1年 {_fmt_pct(snapshot.period_returns.get('1y'))}，"
            f"规模 {_fmt_float(snapshot.current_scale_billion)} 亿，"
            f"前三持仓 {top_holdings}"
        )
    hsgt_warning = market_snapshot is not None and _has_suspicious_hsgt(market_snapshot)
    if enhancement.warnings or hsgt_warning:
        lines.append("")
        lines.append("## 数据质量告警")
        lines.append("")
        for warning in enhancement.warnings:
            lines.append(f"- {warning}")
        if hsgt_warning:
            lines.append("- 北向/南向资金字段口径异常或量级异常，只作辅助，不作为硬开关。")

    lines.append("")
    lines.append("## 备注")
    lines.append("")
    lines.append("- 盘中估值只用于跟踪，不等于最终确认净值。")
    lines.append("- 主口径优先于板块和叙事名称；`BK` 板块只能作为辅助证据。")
    return "\n".join(lines)


def _append_decision_summary(
    lines: list[str],
    context: DecisionContext,
    confirmed_report,
    total_daily_pnl: float,
    daily_pnl: list[dict[str, object]],
) -> None:
    highest_risk = _highest_risk_signal(context.action_signals)
    action_summary = _portfolio_action_summary(context)
    do_not_do = _do_not_do_summary(context)
    loss_driver = _largest_daily_loss_driver(daily_pnl)
    lines.append("## 决策摘要")
    lines.append("")
    lines.append(f"- 今日结论：{context.environment.label_cn}（{context.environment.state}），{action_summary}")
    lines.append(f"- 市场阶段：{context.stage.label_cn}（{context.stage.stage}）")
    lines.append(f"- 组合动作：{_fmt_daily_pnl_text(total_daily_pnl)}；{_portfolio_action_detail(context)}")
    if highest_risk is not None:
        lines.append(f"- 最高风险袖子：{highest_risk.fund_code} {highest_risk.fund_name}，动作信号 `{highest_risk.action}`，原因：{highest_risk.rationale}")
    if loss_driver is not None:
        report = next((item for item in confirmed_report.positions if item.fund_code == loss_driver["fund_code"]), None)
        weight_text = _fmt_pct(report.weight * 100) if report is not None else "--"
        lines.append(
            f"- 今日主要拖累：{loss_driver['fund_code']} {loss_driver['fund_name']}，"
            f"今日估算盈亏 {float(loss_driver['daily_pnl']):+.2f} 元，当前权重 {weight_text}"
        )
    lines.append(f"- 最高置信动作：{_highest_confidence_action(context.action_signals)}")
    lines.append(f"- 禁止动作：{do_not_do}")
    lines.append(f"- 报告置信度：{_confidence_label(context.confidence.level)}；决策边界：{context.confidence.decision_limit}")
    if context.environment.reasons:
        lines.append("- 核心依据：" + "；".join(context.environment.reasons[:4]))
    lines.append("")


def _append_cash_profile(lines: list[str], cash: CashProfile) -> None:
    lines.append("## 现金与部署预算")
    lines.append("")
    lines.append(f"- 总计划资金：{_fmt_money(cash.total_plan_amount)}")
    lines.append(f"- 可用现金：{_fmt_money(cash.available_cash)}")
    lines.append(f"- 待确认买入占用：{_fmt_money(cash.pending_buy_total)}")
    lines.append(f"- 扣除待确认后的现金：{_fmt_money(cash.expected_cash)}")
    lines.append(f"- 当前环境建议现金保留：{_fmt_pct(cash.recommended_reserve_pct * 100 if cash.recommended_reserve_pct is not None else None)} / {_fmt_money(cash.recommended_reserve_amount)}")
    lines.append(f"- 可部署预算：{_fmt_money(cash.deployment_budget)}")
    if cash.cash_usage_pct is not None:
        lines.append(f"- 计划资金已使用：{_fmt_pct(cash.cash_usage_pct)}")
    if cash.warning:
        lines.append(f"- 现金模型告警：{cash.warning}")
    lines.append("")


def _append_next_day_action_table(lines: list[str], signals: tuple[ActionSignal, ...]) -> None:
    lines.append("## 明日动作表")
    lines.append("")
    lines.append("| 基金 | 当前信号 | 动作 | 交易节奏 | 价格条件 | 触发条件 | 执行约束 | 取消/失效条件 | 置信度 |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for signal in signals:
        lines.append(
            "| "
            f"{signal.fund_code} {signal.fund_name} | "
            f"{signal.current_signal or '--'} | "
            f"{_action_label(signal.action)} / {signal.urgency} | "
            f"{signal.trade_cadence} | "
            f"{_format_price_triggers(signal)} | "
            f"{_join_limited(signal.trigger_conditions)} | "
            f"{_join_limited(_signal_constraints(signal), limit=2)} | "
            f"{_join_limited(signal.invalidation_conditions)} | "
            f"{_confidence_label(signal.confidence)} / {signal.evidence_grade} |"
        )
    lines.append("")


def _append_scenario_tree(lines: list[str], context: DecisionContext) -> None:
    lines.append("## 三情景决策树")
    lines.append("")
    lines.append("| 情景 | 盘面条件 | 组合动作 | 标的动作 | 禁止事项 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for scenario in context.scenarios:
        lines.append(
            "| "
            f"{scenario.label_cn} | {scenario.market_condition} | {scenario.portfolio_action} | "
            f"{_join_limited(scenario.fund_actions, empty='逐只按明日动作表执行')} | "
            f"{_join_limited(scenario.do_not_do)} |"
        )
    lines.append("")


def _append_report_confidence(lines: list[str], context: DecisionContext) -> None:
    lines.append("## 报告置信度")
    lines.append("")
    lines.append(f"- 置信度：{_confidence_label(context.confidence.level)}")
    lines.append(f"- 综合证据等级：{context.confidence.evidence_grade}")
    lines.append(f"- 决策限制：{context.confidence.decision_limit}")
    lines.append(f"- 解释：{context.confidence.explanation}")
    if context.confidence.missing_fields:
        lines.append("- 缺失字段：" + "；".join(context.confidence.missing_fields))
    if context.confidence.degraded_sources:
        lines.append("- 降级数据：" + "；".join(context.confidence.degraded_sources[:6]))
    lines.append("")


def _append_market_snapshot(lines: list[str], market_snapshot: BroadMarketSnapshot) -> None:
    lines.append("## 市场快照")
    lines.append("")
    if market_snapshot.environment is not None:
        env = market_snapshot.environment
        lines.append(
            f"- 交易环境评级: {env.label_cn} / {env.state}，综合分 {env.score}，"
            f"流动性 {env.liquidity_score}，情绪 {env.sentiment_score}，趋势 {env.trend_score}，资金 {env.flow_score if env.flow_score is not None else '--'}，置信度 {_confidence_label(env.confidence)}"
        )
        lines.append(f"- 环境允许动作: {', '.join(env.allowed_actions) or '--'}；禁止动作: {', '.join(env.blocked_actions) or '--'}")
    if market_snapshot.stage is not None:
        stage = market_snapshot.stage
        lines.append(
            f"- 市场阶段: {stage.label_cn} / {stage.stage}；下一确认条件: {', '.join(stage.next_confirmation_needed) or '--'}"
        )
    for label in ("上证", "深成", "创业板", "沪深300", "科创50", "中证1000"):
        quote = market_snapshot.indices.get(label)
        if quote is None:
            lines.append(f"- {label}: 数据缺失")
            continue
        lines.append(
            f"- {label}: {_fmt_pct(quote.pct_change)}，成交额 {_fmt_amount_yi(quote.amount_yuan)}，"
            f"换手 {_fmt_pct(quote.turnover_pct)}，振幅 {_fmt_pct(quote.amplitude_pct)}"
        )
    if market_snapshot.total_amount_yuan is not None:
        lines.append(
            f"- 两市成交额: {_fmt_amount_yi(market_snapshot.total_amount_yuan)}，"
            f"较5日均额 {_fmt_pct(market_snapshot.amount_vs_5d_pct)}"
        )
    else:
        lines.append("- 两市成交额: 数据缺失")
    if market_snapshot.breadth is not None:
        lines.append(
            f"- 全市场涨跌家数: 上涨 {market_snapshot.breadth.up_count} / 下跌 {market_snapshot.breadth.down_count} / "
            f"平盘 {market_snapshot.breadth.flat_count} / 涨停 {market_snapshot.breadth.limit_up_count} / "
            f"跌停 {market_snapshot.breadth.limit_down_count} / 来源 {market_snapshot.breadth.source}"
        )
    else:
        lines.append("- 全市场涨跌家数: 数据缺失")
    if market_snapshot.market_flow is not None:
        lines.append(
            f"- 主力资金面: {market_snapshot.market_flow.summary} | "
            f"交易日 {market_snapshot.market_flow.trade_date or '--'} | 信号 {market_snapshot.market_flow.signal}"
        )
        if _has_suspicious_hsgt(market_snapshot):
            lines.append("- 资金口径告警: 北向/南向字段量级异常，需复核口径，不作为执行硬开关")
    if market_snapshot.theme_contexts:
        lines.append("- 战术主题信号:")
        for fund_code, context in sorted(market_snapshot.theme_contexts.items()):
            fragments = [f"{fund_code} {context.theme_name}"]
            if context.concept_flow is not None:
                fragments.append(f"概念={context.concept_flow.signal}")
            if context.industry_flow is not None:
                fragments.append(f"行业={context.industry_flow.signal}")
            if context.market_flow is not None:
                fragments.append(f"市场={context.market_flow.signal}")
            if context.warnings:
                fragments.append("告警=" + ",".join(context.warnings))
            lines.append("- " + " | ".join(fragments))
    if market_snapshot.warnings:
        lines.append("- 市场快照告警: " + " | ".join(market_snapshot.warnings))
    lines.append("")


def _build_daily_pnl(positions: list[LedgerPosition], snapshots: dict[str, FundSnapshot]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for position in positions:
        snapshot = snapshots[position.fund_code]
        active_nav = snapshot.active_nav
        pct = snapshot.estimated_change_pct
        previous_nav = active_nav / (1 + pct / 100.0) if pct is not None and pct > -99 else None
        daily_pnl = position.shares * (active_nav - previous_nav) if previous_nav is not None else 0.0
        rows.append(
            {
                "fund_code": position.fund_code,
                "fund_name": position.fund_name or snapshot.name,
                "estimated_change_pct": pct,
                "daily_pnl": daily_pnl,
            }
        )
    return rows


def _evidence_grades_for_reports(reports, primary_quotes: dict[str, object], proxy_quotes: dict[str, object]) -> dict[str, str]:
    result: dict[str, str] = {}
    for report in reports:
        entry = get_theme_registry_entry(report.fund_code)
        if entry is None:
            continue
        result[report.fund_code] = _evidence_grade(
            entry,
            primary_quotes.get(report.fund_code),
            proxy_quotes.get(report.fund_code),
            report.fund_type,
        )
    return result


def _portfolio_action_summary(context: DecisionContext) -> str:
    state = context.environment.state
    if state == "risk_on":
        return "允许分批进攻"
    if state == "selective_attack":
        return "只允许选择性进攻"
    if state == "defensive_only":
        return "只做防守和观察"
    if state == "reduce_only":
        return "只减不增"
    return "全面停止新增风险"


def _portfolio_action_detail(context: DecisionContext) -> str:
    if context.environment.state in {"reduce_only", "halt_new_risk"}:
        return "不新增权益/主题仓位，只处理风险控制和观察"
    if context.environment.state == "defensive_only":
        return "防守优先，主题仓位只等触发条件"
    if context.environment.state == "selective_attack":
        return "只给强势、低配且证据完整的袖子分批"
    return "允许按目标和趋势分批部署"


def _do_not_do_summary(context: DecisionContext) -> str:
    blocked = list(context.environment.blocked_actions)
    if not blocked:
        return "不突破目标纪律，不忽略数据置信度"
    mapping = {
        "new_equity_buy": "不新增权益仓",
        "new_theme_buy": "不新加主题仓",
        "weak_theme_averaging": "不摊平弱主题",
        "lump_sum_equity_buy": "不单笔大额买权益",
        "all_new_buy": "不做任何新增买入",
    }
    return "；".join(mapping.get(item, item) for item in blocked[:5])


def _highest_risk_signal(signals: tuple[ActionSignal, ...]) -> ActionSignal | None:
    order = {"reduce_required": 5, "trim_candidate": 4, "add_blocked": 3, "watch": 2, "hold": 1, "add_allowed": 0}
    if not signals:
        return None
    return sorted(signals, key=lambda item: (order.get(item.action, 1), item.current_weight or 0.0), reverse=True)[0]


def _highest_confidence_action(signals: tuple[ActionSignal, ...]) -> str:
    order = {"high": 3, "medium": 2, "low": 1}
    actionable = [item for item in signals if item.action not in {"hold"}]
    pool = actionable or list(signals)
    if not pool:
        return "无"
    selected = sorted(pool, key=lambda item: (order.get(item.confidence, 0), item.current_weight or 0.0), reverse=True)[0]
    return f"{selected.fund_code} {selected.fund_name}: {_action_label(selected.action)}"


def _largest_daily_loss_driver(daily_pnl: list[dict[str, object]]) -> dict[str, object] | None:
    negative = [item for item in daily_pnl if float(item.get("daily_pnl") or 0.0) < 0]
    if not negative:
        return None
    return sorted(negative, key=lambda item: abs(float(item.get("daily_pnl") or 0.0)), reverse=True)[0]


def _fmt_daily_pnl_text(value: float) -> str:
    if value < 0:
        return f"今日估算亏损 {value:.2f} 元"
    if value > 0:
        return f"今日估算盈利 +{value:.2f} 元"
    return "今日估算盈亏接近0"


def _action_label(action: str) -> str:
    mapping = {
        "no_action": "无操作",
        "hold": "持有",
        "watch": "观察",
        "add_allowed": "允许加仓",
        "add_blocked": "禁止加仓",
        "trim_candidate": "减仓候选",
        "reduce_required": "需要减仓",
        "exit_candidate": "退出候选",
    }
    return mapping.get(action, action)


def _confidence_label(value: str) -> str:
    mapping = {"high": "高", "medium": "中", "low": "低"}
    return mapping.get(value, value)


def _join_limited(values, *, limit: int = 3, empty: str = "--") -> str:
    items = [str(item) for item in values if str(item)]
    if not items:
        return empty
    text = "；".join(items[:limit])
    if len(items) > limit:
        text += f"；另{len(items) - limit}项"
    return text


def _pending_by_code(orders: tuple[PendingOrder, ...]) -> dict[str, float]:
    result: dict[str, float] = {}
    for order in orders:
        result[order.fund_code] = result.get(order.fund_code, 0.0) + order.pending_buy_amount
    return result


def _target_weight(profile: TargetProfile | None) -> float | None:
    if profile is None:
        return None
    return profile.aggressive_weight if profile.aggressive_weight is not None else profile.balanced_weight


def _cost_line_status(report) -> str:
    if report is None:
        return "--"
    if report.current_nav < report.cost_nav:
        return f"跌破成本线 {_fmt_pct(report.pnl_pct * 100)}"
    return f"高于成本线 {_fmt_pct(report.pnl_pct * 100)}"


def _cost_break_shape(report, snapshot: FundSnapshot | None) -> str:
    confirmed_nav = snapshot.latest_nav if snapshot is not None else report.current_nav
    estimated_nav = snapshot.estimated_nav if snapshot is not None else None
    history = snapshot.cumulative_nav_history if snapshot is not None else ()
    confirmed_below = confirmed_nav < report.cost_nav
    estimated_below = estimated_nav is not None and estimated_nav < report.cost_nav
    if confirmed_below:
        streak = _cost_break_streak(history, report.cost_nav)
        if streak == 1:
            return "确认首次跌破成本线"
        if streak > 1:
            return f"确认连续跌破成本线 {streak} 日"
        return "确认跌破成本线"
    if estimated_below:
        recent_confirmed_below = _cost_break_streak(history, report.cost_nav) > 0
        return "盘中估算再度跌破，待最终净值确认" if recent_confirmed_below else "盘中估算首次跌破，待最终净值确认"
    distance = _distance_pct(confirmed_nav, report.cost_nav) or 0.0
    if 0 <= distance <= 1.0:
        return "贴近成本线，容易反复"
    return "未跌破成本"


def _cost_break_streak(history: tuple[tuple[object, float], ...], cost_nav: float) -> int:
    streak = 0
    for _, nav in reversed(history):
        if nav < cost_nav:
            streak += 1
            continue
        break
    return streak


def _new_cash_view(report, target_weight: float | None) -> str:
    if target_weight is None:
        return "缺目标权重，不能判断"
    drift = report.weight - target_weight
    if drift >= 0.015:
        return "相对目标超配，停止吃新钱"
    if drift <= -0.015:
        return "相对目标低配，可进入候选"
    return "接近目标，需看主口径强弱"


def _risk_exposure(reports) -> dict[str, float]:
    exposure = {
        "A股权益": 0.0,
        "主题成长/新能源链": 0.0,
        "宽基核心资产": 0.0,
        "黄金/商品防守": 0.0,
        "纳指/QDII美元资产": 0.0,
    }
    for report in reports:
        code = report.fund_code
        if code in {"025832", "021033", "110020"}:
            exposure["A股权益"] += report.weight
        if code in {"025832", "021033"}:
            exposure["主题成长/新能源链"] += report.weight
        if code == "110020":
            exposure["宽基核心资产"] += report.weight
        if code == "000216":
            exposure["黄金/商品防守"] += report.weight
        if code in {"270042", "000834"}:
            exposure["纳指/QDII美元资产"] += report.weight
    return exposure


def _trend_position(metrics: QuotePositionMetrics | None) -> str:
    if metrics is None:
        return "历史缺失"
    extra = ""
    if metrics.momentum_state:
        extra = f"，动量={metrics.momentum_state}"
    if metrics.rsi14 is not None:
        extra += f"，RSI14={metrics.rsi14:.1f}"
    return (
        f"距MA5 {_fmt_pct(metrics.distance_to_ma5_pct)}，"
        f"距MA10 {_fmt_pct(metrics.distance_to_ma10_pct)}，"
        f"距MA20 {_fmt_pct(metrics.distance_to_ma20_pct)}"
        f"{extra}"
    )


def _twenty_day_position(metrics: QuotePositionMetrics | None) -> str:
    if metrics is None:
        return "历史缺失"
    rank_text = f"，跌幅排名 {metrics.pct_change_rank_20d}/{metrics.sample_size}" if metrics.pct_change_rank_20d else ""
    return (
        f"距20日高 {_fmt_pct(metrics.distance_to_20d_high_pct)}，"
        f"距20日低 {_fmt_pct(metrics.distance_to_20d_low_pct)}"
        f"{rank_text}"
    )


def _volume_position(metrics: QuotePositionMetrics | None) -> str:
    if metrics is None:
        return "历史缺失"
    amount_text = _fmt_pct(metrics.amount_vs_5d_pct)
    if metrics.amount_vs_5d_pct is None:
        return "成交额较5日均额 --"
    if metrics.amount_vs_5d_pct >= 20:
        volume_state = "放量"
    elif metrics.amount_vs_5d_pct <= -20:
        volume_state = "缩量"
    else:
        volume_state = "平量"
    direction = "下跌" if (metrics.latest_pct_change or 0.0) < 0 else ("上涨" if (metrics.latest_pct_change or 0.0) > 0 else "平盘")
    if volume_state == "放量" and direction == "下跌":
        meaning = "放量下跌，优先按抛压/恐慌释放解释"
    elif volume_state == "缩量" and direction == "下跌":
        meaning = "缩量下跌，承接与卖压都不足"
    elif volume_state == "放量" and direction == "上涨":
        meaning = "放量上涨，承接改善"
    else:
        meaning = f"{volume_state}{direction}"
    streak = ""
    if metrics.consecutive_down_days >= 2:
        streak = f"，连续下跌{metrics.consecutive_down_days}日"
    elif metrics.consecutive_up_days >= 2:
        streak = f"，连续上涨{metrics.consecutive_up_days}日"
    return f"成交额较5日均额 {amount_text}，{meaning}{streak}"


def _format_price_triggers(signal: ActionSignal) -> str:
    if not signal.price_triggers:
        return "--"
    values = []
    for trigger in signal.price_triggers[:3]:
        price_text = _fmt_float(trigger.price)
        values.append(f"{trigger.label}{trigger.operator}{price_text}({trigger.action})")
    if len(signal.price_triggers) > 3:
        values.append(f"另{len(signal.price_triggers) - 3}项")
    return "；".join(values)


def _signal_constraints(signal: ActionSignal) -> tuple[str, ...]:
    values = list(signal.execution_constraints)
    if signal.qdii_execution_window:
        values.insert(0, signal.qdii_execution_window)
    return tuple(dict.fromkeys(values))


def _evidence_grade(entry, primary_quote: object | None, proxy_quote: object | None, fund_type: str) -> str:
    if primary_quote is None:
        return "C(代理)" if proxy_quote is not None else "D"
    if entry.primary_quote_kind == "proxy_etf" or "QDII" in fund_type.upper():
        return "C(代理)"
    if proxy_quote is None:
        return "B"
    return "A"


def _qdii_proxy_caveat(qdii_market: QDIIMarketSnapshot | None, fund_code: str) -> str:
    if qdii_market is None:
        return "QDII专项数据未接入，本行只能作为A股时段代理"
    missing = []
    if qdii_market.nasdaq100_pct_change is None:
        missing.append("隔夜纳指100")
    if qdii_market.usdcnh_pct_change is None and qdii_market.usdcny_mid_pct_change is None:
        missing.append("美元/人民币")
    if fund_code not in qdii_market.etf_discount_pct_by_fund:
        missing.append("ETF折溢价")
    if missing:
        return "缺 " + "/".join(missing) + "；不能把A股代理当最终NAV"
    discount = qdii_market.etf_discount_pct_by_fund.get(fund_code)
    if discount is not None and abs(discount) >= 1.0:
        return f"折溢价偏离 {discount:.2f}%，A股代理与真实NAV可能明显偏离"
    return "纳指/汇率/折溢价已纳入；仍以最终基金净值为准"


def _normalize_code(value: str | None) -> str | None:
    if not value:
        return None
    digits = "".join(ch for ch in value if ch.isdigit())
    return digits or None


def _has_suspicious_hsgt(market_snapshot: BroadMarketSnapshot) -> bool:
    if market_snapshot.market_flow is None:
        return False
    metrics = market_snapshot.market_flow.metrics
    north = metrics.get("hsgt_north_money")
    south = metrics.get("hsgt_south_money")
    return any(isinstance(value, (int, float)) and abs(float(value)) > 10000 for value in (north, south))


def _build_alerts(snapshot: FundSnapshot) -> list[str]:
    alerts: list[str] = []
    if snapshot.estimated_change_pct is not None and snapshot.estimated_change_pct <= -1.5:
        alerts.append("盘中回撤较大")
    if snapshot.period_returns.get("1y") is not None and snapshot.period_returns["1y"] <= -15:
        alerts.append("近1年偏弱")
    if snapshot.current_scale_billion is not None and snapshot.current_scale_billion >= 300:
        alerts.append("大体量基金")
    if not snapshot.top_holdings:
        alerts.append("缺少持仓穿透")
    return alerts


def _fmt_pct(value: float | None) -> str:
    if value is None:
        return "--"
    return f"{value:.2f}%"


def _fmt_float(value: float | None) -> str:
    if value is None:
        return "--"
    return f"{value:.4f}" if abs(value) < 10 else f"{value:.2f}"


def _fmt_amount_yi(value: float | None) -> str:
    if value is None:
        return "--"
    return f"{value / 1e8:.2f}亿"


def _fmt_money(value: float | None) -> str:
    if value is None:
        return "--"
    return f"{value:.2f} 元"


def _distance_pct(value: float | None, base: float | None) -> float | None:
    if value is None or base in (None, 0.0):
        return None
    return (value / base - 1.0) * 100.0


def _compact_error(exc: Exception, *, limit: int = 120) -> str:
    text = str(exc).replace("\n", " ")
    return text[:limit] + "..." if len(text) > limit else text
