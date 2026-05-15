from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from datetime import datetime
import json
from pathlib import Path
import subprocess
from zoneinfo import ZoneInfo

from .config import load_settings
from .board_watch import EastmoneyBoardClient
from .decision_engine import build_decision_context, evaluate_market_environment, evaluate_market_stage
from .execution_rules import evaluate_execution_constraints
from .ledger_db import load_signal_states_from_db, update_signal_states_from_reports
from .market_snapshot import BroadMarketClient, load_market_snapshot
from .models import (
    BroadMarketSnapshot,
    ExecutionRunRecord,
    FundSnapshot,
    IndexQuote,
    PendingOrder,
    PositionReport,
    QDIIMarketSnapshot,
    QuotePositionMetrics,
    ReportConfidence,
    RebalanceAction,
    RebalancePlan,
    TargetProfile,
    TradeExecutionObservability,
)
from .reporting import write_execution_observability_report, write_trade_execution_report
from .planning import build_rebalance_plan, rebuild_plan_with_actions
from .portfolio_workflow import (
    build_portfolio_report,
    build_portfolio_state_from_inputs,
    positions_with_pending_orders,
)
from .strategy import load_strategy_profile
from .targets import generate_target_profiles
from .theme_registry import get_theme_registry_entry
from .qdii_market import collect_qdii_market_snapshot
from .quote_history import collect_quote_position_metrics


SH_TZ = ZoneInfo("Asia/Shanghai")
DEFAULT_LEDGER_PATH = Path("data") / "holdings_20260513_held.csv"
DEFAULT_PENDING_ORDERS_PATH = Path("data") / "pending_orders_20260513_midday.csv"
DEFAULT_TARGETS_PATH = Path("tmp-review") / "targets.generated.csv"

INDEX_ORDER: tuple[str, ...] = ("上证", "深成", "创业板", "沪深300", "科创50", "中证1000")


@dataclass(frozen=True)
class TradeExecutionConfig:
    ledger_path: str | None = None
    db_path: str | None = None
    pending_orders_path: str | None = None
    targets_path: str | None = None
    transactions_path: str | None = None
    target_style: str = "aggressive"
    analysis_mode: str = "full"
    new_cash: float = 2000.0
    total_plan_amount: float | None = None
    available_cash: float | None = None
    state_db_path: str | None = None
    min_trade: float = 10.0
    allow_sell: bool = False
    focus_funds: tuple[str, ...] = ()
    focus_boards: tuple[str, ...] = ()
    market_snapshot_path: str | None = None
    simulate_time: str | None = None
    now: datetime | None = None


@dataclass(frozen=True)
class TradeExecutionResult:
    run_id: str
    markdown: str
    decision: str
    confidence: str
    effective_time: datetime
    latest_execute_time: str
    used_generated_targets: bool
    target_source_path: str | None
    portfolio_source_path: str
    pending_orders_path: str | None
    transactions_source_path: str | None
    strategy_version: str
    report_path: str | None
    observability_path: str | None
    observability: TradeExecutionObservability
    order_rows: tuple[dict[str, object], ...]
    evidence_items: tuple[dict[str, object], ...]
    invalidation_items: tuple[str, ...]


def run_trade_execution(config: TradeExecutionConfig) -> TradeExecutionResult:
    settings = load_settings()
    strategy_profile = load_strategy_profile(settings)
    now = _resolve_now(config.now, config.simulate_time)
    state, pending_path, transactions_source, explicit_target_source = build_portfolio_state_from_inputs(
        ledger_path=config.ledger_path,
        db_path=config.db_path,
        pending_orders_path=config.pending_orders_path,
        transactions_path=config.transactions_path,
        targets_path=config.targets_path,
        target_style=config.target_style,
    )

    used_generated_targets = False
    target_source_path = explicit_target_source
    if not state.target_profiles:
        generated_profiles = generate_target_profiles(state.positions, style=config.target_style)
        state = state.__class__(
            source_path=state.source_path,
            positions=state.positions,
            pending_orders=state.pending_orders,
            transactions=state.transactions,
            target_profiles=generated_profiles,
            target_style=state.target_style,
            warnings=list(state.warnings) + ["target profiles missing; generated from current holdings for execution"],
        )
        used_generated_targets = True
        target_source_path = "generated_from_current_holdings"

    market_snapshot = (
        load_market_snapshot(config.market_snapshot_path)
        if config.market_snapshot_path
        else BroadMarketClient(settings=settings).fetch_snapshot()
    )

    from .datasource import EastmoneyClient

    client = EastmoneyClient()
    codes = sorted({item.fund_code for item in state.positions}.union(item.fund_code for item in state.pending_orders))
    snapshots = client.fetch_snapshots(codes, fast=config.analysis_mode == "fast")

    confirmed_report = build_portfolio_report(
        positions=state.positions,
        portfolio_source_path=state.source_path,
        snapshots=snapshots,
    )
    expected_positions = positions_with_pending_orders(state.positions, state.pending_orders, snapshots)
    expected_report = build_portfolio_report(
        positions=expected_positions,
        portfolio_source_path=state.source_path,
        snapshots=snapshots,
    )

    board_snapshots = _collect_board_snapshots(
        focus_funds=_normalize_codes(config.focus_funds) or _infer_focus_funds(state.positions, expected_report.positions),
        focus_boards=config.focus_boards,
        preloaded_snapshots=snapshots,
    )
    plan = _build_execution_plan(
        expected_report=expected_report,
        target_profiles=state.target_profiles,
        pending_orders=state.pending_orders,
        transactions=state.transactions,
        new_cash=config.new_cash,
        min_trade=config.min_trade,
        allow_sell=config.allow_sell,
    )

    context = _evaluate_context(
        now=now,
        strategy_profile=strategy_profile,
        confirmed_report=confirmed_report,
        expected_report=expected_report,
        market_snapshot=market_snapshot,
        board_snapshots=board_snapshots,
        pending_orders=state.pending_orders,
        target_profiles=state.target_profiles,
        plan=plan,
        used_generated_targets=used_generated_targets,
        state_warnings=state.warnings,
        snapshots=snapshots,
        total_plan_amount=config.total_plan_amount,
        available_cash=config.available_cash,
        state_db_path=config.state_db_path,
    )
    markdown = _render_trade_execution_markdown(context)
    run_id = now.strftime("tradeexec-%Y%m%d-%H%M%S")
    return TradeExecutionResult(
        run_id=run_id,
        markdown=markdown,
        decision=context["decision"],
        confidence=context["confidence"],
        effective_time=now,
        latest_execute_time=context["latest_execute_time"],
        used_generated_targets=used_generated_targets,
        target_source_path=target_source_path,
        portfolio_source_path=state.source_path,
        pending_orders_path=pending_path,
        transactions_source_path=transactions_source,
        strategy_version=strategy_profile.version,
        report_path=None,
        observability_path=None,
        observability=context["observability"],
        order_rows=tuple(context["order_rows"]),
        evidence_items=tuple(context["evidence_items"]),
        invalidation_items=tuple(context["invalidation_items"]),
    )


