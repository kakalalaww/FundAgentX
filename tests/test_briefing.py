from __future__ import annotations

import unittest
from datetime import date, datetime

from fund_agent.briefing import BriefingEnhancement, render_daily_briefing
from fund_agent.models import (
    BroadMarketSnapshot,
    FundSnapshot,
    IndexQuote,
    LedgerPosition,
    MarketBreadth,
    PendingOrder,
    QDIIMarketSnapshot,
    QuotePositionMetrics,
    TacticalSignal,
    TargetProfile,
    ThemeTacticalContext,
)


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
        self.assertIn("## 决策摘要", text)
        self.assertIn("## 现金与部署预算", text)
        self.assertIn("## 明日动作表", text)
        self.assertIn("## 三情景决策树", text)
        self.assertIn("## 报告置信度", text)
        self.assertIn("两市成交额", text)
        self.assertIn("全市场涨跌家数", text)
        self.assertIn("主力资金面", text)
        self.assertIn("战术主题信号", text)

    def test_render_daily_briefing_includes_enhanced_portfolio_sections(self) -> None:
        positions = [
            LedgerPosition(
                fund_code="025832",
                shares=1000.0,
                cost_amount=1000.0,
                platform="alipay",
                fund_name="天弘中证电网设备主题指数A",
                target_weight=0.45,
                manual_category="权益指数",
            ),
            LedgerPosition(
                fund_code="000216",
                shares=500.0,
                cost_amount=600.0,
                platform="alipay",
                fund_name="华安黄金ETF联接A",
                target_weight=0.18,
                manual_category="商品",
            ),
            LedgerPosition(
                fund_code="270042",
                shares=100.0,
                cost_amount=200.0,
                platform="alipay",
                fund_name="广发纳斯达克100ETF联接(QDII)A",
                target_weight=0.10,
                manual_category="QDII",
            ),
        ]
        snapshots = {
            "025832": FundSnapshot(
                code="025832",
                name="天弘中证电网设备主题指数A",
                fund_type="权益指数",
                latest_nav_date=date(2026, 5, 15),
                latest_nav=0.98,
                estimated_nav=0.97,
                estimated_change_pct=-3.08,
                estimated_time=datetime(2026, 5, 15, 14, 52, 0),
            ),
            "000216": FundSnapshot(
                code="000216",
                name="华安黄金ETF联接A",
                fund_type="商品",
                latest_nav_date=date(2026, 5, 15),
                latest_nav=1.21,
                estimated_nav=1.17,
                estimated_change_pct=-2.20,
                estimated_time=datetime(2026, 5, 15, 14, 52, 0),
                cumulative_nav_history=((date(2026, 5, 14), 1.21),),
            ),
            "270042": FundSnapshot(
                code="270042",
                name="广发纳斯达克100ETF联接(QDII)A",
                fund_type="QDII",
                latest_nav_date=date(2026, 5, 15),
                latest_nav=2.01,
                estimated_nav=2.02,
                estimated_change_pct=0.69,
                estimated_time=datetime(2026, 5, 15, 14, 52, 0),
            ),
        }
        enhancement = BriefingEnhancement(
            pending_orders=(
                PendingOrder(
                    fund_code="000216",
                    platform="alipay",
                    pending_buy_amount=300.0,
                    order_date=date(2026, 5, 15),
                    fund_name="华安黄金ETF联接A",
                ),
            ),
            target_profiles=(
                TargetProfile(fund_code="025832", aggressive_weight=0.45),
                TargetProfile(fund_code="000216", aggressive_weight=0.18),
                TargetProfile(fund_code="270042", aggressive_weight=0.10),
            ),
            primary_quotes={
                "025832": IndexQuote("931994", "电网设备主题", 3487.94, -3.24, 936.87e8, None, 4.68),
                "000216": IndexQuote("518880", "华安黄金ETF", 6.0, -2.10, 100e8, None, 2.5),
                "270042": IndexQuote("159941", "纳指ETF广发", 1.6, 0.69, 20e8, None, 1.2),
            },
            proxy_quotes={
                "025832": IndexQuote("560390", "电网设备ETF易方达", 0.9, -3.10, 5e8, None, 4.0),
                "270042": IndexQuote("159941", "纳指ETF广发", 1.6, 0.69, 20e8, None, 1.2),
            },
            quote_metrics={
                "025832": QuotePositionMetrics(
                    symbol="931994",
                    name="电网设备主题",
                    latest_pct_change=-3.24,
                    distance_to_ma5_pct=-4.0,
                    distance_to_ma10_pct=-5.0,
                    distance_to_ma20_pct=-6.0,
                    distance_to_20d_high_pct=-10.0,
                    distance_to_20d_low_pct=1.0,
                    amount_vs_5d_pct=30.0,
                    pct_change_rank_20d=1,
                    sample_size=20,
                ),
                "000216": QuotePositionMetrics(symbol="518880", name="华安黄金ETF", amount_vs_5d_pct=-10.0),
                "270042": QuotePositionMetrics(symbol="159941", name="纳指ETF广发", latest_pct_change=0.69, amount_vs_5d_pct=5.0),
            },
            qdii_market=QDIIMarketSnapshot(
                nasdaq100_latest=26635.22,
                nasdaq100_pct_change=0.88,
                usdcnh_latest=6.8079,
                usdcnh_pct_change=0.30,
                usdcny_mid_latest=6.8415,
                usdcny_mid_pct_change=0.02,
                etf_discount_pct_by_fund={"270042": -3.21},
                etf_iopv_by_fund={"270042": 1.5154},
            ),
        )

        text = render_daily_briefing(
            positions,
            snapshots,
            source_name="unit-test",
            enhancement=enhancement,
        )

        self.assertIn("## 决策摘要", text)
        self.assertIn("## 现金与部署预算", text)
        self.assertIn("## 明日动作表", text)
        self.assertIn("交易节奏", text)
        self.assertIn("价格条件", text)
        self.assertIn("## 三情景决策树", text)
        self.assertIn("## 报告置信度", text)
        self.assertIn("025832 天弘中证电网设备主题指数A", text)
        self.assertIn("减仓候选", text)
        self.assertIn("全面停止", text)
        self.assertIn("## 组合层总览", text)
        self.assertIn("今日组合估算涨跌幅", text)
        self.assertIn("## 今日损益归因", text)
        self.assertIn("净损益贡献", text)
        self.assertIn("亏损贡献", text)
        self.assertIn("## 主口径与趋势量能矩阵", text)
        self.assertIn("电网设备主题(931994)", text)
        self.assertIn("电网设备ETF易方达(560390)", text)
        self.assertIn("放量下跌", text)
        self.assertIn("## 成本线与仓位纪律", text)
        self.assertIn("成本线状态", text)
        self.assertIn("盘中估算首次跌破，待最终净值确认", text)
        self.assertIn("## 已确认 vs 待确认 vs 确认后结构", text)
        self.assertIn("确认后偏离目标", text)
        self.assertIn("## 风险暴露拆分", text)
        self.assertIn("025832 天弘中证电网设备主题指数A", text)
        self.assertIn("021033 易方达储能电池ETF联接A", text)
        self.assertIn("## QDII 专项", text)
        self.assertIn("纳指100：26635.22 / 0.88%", text)
        self.assertIn("1.5154 / -3.21%", text)
        self.assertIn("折溢价偏离 -3.21%", text)
        self.assertIn("C(代理)", text)


if __name__ == "__main__":
    unittest.main()
