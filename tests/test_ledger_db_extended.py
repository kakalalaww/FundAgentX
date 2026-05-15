from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from datetime import date, datetime

from fund_agent.ledger_db import (
    get_db_stats,
    import_targets_to_db,
    import_transactions_to_db,
    init_ledger_db,
    insert_execution_review,
    load_signal_states_from_db,
    upsert_execution_run,
    upsert_signal_states,
    update_signal_states_from_reports,
)
from fund_agent.models import ExecutionReviewRecord, ExecutionRunRecord, FundSignalState, PositionReport


class LedgerDbExtendedTest(unittest.TestCase):
    def test_import_transactions_and_targets(self) -> None:
        stats = {}
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "ledger.db"
            tx_path = Path(temp_dir) / "transactions.csv"
            targets_path = Path(temp_dir) / "targets.csv"
            tx_path.write_text(
                (
                    "fund_code,platform,trade_type,trade_date,confirm_date,amount,shares,nav,fee,status,source,fund_name,theme,note\n"
                    "270042,alipay,buy,2026-05-10,2026-05-11,100.00,12.5,8.0,0.0,confirmed,manual,广发纳斯达克100ETF联接(QDII)A,纳指,test\n"
                ),
                encoding="utf-8",
            )
            targets_path.write_text(
                (
                    "fund_code,fund_name,category,theme,aggressive_weight,balanced_weight,max_weight,min_weight,cooldown_days,allow_incremental_buy,allow_trim,note\n"
                    "270042,广发纳斯达克100ETF联接(QDII)A,QDII,纳指,0.4,0.3,0.45,0,2,true,true,test\n"
                ),
                encoding="utf-8",
            )
            init_ledger_db(db_path)
            import_transactions_to_db(tx_path, db_path)
            import_targets_to_db(targets_path, db_path)
            stats = get_db_stats(db_path)

        self.assertEqual(stats["transactions"], 1)
        self.assertEqual(stats["targets"], 1)

    def test_upsert_execution_run_and_insert_review(self) -> None:
        stats = {}
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "ledger.db"
            init_ledger_db(db_path)
            upsert_execution_run(
                ExecutionRunRecord(
                    run_id="tradeexec-20260514-145200",
                    generated_at=datetime(2026, 5, 14, 14, 52, 0),
                    effective_time=datetime(2026, 5, 14, 14, 52, 0),
                    strategy_version="fund-workspace-v1",
                    portfolio_source_path="D:/fund-workspace/data/holdings.csv",
                    pending_orders_path=None,
                    targets_source_path="D:/fund-workspace/tmp-review/targets.csv",
                    transactions_source_path=None,
                    decision="只做计划不执行",
                    confidence="高",
                    latest_execute_time="14:56 Asia/Shanghai",
                    used_generated_targets=False,
                    report_path="D:/fund-workspace/reports/a.md",
                    observability_path="D:/fund-workspace/reports/a.json",
                    markdown="test",
                    observability_payload={"block_stage": "market_weak"},
                    order_rows=(),
                    evidence_items=(),
                    invalidation_items=(),
                ),
                db_path,
            )
            insert_execution_review(
                ExecutionReviewRecord(
                    run_id="tradeexec-20260514-145200",
                    fund_code="270042",
                    review_stage="next_day",
                    order_status="reviewed",
                    review_time=datetime(2026, 5, 15, 9, 35, 0),
                    actual_action="hold",
                    trade_date=date(2026, 5, 14),
                    confirm_date=date(2026, 5, 15),
                    next_day_pnl_pct=1.25,
                    thesis_verdict="mixed",
                    misjudgment_reason="market remained weak",
                    verification_note="unit test",
                    synced_transaction=True,
                ),
                db_path,
            )
            stats = get_db_stats(db_path)

        self.assertEqual(stats["execution_runs"], 1)
        self.assertEqual(stats["execution_reviews"], 1)

    def test_signal_state_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "ledger.db"
            init_ledger_db(db_path)
            upsert_signal_states(
                [
                    FundSignalState(
                        fund_code="025832",
                        peak_pnl_pct=12.5,
                        peak_pnl_amount=120.0,
                        consecutive_cost_break_days=2,
                        consecutive_loss_leader_days=1,
                        last_nav=0.98,
                        last_pnl_pct=-1.5,
                        last_daily_pnl=-65.0,
                        last_updated=datetime(2026, 5, 15, 15, 0, 0),
                        payload={"fund_name": "天弘中证电网设备主题指数A"},
                    )
                ],
                db_path,
            )
            states = load_signal_states_from_db(db_path)
            stats = get_db_stats(db_path)

        self.assertEqual(stats["signal_states"], 1)
        self.assertEqual(states["025832"].consecutive_cost_break_days, 2)
        self.assertEqual(states["025832"].payload["fund_name"], "天弘中证电网设备主题指数A")

    def test_signal_state_same_day_update_does_not_double_count(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "ledger.db"
            init_ledger_db(db_path)
            report = _position_report("021033", current_nav=1.86, cost_nav=1.90)
            update_signal_states_from_reports(
                [report],
                daily_pnl_by_code={"021033": -1.0},
                confirmed_nav_by_code={"021033": 1.86},
                db_path=db_path,
                as_of=datetime(2026, 5, 15, 15, 0, 0),
            )
            update_signal_states_from_reports(
                [report],
                daily_pnl_by_code={"021033": -1.0},
                confirmed_nav_by_code={"021033": 1.86},
                db_path=db_path,
                as_of=datetime(2026, 5, 15, 16, 0, 0),
            )
            states = load_signal_states_from_db(db_path)

        self.assertEqual(states["021033"].consecutive_cost_break_days, 1)


if __name__ == "__main__":
    unittest.main()


def _position_report(fund_code: str, *, current_nav: float, cost_nav: float) -> PositionReport:
    return PositionReport(
        fund_code=fund_code,
        fund_name="unit-test",
        platform="alipay",
        fund_type="权益指数",
        shares=100.0,
        cost_amount=cost_nav * 100.0,
        cost_nav=cost_nav,
        current_nav=current_nav,
        current_value=current_nav * 100.0,
        pnl_amount=(current_nav - cost_nav) * 100.0,
        pnl_pct=current_nav / cost_nav - 1.0,
        weight=1.0,
        latest_nav_date=date(2026, 5, 15),
        estimated_time=datetime(2026, 5, 15, 14, 52, 0),
        managers=(),
        current_scale_billion=None,
        target_weight=None,
        period_returns={},
        top_holdings=(),
        note="",
    )
