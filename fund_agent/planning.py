from __future__ import annotations

from datetime import datetime

from .models import PortfolioReport, RebalanceAction, RebalancePlan


def build_rebalance_plan(
    report: PortfolioReport,
    *,
    new_cash: float = 0.0,
    allow_sell: bool = False,
    min_trade: float = 1.0,
) -> RebalancePlan:
    if min_trade < 0:
        raise ValueError("min_trade must be >= 0")

    target_positions = [item for item in report.positions if item.target_weight is not None and item.target_weight > 0]
    if not target_positions:
        raise ValueError("rebalance requires target_weight on at least one holding")

    raw_target_sum = sum(item.target_weight or 0.0 for item in target_positions)
    if raw_target_sum <= 0:
        raise ValueError("sum of target_weight must be > 0")

    normalized_targets = {
        item.fund_code: (item.target_weight or 0.0) / raw_target_sum for item in target_positions
    }

    portfolio_value = report.total_value
    effective_new_cash = max(new_cash, 0.0)
    target_base_value = portfolio_value + effective_new_cash
    actions: list[RebalanceAction] = []

    if allow_sell:
        for item in report.positions:
            if item.fund_code not in normalized_targets:
                continue
            target_weight = normalized_targets[item.fund_code]
            target_value = target_weight * target_base_value
            gap_value = target_value - item.current_value
            buy_amount = gap_value if gap_value >= min_trade else 0.0
            sell_amount = -gap_value if gap_value <= -min_trade else 0.0
            note = "buy" if buy_amount else "sell" if sell_amount else "hold"
            actions.append(
                RebalanceAction(
                    fund_code=item.fund_code,
                    fund_name=item.fund_name,
                    current_weight=item.weight,
                    target_weight=target_weight,
                    current_value=item.current_value,
                    target_value=target_value,
                    gap_value=gap_value,
                    buy_amount=buy_amount,
                    sell_amount=sell_amount,
                    drift=item.weight - target_weight,
                    note=note,
                )
            )
        actions.sort(key=lambda item: abs(item.gap_value), reverse=True)
        summary = _build_rebalance_summary(report, actions, effective_new_cash, allow_sell)
        return RebalancePlan(
            generated_at=datetime.now(),
            ledger_path=report.ledger_path,
            total_value=portfolio_value,
            new_cash=new_cash,
            allow_sell=allow_sell,
            actions=actions,
            summary=summary,
        )

    underweights: list[tuple[str, float]] = []
    for item in report.positions:
        if item.fund_code not in normalized_targets:
            continue
        target_weight = normalized_targets[item.fund_code]
        target_value = target_weight * target_base_value
        gap_value = target_value - item.current_value
        if gap_value > 0:
            underweights.append((item.fund_code, gap_value))

    total_underweight = sum(gap for _, gap in underweights)
    allocation_map: dict[str, float] = {}
    if new_cash > 0 and total_underweight > 0:
        for code, gap in underweights:
            allocation_map[code] = min(gap, new_cash * gap / total_underweight)

    for item in report.positions:
        if item.fund_code not in normalized_targets:
            continue
        target_weight = normalized_targets[item.fund_code]
        target_value = target_weight * target_base_value
        gap_value = target_value - item.current_value
        buy_amount = allocation_map.get(item.fund_code, 0.0)
        drift = item.weight - target_weight
        if gap_value > min_trade and drift > 0:
            note = "currently overweight, but can still absorb new cash"
        elif gap_value > min_trade:
            note = "underweight"
        elif gap_value < -min_trade:
            note = "overweight, trim only if you allow sells"
        else:
            note = "near target"
        if gap_value > min_trade and new_cash <= 0:
            note = "underweight, no new cash"
        actions.append(
            RebalanceAction(
                fund_code=item.fund_code,
                fund_name=item.fund_name,
                current_weight=item.weight,
                target_weight=target_weight,
                current_value=item.current_value,
                target_value=target_value,
                gap_value=gap_value,
                buy_amount=buy_amount if buy_amount >= min_trade else 0.0,
                sell_amount=0.0,
                drift=drift,
                note=note,
            )
        )

    actions.sort(key=lambda item: abs(item.drift), reverse=True)
    summary = _build_rebalance_summary(report, actions, new_cash, allow_sell)
    return RebalancePlan(
        generated_at=datetime.now(),
        ledger_path=report.ledger_path,
        total_value=portfolio_value,
        new_cash=new_cash,
        allow_sell=allow_sell,
        actions=actions,
        summary=summary,
    )


def rebuild_plan_with_actions(plan: RebalancePlan, actions: list[RebalanceAction], summary_extra: list[str] | None = None) -> RebalancePlan:
    summary = list(plan.summary)
    if summary_extra:
        summary.extend(summary_extra)
    return RebalancePlan(
        generated_at=plan.generated_at,
        ledger_path=plan.ledger_path,
        total_value=plan.total_value,
        new_cash=plan.new_cash,
        allow_sell=plan.allow_sell,
        actions=actions,
        summary=summary,
    )


def _build_rebalance_summary(
    report: PortfolioReport,
    actions: list[RebalanceAction],
    new_cash: float,
    allow_sell: bool,
) -> list[str]:
    summary = [
        f"当前组合估算市值 {report.total_value:.2f}，本次规划新增资金 {new_cash:.2f}。",
    ]
    biggest_drift = max(actions, key=lambda item: abs(item.drift), default=None)
    if biggest_drift is not None:
        summary.append(
            f"偏离最大的基金是 {biggest_drift.fund_name}({biggest_drift.fund_code})，"
            f"当前 {biggest_drift.current_weight:.2%}，目标 {biggest_drift.target_weight:.2%}。"
        )
    if not allow_sell:
        summary.append("当前是只用新增资金修正偏离，不主动给出卖出指令。")
        buy_total = sum(item.buy_amount for item in actions)
        if new_cash >= report.total_value:
            summary.append("新增资金接近或超过现有仓位时，部分当前超配基金也可能继续吸收资金，这是扩表后的结果。")
        if new_cash > buy_total:
            summary.append(f"按当前偏离分配后，仍有 {new_cash - buy_total:.2f} 资金未使用。")
    else:
        sell_total = sum(item.sell_amount for item in actions)
        buy_total = sum(item.buy_amount for item in actions)
        summary.append(f"允许卖出模式下，计划卖出 {sell_total:.2f}，买入 {buy_total:.2f}。")
    return summary
