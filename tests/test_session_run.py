from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fund_agent.models import FundSnapshot
from fund_agent.session_run import run_session


class SessionRunTest(unittest.TestCase):
    def test_run_session_writes_summary(self) -> None:
        summary_exists = False
        portfolio_exists = False
        payload: dict[str, object] = {}
        with tempfile.TemporaryDirectory() as temp_dir:
            ledger_path = Path(temp_dir) / "ledger.csv"
            output_dir = Path(temp_dir) / "out"
            ledger_path.write_text(
                "fund_code,shares,cost_amount,platform,fund_name\n270042,10,100,alipay,广发纳斯达克100ETF联接(QDII)A\n",
                encoding="utf-8",
            )
            snapshot = FundSnapshot(
                code="270042",
                name="广发纳斯达克100ETF联接(QDII)A",
                fund_type="QDII",
                latest_nav_date=__import__("datetime").date(2026, 5, 13),
                latest_nav=10.0,
                estimated_nav=10.1,
                estimated_change_pct=1.0,
                estimated_time=None,
            )
            with patch("fund_agent.datasource.EastmoneyClient.fetch_snapshots", return_value={"270042": snapshot}):
                artifacts = run_session(
                    ledger_path=str(ledger_path),
                    output_dir=str(output_dir),
                    with_advisor=False,
                    with_rebalance=False,
                    analysis_mode="fast",
                )
                summary_exists = Path(artifacts.summary_path).exists()
                portfolio_exists = Path(artifacts.portfolio_report_path or "").exists()
                payload = json.loads(Path(artifacts.summary_path).read_text(encoding="utf-8"))

        self.assertTrue(summary_exists)
        self.assertTrue(portfolio_exists)
        self.assertEqual(payload["analysis_mode"], "fast")
        self.assertIn("elapsed_ms", payload)
        self.assertEqual(payload["snapshot_count"], 1)


if __name__ == "__main__":
    unittest.main()
