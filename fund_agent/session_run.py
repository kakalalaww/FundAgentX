from __future__ import annotations

from datetime import datetime
from pathlib import Path

from .briefing import build_briefing_enhancement, render_daily_briefing
from .datasource import EastmoneyClient
from .market_snapshot import BroadMarketClient, market_snapshot_to_dict
from .planning import build_rebalance_plan
from .portfolio_workflow import build_advisor_report, build_portfolio_report, build_portfolio_state_from_inputs, write_session_summary
from .reporting import write_advisor_report, write_briefing_report, write_markdown_report, write_rebalance_report
from .models import SessionArtifacts


def run_session(
    *,
    output_dir: str | Path,
    ledger_path: str | None = None,
    db_path: str | None = None,
    pending_orders_path: str | None = None,
    transactions_path: str | None = None,
    targets_path: str | None = None,
    market_state_path: str | None = None,
    target_style: str = "aggressive",
    mode: str = "close",
    with_briefing: bool = True,
    with_advisor: bool = True,
    with_rebalance: bool = True,
    allow_sell: bool = False,
    min_trade: float = 10.0,
    analysis_mode: str = "full",
    total_plan_amount: float | None = None,
    available_cash: float | None = None,
    state_db_path: str | None = None,
) -> SessionArtifacts:
    started_at = datetime.now()
    target_dir = Path(output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    state, _pending_path, _tx_source, _target_source = build_portfolio_state_from_inputs(
        ledger_path=ledger_path,
        db_path=db_path,
        pending_orders_path=pending_orders_path,
        transactions_path=transactions_path,
        targets_path=targets_path,
        target_style=target_style,
    )
    client = EastmoneyClient()
    snapshot_codes = sorted({item.fund_code for item in state.positions}.union(item.fund_code for item in state.pending_orders))
    snapshots = client.fetch_snapshots(snapshot_codes, fast=analysis_mode == "fast")
    market_snapshot = BroadMarketClient().fetch_snapshot()

    portfolio_report = build_portfolio_report(
        positions=state.positions,
        portfolio_source_path=state.source_path,
        snapshots=snapshots,
    )
    portfolio_report_path = write_markdown_report(portfolio_report, target_dir)

    advisor_report_path = None
    rebalance_report_path = None
    briefing_report_path = None
    advisor_report = None

    if with_advisor:
        advisor_report = build_advisor_report(
            ledger_path=ledger_path,
            db_path=db_path,
            pending_orders_path=pending_orders_path,
            transactions_path=transactions_path,
            targets_path=targets_path,
            market_state_path=market_state_path,
            target_style=target_style,
            min_trade=min_trade,
            allow_sell=allow_sell,
            analysis_mode=analysis_mode,
            preloaded_state=state,
            preloaded_snapshots=snapshots,
            preloaded_confirmed_report=portfolio_report,
            preloaded_market_snapshot=market_snapshot,
        )
        advisor_report_path = str(write_advisor_report(advisor_report, target_dir))
        if with_rebalance and advisor_report.expected_rebalance_plan is not None:
            rebalance_report_path = str(write_rebalance_report(advisor_report.expected_rebalance_plan, target_dir))
    elif with_rebalance and any(item.target_weight is not None and item.target_weight > 0 for item in portfolio_report.positions):
        plan = build_rebalance_plan(
            portfolio_report,
            new_cash=0.0,
            allow_sell=allow_sell,
            min_trade=min_trade,
        )
        rebalance_report_path = str(write_rebalance_report(plan, target_dir))

    if with_briefing:
        enhancement = build_briefing_enhancement(
            state.positions,
            snapshots,
            pending_orders=state.pending_orders,
            target_profiles=state.target_profiles,
            total_plan_amount=total_plan_amount,
            available_cash=available_cash,
            state_db_path=state_db_path or db_path,
        )
        markdown = render_daily_briefing(
            state.positions,
            snapshots,
            source_name="东方财富 fundgz / pingzhongdata / fundf10",
            market_snapshot=market_snapshot,
            enhancement=enhancement,
        )
        briefing_report_path = str(write_briefing_report(markdown, target_dir))

    completed_at = datetime.now()
    elapsed_ms = int((completed_at - started_at).total_seconds() * 1000)
    blocked_action_count = 0
    actionable_buy_count = 0
    actionable_sell_count = 0
    execution_warning_count = 0
    if advisor_report is not None:
        blocked_action_count = int(advisor_report.diagnostics.get("blocked_action_count", 0))
        actionable_buy_count = int(advisor_report.diagnostics.get("actionable_buy_count", 0))
        actionable_sell_count = int(advisor_report.diagnostics.get("actionable_sell_count", 0))
        execution_warning_count = len(advisor_report.execution_warnings)

    summary_path = write_session_summary(
        output_dir=target_dir,
        payload={
            "mode": mode,
            "analysis_mode": analysis_mode,
            "started_at": started_at.isoformat(sep=" "),
            "completed_at": completed_at.isoformat(sep=" "),
            "elapsed_ms": elapsed_ms,
            "source_path": state.source_path,
            "target_style": target_style,
            "positions": len(state.positions),
            "pending_orders": len(state.pending_orders),
            "transactions": len(state.transactions),
            "targets": len(state.target_profiles),
            "snapshot_count": len(snapshots),
            "market_snapshot": market_snapshot_to_dict(market_snapshot),
            "blocked_action_count": blocked_action_count,
            "actionable_buy_count": actionable_buy_count,
            "actionable_sell_count": actionable_sell_count,
            "execution_warning_count": execution_warning_count,
            "artifacts": {
                "portfolio_report_path": str(portfolio_report_path),
                "advisor_report_path": advisor_report_path,
                "briefing_report_path": briefing_report_path,
                "rebalance_report_path": rebalance_report_path,
            },
            "warnings": state.warnings,
            "diagnostics": advisor_report.diagnostics if advisor_report is not None else {},
        },
    )
    return SessionArtifacts(
        summary_path=str(summary_path),
        advisor_report_path=advisor_report_path,
        portfolio_report_path=str(portfolio_report_path),
        briefing_report_path=briefing_report_path,
        rebalance_report_path=rebalance_report_path,
    )
