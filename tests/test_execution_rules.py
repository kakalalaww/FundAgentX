from __future__ import annotations

import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

from fund_agent.execution_rules import evaluate_execution_constraints
from fund_agent.market_state import write_market_state
from fund_agent.models import FundSnapshot, MarketState, PendingOrder, PositionReport, RebalanceAction, TargetProfile
from fund_agent.portfolio_workflow import build_advisor_report


class ExecutionRulesTest(unittest.TestCase):
    def test_pending_order_blocks_buy(self) -> None:
        actions = [
            RebalanceAction(
                fund_code="270042",
                fund_name="广发纳斯达克100ETF联接(QDII)A",
                current_weight=0.2,
                target_weight=0.3,
                current_value=100.0,
                target_value=150.0,
                gap_value=50.0,
                buy_amount=50.0,
                sell_amount=0.0,
                drift=-0.1,
            )
        ]
        reports = [
            PositionReport(
                fund_code="270042",
                fund_name="广发纳斯达克100ETF联接(QDII)A",
                platform="alipay",
                fund_type="QDII",
                shares=10,
                cost_amount=100.0,
                cost_nav=10.0,
                current_nav=10.0,
                current_value=100.0,
                pnl_amount=0.0,
                pnl_pct=0.0,
                weight=0.2,
                latest_nav_date=date(2026, 5, 13),
                estimated_time=datetime(2026, 5, 13, 15, 0, 0),
                managers=(),
                current_scale_billion=None,
                target_weight=0.3,
                period_returns={},
                top_holdings=(),
                note="",
                category="QDII",
                theme="纳指",
            )
        ]
        constrained, warnings = evaluate_execution_constraints(
            actions=actions,
            reports=reports,
            pending_orders=[PendingOrder(fund_code="270042", platform="alipay", pending_buy_amount=10.0)],
            transactions=[],
            target_profiles=[TargetProfile(fund_code="270042", aggressive_weight=0.3, theme="纳指")],
            market_state=MarketState(as_of=date(2026, 5, 13), theme_strength_map={"纳指": 0.2}),
        )
        self.assertTrue(constrained[0].blocked)
        self.assertTrue(warnings)

    def test_advisor_market_state_suggestion_is_not_duplicated_without_pending_orders(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            ledger_path = Path(temp_dir) / "ledger.csv"
            targets_path = Path(temp_dir) / "targets.csv"
            market_state_path = Path(temp_dir) / "market_state.json"
            ledger_path.write_text(
                "fund_code,shares,cost_amount,platform,fund_name\n270042,10,100,alipay,广发纳斯达克100ETF联接(QDII)A\n",
                encoding="utf-8",
            )
            targets_path.write_text(
                (
                    "fund_code,fund_name,category,theme,aggressive_weight,balanced_weight,max_weight,min_weight,cooldown_days,"
                    "allow_incremental_buy,allow_trim,note\n"
                    "270042,广发纳斯达克100ETF联接(QDII)A,QDII,纳指,0.40,0.30,0.45,0,2,true,true,test\n"
                ),
                encoding="utf-8",
            )
            write_market_state(
                market_state_path,
                MarketState(
                    as_of=date(2026, 5, 13),
                    market_phase="risk_on",
                    rotation_mode="trend_continuation",
                    risk_bias="aggressive",
                    primary_theme="纳指",
                    theme_strength_map={"纳指": 0.8},
                ),
            )
            snapshot = {
                "270042": FundSnapshot(
                    code="270042",
                    name="广发纳斯达克100ETF联接(QDII)A",
                    fund_type="QDII",
                    latest_nav_date=date(2026, 5, 13),
                    latest_nav=10.0,
                    estimated_nav=10.1,
                    estimated_change_pct=1.0,
                    estimated_time=None,
                )
            }
            with patch("fund_agent.datasource.EastmoneyClient.fetch_snapshots", return_value=snapshot):
                advisor = build_advisor_report(
                    ledger_path=str(ledger_path),
                    targets_path=str(targets_path),
                    market_state_path=str(market_state_path),
                )

        continuation_lines = [item for item in advisor.expected_report.suggestions if "主线延续" in item]
        primary_theme_lines = [item for item in advisor.expected_report.suggestions if "纳指" in item]
        self.assertEqual(len(continuation_lines), 1)
        self.assertEqual(len(primary_theme_lines), 1)


if __name__ == "__main__":
    unittest.main()
