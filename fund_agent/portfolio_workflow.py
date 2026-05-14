from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from .analysis import PortfolioAnalyzer
from .datasource import EastmoneyClient
from .decision_engine import extend_suggestions_with_market_state
from .execution_rules import evaluate_execution_constraints
from .ledger import load_ledger
from .ledger_db import load_positions_from_db, load_target_profiles_from_db, load_transactions_from_db
from .market_snapshot import BroadMarketClient
from .market_state import load_market_state
from .models import (
    AdvisorReport,
    BroadMarketSnapshot,
    FundSnapshot,
    LedgerPosition,
    MarketState,
    PendingOrder,
    PortfolioReport,
    PortfolioState,
)
from .pending_orders import load_pending_orders
from .planning import build_rebalance_plan, rebuild_plan_with_actions
from .positions_state import build_portfolio_state
from .targets import load_target_profiles
from .transactions import load_transactions


def build_portfolio_report(
    *,
    positions: list[LedgerPosition],
    portfolio_source_path: str,
    snapshots: dict[str, FundSnapshot],
) -> PortfolioReport:
    return PortfolioAnalyzer().analyze(positions, snapshots, ledger_path=portfolio_source_path)


def load_portfolio_positions(*, ledger_path: str | None = None, db_path: str | None = None) -> tuple[list[LedgerPosition], str]:
    if bool(ledger_path) == bool(db_path):
        raise ValueError("provide exactly one of `ledger_path` or `db_path`")
    if ledger_path:
        resolved = str(Path(ledger_path).resolve())
        return load_ledger(ledger_path), resolved
    assert db_path is not None
    resolved = str(Path(db_path).resolve())
    return load_positions_from_db(db_path), resolved


def load_pending_orders_optional(path: str | None) -> tuple[list[PendingOrder], str | None]:
    if not path:
        return [], None
    resolved = str(Path(path).resolve())
    return load_pending_orders(path), resolved


def load_transactions_optional(path: str | None, *, db_path: str | None = None) -> tuple[list, str | None]:
    if path:
        resolved = str(Path(path).resolve())
        return load_transactions(path), resolved
    if db_path:
        return load_transactions_from_db(db_path), str(Path(db_path).resolve())
    return [], None


def load_targets_optional(path: str | None, *, db_path: str | None = None) -> tuple[list, str | None]:
    if path:
        resolved = str(Path(path).resolve())
        return load_target_profiles(path), resolved
    if db_path:
        return load_target_profiles_from_db(db_path), str(Path(db_path).resolve())
    return [], None


def load_market_state_optional(path: str | None) -> tuple[MarketState | None, str | None]:
    if not path:
        return None, None
    resolved = str(Path(path).resolve())
    return load_market_state(path), resolved


def positions_with_pending_orders(
    positions: list[LedgerPosition],
    orders: list[PendingOrder],
    snapshots: dict[str, FundSnapshot],
) -> list[LedgerPosition]:
    merged = {item.fund_code: item for item in positions}
    for order in orders:
        snapshot = snapshots[order.fund_code]
        estimated_nav = snapshot.active_nav
        estimated_shares = order.pending_buy_amount / estimated_nav if estimated_nav > 0 else 0.0
        existing = merged.get(order.fund_code)
        if existing is not None:
            merged[order.fund_code] = replace(
                existing,
                shares=existing.shares + estimated_shares,
                cost_amount=existing.cost_amount + order.pending_buy_amount,
                note=_merge_notes(existing.note, order.note),
            )
            continue
        merged[order.fund_code] = LedgerPosition(
            fund_code=order.fund_code,
            shares=estimated_shares,
            cost_amount=order.pending_buy_amount,
            platform=order.platform,
            fund_name=order.fund_name or snapshot.name,
            target_weight=None,
            manual_category="",
            note=_merge_notes("", order.note or "pending order only"),
        )
    return list(merged.values())


def run_portfolio_report(
    *,
    positions: list[LedgerPosition],
    portfolio_source_path: str,
    client: EastmoneyClient | None = None,
    analysis_mode: str = "full",
) -> PortfolioReport:
    active_client = client or EastmoneyClient()
    snapshots = active_client.fetch_snapshots([item.fund_code for item in positions], fast=analysis_mode == "fast")
    return build_portfolio_report(
        positions=positions,
        portfolio_source_path=portfolio_source_path,
        snapshots=snapshots,
    )


