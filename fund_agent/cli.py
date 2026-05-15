from __future__ import annotations

import argparse
import json
from datetime import date
from datetime import datetime
from pathlib import Path

import requests

from .board_watch import EastmoneyBoardClient, format_board_snapshot
from .briefing import build_briefing_enhancement, render_daily_briefing
from .datasource import EastmoneyClient
from .doctor import format_doctor_text, run_doctor
from .ledger import load_ledger
from .ledger_db import (
    export_db_to_csv,
    get_db_stats,
    import_csv_to_db,
    import_targets_to_db,
    import_transactions_to_db,
    init_ledger_db,
    insert_execution_review,
    load_signal_states_from_db,
    load_positions_from_db,
    upsert_execution_run,
)
from .market_snapshot import BroadMarketClient, format_market_snapshot, market_snapshot_to_dict, write_market_snapshot
from .market_state import write_market_state
from .models import MarketState
from .models import ExecutionReviewRecord
from .ocr_import import import_ocr_draft_csv, write_ocr_normalized_ledger
from .planning import build_rebalance_plan
from .portfolio_workflow import (
    build_advisor_report,
    build_portfolio_report,
    build_portfolio_state_from_inputs,
    load_portfolio_positions,
    prepare_analysis_context,
)
from .reporting import write_advisor_report, write_briefing_report, write_markdown_report, write_rebalance_report
from .session_run import run_session
from .targets import (
    generate_target_profiles_from_ledger,
    load_target_profiles,
    validate_target_profiles,
    write_target_profiles,
)
from .trade_execution import (
    TradeExecutionConfig,
    build_execution_run_record,
    persist_trade_execution_result,
    resolve_default_input_path,
    run_trade_execution,
)
from .transactions import write_transactions_template
from .tushare_private import check_tushare_connection
from .tushare_probe import format_tushare_probe_report, run_tushare_capability_probe
from .workspace_map import build_workspace_map, format_workspace_map_text
from .xalpha_bridge import detect_xalpha


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Local-first fund analysis agent")
    subparsers = parser.add_subparsers(dest="command", required=True)

    diagnose = subparsers.add_parser("diagnose", help="analyze a portfolio ledger")
    _add_portfolio_source_args(diagnose)
    _add_analysis_mode_arg(diagnose)
    diagnose.add_argument("--output-dir", default="reports", help="report output directory")

    doctor = subparsers.add_parser("doctor", help="check runtime, skills, and optional integrations")
    doctor.add_argument("--live", action="store_true", help="perform live network checks")
    doctor.add_argument("--json", action="store_true", help="print JSON instead of formatted text")

    workspace_map = subparsers.add_parser("workspace-map", help="print the canonical workspace tool/data routing map")
    workspace_map.add_argument("--json", action="store_true", help="print JSON instead of formatted text")

    validate = subparsers.add_parser("validate-ledger", help="validate a holdings ledger")
    validate.add_argument("--ledger", required=True, help="path to holdings csv")

    rebalance = subparsers.add_parser("rebalance", help="plan target-weight rebalance actions")
    _add_portfolio_source_args(rebalance)
    _add_analysis_mode_arg(rebalance)
    rebalance.add_argument("--targets", help="path to target profiles csv")
    rebalance.add_argument("--target-style", choices=("aggressive", "balanced"), default="aggressive")
    rebalance.add_argument("--new-cash", type=float, default=0.0, help="new cash to deploy")
    rebalance.add_argument("--allow-sell", action="store_true", help="allow sell recommendations")
    rebalance.add_argument("--min-trade", type=float, default=10.0, help="ignore smaller trade suggestions")
    rebalance.add_argument("--output-dir", default="reports", help="report output directory")

    briefing = subparsers.add_parser("briefing", help="generate a daily portfolio briefing")
    _add_portfolio_source_args(briefing)
    _add_analysis_mode_arg(briefing)
    briefing.add_argument("--pending-orders", help="path to pending orders csv")
    briefing.add_argument("--transactions", help="path to transaction csv")
    briefing.add_argument("--targets", help="path to target profiles csv")
    briefing.add_argument("--target-style", choices=("aggressive", "balanced"), default="aggressive")
    briefing.add_argument("--total-plan-amount", type=float, help="total planned capital for cash reserve modeling")
    briefing.add_argument("--available-cash", type=float, help="currently available cash before pending orders")
    briefing.add_argument("--state-db", help="sqlite state db for signal-state persistence")
    briefing.add_argument("--output-dir", default="reports", help="report output directory")

    advisor = subparsers.add_parser("advisor", help="generate a unified portfolio + pending-order advisor report")
    _add_portfolio_source_args(advisor)
    _add_analysis_mode_arg(advisor)
    advisor.add_argument("--pending-orders", help="path to pending orders csv")
    advisor.add_argument("--transactions", help="path to transaction csv")
    advisor.add_argument("--targets", help="path to target profiles csv")
    advisor.add_argument("--market-state", help="path to market-state json")
    advisor.add_argument("--target-style", choices=("aggressive", "balanced"), default="aggressive")
    advisor.add_argument("--allow-sell", action="store_true", help="allow sell recommendations in expected-state planning")
    advisor.add_argument("--min-trade", type=float, default=10.0, help="ignore smaller trade suggestions")
    advisor.add_argument("--output-dir", default="reports", help="report output directory")

    trade_execution = subparsers.add_parser("trade-execution", help="generate strict tail-close execution instructions")
    _add_portfolio_source_args(trade_execution)
    _add_analysis_mode_arg(trade_execution)
    trade_execution.add_argument("--pending-orders", help="path to pending orders csv")
    trade_execution.add_argument("--targets", help="path to target profiles csv")
    trade_execution.add_argument("--transactions", help="path to transaction csv")
    trade_execution.add_argument("--target-style", choices=("aggressive", "balanced"), default="aggressive")
    trade_execution.add_argument("--new-cash", type=float, default=2000.0, help="max new cash for this execution pass")
    trade_execution.add_argument("--total-plan-amount", type=float, help="total planned capital for cash reserve modeling")
    trade_execution.add_argument("--available-cash", type=float, help="currently available cash before pending orders")
    trade_execution.add_argument("--state-db", help="sqlite state db for signal-state persistence")
    trade_execution.add_argument("--allow-sell", action="store_true", help="allow sell recommendations")
    trade_execution.add_argument("--min-trade", type=float, default=10.0, help="ignore smaller trade suggestions")
    trade_execution.add_argument("--simulate-time", help="simulate current Asia/Shanghai time like 14:52")
    trade_execution.add_argument("--focus-funds", help="comma-separated focus fund codes")
    trade_execution.add_argument("--focus-boards", help="comma-separated focus board codes")
    trade_execution.add_argument("--market-snapshot", help="path to pre-fetched market snapshot json")
    trade_execution.add_argument("--output-dir", default="reports", help="report output directory")
    trade_execution.add_argument("--write-db", help="optional sqlite db path to persist execution run metadata")

    fund = subparsers.add_parser("fund", help="inspect a single fund snapshot")
    fund.add_argument("--code", required=True, help="6-digit fund code")

    theme_board = subparsers.add_parser("theme-board", help="inspect an Eastmoney industry/theme board snapshot")
    theme_board.add_argument("--board", required=True, help="board code like BK0457 or exact Eastmoney board name")
    theme_board.add_argument("--fund-code", help="optional fund code to map board moves back to a held fund")
    theme_board.add_argument("--json", action="store_true", help="print JSON instead of formatted text")

    tushare_check = subparsers.add_parser("tushare-check", help="verify the private Tushare endpoint wiring")
    tushare_check.add_argument("--ts-code", default="000001.SZ", help="security code for pro_bar test")
    tushare_check.add_argument("--index-limit", type=int, default=5, help="row count for index_basic sample")
    tushare_check.add_argument("--bar-limit", type=int, default=3, help="row count for pro_bar sample")
    tushare_check.add_argument("--json", action="store_true", help="print JSON instead of formatted text")

    tushare_probe = subparsers.add_parser("tushare-probe", help="probe practical Tushare capability coverage")
    tushare_probe.add_argument("--json", action="store_true", help="print JSON instead of formatted text")

    ledger_db = subparsers.add_parser("ledger-db", help="manage sqlite ledger workflow")
    ledger_db_sub = ledger_db.add_subparsers(dest="db_command", required=True)
    db_init = ledger_db_sub.add_parser("init", help="initialize sqlite ledger db")
    db_init.add_argument("--db", required=True, help="path to sqlite db file")
    db_import = ledger_db_sub.add_parser("import-csv", help="import ledger csv into sqlite db")
    db_import.add_argument("--db", required=True, help="path to sqlite db file")
    db_import.add_argument("--ledger", required=True, help="path to holdings csv")
    db_import.add_argument("--append", action="store_true", help="append records instead of replace")
    db_import_tx = ledger_db_sub.add_parser("import-transactions", help="import transactions csv into sqlite db")
    db_import_tx.add_argument("--db", required=True, help="path to sqlite db file")
    db_import_tx.add_argument("--input", required=True, help="path to transactions csv")
    db_import_tx.add_argument("--append", action="store_true", help="append records instead of replace")
    db_import_targets = ledger_db_sub.add_parser("import-targets", help="import target profiles csv into sqlite db")
    db_import_targets.add_argument("--db", required=True, help="path to sqlite db file")
    db_import_targets.add_argument("--input", required=True, help="path to target profiles csv")
    db_import_targets.add_argument("--append", action="store_true", help="append records instead of replace")
    db_export = ledger_db_sub.add_parser("export-csv", help="export sqlite ledger to csv")
    db_export.add_argument("--db", required=True, help="path to sqlite db file")
    db_export.add_argument("--ledger", required=True, help="target csv path")
    db_stats = ledger_db_sub.add_parser("stats", help="show sqlite ledger stats")
    db_stats.add_argument("--db", required=True, help="path to sqlite db file")
    db_signal_state = ledger_db_sub.add_parser("signal-state", help="show persisted portfolio signal state")
    db_signal_state.add_argument("--db", required=True, help="path to sqlite db file")
    db_diagnose = ledger_db_sub.add_parser("diagnose", help="analyze positions from sqlite db")
    db_diagnose.add_argument("--db", required=True, help="path to sqlite db file")
    _add_analysis_mode_arg(db_diagnose)
    db_diagnose.add_argument("--output-dir", default="reports", help="report output directory")

    transactions = subparsers.add_parser("transactions", help="manage transaction ledger workflow")
    tx_sub = transactions.add_subparsers(dest="tx_command", required=True)
    tx_template = tx_sub.add_parser("template", help="write transaction template csv")
    tx_template.add_argument("--output", required=True, help="target csv path")
    tx_import = tx_sub.add_parser("import", help="import transactions into sqlite db")
    tx_import.add_argument("--db", required=True, help="path to sqlite db file")
    tx_import.add_argument("--input", required=True, help="path to transactions csv")
    tx_import.add_argument("--append", action="store_true", help="append records instead of replace")

    targets = subparsers.add_parser("targets", help="manage target profile workflow")
    targets_sub = targets.add_subparsers(dest="targets_command", required=True)
    targets_init = targets_sub.add_parser("init", help="generate target profiles from current holdings")
    targets_init.add_argument("--ledger", required=True, help="path to holdings csv")
    targets_init.add_argument("--style", choices=("aggressive", "balanced"), default="aggressive")
    targets_init.add_argument("--output", required=True, help="target csv path")
    targets_validate = targets_sub.add_parser("validate", help="validate target profiles")
    targets_validate.add_argument("--input", required=True, help="path to target profiles csv")
    targets_validate.add_argument("--style", choices=("aggressive", "balanced"), default="aggressive")
    targets_import = targets_sub.add_parser("import", help="import target profiles into sqlite db")
    targets_import.add_argument("--db", required=True, help="path to sqlite db file")
    targets_import.add_argument("--input", required=True, help="path to target profiles csv")
    targets_import.add_argument("--append", action="store_true", help="append records instead of replace")

    state = subparsers.add_parser("state", help="rebuild portfolio state from transactions and targets")
    state_sub = state.add_subparsers(dest="state_command", required=True)
    state_rebuild = state_sub.add_parser("rebuild", help="rebuild positions from state inputs")
    _add_portfolio_source_args(state_rebuild)
    state_rebuild.add_argument("--transactions", help="path to transaction csv")
    state_rebuild.add_argument("--targets", help="path to target profiles csv")
    state_rebuild.add_argument("--target-style", choices=("aggressive", "balanced"), default="aggressive")
    state_rebuild.add_argument("--json", action="store_true", help="print JSON instead of text")

    execution_review = subparsers.add_parser("execution-review", help="record execution outcome and next-day review")
    execution_review.add_argument("--db", required=True, help="path to sqlite db file")
    execution_review.add_argument("--run-id", required=True, help="trade execution run id")
    execution_review.add_argument("--fund-code", required=True, help="6-digit fund code")
    execution_review.add_argument("--review-stage", choices=("placed", "confirmed", "next_day"), required=True)
    execution_review.add_argument("--order-status", choices=("planned", "placed", "confirmed", "canceled", "reviewed"), required=True)
    execution_review.add_argument("--review-time", help="review timestamp like 2026-05-14 15:02:00")
    execution_review.add_argument("--actual-action", default="", help="actual action such as buy/sell/hold")
    execution_review.add_argument("--actual-amount", type=float, help="actual amount")
    execution_review.add_argument("--actual-shares", type=float, help="actual shares")
    execution_review.add_argument("--actual-nav", type=float, help="actual nav")
    execution_review.add_argument("--trade-date", help="actual trade date YYYY-MM-DD")
    execution_review.add_argument("--confirm-date", help="actual confirm date YYYY-MM-DD")
    execution_review.add_argument("--next-day-pnl-pct", type=float, help="next day pnl percent in raw percent units")
    execution_review.add_argument("--thesis-verdict", default="", help="thesis verdict such as valid/invalid/mixed")
    execution_review.add_argument("--misjudgment-reason", default="", help="why the original call was wrong or incomplete")
    execution_review.add_argument("--verification-note", default="", help="review note")
    execution_review.add_argument("--synced-transaction", action="store_true", help="mark whether transaction csv/db has been synced")

    market = subparsers.add_parser("market-state", help="manage market-state input")
    market_sub = market.add_subparsers(dest="market_command", required=True)
    market_write = market_sub.add_parser("write-sample", help="write a sample market-state json")
    market_write.add_argument("--output", required=True, help="target json path")
    market_fetch = market_sub.add_parser("fetch", help="fetch a live broad market snapshot")
    market_fetch.add_argument("--json", action="store_true", help="print JSON instead of formatted text")
    market_fetch.add_argument("--output", help="optional target json path for the fetched snapshot")

    session = subparsers.add_parser("session", help="run a shared-snapshot multi-report session")
    session_sub = session.add_subparsers(dest="session_command", required=True)
    session_run_parser = session_sub.add_parser("run", help="run a full reporting session")
    _add_portfolio_source_args(session_run_parser)
    _add_analysis_mode_arg(session_run_parser)
    session_run_parser.add_argument("--pending-orders", help="path to pending orders csv")
    session_run_parser.add_argument("--transactions", help="path to transaction csv")
    session_run_parser.add_argument("--targets", help="path to target profiles csv")
    session_run_parser.add_argument("--market-state", help="path to market-state json")
    session_run_parser.add_argument("--target-style", choices=("aggressive", "balanced"), default="aggressive")
    session_run_parser.add_argument("--mode", choices=("midday", "close", "weekly"), default="close")
    session_run_parser.add_argument("--allow-sell", action="store_true", help="allow sell recommendations")
    session_run_parser.add_argument("--min-trade", type=float, default=10.0, help="ignore smaller trade suggestions")
    session_run_parser.add_argument("--total-plan-amount", type=float, help="total planned capital for cash reserve modeling")
    session_run_parser.add_argument("--available-cash", type=float, help="currently available cash before pending orders")
    session_run_parser.add_argument("--state-db", help="sqlite state db for signal-state persistence")
    session_run_parser.add_argument("--output-dir", default="reports", help="report output directory")
    session_run_parser.add_argument("--no-briefing", action="store_true", help="skip briefing output")
    session_run_parser.add_argument("--no-advisor", action="store_true", help="skip advisor output")
    session_run_parser.add_argument("--no-rebalance", action="store_true", help="skip rebalance output")

    xalpha = subparsers.add_parser("xalpha-status", help="check optional xalpha integration status")
    xalpha.add_argument("--json", action="store_true", help="print JSON status")

    ocr = subparsers.add_parser("ocr-normalize", help="normalize OCR draft csv into standard ledger csv")
    ocr.add_argument("--input", required=True, help="path to OCR draft csv")
    ocr.add_argument("--output", required=True, help="path to normalized ledger csv")

    return parser


