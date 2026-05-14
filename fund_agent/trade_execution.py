from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .board_watch import EastmoneyBoardClient
from .execution_rules import evaluate_execution_constraints
from .market_snapshot import BroadMarketClient
from .models import (
    BroadMarketSnapshot,
    PendingOrder,
    PositionReport,
    RebalanceAction,
    RebalancePlan,
    TargetProfile,
)
from .planning import build_rebalance_plan, rebuild_plan_with_actions
from .portfolio_workflow import (
    build_portfolio_report,
    build_portfolio_state_from_inputs,
    positions_with_pending_orders,
)
from .targets import generate_target_profiles
from .theme_registry import get_theme_registry_entry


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
    min_trade: float = 10.0
    allow_sell: bool = False
    focus_funds: tuple[str, ...] = ()
    focus_boards: tuple[str, ...] = ()
    simulate_time: str | None = None
    now: datetime | None = None


@dataclass(frozen=True)
class TradeExecutionResult:
    markdown: str
    decision: str
    confidence: str
    effective_time: datetime
    latest_execute_time: str
    used_generated_targets: bool
    target_source_path: str | None


def run_trade_execution(config: TradeExecutionConfig) -> TradeExecutionResult:
    now = _resolve_now(config.now, config.simulate_time)
    state, pending_path, _, explicit_target_source = build_portfolio_state_from_inputs(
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

    market_snapshot = BroadMarketClient().fetch_snapshot()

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
        confirmed_report=confirmed_report,
        expected_report=expected_report,
        market_snapshot=market_snapshot,
        board_snapshots=board_snapshots,
        pending_orders=state.pending_orders,
        plan=plan,
        used_generated_targets=used_generated_targets,
    )
    markdown = _render_trade_execution_markdown(context)
    return TradeExecutionResult(
        markdown=markdown,
        decision=context["decision"],
        confidence=context["confidence"],
        effective_time=now,
        latest_execute_time=context["latest_execute_time"],
        used_generated_targets=used_generated_targets,
        target_source_path=target_source_path,
    )


def resolve_default_input_path(kind: str) -> str | None:
    mapping = {
        "ledger": DEFAULT_LEDGER_PATH,
        "pending_orders": DEFAULT_PENDING_ORDERS_PATH,
        "targets": DEFAULT_TARGETS_PATH,
    }
    path = mapping.get(kind)
    if path is None:
        return None
    resolved = (Path.cwd() / path).resolve()
    if not resolved.exists():
        return None
    return str(resolved)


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
    confirmed_report,
    expected_report,
    market_snapshot: BroadMarketSnapshot,
    board_snapshots: dict[str, dict[str, object]],
    pending_orders: list[PendingOrder],
    plan: RebalancePlan | None,
    used_generated_targets: bool,
) -> dict[str, object]:
    decision = "只做计划不执行"
    confidence = "高"
    latest_execute_time = "14:56 Asia/Shanghai"
    execution_summary = ""

    key_data_missing: list[str] = []
    market_is_weak = False
    structure_is_crowded = False
    dominant_theme_weak = False

    if now.hour >= 15:
        execution_summary = "当前时间已过 15:00，按纪律只能保留计划，不执行当日场外申购。"
    else:
        required_index_lines = _build_index_evidence(market_snapshot)
        if len(required_index_lines) < len(INDEX_ORDER):
            key_data_missing.append("宽基指数快照不完整")

        if market_snapshot.total_amount_yuan is None or market_snapshot.amount_vs_5d_pct is None:
            key_data_missing.append("两市成交额或5日比较缺失")
        if market_snapshot.breadth is None:
            key_data_missing.append("全市场上涨/下跌家数缺失")

        market_flow = market_snapshot.market_flow
        market_is_weak = bool(
            market_flow and market_flow.signal.startswith("risk_off")
        ) or _all_major_indices_negative(market_snapshot)

        top3_weight = sum(item.weight for item in expected_report.positions[:3])
        structure_is_crowded = top3_weight >= 0.82 or any(item.weight >= 0.40 for item in expected_report.positions)

        dominant_theme_weak = _dominant_theme_is_weak(expected_report.positions, board_snapshots, market_snapshot)

        if key_data_missing:
            execution_summary = "关键实时字段缺失且会影响方向判断，按纪律只做计划不执行。"
        elif market_is_weak and dominant_theme_weak:
            execution_summary = "市场与主仓主题同时偏弱，今天新增风险敞口的胜率不够，不执行。"
        elif market_is_weak:
            execution_summary = "市场整体仍是 risk_off / 普跌结构，今天不放行新增风险动作。"
        elif structure_is_crowded and dominant_theme_weak:
            execution_summary = "组合已偏拥挤，主仓主题又未给出承接确认，不执行。"
        else:
            candidate_actions = _extract_candidate_actions(plan)
            if not candidate_actions:
                execution_summary = "当前没有通过约束筛选的新增动作，维持持有不动。"
            else:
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
        pending_orders=pending_orders,
        key_data_missing=key_data_missing,
    )
    invalidation_items = _build_invalidation_items(
        now=now,
        decision=decision,
        market_snapshot=market_snapshot,
        board_snapshots=board_snapshots,
    )

    if decision == "只做计划不执行":
        confidence = "高" if key_data_missing or now.hour >= 15 or (market_is_weak and dominant_theme_weak) else "中"

    return {
        "decision": decision,
        "confidence": confidence,
        "execution_summary": execution_summary,
        "latest_execute_time": latest_execute_time,
        "order_rows": order_rows,
        "evidence_items": evidence_items,
        "invalidation_items": invalidation_items,
        "used_generated_targets": used_generated_targets,
    }


