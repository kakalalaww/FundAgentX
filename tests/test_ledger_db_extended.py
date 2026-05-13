from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fund_agent.ledger_db import get_db_stats, import_targets_to_db, import_transactions_to_db, init_ledger_db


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


if __name__ == "__main__":
    unittest.main()
