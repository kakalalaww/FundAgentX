from __future__ import annotations

from datetime import date

from .models import MarketState, PendingOrder, PositionReport, RebalanceAction, TargetProfile, TransactionRecord


def evaluate_execution_constraints(
    *,
    actions: list[RebalanceAction],
    reports: list[PositionReport],
    pending_orders: list[PendingOrder],
    transactions: list[TransactionRecord],
    target_profiles: list[TargetProfile],
    market_state: MarketState | None,
    today: date | None = None,
) -> tuple[list[RebalanceAction], list[str]]:
    current_date = today or date.today()
    pending_by_code = {item.fund_code for item in pending_orders}
    profile_map = {item.fund_code: item for item in target_profiles}
    report_map = {item.fund_code: item for item in reports}
    warnings: list[str] = []
    updated: list[RebalanceAction] = []

    for action in actions:
        blocked = False
        reasons: list[str] = []
        profile = profile_map.get(action.fund_code)
        report = report_map.get(action.fund_code)

        if action.buy_amount > 0 and action.fund_code in pending_by_code:
            blocked = True
            reasons.append("pending buy exists")

        if action.buy_amount > 0 and profile and not profile.allow_incremental_buy:
            blocked = True
            reasons.append("target profile disables incremental buys")

        if action.sell_amount > 0 and profile and not profile.allow_trim:
            blocked = True
            reasons.append("target profile disables trimming")

        if action.buy_amount > 0 and profile:
            last_buy = _find_last_trade_date(
                transactions,
                fund_code=action.fund_code,
                trade_type="buy",
                status="confirmed",
            )
            if last_buy is not None and (current_date - last_buy).days < profile.cooldown_days:
                blocked = True
                reasons.append(f"cooldown active ({profile.cooldown_days}d)")

        if action.buy_amount > 0 and market_state and profile and profile.theme:
            theme_strength = market_state.theme_strength_map.get(profile.theme)
            if theme_strength is not None and theme_strength < 0:
                blocked = True
                reasons.append("theme strength is negative")

        if action.buy_amount > 0 and market_state and market_state.risk_bias == "defensive":
            if report and report.fund_type not in {"债券", "货币", "REITs", "黄金", "商品"}:
                reasons.append("defensive market bias")

        if action.sell_amount > 0 and report and report.pnl_pct > 0 and market_state:
            if market_state.primary_theme and profile and profile.theme == market_state.primary_theme:
                reasons.append("primary theme intact; prefer partial trim only")

        blocked_reason = "; ".join(reasons)
        if blocked:
            warnings.append(f"{action.fund_code} blocked: {blocked_reason}")
            updated.append(
                RebalanceAction(
                    fund_code=action.fund_code,
                    fund_name=action.fund_name,
                    current_weight=action.current_weight,
                    target_weight=action.target_weight,
                    current_value=action.current_value,
                    target_value=action.target_value,
                    gap_value=action.gap_value,
                    buy_amount=0.0 if action.buy_amount > 0 else action.buy_amount,
                    sell_amount=0.0 if action.sell_amount > 0 else action.sell_amount,
                    drift=action.drift,
                    note=action.note,
                    blocked=True,
                    blocked_reason=blocked_reason,
                )
            )
            continue

        updated.append(
            RebalanceAction(
                fund_code=action.fund_code,
                fund_name=action.fund_name,
                current_weight=action.current_weight,
                target_weight=action.target_weight,
                current_value=action.current_value,
                target_value=action.target_value,
                gap_value=action.gap_value,
                buy_amount=action.buy_amount,
                sell_amount=action.sell_amount,
                drift=action.drift,
                note=action.note,
                blocked=bool(reasons),
                blocked_reason=blocked_reason,
            )
        )
    return updated, warnings


def _find_last_trade_date(
    transactions: list[TransactionRecord],
    *,
    fund_code: str,
    trade_type: str,
    status: str,
) -> date | None:
    dates = [
        item.trade_date
        for item in transactions
        if item.fund_code == fund_code and item.trade_type == trade_type and item.status == status
    ]
    return max(dates) if dates else None