def resolve_default_input_path(kind: str) -> str | None:
    dynamic_defaults = {
        "ledger": ((Path.cwd() / "data").resolve(), "holdings_*_held.csv"),
        "pending_orders": ((Path.cwd() / "data").resolve(), "pending_orders_*.csv"),
    }
    dynamic = dynamic_defaults.get(kind)
    if dynamic is not None:
        latest = _latest_matching_file(dynamic[0], dynamic[1])
        if latest is not None:
            return str(latest)

    mapping = {
        "ledger": DEFAULT_LEDGER_PATH,
        "pending_orders": DEFAULT_PENDING_ORDERS_PATH,
        "targets": DEFAULT_TARGETS_PATH,
        "state_db": Path("tmp-review") / "state.db",
    }
    path = mapping.get(kind)
    if path is None:
        return None
    resolved = (Path.cwd() / path).resolve()
    if not resolved.exists():
        return None
    return str(resolved)


def _latest_matching_file(root: Path, pattern: str) -> Path | None:
    if not root.exists():
        return None
    matches = sorted(root.glob(pattern), key=lambda item: item.stat().st_mtime, reverse=True)
    return matches[0].resolve() if matches else None


def _build_execution_plan(
    *,
    expected_report,
    target_profiles: list[TargetProfile],
    pending_orders: list[PendingOrder],
    transactions,
    new_cash: float,
    min_trade: float,
    allow_sell: bool,
) -> RebalancePlan | None:
    if not target_profiles:
        return None
    base_plan = build_rebalance_plan(
        expected_report,
        new_cash=new_cash,
        allow_sell=allow_sell,
        min_trade=min_trade,
    )
    constrained_actions, warnings = evaluate_execution_constraints(
        actions=base_plan.actions,
        reports=expected_report.positions,
        pending_orders=pending_orders,
        transactions=transactions,
        target_profiles=target_profiles,
        market_state=None,
    )
    return rebuild_plan_with_actions(
        base_plan,
        constrained_actions,
        summary_extra=[f"execution_warnings={len(warnings)}"] if warnings else None,
    )


