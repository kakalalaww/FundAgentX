from __future__ import annotations

from dataclasses import replace

from .models import LedgerPosition, PendingOrder, PortfolioState, TargetProfile, TransactionRecord


def rebuild_positions_from_transactions(records: list[TransactionRecord]) -> list[LedgerPosition]:
    states: dict[str, dict[str, object]] = {}
    for record in sorted(records, key=lambda item: (item.trade_date, item.confirm_date or item.trade_date)):
        if record.status != "confirmed":
            continue
        state = states.setdefault(
            record.fund_code,
            {
                "fund_code": record.fund_code,
                "shares": 0.0,
                "cost_amount": 0.0,
                "platform": record.platform,
                "fund_name": record.fund_name,
                "note": [],
            },
        )
        if record.trade_type in {"buy", "transfer_in"}:
            if record.shares is not None:
                state["shares"] = float(state["shares"]) + record.shares
            elif record.nav:
                state["shares"] = float(state["shares"]) + record.amount / record.nav
            state["cost_amount"] = float(state["cost_amount"]) + record.amount + record.fee
        elif record.trade_type in {"sell", "transfer_out"}:
            if record.shares is not None:
                state["shares"] = max(0.0, float(state["shares"]) - record.shares)
            if record.nav and record.shares is not None:
                reduction = min(float(state["cost_amount"]), record.nav * record.shares)
                state["cost_amount"] = max(0.0, float(state["cost_amount"]) - reduction)
        elif record.trade_type == "dividend":
            state["cost_amount"] = max(0.0, float(state["cost_amount"]) - record.amount)
        if record.note:
            state["note"].append(record.note)

    positions: list[LedgerPosition] = []
    for state in states.values():
        shares = float(state["shares"])
        cost_amount = float(state["cost_amount"])
        if shares <= 0 or cost_amount <= 0:
            continue
        positions.append(
            LedgerPosition(
                fund_code=str(state["fund_code"]),
                shares=shares,
                cost_amount=cost_amount,
                platform=str(state["platform"] or "alipay"),
                fund_name=str(state["fund_name"] or ""),
                note=" | ".join(state["note"]) if state["note"] else "rebuilt_from_transactions",
            )
        )
    positions.sort(key=lambda item: item.fund_code)
    return positions


def apply_target_profiles(
    positions: list[LedgerPosition],
    profiles: list[TargetProfile],
    *,
    style: str,
) -> tuple[list[LedgerPosition], list[str]]:
    profile_map = {item.fund_code: item for item in profiles}
    warnings: list[str] = []
    updated: list[LedgerPosition] = []
    for position in positions:
        profile = profile_map.get(position.fund_code)
        if profile is None:
            warnings.append(f"{position.fund_code} missing target profile")
            updated.append(position)
            continue
        target_weight = profile.resolve_weight(style)
        if target_weight is None:
            warnings.append(f"{position.fund_code} missing `{style}` target weight")
        updated.append(
            replace(
                position,
                target_weight=target_weight,
                manual_category=position.manual_category or profile.category,
                note=_merge_notes(position.note, profile.note),
            )
        )
    return updated, warnings


def build_portfolio_state(
    *,
    source_path: str,
    positions: list[LedgerPosition],
    pending_orders: list[PendingOrder],
    transactions: list[TransactionRecord],
    target_profiles: list[TargetProfile],
    target_style: str,
) -> PortfolioState:
    warnings: list[str] = []
    effective_positions = positions
    if transactions:
        rebuilt = rebuild_positions_from_transactions(transactions)
        if rebuilt:
            effective_positions = rebuilt
        else:
            warnings.append("transaction records were provided but no confirmed positions could be rebuilt")
    if target_profiles:
        effective_positions, target_warnings = apply_target_profiles(
            effective_positions,
            target_profiles,
            style=target_style,
        )
        warnings.extend(target_warnings)
    return PortfolioState(
        source_path=source_path,
        positions=effective_positions,
        pending_orders=pending_orders,
        transactions=transactions,
        target_profiles=target_profiles,
        target_style=target_style,
        warnings=warnings,
    )


def _merge_notes(left: str, right: str) -> str:
    values = [item.strip() for item in (left, right) if item and item.strip()]
    return " | ".join(values)
