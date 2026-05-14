from __future__ import annotations

import unittest
from datetime import date, datetime

from fund_agent.briefing import render_daily_briefing
from fund_agent.models import BroadMarketSnapshot, FundSnapshot, IndexQuote, LedgerPosition, MarketBreadth, TacticalSignal, ThemeTacticalContext


class BriefingRenderTest(unittest.TestCase):
    def test_render_daily_briefing_includes_market_snapshot(self) -> None:
        positions = [
            LedgerPosition(
                fund_code="270042",
                shares=10.0,
                cost_amount=100.0,
                platform="alipay",
                fund_name="广发纳斯达克100ETF联接(QDII)A",
            )
        ]
        snapshots = {
            "270042": FundSnapshot(
                code="270042",
                name="广发纳斯达克100ETF联接(QDII)A",
                fund_type="QDII",
                latest_nav_date=date(2026, 5, 13),
                latest_nav=10.0,
                estimated_nav=10.1,
                estimated_change_pct=1.0,
                estimated_time=datetime(2026, 5, 14, 14, 30, 0),
            )
        }
        market_snapshot = BroadMarketSnapshot(
            generated_at=datetime(2026, 5, 14, 14, 35, 0),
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
                as_of=datetime(2026, 5, 14, 14, 35, 0),
                signal="risk_off_confirmed",
                summary="大盘主力净流出 100亿，北向缺失",
            ),
            theme_contexts={
                "270042": ThemeTacticalContext(
                    fund_code="270042",
                    theme_name="纳斯达克100",
                    market_flow=TacticalSignal(
                        name="market_flow",
                        source="unit-test",
                        trade_date="20260514",
                        signal="risk_off_confirmed",
                        summary="unit-test",
                    ),
                )
            },
        )

        text = render_daily_briefing(
            positions,
            snapshots,
            source_name="unit-test",
            market_snapshot=market_snapshot,
        )

        self.assertIn("## 市场快照", text)
        self.assertIn("两市成交额", text)
        self.assertIn("全市场涨跌家数", text)
        self.assertIn("主力资金面", text)
        self.assertIn("战术主题信号", text)


if __name__ == "__main__":
    unittest.main()