def _evaluate_context(
    *,
    now: datetime,
    strategy_profile,
    confirmed_report,
    expected_report,
    market_snapshot: BroadMarketSnapshot,
    board_snapshots: dict[str, dict[str, object]],
    pending_orders: list[PendingOrder],
    target_profiles: list[TargetProfile],
    plan: RebalancePlan | None,
    used_generated_targets: bool,
    state_warnings: list[str],
    snapshots: dict[str, FundSnapshot],
    total_plan_amount: float | None,
    available_cash: float | None,
    state_db_path: str | None,
) -> dict[str, object]:
    decision = "只做计划不执行"
    confidence = "高"
    latest_execute_time = strategy_profile.latest_execute_time
    execution_summary = ""
    downgrade_reasons: list[str] = []

    key_data_missing: list[str] = []
    market_is_weak = False
    structure_is_crowded = False
    dominant_theme_weak = False
    primary_quotes, primary_quote_warnings = _collect_primary_quotes(expected_report.positions)
    proxy_quotes, proxy_quote_warnings = _collect_proxy_etf_quotes(expected_report.positions)
    quote_metrics, quote_metric_warnings = collect_quote_position_metrics([item.fund_code for item in expected_report.positions])
    qdii_market = collect_qdii_market_snapshot([item.fund_code for item in expected_report.positions])
    signal_states = {}
    if state_db_path:
        try:
            signal_states = load_signal_states_from_db(state_db_path)
        except Exception as exc:
            state_warnings.append(f"signal_state_unavailable:{_compact_error(exc)}")
    if market_snapshot.environment is None:
        market_environment = evaluate_market_environment(market_snapshot)
    else:
        market_environment = market_snapshot.environment
    if market_snapshot.stage is None:
        market_stage = evaluate_market_stage(market_snapshot, market_environment)
    else:
        market_stage = market_snapshot.stage
    evidence_grade_map = _build_trade_evidence_grades(expected_report.positions, primary_quotes, proxy_quotes)
    decision_context = build_decision_context(
        positions=[],
        confirmed_report=expected_report,
        snapshots=snapshots,
        market_snapshot=market_snapshot,
        primary_quotes=primary_quotes,
        proxy_quotes=proxy_quotes,
        quote_metrics=quote_metrics,
        qdii_market=qdii_market,
        target_by_code={item.fund_code: item for item in target_profiles},
        evidence_grades=evidence_grade_map,
        pending_buy_total=sum(item.pending_buy_amount for item in pending_orders),
        total_plan_amount=total_plan_amount,
        available_cash=available_cash,
        signal_states=signal_states,
    )
    if state_db_path:
        try:
            update_signal_states_from_reports(
                expected_report.positions,
                daily_pnl_by_code=_estimate_daily_pnl_by_code(expected_report.positions, snapshots),
                confirmed_nav_by_code={
                    code: snapshot.latest_nav
                    for code, snapshot in snapshots.items()
                },
                db_path=state_db_path,
                as_of=now,
            )
        except Exception as exc:
            state_warnings.append(f"signal_state_write_failed:{_compact_error(exc)}")
    tactical_focus = _select_tactical_focus_position(expected_report.positions, primary_quotes)
    block_stage = "precheck"
    candidate_actions = _extract_candidate_actions(plan)
    blocked_action_count = len(plan.actions) - len(candidate_actions) if plan is not None else 0

    if now.hour >= strategy_profile.execution_cutoff_hour:
        block_stage = "time_cutoff"
        downgrade_reasons.append("after_execution_cutoff")
        execution_summary = "当前时间已过 15:00，按纪律只能保留计划，不执行当日场外申购。"
    else:
        required_index_lines = _build_index_evidence(market_snapshot)
        if len(required_index_lines) < len(INDEX_ORDER):
            key_data_missing.append("宽基指数快照不完整")

        if market_snapshot.total_amount_yuan is None or market_snapshot.amount_vs_5d_pct is None:
            key_data_missing.append("两市成交额或5日比较缺失")
        if market_snapshot.breadth is None:
            key_data_missing.append("全市场上涨/下跌家数缺失")
        if tactical_focus is not None:
            focus_entry = get_theme_registry_entry(tactical_focus.fund_code)
            if focus_entry is not None and (focus_entry.primary_quote_secid or focus_entry.tracking_index_secid):
                if tactical_focus.fund_code not in primary_quotes and tactical_focus.fund_code not in proxy_quotes:
                    key_data_missing.append(
                        f"主仓主口径缺失:{tactical_focus.fund_code} "
                        f"{focus_entry.primary_quote_name or focus_entry.tracking_index_name or focus_entry.theme_name}"
                    )

        market_flow = market_snapshot.market_flow
        market_is_weak = market_environment.state in {"reduce_only", "halt_new_risk"} or bool(
            market_flow and market_flow.signal.startswith("risk_off")
        ) or _all_major_indices_negative(market_snapshot)

        top3_weight = sum(item.weight for item in expected_report.positions[:3])
        structure_is_crowded = (
            top3_weight >= strategy_profile.crowded_top3_weight
            or any(item.weight >= strategy_profile.crowded_single_fund_weight for item in expected_report.positions)
        )

        dominant_theme_weak = _dominant_theme_is_weak(
            expected_report.positions,
            board_snapshots,
            market_snapshot,
            primary_quotes,
            proxy_quotes,
        )

        if key_data_missing:
            block_stage = "missing_key_data"
            downgrade_reasons.append("key_realtime_fields_missing")
            execution_summary = "关键实时字段缺失且会影响方向判断，按纪律只做计划不执行。"
        elif market_environment.state == "halt_new_risk":
            block_stage = "halt_new_risk"
            downgrade_reasons.append("market_environment_halt_new_risk")
            execution_summary = f"交易环境={market_environment.label_cn}，只允许计划和风险控制，不放行新增买入。"
        elif market_is_weak and dominant_theme_weak:
            block_stage = "market_and_theme_weak"
            downgrade_reasons.append("market_and_dominant_theme_weak")
            execution_summary = "市场与主仓主题同时偏弱，今天新增风险敞口的胜率不够，不执行。"
        elif market_is_weak:
            block_stage = "market_weak"
            downgrade_reasons.append("market_risk_off")
            execution_summary = "市场整体仍是 risk_off / 普跌结构，今天不放行新增风险动作。"
        elif structure_is_crowded and dominant_theme_weak:
            block_stage = "crowded_and_theme_weak"
            downgrade_reasons.append("crowded_structure_with_weak_theme")
            execution_summary = "组合已偏拥挤，主仓主题又未给出承接确认，不执行。"
        else:
            if not candidate_actions:
                block_stage = "no_actionable_plan"
                downgrade_reasons.append("no_actionable_candidate_actions")
                execution_summary = "当前没有通过约束筛选的新增动作，维持持有不动。"
            else:
                block_stage = "actionable"
                first_action = candidate_actions[0]
                decision = _decide_action_label(first_action)
                confidence = "中"
                execution_summary = (
                    f"仅执行 {first_action.fund_code} {first_action.fund_name} 的纪律化动作，"
                    f"金额 {first_action.buy_amount or first_action.sell_amount:.2f} 元。"
                )

    order_rows = _build_order_rows(
        decision=decision,
        latest_execute_time=latest_execute_time,
        expected_positions=expected_report.positions,
        board_snapshots=board_snapshots,
        plan=plan,
        market_is_weak=market_is_weak,
        structure_is_crowded=structure_is_crowded,
        dominant_theme_weak=dominant_theme_weak,
        now=now,
    )
    evidence_items = _build_evidence_items(
        now=now,
        expected_report=expected_report,
        market_snapshot=market_snapshot,
        board_snapshots=board_snapshots,
        primary_quotes=primary_quotes,
        proxy_quotes=proxy_quotes,
        pending_orders=pending_orders,
        key_data_missing=key_data_missing,
    )
    invalidation_items = _build_invalidation_items(
        now=now,
        decision=decision,
        market_snapshot=market_snapshot,
        board_snapshots=board_snapshots,
        expected_positions=expected_report.positions,
        primary_quotes=primary_quotes,
    )

    if decision == "只做计划不执行":
        confidence = "高" if key_data_missing or now.hour >= strategy_profile.execution_cutoff_hour or (market_is_weak and dominant_theme_weak) else "中"

    board_warnings = _collect_board_warnings(board_snapshots)
    observability = TradeExecutionObservability(
        strategy_version=strategy_profile.version,
        block_stage=block_stage,
        data_sources={
            "portfolio_truth": "ledger_or_db",
            "fund_quotes": "eastmoney_fundgz/pingzhongdata/fundf10",
            "market_snapshot": "eastmoney_push2+tencent_fallback+tushare_optional",
            "board_watch": "eastmoney_board_watch+tushare_optional",
            "primary_quotes": "eastmoney_push2delay/push2_stock_get+web_probe+proxy_etf_fallback",
        },
        key_data_missing=tuple(key_data_missing),
        downgrade_reasons=tuple(downgrade_reasons),
        state_warnings=tuple(state_warnings),
        market_warnings=tuple(list(market_snapshot.warnings) + primary_quote_warnings + proxy_quote_warnings + quote_metric_warnings + list(qdii_market.warnings)),
        board_warnings=tuple(board_warnings),
        candidate_action_count=len(plan.actions) if plan is not None else 0,
        actionable_action_count=len(candidate_actions),
        blocked_action_count=blocked_action_count,
        market_is_weak=market_is_weak,
        structure_is_crowded=structure_is_crowded,
        dominant_theme_weak=dominant_theme_weak,
        used_generated_targets=used_generated_targets,
        market_environment_state=market_environment.state,
        market_stage=market_stage.stage,
        report_confidence=decision_context.confidence.level,
        key_metrics={
            "top3_weight": round(sum(item.weight for item in expected_report.positions[:3]), 6) if expected_report.positions else 0.0,
            "max_single_fund_weight": round(max((item.weight for item in expected_report.positions), default=0.0), 6),
            "pending_order_count": len(pending_orders),
            "market_total_amount_yuan": market_snapshot.total_amount_yuan,
            "market_amount_vs_5d_pct": market_snapshot.amount_vs_5d_pct,
            "breadth_up_count": market_snapshot.breadth.up_count if market_snapshot.breadth is not None else None,
            "breadth_down_count": market_snapshot.breadth.down_count if market_snapshot.breadth is not None else None,
            "market_flow_signal": market_snapshot.market_flow.signal if market_snapshot.market_flow is not None else None,
            "primary_quote_count": len(primary_quotes),
            "proxy_quote_count": len(proxy_quotes),
            "quote_metrics_count": len(quote_metrics),
            "cash_deployment_budget": decision_context.cash_profile.deployment_budget,
            "cash_recommended_reserve_pct": decision_context.cash_profile.recommended_reserve_pct,
        },
    )

    return {
        "decision": decision,
        "confidence": confidence,
        "execution_summary": execution_summary,
        "latest_execute_time": latest_execute_time,
        "decision_context": decision_context,
        "order_rows": order_rows,
        "evidence_items": evidence_items,
        "invalidation_items": invalidation_items,
        "used_generated_targets": used_generated_targets,
        "observability": observability,
    }


