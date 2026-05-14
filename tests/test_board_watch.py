from __future__ import annotations

import unittest
from datetime import date

from fund_agent.board_watch import build_fund_board_link, build_history_compare, build_representative_stock_flow
from fund_agent.models import FundHolding, FundSnapshot


class BoardHistoryCompareTest(unittest.TestCase):
    def test_build_history_compare_uses_recent_5_and_10_day_windows(self) -> None:
        rows = []
        for idx in range(1, 13):
            rows.append(
                {
                    "date": f"2026-05-{idx:02d}",
                    "close": 100.0 + idx,
                    "pct_change": 0.1 * idx,
                    "amount": 1000.0 + idx * 10,
                    "volume": 2000.0 + idx * 20,
                    "turnover": 3.0 + idx * 0.1,
                }
            )

        result = build_history_compare(rows)

        self.assertEqual(result["sample_days"], 12)
        self.assertAlmostEqual(result["today_close"], 112.0)
        self.assertAlmostEqual(result["today_pct"], 1.2)
        self.assertAlmostEqual(result["avg5_amount"], 1090.0)
        self.assertAlmostEqual(result["avg10_amount"], 1065.0)
        self.assertAlmostEqual(result["amount_vs_5d"], 1120.0 / 1090.0 - 1.0)


class FundBoardLinkTest(unittest.TestCase):
    def test_build_fund_board_link_matches_holdings_by_stock_code(self) -> None:
        snapshot = FundSnapshot(
            code="025832",
            name="天弘中证电网设备主题指数A",
            fund_type="权益指数",
            latest_nav_date=date(2026, 5, 8),
            latest_nav=1.43,
            estimated_nav=1.4295,
            estimated_change_pct=-0.31,
            estimated_time=None,
            top_holdings=(
                FundHolding("600406", "国电南瑞", 8.0),
                FundHolding("002028", "思源电气", 10.0),
                FundHolding("999999", "不在板块里", 5.0),
            ),
        )
        constituents = [
            {"code": "600406", "name": "国电南瑞", "pct_change": -1.36, "amount": 1.0e9, "turnover": 2.5},
            {"code": "002028", "name": "思源电气", "pct_change": -4.15, "amount": 2.0e9, "turnover": 3.5},
        ]

        result = build_fund_board_link(snapshot, constituents)

        self.assertAlmostEqual(result["matched_weight_pct"], 18.0)
        self.assertEqual(len(result["matched_top_holdings"]), 2)
        self.assertAlmostEqual(result["approx_weighted_pct_contribution"], -0.5238)

    def test_build_representative_stock_flow_uses_top_holdings_and_flow_rows(self) -> None:
        snapshot = FundSnapshot(
            code="025832",
            name="天弘中证电网设备主题指数A",
            fund_type="权益指数",
            latest_nav_date=date(2026, 5, 8),
            latest_nav=1.43,
            estimated_nav=1.4295,
            estimated_change_pct=-0.31,
            estimated_time=None,
            top_holdings=(
                FundHolding("600406", "国电南瑞", 8.0),
                FundHolding("002028", "思源电气", 10.0),
            ),
        )
        constituents = [
            {"code": "600406", "name": "国电南瑞", "pct_change": -1.36, "amount": 1.0e9, "turnover": 2.5},
            {"code": "002028", "name": "思源电气", "pct_change": -4.15, "amount": 2.0e9, "turnover": 3.5},
        ]
        flows = {
            "600406": {"trade_date": "20260514", "pct_change": -1.36, "net_amount": -10.0, "net_d5_amount": 5.0},
            "002028": {"trade_date": "20260514", "pct_change": -4.15, "net_amount": -20.0, "net_d5_amount": -3.0},
        }

        result = build_representative_stock_flow(snapshot, constituents, stock_flow_rows=flows, limit=2)

        self.assertEqual(len(result["items"]), 2)
        self.assertAlmostEqual(result["matched_weight_pct"], 18.0)


if __name__ == "__main__":
    unittest.main()
