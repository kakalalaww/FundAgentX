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
    upsert_execution_run,
)
from fund_agent.models import ExecutionReviewRecord, ExecutionRunRecord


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


if __name__ == "__main__":
    unittest.main()
