from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fund_agent.pending_orders import load_pending_orders


class PendingOrdersLoaderTest(unittest.TestCase):
    def test_load_pending_orders(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            csv_path = Path(temp_dir) / "pending.csv"
            csv_path.write_text(
                (
                    "fund_code,platform,pending_buy_amount,order_date,fund_name,note\n"
                    "270042,alipay,10.00,2026-05-13,广发纳斯达克100ETF联接(QDII)A,test\n"
                ),
                encoding="utf-8",
            )
            orders = load_pending_orders(csv_path)

        self.assertEqual(len(orders), 1)
        self.assertEqual(orders[0].fund_code, "270042")
        self.assertEqual(orders[0].pending_buy_amount, 10.0)
        self.assertEqual(orders[0].platform, "alipay")


if __name__ == "__main__":
    unittest.main()