def prepare_analysis_context(
    *,
    ledger_path: str | None = None,
    db_path: str | None = None,
    pending_orders_path: str | None = None,
    transactions_path: str | None = None,
    targets_path: str | None = None,
    target_style: str = "aggressive",
    analysis_mode: str = "full",
    include_market_snapshot: bool = False,
) -> tuple[PortfolioState, dict[str, FundSnapshot], BroadMarketSnapshot | None, str | None, str | None, str | None]:
    state, pending_orders_resolved, transactions_source, target_source = build_portfolio_state_from_inputs(
        ledger_path=ledger_path,
        db_path=db_path,
        pending_orders_path=pending_orders_path,
        transactions_path=transactions_path,
        targets_path=targets_path,
        target_style=target_style,
    )
    client = EastmoneyClient()
    codes = sorted({item.fund_code for item in state.positions}.union(item.fund_code for item in state.pending_orders))
    snapshots = client.fetch_snapshots(codes, fast=analysis_mode == "fast")
    market_snapshot = BroadMarketClient().fetch_snapshot() if include_market_snapshot else None
    return (
        state,
        snapshots,
        market_snapshot,
        pending_orders_resolved,
        transactions_source,
        target_source,
    )


def build_portfolio_state_from_inputs(
    *,
    ledger_path: str | None = None,
    db_path: str | None = None,
    pending_orders_path: str | None = None,
    transactions_path: str | None = None,
    targets_path: str | None = None,
    target_style: str = "aggressive",
) -> tuple[PortfolioState, str | None, str | None, str | None]:
    positions, source_path = load_portfolio_positions(ledger_path=ledger_path, db_path=db_path)
    pending_orders, pending_orders_resolved = load_pending_orders_optional(pending_orders_path)
    transactions, transactions_source = load_transactions_optional(transactions_path, db_path=db_path)
    targets, target_source = load_targets_optional(targets_path, db_path=db_path)
    state = build_portfolio_state(
        source_path=source_path,
        positions=positions,
        pending_orders=pending_orders,
        transactions=transactions,
        target_profiles=targets,
        target_style=target_style,
    )
    return state, pending_orders_resolved, transactions_source, target_source


