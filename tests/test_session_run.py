from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fund_agent.models import BroadMarketSnapshot, FundSnapshot, IndexQuote, MarketBreadth, TacticalSignal, ThemeTacticalContext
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
            market_snapshot = BroadMarketSnapshot(
                generated_at=__import__("datetime").datetime(2026, 5, 14, 14, 30, 0),
                indices={
                    "上证": IndexQuote("000001.SH", "上证指数", 3200.0, -0.5, 1.2e12, 1.5, 2.0),
                    "深成": IndexQuote("399001.SZ", "深证成指", 10000.0, -0.8, 1.3e12, 2.5, 3.0),
                },
                breadth=MarketBreadth(5000, 1800, 3000, 200, 40, 10, 2.5e12, "unit-test"),
                total_amount_yuan=2.5e12,
                avg_5d_amount_yuan=2.0e12,
                amount_vs_5d_pct=25.0,
                market_flow=TacticalSignal(
                    name="market_flow",
                    source="unit-test",
                    trade_date="20260514",
                    signal="risk_off_confirmed",
                    summary="unit-test market flow",
                ),
                theme_contexts={
                    "270042": ThemeTacticalContext(
                        fund_code="270042",
                        theme_name="纳斯达克100",
                    )
                },
            )
            with (
                patch("fund_agent.datasource.EastmoneyClient.fetch_snapshots", return_value={"270042": snapshot}),
                patch("fund_agent.session_run.BroadMarketClient.fetch_snapshot", return_value=market_snapshot),
            ):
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
        self.assertIn("market_snapshot", payload)
        self.assertIn("market_flow", payload["market_snapshot"])
        self.assertIn("theme_contexts", payload["market_snapshot"])


if __name__ == "__main__":
    unittest.main()