def _render_trade_execution_markdown(context: dict[str, object]) -> str:
    lines: list[str] = []
    decision_context = context.get("decision_context")
    if decision_context is not None:
        lines.append("## 0. 决策摘要")
        lines.append(f"- 交易环境：{decision_context.environment.label_cn} / {decision_context.environment.state}，综合分 {decision_context.environment.score}，置信度 {decision_context.environment.confidence}")
        lines.append(f"- 市场阶段：{decision_context.stage.label_cn} / {decision_context.stage.stage}")
        lines.append(f"- 报告置信度：{decision_context.confidence.level}，证据等级 {decision_context.confidence.evidence_grade}，决策边界 {decision_context.confidence.decision_limit}")
        lines.append(
            "- 现金纪律："
            f"可用现金 {_fmt_money(decision_context.cash_profile.available_cash)}，"
            f"待确认 {_fmt_money(decision_context.cash_profile.pending_buy_total)}，"
            f"建议保留 {_fmt_pct_value(decision_context.cash_profile.recommended_reserve_pct * 100 if decision_context.cash_profile.recommended_reserve_pct is not None else None)}，"
            f"可部署 {_fmt_money(decision_context.cash_profile.deployment_budget)}"
        )
        lines.append(f"- 允许动作：{', '.join(decision_context.environment.allowed_actions) or '--'}")
        lines.append(f"- 禁止动作：{', '.join(decision_context.environment.blocked_actions) or '--'}")
        if decision_context.environment.reasons:
            lines.append("- 核心依据：" + "；".join(decision_context.environment.reasons[:4]))
        lines.append("")
    lines.append("## 1. 最终交易指令")
    lines.append(f"- 决策指令：{context['decision']}")
    lines.append(f"- 置信度：{context['confidence']}")
    lines.append(f"- 执行摘要：{context['execution_summary']}")
    lines.append(f"- 最晚执行时间：{context['latest_execute_time']}")
    lines.append("")
    lines.append("## 2. 下单清单")
    lines.append("| 基金代码 + 名称 | 动作 | 金额或份额 | 执行时点 | 触发条件 | 取消条件 | 为什么是现在动 |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- |")
    for row in context["order_rows"]:
        lines.append(
            f"| {row['fund']} | {row['action']} | {row['amount']} | {row['time']} | "
            f"{row['trigger']} | {row['cancel']} | {row['why_now']} |"
        )
    lines.append("")
    lines.append("## 3. 核心证据链")
    for item in context["evidence_items"]:
        lines.append(
            f"- 指标：{item['metric']}；数值：{item['value']}；结论：{item['conclusion']}；"
            f"数据时间：{item['time']}"
        )
    lines.append("")
    lines.append("## 4. 失效条件")
    for item in context["invalidation_items"]:
        lines.append(f"- {item}")
    if decision_context is not None:
        lines.append("")
        lines.append("## 5. 三情景决策树")
        lines.append("| 情景 | 盘面条件 | 组合动作 | 禁止事项 |")
        lines.append("| --- | --- | --- | --- |")
        for scenario in decision_context.scenarios:
            lines.append(
                f"| {scenario.label_cn} | {scenario.market_condition} | {scenario.portfolio_action} | "
                f"{'；'.join(scenario.do_not_do) or '--'} |"
            )
        lines.append("")
        lines.append("## 6. 标的动作门槛")
        lines.append("| 基金 | 动作 | 节奏 | 价格条件 | QDII窗口/执行约束 |")
        lines.append("| --- | --- | --- | --- | --- |")
        for signal in decision_context.action_signals:
            lines.append(
                f"| {signal.fund_code} {signal.fund_name} | {signal.action} | {signal.trade_cadence} | "
                f"{_format_signal_price_triggers(signal)} | {_format_signal_constraints(signal)} |"
            )
    return "\n".join(lines)


def _build_order_rows(
    *,
    decision: str,
    latest_execute_time: str,
    expected_positions: list[PositionReport],
    board_snapshots: dict[str, dict[str, object]],
    plan: RebalancePlan | None,
    market_is_weak: bool,
    structure_is_crowded: bool,
    dominant_theme_weak: bool,
    now: datetime,
) -> list[dict[str, str]]:
    action_candidates = _extract_candidate_actions(plan)
    if decision == "只做计划不执行" or not action_candidates:
        rows: list[dict[str, str]] = []
        for item in expected_positions:
            rows.append(
                {
                    "fund": f"{item.fund_code} {item.fund_name}",
                    "action": "持有/不动",
                    "amount": "0 元",
                    "time": latest_execute_time,
                    "trigger": "当前不满足新增风险动作门槛",
                    "cancel": "若 15:00 前市场与主仓主题同步转强，再重新评估",
                    "why_now": _build_no_trade_reason(
                        market_is_weak=market_is_weak,
                        structure_is_crowded=structure_is_crowded,
                        dominant_theme_weak=dominant_theme_weak,
                        now=now,
                    ),
                }
            )
        return rows

    rows = []
    for action in action_candidates[:3]:
        amount = action.buy_amount if action.buy_amount > 0 else action.sell_amount
        rows.append(
            {
                "fund": f"{action.fund_code} {action.fund_name}",
                "action": _decide_action_label(action),
                "amount": f"{amount:.2f} 元",
                "time": latest_execute_time,
                "trigger": "市场与结构门槛均已满足，且该基金仍处于目标仓位以下",
                "cancel": "主仓相关主题板块转弱或 15:00 前无法完成当日申购",
                "why_now": "因为当前动作比继续空等更能改善结构，且仍在当日有效窗口内",
            }
        )
    return rows


