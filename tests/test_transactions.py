from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fund_agent.transactions import load_transactions


class TransactionsLoaderTest(unittest.TestCase):
    def test_load_transactions(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            csv_path = Path(temp_dir) / "transactions.csv"
            csv_path.write_text(
                (
                    "fund_code,platform,trade_type,trade_date,confirm_date,amount,shares,nav,fee,status,source,fund_name,theme,note\n"
                    "270042,alipay,buy,2026-05-10,2026-05-11,100.00,12.5,8.0,0.0,confirmed,manual,广发纳斯达克100ETF联接(QDII)A,纳指,test\n"
                ),
                encoding="utf-8",
            )
            rows = load_transactions(csv_path)

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].fund_code, "270042")
        self.assertEqual(rows[0].trade_type, "buy")
        self.assertEqual(rows[0].amount, 100.0)


if __name__ == "__main__":
    unittest.main()