def _render_trade_execution_markdown(context: dict[str, object]) -> str:
    lines: list[str] = []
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
        for item in expected_positions[: min(4, len(expected_positions))]:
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

    items.extend(_build_index_evidence(market_snapshot)[2:3])

    dominant = expected_report.positions[0] if expected_report.positions else None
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

    return items[:6]


def _build_invalidation_items(
    *,
    now: datetime,
    decision: str,
    market_snapshot: BroadMarketSnapshot,
    board_snapshots: dict[str, dict[str, object]],
) -> list[str]:
    data_time = _fmt_dt(now)
    items = [
        f"若当前时间到达 15:00 Asia/Shanghai 仍未完成当日有效申购判断，立即转为只做计划不执行。数据时间：{data_time}",
        f"若全市场上涨/下跌家数、两市成交额或主仓主题板块三者中任一关键字段失真或不可得，立即暂停今天全部操作。数据时间：{data_time}",
    ]
    if market_snapshot.market_flow is not None:
        items.append(
            f"若市场主力资金信号继续维持 {market_snapshot.market_flow.signal} 或进一步转弱，不执行新增风险动作。数据时间：{_signal_time(market_snapshot.market_flow, fallback=data_time)}"
        )
    if board_snapshots:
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


def _collect_board_snapshots(*, focus_funds: tuple[str, ...], focus_boards: tuple[str, ...]) -> dict[str, dict[str, object]]:
    client = EastmoneyBoardClient()
    snapshots: dict[str, dict[str, object]] = {}
    for fund_code in focus_funds:
        entry = get_theme_registry_entry(fund_code)
        if entry is None or not entry.board_code:
            continue
        try:
            snapshots[fund_code] = client.build_snapshot(entry.board_code, fund_code=fund_code)
        except Exception:
            continue
    for board_code in focus_boards:
        key = f"board:{board_code}"
        try:
            snapshots[key] = client.build_snapshot(board_code)
        except Exception:
            continue
    return snapshots


def _infer_focus_funds(positions, reports: list[PositionReport]) -> tuple[str, ...]:
    candidates = [item.fund_code for item in reports if get_theme_registry_entry(item.fund_code) and item.weight >= 0.08]
    if candidates:
        return tuple(candidates[:3])
    fallback = [item.fund_code for item in positions if get_theme_registry_entry(item.fund_code)]
    return tuple(fallback[:3])


def _extract_candidate_actions(plan: RebalancePlan | None) -> list[RebalanceAction]:
    if plan is None:
        return []
    return [
        item
        for item in plan.actions
        if not item.blocked and (item.buy_amount > 0 or item.sell_amount > 0)
    ]


def _dominant_theme_is_weak(
    reports: list[PositionReport],
    board_snapshots: dict[str, dict[str, object]],
    market_snapshot: BroadMarketSnapshot,
) -> bool:
    if not reports:
        return False
    dominant = reports[0]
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


def _normalize_codes(values: tuple[str, ...]) -> tuple[str, ...]:
    normalized: list[str] = []
    for value in values:
        digits = "".join(ch for ch in value if ch.isdigit())
        if digits:
            normalized.append(digits.zfill(6))
    return tuple(normalized)