def _build_evidence_items(
    *,
    now: datetime,
    expected_report,
    market_snapshot: BroadMarketSnapshot,
    board_snapshots: dict[str, dict[str, object]],
    primary_quotes: dict[str, IndexQuote],
    proxy_quotes: dict[str, IndexQuote],
    pending_orders: list[PendingOrder],
    key_data_missing: list[str],
) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    data_time = _fmt_dt(now)

    if market_snapshot.total_amount_yuan is None or market_snapshot.amount_vs_5d_pct is None:
        items.append(
            {
                "metric": "两市成交额及较5日均额变化",
                "value": "数据缺失，此项无法判断",
                "conclusion": "关键流动性口径缺失，不能据此放宽执行门槛",
                "time": data_time,
            }
        )
    else:
        items.append(
            {
                "metric": "两市成交额及较5日均额变化",
                "value": (
                    f"{market_snapshot.total_amount_yuan / 1e8:.2f}亿，"
                    f"较5日均额 {market_snapshot.amount_vs_5d_pct:.2f}%"
                ),
                "conclusion": "成交放大但不代表可直接加仓，仍需看内部结构",
                "time": _signal_time(market_snapshot.market_flow, fallback=data_time),
            }
        )

    items.extend(_build_index_evidence(market_snapshot)[:2])

    if market_snapshot.breadth is None:
        items.append(
            {
                "metric": "全市场上涨/下跌家数",
                "value": "数据缺失，此项无法判断",
                "conclusion": "广度缺失会直接削弱执行把握，默认不放宽动作",
                "time": data_time,
            }
        )
    else:
        breadth = market_snapshot.breadth
        items.append(
            {
                "metric": "全市场上涨/下跌家数",
                "value": f"上涨 {breadth.up_count} / 下跌 {breadth.down_count}",
                "conclusion": "市场内部明显偏弱",
                "time": data_time,
            }
        )

    market_flow = market_snapshot.market_flow
    if market_flow is None:
        items.append(
            {
                "metric": "大盘主力资金",
                "value": "数据缺失，此项无法判断",
                "conclusion": "缺少主力承接确认，不放宽执行",
                "time": data_time,
            }
        )
    else:
        items.append(
            {
                "metric": "大盘主力资金",
                "value": market_flow.summary,
                "conclusion": f"市场资金信号为 {market_flow.signal}",
                "time": _signal_time(market_flow, fallback=data_time),
            }
        )

    dominant = _select_tactical_focus_position(expected_report.positions, primary_quotes)
    if dominant is not None:
        primary_quote = primary_quotes.get(dominant.fund_code)
        if primary_quote is None:
            entry = get_theme_registry_entry(dominant.fund_code)
            metric_name = (
                f"主仓主口径 {entry.primary_quote_name or entry.tracking_index_name}"
                if entry is not None and (entry.primary_quote_name or entry.tracking_index_name)
                else f"主仓主口径 {dominant.fund_code} {dominant.fund_name}"
            )
            items.append(
                {
                    "metric": metric_name,
                    "value": "数据缺失，此项无法判断",
                    "conclusion": "基金主口径缺失，不能用板块或风格代理替代判断",
                    "time": data_time,
                }
            )
        else:
            entry = get_theme_registry_entry(dominant.fund_code)
            quote_kind = _primary_quote_kind_label(entry.primary_quote_kind if entry is not None else "")
            items.append(
                {
                    "metric": f"主仓主口径/{quote_kind} {primary_quote.name}({primary_quote.symbol})",
                    "value": f"涨跌 {_fmt_pct(primary_quote.pct_change)}，成交额 {_fmt_yi(primary_quote.amount_yuan)}",
                    "conclusion": "主仓主口径走弱" if (primary_quote.pct_change or 0) < 0 else "主仓主口径走强",
                    "time": data_time,
                }
            )

    matrix = _build_primary_quote_matrix_evidence(expected_report.positions, primary_quotes, proxy_quotes)
    if matrix is not None:
        items.append(matrix)

    items.extend(_build_index_evidence(market_snapshot)[2:3])

    if dominant is not None:
        board_info = board_snapshots.get(dominant.fund_code)
        if board_info is None:
            items.append(
                {
                    "metric": f"主仓主题板块 {dominant.fund_code} {dominant.fund_name}",
                    "value": "数据缺失，此项无法判断",
                    "conclusion": "主仓主题未完成板块确认，执行应更保守",
                    "time": data_time,
                }
            )
        else:
            board_name = str(board_info.get("board_name") or board_info.get("board_code") or "--")
            spot = board_info.get("spot") or {}
            breadth = board_info.get("breadth") or {}
            items.append(
                {
                    "metric": f"主仓主题板块 {board_name}",
                    "value": (
                        f"涨跌 { _fmt_pct(spot.get('pct_change')) }，"
                        f"上涨/下跌 {breadth.get('up', '数据缺失')} / {breadth.get('down', '数据缺失')}"
                    ),
                    "conclusion": "主仓主题未见同步转强" if (spot.get("pct_change") or 0) <= 0 else "主仓主题有一定承接",
                    "time": data_time,
                }
            )

    if pending_orders:
        pending_total = sum(item.pending_buy_amount for item in pending_orders)
        items.append(
            {
                "metric": "待确认订单影响",
                "value": f"待确认买入 {pending_total:.2f} 元，笔数 {len(pending_orders)}",
                "conclusion": "已有待确认订单时，不应再无纪律重复追单",
                "time": data_time,
            }
        )

    if key_data_missing:
        items.append(
            {
                "metric": "关键字段完整性",
                "value": "；".join(key_data_missing),
                "conclusion": "触发缺数降级，默认只做计划不执行",
                "time": data_time,
            }
        )

    if len(items) < 6:
        items.extend(_build_index_evidence(market_snapshot)[3:])

    return _select_core_evidence_items(items, limit=6)


def _select_core_evidence_items(items: list[dict[str, str]], *, limit: int) -> list[dict[str, str]]:
    required_patterns = (
        "两市成交额",
        "全市场上涨/下跌家数",
        "大盘主力资金",
        "主仓主口径",
        "持仓基金主口径/场内代理矩阵",
        "关键字段完整性",
    )
    selected: list[dict[str, str]] = []
    for pattern in required_patterns:
        for item in items:
            if pattern in item["metric"] and item not in selected:
                selected.append(item)
                break
    for item in items:
        if len(selected) >= limit:
            break
        if item not in selected:
            selected.append(item)
    return selected[:limit]


def _build_primary_quote_matrix_evidence(
    positions: list[PositionReport],
    primary_quotes: dict[str, IndexQuote],
    proxy_quotes: dict[str, IndexQuote],
) -> dict[str, str] | None:
    rows: list[str] = []
    primary_missing = 0
    for position in positions:
        entry = get_theme_registry_entry(position.fund_code)
        if entry is None or not (entry.primary_quote_code or entry.tracking_index_code or entry.proxy_etf_code):
            continue
        quote = primary_quotes.get(position.fund_code)
        proxy_quote = proxy_quotes.get(position.fund_code)
        signal_name = entry.primary_quote_name or entry.tracking_index_name or entry.proxy_etf_name or entry.theme_name
        signal_code = entry.primary_quote_code or entry.tracking_index_code or entry.proxy_etf_code or "--"
        signal_kind = _primary_quote_kind_label(entry.primary_quote_kind)
        primary_part = f"{signal_kind} {signal_name}({signal_code})=缺失"
        if quote is not None:
            primary_part = (
                f"{signal_kind} {quote.name}({quote.symbol}) "
                f"涨跌 {_fmt_pct(quote.pct_change)} 成交额 {_fmt_yi(quote.amount_yuan)}"
            )
        else:
            primary_missing += 1

        proxy_part = ""
        proxy_code = _normalize_market_code(entry.proxy_etf_code)
        if proxy_code:
            if quote is not None and _normalize_market_code(quote.symbol) == proxy_code:
                proxy_part = "；代理=同主口径"
            elif proxy_quote is not None:
                proxy_part = (
                    f"；代理 {proxy_quote.name}({proxy_quote.symbol}) "
                    f"涨跌 {_fmt_pct(proxy_quote.pct_change)} 成交额 {_fmt_yi(proxy_quote.amount_yuan)}"
                )
            else:
                proxy_part = f"；代理 {entry.proxy_etf_name or proxy_code}({proxy_code})=缺失"

        rows.append(f"{position.fund_code}:{primary_part}{proxy_part}")
    if not rows:
        return None
    return {
        "metric": "持仓基金主口径/场内代理矩阵",
        "value": "；".join(rows[:6]),
        "conclusion": "主口径矩阵存在缺口" if primary_missing else "持仓主口径数据已逐只纳入判断",
        "time": _fmt_dt(datetime.now(SH_TZ)),
    }


