from __future__ import annotations

import unittest
from datetime import datetime

from fund_agent.models import PortfolioReport, PositionReport
from fund_agent.planning import build_rebalance_plan


class RebalancePlanTest(unittest.TestCase):
    def test_buy_only_plan_uses_new_cash(self) -> None:
        report = PortfolioReport(
            generated_at=datetime(2026, 5, 8, 13, 0, 0),
            ledger_path="sample.csv",
            total_cost=1000.0,
            total_value=1000.0,
            total_pnl_amount=0.0,
            total_pnl_pct=0.0,
            positions=[
                PositionReport(
                    fund_code="A",
                    fund_name="A基金",
                    platform="alipay",
                    fund_type="权益指数",
                    shares=1,
                    cost_amount=300.0,
                    cost_nav=300.0,
                    current_nav=300.0,
                    current_value=300.0,
                    pnl_amount=0.0,
                    pnl_pct=0.0,
                    weight=0.30,
                    latest_nav_date=datetime(2026, 5, 8).date(),
                    estimated_time=None,
                    managers=(),
                    current_scale_billion=None,
                    target_weight=0.50,
                    period_returns={},
                    top_holdings=(),
                    note="",
                ),
                PositionReport(
                    fund_code="B",
                    fund_name="B基金",
                    platform="alipay",
                    fund_type="QDII",
                    shares=1,
                    cost_amount=700.0,
                    cost_nav=700.0,
                    current_nav=700.0,
                    current_value=700.0,
                    pnl_amount=0.0,
                    pnl_pct=0.0,
                    weight=0.70,
                    latest_nav_date=datetime(2026, 5, 8).date(),
                    estimated_time=None,
                    managers=(),
                    current_scale_billion=None,
                    target_weight=0.50,
                    period_returns={},
                    top_holdings=(),
                    note="",
                ),
            ],
            category_allocation={},
            platform_allocation={},
            manager_allocation={},
            stock_overlap=[],
            risk_flags=[],
            suggestions=[],
        )

        plan = build_rebalance_plan(report, new_cash=200.0, allow_sell=False, min_trade=1.0)
        action_map = {item.fund_code: item for item in plan.actions}

        self.assertAlmostEqual(action_map["A"].buy_amount, 200.0)
        self.assertAlmostEqual(action_map["B"].buy_amount, 0.0)
        self.assertTrue(any("只用新增资金" in item for item in plan.summary))

    def test_note_explains_overweight_but_still_absorbs_cash(self) -> None:
        report = PortfolioReport(
            generated_at=datetime(2026, 5, 8, 13, 0, 0),
            ledger_path="sample.csv",
            total_cost=1000.0,
            total_value=1000.0,
            total_pnl_amount=0.0,
            total_pnl_pct=0.0,
            positions=[
                PositionReport(
                    fund_code="A",
                    fund_name="A基金",
                    platform="alipay",
                    fund_type="权益指数",
                    shares=1,
                    cost_amount=600.0,
                    cost_nav=600.0,
                    current_nav=600.0,
                    current_value=600.0,
                    pnl_amount=0.0,
                    pnl_pct=0.0,
                    weight=0.60,
                    latest_nav_date=datetime(2026, 5, 8).date(),
                    estimated_time=None,
                    managers=(),
                    current_scale_billion=None,
                    target_weight=0.50,
                    period_returns={},
                    top_holdings=(),
                    note="",
                ),
                PositionReport(
                    fund_code="B",
                    fund_name="B基金",
                    platform="alipay",
                    fund_type="QDII",
                    shares=1,
                    cost_amount=400.0,
                    cost_nav=400.0,
                    current_nav=400.0,
                    current_value=400.0,
                    pnl_amount=0.0,
                    pnl_pct=0.0,
                    weight=0.40,
                    latest_nav_date=datetime(2026, 5, 8).date(),
                    estimated_time=None,
                    managers=(),
                    current_scale_billion=None,
                    target_weight=0.50,
                    period_returns={},
                    top_holdings=(),
                    note="",
                ),
            ],
            category_allocation={},
            platform_allocation={},
            manager_allocation={},
            stock_overlap=[],
            risk_flags=[],
            suggestions=[],
        )

        plan = build_rebalance_plan(report, new_cash=1000.0, allow_sell=False, min_trade=1.0)
        action_map = {item.fund_code: item for item in plan.actions}

        self.assertIn("overweight", action_map["A"].note)
        self.assertGreater(action_map["A"].buy_amount, 0.0)


if __name__ == "__main__":
    unittest.main()
