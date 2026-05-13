from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fund_agent.ledger import load_ledger


class LedgerLoaderTest(unittest.TestCase):
    def test_cost_nav_can_backfill_shares(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            ledger_path = Path(temp_dir) / "ledger.csv"
            ledger_path.write_text(
                "fund_code,cost_amount,cost_nav,platform\n161725,350,0.7,alipay\n",
                encoding="utf-8",
            )
            positions = load_ledger(ledger_path)

        self.assertEqual(len(positions), 1)
        self.assertEqual(positions[0].fund_code, "161725")
        self.assertAlmostEqual(positions[0].shares, 500.0)
        self.assertAlmostEqual(positions[0].cost_amount, 350.0)


if __name__ == "__main__":
    unittest.main()