def _build_invalidation_items(
    *,
    now: datetime,
    decision: str,
    market_snapshot: BroadMarketSnapshot,
    board_snapshots: dict[str, dict[str, object]],
    expected_positions: list[PositionReport],
    primary_quotes: dict[str, IndexQuote],
) -> list[str]:
    data_time = _fmt_dt(now)
    items = [
        f"若当前时间到达 15:00 Asia/Shanghai 仍未完成当日有效申购判断，立即转为只做计划不执行。数据时间：{data_time}",
        f"若全市场上涨/下跌家数、两市成交额或主仓主口径三者中任一关键字段失真或不可得，立即暂停今天全部操作。数据时间：{data_time}",
    ]
    if market_snapshot.market_flow is not None:
        items.append(
            f"若市场主力资金信号继续维持 {market_snapshot.market_flow.signal} 或进一步转弱，不执行新增风险动作。数据时间：{_signal_time(market_snapshot.market_flow, fallback=data_time)}"
        )
    dominant = _select_tactical_focus_position(expected_positions, primary_quotes)
    primary_quote = primary_quotes.get(dominant.fund_code) if dominant is not None else None
    if primary_quote is not None:
        items.append(
            f"若 {primary_quote.name}({primary_quote.symbol}) 尾盘维持下跌或进一步走弱，不执行新增风险动作。数据时间：{data_time}"
        )
    elif board_snapshots:
        first_board = next(iter(board_snapshots.values()))
        board_name = str(first_board.get("board_name") or first_board.get("board_code") or "主仓板块")
        items.append(f"若 {board_name} 板块尾盘再次走弱且基金估值不同步修复，暂停今天全部操作。数据时间：{data_time}")
    return items[:4]


def _build_index_evidence(snapshot: BroadMarketSnapshot) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    data_time = _fmt_dt(snapshot.generated_at)
    for label in INDEX_ORDER:
        quote = snapshot.indices.get(label)
        if quote is None or quote.pct_change is None:
            continue
        items.append(
            {
                "metric": f"{label}当日涨跌幅",
                "value": f"{quote.pct_change:.2f}%",
                "conclusion": "指数走弱" if quote.pct_change < 0 else "指数走强",
                "time": data_time,
            }
        )
    return items


def _collect_board_snapshots(
    *,
    focus_funds: tuple[str, ...],
    focus_boards: tuple[str, ...],
    preloaded_snapshots: dict[str, FundSnapshot] | None = None,
) -> dict[str, dict[str, object]]:
    client = EastmoneyBoardClient()
    snapshots: dict[str, dict[str, object]] = {}
    for fund_code in focus_funds:
        entry = get_theme_registry_entry(fund_code)
        if entry is None or not entry.board_code:
            continue
        try:
            snapshots[fund_code] = client.build_snapshot(
                entry.board_code,
                fund_code=fund_code,
                fund_snapshot=(preloaded_snapshots or {}).get(fund_code),
            )
        except Exception:
            continue
    for board_code in focus_boards:
        key = f"board:{board_code}"
        try:
            snapshots[key] = client.build_snapshot(board_code)
        except Exception:
            continue
    return snapshots


def _collect_primary_quotes(reports: list[PositionReport]) -> tuple[dict[str, IndexQuote], list[str]]:
    client = BroadMarketClient()
    quotes: dict[str, IndexQuote] = {}
    warnings: list[str] = []
    for report in reports:
        entry = get_theme_registry_entry(report.fund_code)
        secid = None
        code = None
        name = None
        if entry is not None:
            secid = entry.primary_quote_secid or entry.tracking_index_secid
            code = entry.primary_quote_code or entry.tracking_index_code
            name = entry.primary_quote_name or entry.tracking_index_name or entry.theme_name
        if entry is None or not secid:
            continue
        try:
            quotes[report.fund_code] = client.fetch_index_quote_by_secid(
                name or entry.theme_name,
                secid,
                code or secid,
            )
        except Exception as exc:
            web_status = _probe_primary_quote_web_page(secid)
            warnings.append(
                f"primary_quote_unavailable:{report.fund_code}:"
                f"{name or entry.theme_name}:{_compact_error(exc)};{web_status}"
            )
            continue
    return quotes, warnings


def _collect_proxy_etf_quotes(reports: list[PositionReport]) -> tuple[dict[str, IndexQuote], list[str]]:
    codes_by_fund: dict[str, str] = {}
    for report in reports:
        entry = get_theme_registry_entry(report.fund_code)
        if entry is None:
            continue
        code = _normalize_market_code(entry.proxy_etf_code) or entry.primary_quote_code
        if code:
            codes_by_fund[report.fund_code] = code
    if not codes_by_fund:
        return {}, []

    ak_python = Path.cwd() / ".venv-akshare" / "Scripts" / "python.exe"
    if not ak_python.exists():
        return {}, ["proxy_etf_quotes_unavailable: .venv-akshare missing"]

    script = r'''
import contextlib
import io
import json
import sys

import akshare as ak

codes = set(sys.argv[1:])
with contextlib.redirect_stderr(io.StringIO()):
    df = ak.fund_etf_spot_em()
rows = []
for _, row in df.iterrows():
    code = str(row.get("代码", "")).strip()
    if code in codes:
        rows.append({
            "code": code,
            "name": str(row.get("名称", "")).strip(),
            "latest": row.get("最新价"),
            "pct_change": row.get("涨跌幅"),
            "amount": row.get("成交额"),
            "turnover": row.get("换手率"),
            "amplitude": row.get("振幅"),
            "updated_at": str(row.get("更新时间", "")),
        })
print(json.dumps(rows, ensure_ascii=False))
'''
    try:
        completed = subprocess.run(
            [str(ak_python), "-c", script, *sorted(set(codes_by_fund.values()))],
            cwd=str(Path.cwd()),
            capture_output=True,
            timeout=90,
            check=True,
        )
        stdout_text = _decode_subprocess_output(completed.stdout)
        rows = json.loads(stdout_text.strip() or "[]")
    except Exception as exc:
        return {}, [f"proxy_etf_quotes_unavailable: {_compact_error(exc)}"]

    row_by_code = {str(row.get("code", "")): row for row in rows}
    quotes: dict[str, IndexQuote] = {}
    missing: list[str] = []
    for fund_code, code in codes_by_fund.items():
        row = row_by_code.get(code)
        if row is None:
            missing.append(f"{fund_code}:{code}")
            continue
        quotes[fund_code] = IndexQuote(
            symbol=code,
            name=str(row.get("name") or code),
            latest=_to_float(row.get("latest")),
            pct_change=_to_float(row.get("pct_change")),
            amount_yuan=_to_float(row.get("amount")),
            turnover_pct=_to_float(row.get("turnover")),
            amplitude_pct=_to_float(row.get("amplitude")),
        )
    warnings = [f"proxy_etf_quote_missing:{','.join(missing)}"] if missing else []
    return quotes, warnings


