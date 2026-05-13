from __future__ import annotations

import unittest
from datetime import date

from fund_agent.models import TargetProfile, TransactionRecord
from fund_agent.positions_state import apply_target_profiles, rebuild_positions_from_transactions


class PositionsStateTest(unittest.TestCase):
    def test_rebuild_positions_from_transactions(self) -> None:
        records = [
            TransactionRecord(
                fund_code="270042",
                platform="alipay",
                trade_type="buy",
                trade_date=date(2026, 5, 10),
                confirm_date=date(2026, 5, 11),
                amount=100.0,
                shares=12.5,
                nav=8.0,
                status="confirmed",
            )
        ]
        positions = rebuild_positions_from_transactions(records)
        self.assertEqual(len(positions), 1)
        self.assertEqual(positions[0].fund_code, "270042")
        self.assertEqual(positions[0].shares, 12.5)

    def test_apply_target_profiles(self) -> None:
        positions = rebuild_positions_from_transactions(
            [
                TransactionRecord(
                    fund_code="270042",
                    platform="alipay",
                    trade_type="buy",
                    trade_date=date(2026, 5, 10),
                    confirm_date=date(2026, 5, 11),
                    amount=100.0,
                    shares=12.5,
                    nav=8.0,
                    status="confirmed",
                )
            ]
        )
        profiles = [
            TargetProfile(
                fund_code="270042",
                aggressive_weight=0.4,
                balanced_weight=0.3,
                category="QDII",
                theme="纳指",
            )
        ]
        updated, warnings = apply_target_profiles(positions, profiles, style="aggressive")
        self.assertFalse(warnings)
        self.assertEqual(updated[0].target_weight, 0.4)
        self.assertEqual(updated[0].manual_category, "QDII")


if __name__ == "__main__":
    unittest.main()