def build_advisor_report(
    *,
    ledger_path: str | None = None,
    db_path: str | None = None,
    pending_orders_path: str | None = None,
    transactions_path: str | None = None,
    targets_path: str | None = None,
    market_state_path: str | None = None,
    target_style: str = "aggressive",
    min_trade: float = 10.0,
    allow_sell: bool = False,
    analysis_mode: str = "full",
    preloaded_state: PortfolioState | None = None,
    preloaded_snapshots: dict[str, FundSnapshot] | None = None,
    preloaded_confirmed_report: PortfolioReport | None = None,
    preloaded_market_snapshot: BroadMarketSnapshot | None = None,
) -> AdvisorReport:
    transactions_source: str | None = None
    if preloaded_state is None:
        state, pending_orders_resolved, _transactions_source, target_source = build_portfolio_state_from_inputs(
            ledger_path=ledger_path,
            db_path=db_path,
            pending_orders_path=pending_orders_path,
            transactions_path=transactions_path,
            targets_path=targets_path,
            target_style=target_style,
        )
        transactions_source = _transactions_source
    else:
        state = preloaded_state
        pending_orders_resolved = str(Path(pending_orders_path).resolve()) if pending_orders_path else None
        if targets_path:
            target_source = str(Path(targets_path).resolve())
        elif db_path and state.target_profiles:
            target_source = str(Path(db_path).resolve())
        else:
            target_source = None
        if transactions_path:
            transactions_source = str(Path(transactions_path).resolve())
        elif db_path and state.transactions:
            transactions_source = str(Path(db_path).resolve())
    market_state, market_state_resolved = load_market_state_optional(market_state_path)
    market_snapshot = preloaded_market_snapshot or BroadMarketClient().fetch_snapshot()

    if preloaded_snapshots is None:
        client = EastmoneyClient()
        codes = sorted({item.fund_code for item in state.positions}.union(item.fund_code for item in state.pending_orders))
        snapshots = client.fetch_snapshots(codes, fast=analysis_mode == "fast")
    else:
        snapshots = preloaded_snapshots

    if preloaded_confirmed_report is None:
        confirmed_report = build_portfolio_report(
            positions=state.positions,
            portfolio_source_path=state.source_path,
            snapshots=snapshots,
        )
    else:
        confirmed_report = preloaded_confirmed_report
    confirmed_report.suggestions = extend_suggestions_with_market_state(confirmed_report, market_state)

    if state.pending_orders:
        expected_positions = positions_with_pending_orders(state.positions, state.pending_orders, snapshots)
        expected_report = build_portfolio_report(
            positions=expected_positions,
            portfolio_source_path=state.source_path,
            snapshots=snapshots,
        )
        expected_report.suggestions = extend_suggestions_with_market_state(expected_report, market_state)
    else:
        expected_report = confirmed_report

    warnings = list(state.warnings)
    expected_rebalance_plan = None
    execution_warnings: list[str] = []
    if any(item.target_weight is not None and item.target_weight > 0 for item in expected_report.positions):
        base_plan = build_rebalance_plan(
            expected_report,
            new_cash=0.0,
            allow_sell=allow_sell,
            min_trade=min_trade,
        )
        constrained_actions, execution_warnings = evaluate_execution_constraints(
            actions=base_plan.actions,
            reports=expected_report.positions,
            pending_orders=state.pending_orders,
            transactions=state.transactions,
            target_profiles=state.target_profiles,
            market_state=market_state,
        )
        expected_rebalance_plan = rebuild_plan_with_actions(
            base_plan,
            constrained_actions,
            summary_extra=[f"execution_warnings={len(execution_warnings)}"] if execution_warnings else None,
        )
    else:
        warnings.append("expected structure has no target_weight configuration; rebalance plan skipped")

    blocked_count = 0
    actionable_buy_count = 0
    actionable_sell_count = 0
    if expected_rebalance_plan is not None:
        blocked_count = sum(1 for item in expected_rebalance_plan.actions if item.blocked)
        actionable_buy_count = sum(1 for item in expected_rebalance_plan.actions if item.buy_amount > 0)
        actionable_sell_count = sum(1 for item in expected_rebalance_plan.actions if item.sell_amount > 0)

    target_codes = {item.fund_code for item in state.target_profiles}
    missing_target_codes = [item.fund_code for item in state.positions if item.fund_code not in target_codes]
    diagnostics = {
        "analysis_mode": analysis_mode,
        "position_count": len(state.positions),
        "pending_order_count": len(state.pending_orders),
        "transaction_count": len(state.transactions),
        "target_count": len(state.target_profiles),
        "missing_target_codes": missing_target_codes,
        "market_state_attached": market_state is not None,
        "execution_warning_count": len(execution_warnings),
        "warning_count": len(warnings),
        "blocked_action_count": blocked_count,
        "actionable_buy_count": actionable_buy_count,
        "actionable_sell_count": actionable_sell_count,
        "market_snapshot_warning_count": len(market_snapshot.warnings),
        "market_breadth_available": market_snapshot.breadth is not None,
        "market_amount_vs_5d_pct": market_snapshot.amount_vs_5d_pct,
        "market_flow_signal": market_snapshot.market_flow.signal if market_snapshot.market_flow is not None else None,
        "market_flow_trade_date": market_snapshot.market_flow.trade_date if market_snapshot.market_flow is not None else None,
        "theme_context_count": len(market_snapshot.theme_contexts),
        "theme_signals": {
            fund_code: {
                "theme_name": context.theme_name,
                "concept_signal": context.concept_flow.signal if context.concept_flow is not None else None,
                "industry_signal": context.industry_flow.signal if context.industry_flow is not None else None,
                "market_signal": context.market_flow.signal if context.market_flow is not None else None,
                "warnings": list(context.warnings),
            }
            for fund_code, context in market_snapshot.theme_contexts.items()
        },
    }

    return AdvisorReport(
        generated_at=confirmed_report.generated_at,
        portfolio_source_path=state.source_path,
        pending_orders_path=pending_orders_resolved,
        target_source_path=target_source,
        transactions_source_path=transactions_source,
        market_state_path=market_state_resolved,
        target_style=target_style,
        analysis_mode=analysis_mode,
        pending_buy_total=sum(item.pending_buy_amount for item in state.pending_orders),
        confirmed_report=confirmed_report,
        expected_report=expected_report,
        pending_orders=state.pending_orders,
        target_profiles=state.target_profiles,
        market_state=market_state,
        market_snapshot=market_snapshot,
        expected_rebalance_plan=expected_rebalance_plan,
        execution_warnings=execution_warnings,
        warnings=warnings,
        diagnostics=diagnostics,
    )


def write_session_summary(
    *,
    output_dir: str | Path,
    payload: dict[str, object],
) -> Path:
    target_dir = Path(output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    summary_path = target_dir / "session_summary.json"
    summary_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary_path


def _merge_notes(left: str, right: str) -> str:
    values = [item.strip() for item in (left, right) if item and item.strip()]
    return " | ".join(values)