def _normalize_market_code(value: str | None) -> str | None:
    if not value:
        return None
    digits = "".join(ch for ch in value if ch.isdigit())
    return digits or None


def _decode_subprocess_output(value: bytes | str) -> str:
    if isinstance(value, str):
        return value
    for encoding in ("utf-8", "gbk", "cp936"):
        try:
            return value.decode(encoding)
        except UnicodeDecodeError:
            continue
    return value.decode("utf-8", errors="ignore")


def _to_float(value: object) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _probe_primary_quote_web_page(secid: str | None) -> str:
    if not secid:
        return "web_probe=not_configured"
    url = f"https://hf-wap.eastmoney.com/quote/stock/{secid.lower()}.html"
    try:
        import requests

        response = requests.get(
            url,
            timeout=8,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
                )
            },
        )
        if response.ok:
            return f"web_probe=reachable:{url}"
        return f"web_probe=http_{response.status_code}:{url}"
    except Exception as exc:
        return f"web_probe=failed:{_compact_error(exc, limit=80)}:{url}"


def _infer_focus_funds(positions, reports: list[PositionReport]) -> tuple[str, ...]:
    profile = load_strategy_profile()
    candidates = [item.fund_code for item in reports if get_theme_registry_entry(item.fund_code) and item.weight >= profile.focus_fund_min_weight]
    if candidates:
        return tuple(candidates[:3])
    fallback = [item.fund_code for item in positions if get_theme_registry_entry(item.fund_code)]
    return tuple(fallback[:3])


def persist_trade_execution_result(
    result: TradeExecutionResult,
    *,
    output_dir: str | Path = "reports",
) -> TradeExecutionResult:
    report_path = write_trade_execution_report(result, output_dir)
    observability_path = write_execution_observability_report(result, output_dir)
    return TradeExecutionResult(
        run_id=result.run_id,
        markdown=result.markdown,
        decision=result.decision,
        confidence=result.confidence,
        effective_time=result.effective_time,
        latest_execute_time=result.latest_execute_time,
        used_generated_targets=result.used_generated_targets,
        target_source_path=result.target_source_path,
        portfolio_source_path=result.portfolio_source_path,
        pending_orders_path=result.pending_orders_path,
        transactions_source_path=result.transactions_source_path,
        strategy_version=result.strategy_version,
        report_path=str(report_path.resolve()),
        observability_path=str(observability_path.resolve()),
        observability=result.observability,
        order_rows=result.order_rows,
        evidence_items=result.evidence_items,
        invalidation_items=result.invalidation_items,
    )


def build_execution_run_record(result: TradeExecutionResult) -> ExecutionRunRecord:
    return ExecutionRunRecord(
        run_id=result.run_id,
        generated_at=datetime.now(SH_TZ),
        effective_time=result.effective_time,
        strategy_version=result.strategy_version,
        portfolio_source_path=result.portfolio_source_path,
        pending_orders_path=result.pending_orders_path,
        targets_source_path=result.target_source_path,
        transactions_source_path=result.transactions_source_path,
        decision=result.decision,
        confidence=result.confidence,
        latest_execute_time=result.latest_execute_time,
        used_generated_targets=result.used_generated_targets,
        report_path=result.report_path,
        observability_path=result.observability_path,
        markdown=result.markdown,
        observability_payload=trade_execution_observability_to_dict(result.observability),
        order_rows=result.order_rows,
        evidence_items=result.evidence_items,
        invalidation_items=result.invalidation_items,
    )


def trade_execution_observability_to_dict(observability: TradeExecutionObservability) -> dict[str, object]:
    return {
        "strategy_version": observability.strategy_version,
        "block_stage": observability.block_stage,
        "data_sources": dict(observability.data_sources),
        "key_data_missing": list(observability.key_data_missing),
        "downgrade_reasons": list(observability.downgrade_reasons),
        "state_warnings": list(observability.state_warnings),
        "market_warnings": list(observability.market_warnings),
        "board_warnings": list(observability.board_warnings),
        "candidate_action_count": observability.candidate_action_count,
        "actionable_action_count": observability.actionable_action_count,
        "blocked_action_count": observability.blocked_action_count,
        "market_is_weak": observability.market_is_weak,
        "structure_is_crowded": observability.structure_is_crowded,
        "dominant_theme_weak": observability.dominant_theme_weak,
        "used_generated_targets": observability.used_generated_targets,
        "market_environment_state": observability.market_environment_state,
        "market_stage": observability.market_stage,
        "report_confidence": observability.report_confidence,
        "key_metrics": dict(observability.key_metrics),
    }


def _build_trade_evidence_grades(
    reports: list[PositionReport],
    primary_quotes: dict[str, IndexQuote],
    proxy_quotes: dict[str, IndexQuote],
) -> dict[str, str]:
    grades: dict[str, str] = {}
    for report in reports:
        entry = get_theme_registry_entry(report.fund_code)
        if entry is None:
            continue
        if report.fund_code not in primary_quotes:
            grades[report.fund_code] = "C(代理)" if report.fund_code in proxy_quotes else "D"
        elif entry.primary_quote_kind == "proxy_etf" or "QDII" in report.fund_type.upper():
            grades[report.fund_code] = "C(代理)"
        elif report.fund_code not in proxy_quotes:
            grades[report.fund_code] = "B"
        else:
            grades[report.fund_code] = "A"
    return grades


def _collect_board_warnings(board_snapshots: dict[str, dict[str, object]]) -> list[str]:
    warnings: list[str] = []
    for key, snapshot in board_snapshots.items():
        errors = snapshot.get("errors") or []
        for item in errors:
            warnings.append(f"{key}:{item}")
    return warnings


def _extract_candidate_actions(plan: RebalancePlan | None) -> list[RebalanceAction]:
    if plan is None:
        return []
    return [
        item
        for item in plan.actions
        if not item.blocked and (item.buy_amount > 0 or item.sell_amount > 0)
    ]


def _select_tactical_focus_position(
    reports: list[PositionReport],
    primary_quotes: dict[str, IndexQuote] | None = None,
) -> PositionReport | None:
    if not reports:
        return None
    ranked: list[tuple[int, int, PositionReport]] = []
    for index, report in enumerate(reports):
        entry = get_theme_registry_entry(report.fund_code)
        has_primary_quote = report.fund_code in (primary_quotes or {})
        has_primary_mapping = entry is not None and (entry.primary_quote_secid or entry.tracking_index_secid)
        if has_primary_quote or has_primary_mapping:
            priority = entry.tactical_priority if entry is not None else 50
            ranked.append((priority, index, report))
    if ranked:
        return sorted(ranked, key=lambda item: (item[0], item[1]))[0][2]
    return reports[0]


