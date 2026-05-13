from __future__ import annotations

import unittest
from datetime import date, datetime

from fund_agent.models import FundSnapshot, LedgerPosition, PendingOrder
from fund_agent.portfolio_workflow import positions_with_pending_orders


class PendingOrderMergeTest(unittest.TestCase):
    def test_positions_with_pending_orders_updates_existing_position(self) -> None:
        positions = [
            LedgerPosition(
                fund_code="270042",
                shares=55.27,
                cost_amount=400.0,
                platform="alipay",
                fund_name="广发纳斯达克100ETF联接(QDII)A",
            )
        ]
        orders = [
            PendingOrder(
                fund_code="270042",
                platform="alipay",
                pending_buy_amount=20.0,
                order_date=date(2026, 5, 13),
                fund_name="广发纳斯达克100ETF联接(QDII)A",
                note="pending",
            )
        ]
        snapshots = {
            "270042": FundSnapshot(
                code="270042",
                name="广发纳斯达克100ETF联接(QDII)A",
                fund_type="QDII",
                latest_nav_date=date(2026, 5, 13),
                latest_nav=8.0,
                estimated_nav=8.1,
                estimated_change_pct=0.5,
                estimated_time=datetime(2026, 5, 13, 14, 30, 0),
            )
        }

        merged = positions_with_pending_orders(positions, orders, snapshots)

        self.assertEqual(len(merged), 1)
        self.assertAlmostEqual(merged[0].cost_amount, 420.0)
        self.assertAlmostEqual(merged[0].shares, 55.27 + 20.0 / 8.1)
        self.assertIn("pending", merged[0].note)


if __name__ == "__main__":
    unittest.main()
