from __future__ import annotations

import unittest
from datetime import date, datetime

from fund_agent.analysis import PortfolioAnalyzer
from fund_agent.datasource import guess_fund_type
from fund_agent.models import FundHolding, FundSnapshot, LedgerPosition


class GuessFundTypeTest(unittest.TestCase):
    def test_guess_fund_type(self) -> None:
        self.assertEqual(guess_fund_type("招商中证白酒指数(LOF)A"), "权益指数")
        self.assertEqual(guess_fund_type("易方达优质精选混合(QDII)"), "QDII")
        self.assertEqual(guess_fund_type("某某纯债债券A"), "债券")
        self.assertEqual(guess_fund_type("某某黄金ETF联接A"), "商品")


class PortfolioAnalyzerTest(unittest.TestCase):
    def test_concentration_flags_and_overlap(self) -> None:
        positions = [
            LedgerPosition(fund_code="161725", shares=500.0, cost_amount=350.0, platform="alipay"),
            LedgerPosition(fund_code="003095", shares=200.0, cost_amount=380.0, platform="alipay"),
        ]
        snapshots = {
            "161725": FundSnapshot(
                code="161725",
                name="招商中证白酒指数(LOF)A",
                fund_type="权益指数",
                latest_nav_date=date(2026, 5, 7),
                latest_nav=0.6189,
                estimated_nav=0.6157,
                estimated_change_pct=-0.51,
                estimated_time=datetime(2026, 5, 8, 13, 15, 0),
                managers=("侯昊",),
                current_scale_billion=258.37,
                period_returns={"1m": -2.54, "3m": -15.01, "6m": -19.48, "1y": -21.93},
                top_holdings=(FundHolding("600519", "贵州茅台", 9.50),),
            ),
            "003095": FundSnapshot(
                code="003095",
                name="中欧医疗健康混合A",
                fund_type="混合",
                latest_nav_date=date(2026, 5, 7),
                latest_nav=1.7907,
                estimated_nav=1.7486,
                estimated_change_pct=-2.35,
                estimated_time=datetime(2026, 5, 8, 13, 15, 0),
                managers=("葛兰",),
                current_scale_billion=320.0,
                period_returns={"1m": -3.0, "3m": -8.0, "6m": -10.0, "1y": -12.0},
                top_holdings=(FundHolding("600519", "贵州茅台", 10.00),),
            ),
        }

        report = PortfolioAnalyzer().analyze(positions, snapshots, ledger_path="sample.csv")

        self.assertEqual(len(report.positions), 2)
        self.assertTrue(report.stock_overlap)
        self.assertEqual(report.stock_overlap[0][0], "贵州茅台(600519)")
        self.assertTrue(any("少于 3" in item for item in report.risk_flags))
        self.assertTrue(any("集中度偏高" in item for item in report.risk_flags))


if __name__ == "__main__":
    unittest.main()