def _dominant_theme_is_weak(
    reports: list[PositionReport],
    board_snapshots: dict[str, dict[str, object]],
    market_snapshot: BroadMarketSnapshot,
    primary_quotes: dict[str, IndexQuote] | None = None,
    proxy_quotes: dict[str, IndexQuote] | None = None,
) -> bool:
    if not reports:
        return False
    dominant = _select_tactical_focus_position(reports, primary_quotes)
    if dominant is None:
        return False
    primary_quote = (primary_quotes or {}).get(dominant.fund_code)
    if primary_quote is not None and primary_quote.pct_change is not None:
        return primary_quote.pct_change < 0
    proxy_quote = (proxy_quotes or {}).get(dominant.fund_code)
    if proxy_quote is not None and proxy_quote.pct_change is not None:
        return proxy_quote.pct_change < 0
    board_info = board_snapshots.get(dominant.fund_code)
    if board_info is not None:
        spot = board_info.get("spot") or {}
        breadth = board_info.get("breadth") or {}
        pct_change = float(spot.get("pct_change") or 0.0)
        up = int(breadth.get("up") or 0)
        down = int(breadth.get("down") or 0)
        if pct_change < 0 and down > up:
            return True
    theme_ctx = market_snapshot.theme_contexts.get(dominant.fund_code)
    if theme_ctx is not None and theme_ctx.concept_flow is not None:
        return theme_ctx.concept_flow.signal in {"confirmed_weakness", "flow_negative", "price_negative"}
    return False


def _all_major_indices_negative(snapshot: BroadMarketSnapshot) -> bool:
    values = [snapshot.indices.get(label).pct_change for label in INDEX_ORDER if snapshot.indices.get(label) is not None]
    if len(values) < 4:
        return False
    return all(value is not None and value < 0 for value in values)


def _decide_action_label(action: RebalanceAction) -> str:
    if action.buy_amount > 0:
        return "加仓"
    if action.sell_amount > 0:
        return "减仓"
    return "观望"


def _build_no_trade_reason(*, market_is_weak: bool, structure_is_crowded: bool, dominant_theme_weak: bool, now: datetime) -> str:
    if now.hour >= 15:
        return "因为已经过了 15:00，当日场外申购不再有效。"
    reasons: list[str] = []
    if market_is_weak:
        reasons.append("市场偏弱")
    if dominant_theme_weak:
        reasons.append("主仓主题未确认转强")
    if structure_is_crowded:
        reasons.append("组合已偏拥挤")
    if not reasons:
        return "因为当前并没有出现比继续等待更优的纪律化动作。"
    return "因为" + "、".join(reasons) + "，现在动手的胜率不高。"


def _resolve_now(now: datetime | None, simulate_time: str | None) -> datetime:
    if now is not None:
        return now.astimezone(SH_TZ) if now.tzinfo else now.replace(tzinfo=SH_TZ)
    base = datetime.now(SH_TZ)
    if not simulate_time:
        return base
    hour_text, minute_text = simulate_time.split(":", 1)
    return base.replace(hour=int(hour_text), minute=int(minute_text), second=0, microsecond=0)


def _signal_time(signal, *, fallback: str) -> str:
    if signal is None:
        return fallback
    if signal.as_of is not None:
        dt = signal.as_of.astimezone(SH_TZ) if signal.as_of.tzinfo else signal.as_of.replace(tzinfo=SH_TZ)
        return _fmt_dt(dt)
    if signal.trade_date:
        return f"{signal.trade_date} 15:00 Asia/Shanghai"
    return fallback


def _fmt_dt(dt: datetime) -> str:
    resolved = dt.astimezone(SH_TZ) if dt.tzinfo else dt.replace(tzinfo=SH_TZ)
    return resolved.strftime("%Y-%m-%d %H:%M Asia/Shanghai")


def _fmt_pct(value: object) -> str:
    if value in (None, ""):
        return "数据缺失，此项无法判断"
    try:
        return f"{float(value):.2f}%"
    except (TypeError, ValueError):
        return "数据缺失，此项无法判断"


def _fmt_money(value: object) -> str:
    if value in (None, ""):
        return "数据缺失"
    try:
        return f"{float(value):.2f}元"
    except (TypeError, ValueError):
        return "数据缺失"


def _fmt_yi(value: object) -> str:
    if value in (None, ""):
        return "数据缺失，此项无法判断"
    try:
        return f"{float(value) / 1e8:.2f}亿"
    except (TypeError, ValueError):
        return "数据缺失，此项无法判断"


def _fmt_pct_value(value: object) -> str:
    if value in (None, ""):
        return "数据缺失"
    try:
        return f"{float(value):.2f}%"
    except (TypeError, ValueError):
        return "数据缺失"


def _format_signal_price_triggers(signal) -> str:
    if not getattr(signal, "price_triggers", None):
        return "--"
    parts = []
    for trigger in signal.price_triggers[:3]:
        price = "--" if trigger.price is None else f"{trigger.price:.4f}" if abs(trigger.price) < 10 else f"{trigger.price:.2f}"
        parts.append(f"{trigger.label}{trigger.operator}{price}({trigger.action})")
    if len(signal.price_triggers) > 3:
        parts.append(f"另{len(signal.price_triggers) - 3}项")
    return "；".join(parts)


def _format_signal_constraints(signal) -> str:
    values = []
    if getattr(signal, "qdii_execution_window", ""):
        values.append(signal.qdii_execution_window)
    values.extend(getattr(signal, "execution_constraints", ()))
    return "；".join(str(item) for item in dict.fromkeys(values) if item) or "--"


def _estimate_daily_pnl_by_code(reports: list[PositionReport], snapshots: dict[str, FundSnapshot]) -> dict[str, float]:
    result: dict[str, float] = {}
    for report in reports:
        snapshot = snapshots.get(report.fund_code)
        if snapshot is None or snapshot.estimated_change_pct is None or snapshot.estimated_change_pct <= -99:
            result[report.fund_code] = 0.0
            continue
        active_nav = snapshot.active_nav
        previous_nav = active_nav / (1 + snapshot.estimated_change_pct / 100.0)
        result[report.fund_code] = report.shares * (active_nav - previous_nav)
    return result


def _primary_quote_kind_label(value: str) -> str:
    mapping = {
        "tracking_index": "跟踪指数",
        "target_etf": "目标ETF",
        "proxy_etf": "代理ETF",
        "fund_estimate": "基金估值",
    }
    return mapping.get(value or "", "主标的")


def _compact_error(exc: Exception, limit: int = 180) -> str:
    text = " ".join(str(exc).split())
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."


def _normalize_codes(values: tuple[str, ...]) -> tuple[str, ...]:
    normalized: list[str] = []
    for value in values:
        digits = "".join(ch for ch in value if ch.isdigit())
        if digits:
            normalized.append(digits.zfill(6))
    return tuple(normalized)