def _add_portfolio_source_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--ledger", help="path to holdings csv")
    parser.add_argument("--db", help="path to sqlite db file")


def _add_analysis_mode_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--fast", action="store_true", help="skip slower lower-value analysis such as top-holdings overlap")


def _parse_csv_values(raw: str | None) -> tuple[str, ...]:
    if not raw:
        return ()
    return tuple(item.strip() for item in raw.split(",") if item.strip())


def _resolve_positions_and_source(args: argparse.Namespace) -> tuple[list, str]:
    return load_portfolio_positions(ledger_path=getattr(args, "ledger", None), db_path=getattr(args, "db", None))


def run(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return _run_command(args, parser)
    except FileNotFoundError as exc:
        print(f"error: {exc}")
        return 2
    except ValueError as exc:
        print(f"error: {exc}")
        return 2
    except requests.RequestException as exc:
        print(f"network_error: {exc}")
        return 3


def _run_command(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    analysis_mode = "fast" if getattr(args, "fast", False) else "full"

    if args.command == "diagnose":
        positions, source_path = _resolve_positions_and_source(args)
        client = EastmoneyClient()
        snapshots = client.fetch_snapshots([item.fund_code for item in positions], fast=analysis_mode == "fast")
        report = build_portfolio_report(positions=positions, portfolio_source_path=source_path, snapshots=snapshots)
        report_path = write_markdown_report(report, args.output_dir)
        print(f"report: {report_path}")
        print(f"analysis_mode: {analysis_mode}")
        print(f"total_cost: {report.total_cost:.2f}")
        print(f"total_value: {report.total_value:.2f}")
        print(f"total_pnl_pct: {report.total_pnl_pct:.2%}")
        return 0

    if args.command == "doctor":
        result = run_doctor(live=args.live)
        print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else format_doctor_text(result))
        return 0

    if args.command == "workspace-map":
        result = build_workspace_map()
        print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else format_workspace_map_text(result))
        return 0

    if args.command == "validate-ledger":
        positions = load_ledger(args.ledger)
        print(f"ledger: {Path(args.ledger).resolve()}")
        print(f"positions: {len(positions)}")
        print(f"total_cost: {sum(item.cost_amount for item in positions):.2f}")
        print(f"total_shares: {sum(item.shares for item in positions):.2f}")
        return 0

    if args.command == "rebalance":
        ledger_path = args.ledger or (None if args.db else resolve_default_input_path("ledger"))
        targets_path = args.targets or resolve_default_input_path("targets")
        state, snapshots, _, _, _, resolved_targets = prepare_analysis_context(
            ledger_path=ledger_path,
            db_path=args.db,
            targets_path=targets_path,
            target_style=args.target_style,
            analysis_mode=analysis_mode,
            include_market_snapshot=False,
        )
        report = build_portfolio_report(positions=state.positions, portfolio_source_path=state.source_path, snapshots=snapshots)
        plan = build_rebalance_plan(report, new_cash=args.new_cash, allow_sell=args.allow_sell, min_trade=args.min_trade)
        report_path = write_rebalance_report(plan, args.output_dir)
        print(f"report: {report_path}")
        print(f"analysis_mode: {analysis_mode}")
        print(f"portfolio_source: {state.source_path}")
        if resolved_targets:
            print(f"targets_source: {resolved_targets}")
        for line in plan.summary:
            print(f"- {line}")
        return 0

    if args.command == "briefing":
        ledger_path = args.ledger or (None if args.db else resolve_default_input_path("ledger"))
        pending_orders_path = args.pending_orders or resolve_default_input_path("pending_orders")
        targets_path = args.targets or resolve_default_input_path("targets")
        state, snapshots, market_snapshot, resolved_pending_orders, _, resolved_targets = prepare_analysis_context(
            ledger_path=ledger_path,
            db_path=args.db,
            pending_orders_path=pending_orders_path,
            transactions_path=args.transactions,
            targets_path=targets_path,
            target_style=args.target_style,
            analysis_mode=analysis_mode,
            include_market_snapshot=True,
        )
        assert market_snapshot is not None
        enhancement = build_briefing_enhancement(
            state.positions,
            snapshots,
            pending_orders=state.pending_orders,
            target_profiles=state.target_profiles,
            total_plan_amount=args.total_plan_amount,
            available_cash=args.available_cash,
            state_db_path=args.state_db or args.db or resolve_default_input_path("state_db"),
        )
        markdown = render_daily_briefing(
            state.positions,
            snapshots,
            source_name="东方财富 fundgz / pingzhongdata / fundf10",
            market_snapshot=market_snapshot,
            enhancement=enhancement,
        )
        report_path = write_briefing_report(markdown, args.output_dir)
        print(f"report: {report_path}")
        print(f"analysis_mode: {analysis_mode}")
        print(f"portfolio_source: {state.source_path}")
        if resolved_pending_orders:
            print(f"pending_orders_source: {resolved_pending_orders}")
        if resolved_targets:
            print(f"targets_source: {resolved_targets}")
        if enhancement.warnings:
            print("briefing_warnings:")
            for item in enhancement.warnings:
                print(f"- {item}")
        print(f"funds: {len(snapshots)}")
        return 0

    if args.command == "advisor":
        ledger_path = args.ledger or (None if args.db else resolve_default_input_path("ledger"))
        pending_orders_path = args.pending_orders or resolve_default_input_path("pending_orders")
        targets_path = args.targets or resolve_default_input_path("targets")
        state, snapshots, market_snapshot, resolved_pending_orders, resolved_transactions, resolved_targets = prepare_analysis_context(
            ledger_path=ledger_path,
            db_path=args.db,
            pending_orders_path=pending_orders_path,
            transactions_path=args.transactions,
            targets_path=targets_path,
            target_style=args.target_style,
            analysis_mode=analysis_mode,
            include_market_snapshot=True,
        )
        report = build_advisor_report(
            ledger_path=ledger_path,
            db_path=args.db,
            pending_orders_path=resolved_pending_orders,
            transactions_path=resolved_transactions,
            targets_path=resolved_targets,
            market_state_path=args.market_state,
            target_style=args.target_style,
            min_trade=args.min_trade,
            allow_sell=args.allow_sell,
            analysis_mode=analysis_mode,
            preloaded_state=state,
            preloaded_snapshots=snapshots,
            preloaded_market_snapshot=market_snapshot,
        )
        report_path = write_advisor_report(report, args.output_dir)
        print(f"report: {report_path}")
        print(f"analysis_mode: {analysis_mode}")
        print(f"portfolio_source: {state.source_path}")
        if resolved_pending_orders:
            print(f"pending_orders_source: {resolved_pending_orders}")
        if resolved_targets:
            print(f"targets_source: {resolved_targets}")
        print(f"confirmed_total_value: {report.confirmed_report.total_value:.2f}")
        print(f"expected_total_value: {report.expected_report.total_value:.2f}")
        print(f"pending_buy_total: {report.pending_buy_total:.2f}")
        print(f"blocked_action_count: {report.diagnostics.get('blocked_action_count', 0)}")
        print(f"actionable_buy_count: {report.diagnostics.get('actionable_buy_count', 0)}")
        print(f"actionable_sell_count: {report.diagnostics.get('actionable_sell_count', 0)}")
        if report.execution_warnings:
            print("execution_warnings:")
            for item in report.execution_warnings:
                print(f"- {item}")
        if report.warnings:
            print("warnings:")
            for item in report.warnings:
                print(f"- {item}")
        return 0

    if args.command == "trade-execution":
        ledger_path = args.ledger or (None if args.db else resolve_default_input_path("ledger"))
        pending_orders_path = args.pending_orders or resolve_default_input_path("pending_orders")
        targets_path = args.targets or resolve_default_input_path("targets")
        result = run_trade_execution(
            TradeExecutionConfig(
                ledger_path=ledger_path,
                db_path=args.db,
                pending_orders_path=pending_orders_path,
                targets_path=targets_path,
                transactions_path=args.transactions,
                target_style=args.target_style,
                analysis_mode=analysis_mode,
                new_cash=args.new_cash,
                total_plan_amount=args.total_plan_amount,
                available_cash=args.available_cash,
                state_db_path=args.state_db or args.write_db or args.db or resolve_default_input_path("state_db"),
                min_trade=args.min_trade,
                allow_sell=args.allow_sell,
                focus_funds=_parse_csv_values(args.focus_funds),
                focus_boards=_parse_csv_values(args.focus_boards),
                market_snapshot_path=args.market_snapshot,
                simulate_time=args.simulate_time,
            )
        )
        result = persist_trade_execution_result(result, output_dir=args.output_dir)
        if args.write_db:
            upsert_execution_run(build_execution_run_record(result), args.write_db)
        if ledger_path:
            print(f"portfolio_source: {Path(ledger_path).resolve()}")
        if pending_orders_path:
            print(f"pending_orders_source: {Path(pending_orders_path).resolve()}")
        if targets_path:
            print(f"targets_source: {Path(targets_path).resolve()}")
        print(f"run_id: {result.run_id}")
        print(f"strategy_version: {result.strategy_version}")
        if result.report_path:
            print(f"report: {result.report_path}")
        if result.observability_path:
            print(f"observability: {result.observability_path}")
        print(f"block_stage: {result.observability.block_stage}")
        print(result.markdown)
        return 0

    if args.command == "fund":
        snapshot = EastmoneyClient().fetch_snapshot(args.code)
        print(json.dumps(
            {
                "code": snapshot.code,
                "name": snapshot.name,
                "fund_type": snapshot.fund_type,
                "latest_nav_date": snapshot.latest_nav_date.isoformat(),
                "latest_nav": snapshot.latest_nav,
                "estimated_nav": snapshot.estimated_nav,
                "estimated_change_pct": snapshot.estimated_change_pct,
                "estimated_time": snapshot.estimated_time.isoformat(sep=" ") if snapshot.estimated_time else None,
                "managers": list(snapshot.managers),
                "current_scale_billion": snapshot.current_scale_billion,
                "period_returns": snapshot.period_returns,
            },
            ensure_ascii=False,
            indent=2,
        ))
        return 0

    if args.command == "theme-board":
        snapshot = EastmoneyBoardClient().build_snapshot(args.board, fund_code=args.fund_code)
        print(json.dumps(snapshot, ensure_ascii=False, indent=2) if args.json else format_board_snapshot(snapshot))
        return 0

    if args.command == "tushare-check":
        result = check_tushare_connection(ts_code=args.ts_code, index_limit=args.index_limit, bar_limit=args.bar_limit)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(f"http_url: {result['http_url']}")
            print(f"ok: {result['ok']}")
            print(f"index_basic_rows: {result['index_basic_rows']}")
            print(f"daily_rows: {result['daily_rows']}")
            print(f"pro_bar_ts_code: {result['pro_bar_ts_code']}")
            print(f"pro_bar_rows: {result['pro_bar_rows']}")
        return 0 if result["ok"] else 3

    if args.command == "tushare-probe":
        result = run_tushare_capability_probe()
        print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else format_tushare_probe_report(result))
        return 0 if result.get("failed_count", 0) == 0 else 3

    if args.command == "ledger-db":
        if args.db_command == "init":
            init_ledger_db(args.db)
            print(f"initialized: {Path(args.db).resolve()}")
            return 0
        if args.db_command == "import-csv":
            print(f"imported: {import_csv_to_db(args.ledger, args.db, replace=not args.append)}")
            return 0
        if args.db_command == "import-transactions":
            print(f"imported_transactions: {import_transactions_to_db(args.input, args.db, replace=not args.append)}")
            return 0
        if args.db_command == "import-targets":
            print(f"imported_targets: {import_targets_to_db(args.input, args.db, replace=not args.append)}")
            return 0
        if args.db_command == "export-csv":
            print(f"exported: {export_db_to_csv(args.db, args.ledger)}")
            return 0
        if args.db_command == "stats":
            print(json.dumps(get_db_stats(args.db), ensure_ascii=False, indent=2))
            return 0
        if args.db_command == "signal-state":
            states = load_signal_states_from_db(args.db)
            payload = {
                code: {
                    "peak_pnl_pct": state.peak_pnl_pct,
                    "peak_pnl_amount": state.peak_pnl_amount,
                    "consecutive_cost_break_days": state.consecutive_cost_break_days,
                    "consecutive_loss_leader_days": state.consecutive_loss_leader_days,
                    "last_nav": state.last_nav,
                    "last_pnl_pct": state.last_pnl_pct,
                    "last_daily_pnl": state.last_daily_pnl,
                    "last_updated": state.last_updated.isoformat(sep=" ") if state.last_updated else None,
                    "payload": state.payload,
                }
                for code, state in states.items()
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 0
        if args.db_command == "diagnose":
            positions = load_positions_from_db(args.db)
            if not positions:
                raise ValueError("sqlite ledger is empty")
            client = EastmoneyClient()
            snapshots = client.fetch_snapshots([item.fund_code for item in positions], fast=analysis_mode == "fast")
            report = build_portfolio_report(
                positions=positions,
                portfolio_source_path=str(Path(args.db).resolve()),
                snapshots=snapshots,
            )
            report_path = write_markdown_report(report, args.output_dir)
            print(f"report: {report_path}")
            print(f"analysis_mode: {analysis_mode}")
            print(f"total_cost: {report.total_cost:.2f}")
            print(f"total_value: {report.total_value:.2f}")
            print(f"total_pnl_pct: {report.total_pnl_pct:.2%}")
            return 0

    if args.command == "transactions":
        if args.tx_command == "template":
            print(f"output: {write_transactions_template(args.output).resolve()}")
            return 0
        if args.tx_command == "import":
            print(f"imported_transactions: {import_transactions_to_db(args.input, args.db, replace=not args.append)}")
            return 0

    if args.command == "targets":
        if args.targets_command == "init":
            profiles = generate_target_profiles_from_ledger(args.ledger, style=args.style)
            path = write_target_profiles(args.output, profiles)
            print(f"output: {path.resolve()}")
            print(f"profiles: {len(profiles)}")
            return 0
        if args.targets_command == "validate":
            profiles = load_target_profiles(args.input)
            warnings = validate_target_profiles(profiles, style=args.style)
            if warnings:
                print("warnings:")
                for item in warnings:
                    print(f"- {item}")
                return 2
            print("ok: target profiles validated")
            return 0
        if args.targets_command == "import":
            print(f"imported_targets: {import_targets_to_db(args.input, args.db, replace=not args.append)}")
            return 0

    if args.command == "state":
        if args.state_command == "rebuild":
            state, pending_path, tx_source, target_source = build_portfolio_state_from_inputs(
                ledger_path=args.ledger,
                db_path=args.db,
                transactions_path=args.transactions,
                targets_path=args.targets,
                target_style=args.target_style,
            )
            payload = {
                "source_path": state.source_path,
                "pending_orders": len(state.pending_orders),
                "transactions": len(state.transactions),
                "targets": len(state.target_profiles),
                "positions": [
                    {
                        "fund_code": item.fund_code,
                        "fund_name": item.fund_name,
                        "shares": item.shares,
                        "cost_amount": item.cost_amount,
                        "target_weight": item.target_weight,
                        "manual_category": item.manual_category,
                    }
                    for item in state.positions
                ],
                "pending_orders_path": pending_path,
                "transactions_source": tx_source,
                "targets_source": target_source,
                "warnings": state.warnings,
            }
            if args.json:
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(f"positions: {len(state.positions)}")
                print(f"warnings: {len(state.warnings)}")
            return 0

    if args.command == "execution-review":
        review_time = datetime.fromisoformat(args.review_time) if args.review_time else datetime.now()
        trade_date = date.fromisoformat(args.trade_date) if args.trade_date else None
        confirm_date = date.fromisoformat(args.confirm_date) if args.confirm_date else None
        record = ExecutionReviewRecord(
            run_id=args.run_id,
            fund_code="".join(ch for ch in args.fund_code if ch.isdigit()).zfill(6),
            review_stage=args.review_stage,
            order_status=args.order_status,
            review_time=review_time,
            actual_action=args.actual_action,
            actual_amount=args.actual_amount,
            actual_shares=args.actual_shares,
            actual_nav=args.actual_nav,
            trade_date=trade_date,
            confirm_date=confirm_date,
            next_day_pnl_pct=args.next_day_pnl_pct,
            thesis_verdict=args.thesis_verdict,
            misjudgment_reason=args.misjudgment_reason,
            verification_note=args.verification_note,
            synced_transaction=args.synced_transaction,
        )
        insert_execution_review(record, args.db)
        print(f"execution_review_written: {Path(args.db).resolve()}")
        print(f"run_id: {args.run_id}")
        print(f"fund_code: {record.fund_code}")
        print(f"review_stage: {record.review_stage}")
        return 0

    if args.command == "market-state":
        if args.market_command == "write-sample":
            path = write_market_state(
                args.output,
                MarketState(
                    as_of=date.today(),
                    market_phase="risk_on",
                    rotation_mode="trend_continuation",
                    risk_bias="aggressive",
                    primary_theme="科技成长",
                    secondary_themes=("纳指", "电力设备"),
                    policy_support_score=0.7,
                    theme_strength_map={"科技成长": 0.8, "纳指": 0.5, "黄金": -0.1},
                    note="sample_market_state",
                ),
            )
            print(f"output: {path.resolve()}")
            return 0
        if args.market_command == "fetch":
            snapshot = BroadMarketClient().fetch_snapshot()
            if args.output:
                written = write_market_snapshot(args.output, snapshot)
                print(f"output: {written.resolve()}")
            if args.json:
                print(json.dumps(market_snapshot_to_dict(snapshot), ensure_ascii=False, indent=2))
            else:
                print(format_market_snapshot(snapshot))
            return 0

    if args.command == "session":
        if args.session_command == "run":
            ledger_path = args.ledger or (None if args.db else resolve_default_input_path("ledger"))
            pending_orders_path = args.pending_orders or resolve_default_input_path("pending_orders")
            targets_path = args.targets or resolve_default_input_path("targets")
            artifacts = run_session(
                output_dir=args.output_dir,
                ledger_path=ledger_path,
                db_path=args.db,
                pending_orders_path=pending_orders_path,
                transactions_path=args.transactions,
                targets_path=targets_path,
                market_state_path=args.market_state,
                target_style=args.target_style,
                mode=args.mode,
                with_briefing=not args.no_briefing,
                with_advisor=not args.no_advisor,
                with_rebalance=not args.no_rebalance,
                allow_sell=args.allow_sell,
                min_trade=args.min_trade,
                analysis_mode=analysis_mode,
                total_plan_amount=args.total_plan_amount,
                available_cash=args.available_cash,
                state_db_path=args.state_db or args.db or resolve_default_input_path("state_db"),
            )
            if ledger_path:
                print(f"portfolio_source: {Path(ledger_path).resolve()}")
            if pending_orders_path:
                print(f"pending_orders_source: {Path(pending_orders_path).resolve()}")
            if targets_path:
                print(f"targets_source: {Path(targets_path).resolve()}")
            print(json.dumps(artifacts.__dict__, ensure_ascii=False, indent=2))
            return 0

    if args.command == "xalpha-status":
        status = detect_xalpha()
        payload = {"available": status.available, "version": status.version, "message": status.message}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"available: {status.available}")
            print(f"version: {status.version or 'n/a'}")
            print(f"message: {status.message}")
        return 0

    if args.command == "ocr-normalize":
        rows = import_ocr_draft_csv(args.input)
        count = write_ocr_normalized_ledger(rows, args.output)
        print(f"normalized_rows: {count}")
        print(f"output: {Path(args.output).resolve()}")
        return 0

    parser.error("unknown command")
    return 2
