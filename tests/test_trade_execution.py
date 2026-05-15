from __future__ import annotations

import tempfile
import unittest
import subprocess
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from fund_agent.models import (
    BroadMarketSnapshot,
    FundSnapshot,
    IndexQuote,
    MarketBreadth,
    PositionReport,
    TacticalSignal,
    ThemeTacticalContext,
)
from fund_agent.trade_execution import TradeExecutionConfig, persist_trade_execution_result, run_trade_execution


SH_TZ = ZoneInfo("Asia/Shanghai")


class TradeExecutionTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tracking_index_patcher = patch(
            "fund_agent.trade_execution.BroadMarketClient.fetch_index_quote_by_secid",
            return_value=_build_tracking_index_quote(),
        )
        self._tracking_index_patcher.start()
        self._proxy_quote_patcher = patch(
            "fund_agent.trade_execution._collect_proxy_etf_quotes",
            return_value=({}, []),
        )
        self._proxy_quote_patcher.start()

    def tearDown(self) -> None:
        self._proxy_quote_patcher.stop()
        self._tracking_index_patcher.stop()

    def test_after_1500_forces_plan_only(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            ledger_path, targets_path = _write_minimal_inputs(temp_dir)
            with (
                patch("fund_agent.datasource.EastmoneyClient.fetch_snapshots", return_value=_build_snapshots()),
                patch("fund_agent.trade_execution.BroadMarketClient.fetch_snapshot", return_value=_build_market_snapshot()),
                patch("fund_agent.trade_execution.EastmoneyBoardClient.build_snapshot", return_value=_build_board_snapshot()),
            ):
                result = run_trade_execution(
                    TradeExecutionConfig(
                        ledger_path=str(ledger_path),
                        targets_path=str(targets_path),
                        now=datetime(2026, 5, 14, 15, 1, tzinfo=SH_TZ),
                    )
                )

        self.assertEqual(result.decision, "只做计划不执行")
        self.assertIn("当前时间已过 15:00", result.markdown)

    def test_missing_breadth_downgrades_to_plan_only(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            ledger_path, targets_path = _write_minimal_inputs(temp_dir)
            market_snapshot = _build_market_snapshot()
            market_snapshot = BroadMarketSnapshot(
                generated_at=market_snapshot.generated_at,
                indices=market_snapshot.indices,
                breadth=None,
                total_amount_yuan=market_snapshot.total_amount_yuan,
                avg_5d_amount_yuan=market_snapshot.avg_5d_amount_yuan,
                amount_vs_5d_pct=market_snapshot.amount_vs_5d_pct,
                market_flow=market_snapshot.market_flow,
                theme_contexts=market_snapshot.theme_contexts,
                warnings=market_snapshot.warnings,
            )
            with (
                patch("fund_agent.datasource.EastmoneyClient.fetch_snapshots", return_value=_build_snapshots()),
                patch("fund_agent.trade_execution.BroadMarketClient.fetch_snapshot", return_value=market_snapshot),
                patch("fund_agent.trade_execution.EastmoneyBoardClient.build_snapshot", return_value=_build_board_snapshot()),
            ):
                result = run_trade_execution(
                    TradeExecutionConfig(
                        ledger_path=str(ledger_path),
                        targets_path=str(targets_path),
                        now=datetime(2026, 5, 14, 14, 52, tzinfo=SH_TZ),
                    )
                )

        self.assertEqual(result.decision, "只做计划不执行")
        self.assertIn("全市场上涨/下跌家数", result.markdown)
        self.assertIn("数据缺失，此项无法判断", result.markdown)

    def test_output_includes_v2_decision_sections(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            ledger_path, targets_path = _write_minimal_inputs(temp_dir)
            with (
                patch("fund_agent.datasource.EastmoneyClient.fetch_snapshots", return_value=_build_snapshots()),
                patch("fund_agent.trade_execution.BroadMarketClient.fetch_snapshot", return_value=_build_market_snapshot()),
                patch("fund_agent.trade_execution.EastmoneyBoardClient.build_snapshot", return_value=_build_board_snapshot()),
            ):
                result = run_trade_execution(
                    TradeExecutionConfig(
                        ledger_path=str(ledger_path),
                        targets_path=str(targets_path),
                        now=datetime(2026, 5, 14, 14, 52, tzinfo=SH_TZ),
                    )
                )

        self.assertGreaterEqual(result.markdown.count("## "), 6)
        self.assertIn("## 0. 决策摘要", result.markdown)
        self.assertIn("## 1. 最终交易指令", result.markdown)
        self.assertIn("## 2. 下单清单", result.markdown)
        self.assertIn("## 3. 核心证据链", result.markdown)
        self.assertIn("## 4. 失效条件", result.markdown)
        self.assertIn("## 5. 三情景决策树", result.markdown)
        self.assertIn("## 6. 标的动作门槛", result.markdown)
        self.assertIn("交易环境", result.markdown)
        self.assertIn("现金纪律", result.markdown)

    def test_board_snapshot_reuses_preloaded_fund_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            ledger_path, targets_path = _write_minimal_inputs(temp_dir)
            captured_fund_snapshots: list[FundSnapshot | None] = []

            def _capture_build_snapshot(*args, **kwargs):
                captured_fund_snapshots.append(kwargs.get("fund_snapshot"))
                return _build_board_snapshot()

            with (
                patch("fund_agent.datasource.EastmoneyClient.fetch_snapshots", return_value=_build_snapshots()),
                patch("fund_agent.trade_execution.BroadMarketClient.fetch_snapshot", return_value=_build_market_snapshot()),
                patch("fund_agent.trade_execution.EastmoneyBoardClient.build_snapshot", side_effect=_capture_build_snapshot),
            ):
                run_trade_execution(
                    TradeExecutionConfig(
                        ledger_path=str(ledger_path),
                        targets_path=str(targets_path),
                        now=datetime(2026, 5, 14, 14, 52, tzinfo=SH_TZ),
                    )
                )

        self.assertTrue(captured_fund_snapshots)
        self.assertTrue(any(item is not None for item in captured_fund_snapshots))

    def test_result_carries_observability_and_strategy_version(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            ledger_path, targets_path = _write_minimal_inputs(temp_dir)
            with (
                patch("fund_agent.datasource.EastmoneyClient.fetch_snapshots", return_value=_build_snapshots()),
                patch("fund_agent.trade_execution.BroadMarketClient.fetch_snapshot", return_value=_build_market_snapshot()),
                patch("fund_agent.trade_execution.EastmoneyBoardClient.build_snapshot", return_value=_build_board_snapshot()),
            ):
                result = run_trade_execution(
                    TradeExecutionConfig(
                        ledger_path=str(ledger_path),
                        targets_path=str(targets_path),
                        now=datetime(2026, 5, 14, 14, 52, tzinfo=SH_TZ),
                    )
                )

        self.assertEqual(result.strategy_version, "fund-workspace-v1")
        self.assertEqual(result.observability.strategy_version, "fund-workspace-v1")
        self.assertIn(result.observability.block_stage, {"market_weak", "market_and_theme_weak"})
        self.assertTrue(result.observability.market_is_weak)
        self.assertGreaterEqual(result.observability.blocked_action_count, 0)
        self.assertEqual(result.observability.market_environment_state, "reduce_only")
        self.assertEqual(result.observability.market_stage, "risk_release_day_1")
        self.assertIn("cash_recommended_reserve_pct", result.observability.key_metrics)

    def test_thematic_index_fund_uses_tracking_index_before_board(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            ledger_path, targets_path = _write_minimal_inputs(temp_dir)
            with (
                patch("fund_agent.datasource.EastmoneyClient.fetch_snapshots", return_value=_build_snapshots()),
                patch("fund_agent.trade_execution.BroadMarketClient.fetch_snapshot", return_value=_build_market_snapshot()),
                patch("fund_agent.trade_execution.EastmoneyBoardClient.build_snapshot", return_value=_build_board_snapshot()),
            ):
                result = run_trade_execution(
                    TradeExecutionConfig(
                        ledger_path=str(ledger_path),
                        targets_path=str(targets_path),
                        now=datetime(2026, 5, 14, 14, 52, tzinfo=SH_TZ),
                    )
                )

        self.assertEqual(result.observability.block_stage, "market_and_theme_weak")
        self.assertIn("主仓主口径/跟踪指数 电网设备主题(931994)", result.markdown)
        self.assertIn("涨跌 -3.24%", result.markdown)
        self.assertIn("主仓主口径", result.markdown)
        self.assertIn("主仓主口径三者", result.markdown)

    def test_execution_evidence_includes_per_fund_primary_quote_matrix(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            ledger_path, targets_path = _write_minimal_inputs(temp_dir)
            with (
                patch("fund_agent.datasource.EastmoneyClient.fetch_snapshots", return_value=_build_snapshots()),
                patch("fund_agent.trade_execution.BroadMarketClient.fetch_snapshot", return_value=_build_market_snapshot()),
                patch("fund_agent.trade_execution.EastmoneyBoardClient.build_snapshot", return_value=_build_board_snapshot()),
            ):
                result = run_trade_execution(
                    TradeExecutionConfig(
                        ledger_path=str(ledger_path),
                        targets_path=str(targets_path),
                        now=datetime(2026, 5, 14, 14, 52, tzinfo=SH_TZ),
                    )
                )

        self.assertIn("持仓基金主口径/场内代理矩阵", result.markdown)
        self.assertIn("025832:跟踪指数 电网设备主题(931994)", result.markdown)
        self.assertIn("；代理 电网设备ETF易方达(560390)=缺失", result.markdown)
        self.assertIn("110020:跟踪指数", result.markdown)

    def test_matrix_marks_proxy_same_as_primary_when_etf_is_the_primary_signal(self) -> None:
        position = _build_position_report("000216", "华安黄金ETF联接A")
        with patch(
            "fund_agent.trade_execution.datetime",
            wraps=datetime,
        ):
            from fund_agent.trade_execution import _build_primary_quote_matrix_evidence

            matrix = _build_primary_quote_matrix_evidence(
                [position],
                {"000216": IndexQuote("518880", "黄金ETF华安", 7.038, -2.46, 6234000000.0, 5.0, 4.1)},
                {"000216": IndexQuote("518880", "黄金ETF华安", 7.038, -2.46, 6234000000.0, 5.0, 4.1)},
            )

        self.assertIsNotNone(matrix)
        assert matrix is not None
        self.assertIn("000216:目标ETF 黄金ETF华安(518880)", matrix["value"])
        self.assertIn("代理=同主口径", matrix["value"])

    def test_missing_tactical_primary_quote_is_hard_missing_data(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            ledger_path, targets_path = _write_minimal_inputs(temp_dir)
            with (
                patch("fund_agent.datasource.EastmoneyClient.fetch_snapshots", return_value=_build_snapshots()),
                patch("fund_agent.trade_execution.BroadMarketClient.fetch_snapshot", return_value=_build_market_snapshot()),
                patch("fund_agent.trade_execution.EastmoneyBoardClient.build_snapshot", return_value=_build_board_snapshot()),
                patch(
                    "fund_agent.trade_execution.BroadMarketClient.fetch_index_quote_by_secid",
                    side_effect=RuntimeError("primary quote source down"),
                ),
            ):
                result = run_trade_execution(
                    TradeExecutionConfig(
                        ledger_path=str(ledger_path),
                        targets_path=str(targets_path),
                        now=datetime(2026, 5, 14, 14, 52, tzinfo=SH_TZ),
                    )
                )

        self.assertEqual(result.observability.block_stage, "missing_key_data")
        self.assertTrue(any("主仓主口径缺失:025832" in item for item in result.observability.key_data_missing))
        self.assertTrue(any("primary_quote_unavailable:025832" in item for item in result.observability.market_warnings))

    def test_proxy_quote_prevents_hard_missing_data_when_primary_quote_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            ledger_path, targets_path = _write_minimal_inputs(temp_dir)
            with (
                patch("fund_agent.datasource.EastmoneyClient.fetch_snapshots", return_value=_build_snapshots()),
                patch("fund_agent.trade_execution.BroadMarketClient.fetch_snapshot", return_value=_build_market_snapshot()),
                patch("fund_agent.trade_execution.EastmoneyBoardClient.build_snapshot", return_value=_build_board_snapshot()),
                patch(
                    "fund_agent.trade_execution.BroadMarketClient.fetch_index_quote_by_secid",
                    side_effect=RuntimeError("primary quote source down"),
                ),
                patch(
                    "fund_agent.trade_execution._collect_proxy_etf_quotes",
                    return_value=(
                        {
                            "025832": IndexQuote(
                                "560390",
                                "电网设备ETF易方达",
                                1.045,
                                -3.15,
                                211728368.0,
                                14.52,
                                4.63,
                            )
                        },
                        [],
                    ),
                ),
            ):
                result = run_trade_execution(
                    TradeExecutionConfig(
                        ledger_path=str(ledger_path),
                        targets_path=str(targets_path),
                        now=datetime(2026, 5, 14, 14, 52, tzinfo=SH_TZ),
                    )
                )

        self.assertIn("持仓基金主口径/场内代理矩阵", result.markdown)
        self.assertIn("025832:跟踪指数 电网设备主题(931994)=缺失；代理 电网设备ETF易方达(560390)", result.markdown)
        self.assertIn("涨跌 -3.15%", result.markdown)
        self.assertNotEqual(result.observability.block_stage, "missing_key_data")
        self.assertFalse(any("主仓主口径缺失:025832" in item for item in result.observability.key_data_missing))

    def test_collect_proxy_etf_quotes_parses_subprocess_rows(self) -> None:
        self._proxy_quote_patcher.stop()
        self.addCleanup(self._proxy_quote_patcher.start)
        completed = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout=(
                '[{"code":"560390","name":"电网设备ETF易方达","latest":"1.045",'
                '"pct_change":"-3.15","amount":"211728368","turnover":"14.52","amplitude":"4.63"}]'
            ).encode("utf-8"),
            stderr=b"",
        )
        position = _build_position_report("025832", "天弘中证电网设备主题指数A")
        with (
            patch("fund_agent.trade_execution.Path.exists", return_value=True),
            patch("fund_agent.trade_execution.subprocess.run", return_value=completed),
        ):
            from fund_agent.trade_execution import _collect_proxy_etf_quotes

            quotes, warnings = _collect_proxy_etf_quotes([position])

        self.assertEqual(warnings, [])
        self.assertIn("025832", quotes)
        self.assertEqual(quotes["025832"].symbol, "560390")
        self.assertEqual(quotes["025832"].pct_change, -3.15)
        self.assertEqual(quotes["025832"].amount_yuan, 211728368.0)

    def test_persist_trade_execution_result_writes_report_and_observability(self) -> None:
        report_exists = False
        observability_exists = False
        with tempfile.TemporaryDirectory() as temp_dir:
            ledger_path, targets_path = _write_minimal_inputs(temp_dir)
            with (
                patch("fund_agent.datasource.EastmoneyClient.fetch_snapshots", return_value=_build_snapshots()),
                patch("fund_agent.trade_execution.BroadMarketClient.fetch_snapshot", return_value=_build_market_snapshot()),
                patch("fund_agent.trade_execution.EastmoneyBoardClient.build_snapshot", return_value=_build_board_snapshot()),
            ):
                result = run_trade_execution(
                    TradeExecutionConfig(
                        ledger_path=str(ledger_path),
                        targets_path=str(targets_path),
                        now=datetime(2026, 5, 14, 14, 52, tzinfo=SH_TZ),
                    )
                )
                persisted = persist_trade_execution_result(result, output_dir=temp_dir)
                report_exists = Path(persisted.report_path or "").exists()
                observability_exists = Path(persisted.observability_path or "").exists()

        self.assertIsNotNone(persisted.report_path)
        self.assertIsNotNone(persisted.observability_path)
        self.assertTrue(report_exists)
        self.assertTrue(observability_exists)


def _write_minimal_inputs(temp_dir: str) -> tuple[Path, Path]:
    ledger_path = Path(temp_dir) / "ledger.csv"
    targets_path = Path(temp_dir) / "targets.csv"
    ledger_path.write_text(
        (
            "fund_code,shares,cost_amount,platform,fund_name\n"
            "025832,100,1000,alipay,天弘中证电网设备主题指数A\n"
            "110020,100,1200,alipay,易方达沪深300ETF联接A\n"
        ),
        encoding="utf-8",
    )
    targets_path.write_text(
        (
            "fund_code,fund_name,category,theme,aggressive_weight,balanced_weight,max_weight,min_weight,cooldown_days,"
            "allow_incremental_buy,allow_trim,note\n"
            "025832,天弘中证电网设备主题指数A,权益指数,电网设备,0.35,0.30,0.40,0,2,true,true,test\n"
            "110020,易方达沪深300ETF联接A,权益指数,沪深300,0.65,0.60,0.70,0,2,true,true,test\n"
        ),
        encoding="utf-8",
    )
    return ledger_path, targets_path


def _build_snapshots() -> dict[str, FundSnapshot]:
    return {
        "025832": FundSnapshot(
            code="025832",
            name="天弘中证电网设备主题指数A",
            fund_type="权益指数",
            latest_nav_date=datetime(2026, 5, 13).date(),
            latest_nav=1.40,
            estimated_nav=1.36,
            estimated_change_pct=-2.80,
            estimated_time=datetime(2026, 5, 14, 14, 50),
        ),
        "110020": FundSnapshot(
            code="110020",
            name="易方达沪深300ETF联接A",
            fund_type="权益指数",
            latest_nav_date=datetime(2026, 5, 13).date(),
            latest_nav=1.95,
            estimated_nav=1.92,
            estimated_change_pct=-1.60,
            estimated_time=datetime(2026, 5, 14, 14, 50),
        ),
    }


def _build_market_snapshot() -> BroadMarketSnapshot:
    return BroadMarketSnapshot(
        generated_at=datetime(2026, 5, 14, 14, 50, tzinfo=SH_TZ),
        indices={
            "上证": IndexQuote("000001.SH", "上证指数", 3200.0, -1.20, 1.2e12, 1.5, 2.0),
            "深成": IndexQuote("399001.SZ", "深证成指", 10000.0, -1.90, 1.3e12, 2.5, 3.0),
            "创业板": IndexQuote("399006.SZ", "创业板指", 2100.0, -2.30, 7.0e11, 3.0, 3.5),
            "沪深300": IndexQuote("000300.SH", "沪深300", 3600.0, -1.60, 8.0e11, 1.0, 2.1),
            "科创50": IndexQuote("000688.SH", "科创50", 900.0, -2.40, 1.6e11, 2.5, 4.0),
            "中证1000": IndexQuote("000852.SH", "中证1000", 5400.0, -1.80, 6.0e11, 2.8, 2.9),
        },
        breadth=MarketBreadth(5000, 1200, 3600, 200, 40, 30, 2.5e12, "unit-test"),
        total_amount_yuan=2.5e12,
        avg_5d_amount_yuan=2.0e12,
        amount_vs_5d_pct=25.0,
        market_flow=TacticalSignal(
            name="market_flow",
            source="unit-test",
            trade_date="20260514",
            as_of=datetime(2026, 5, 14, 14, 50, tzinfo=SH_TZ),
            signal="risk_off",
            summary="大盘主力净流入 -1200.00亿，净占比 -4.00%，超大单 -700.00亿，大单 -500.00亿",
        ),
        theme_contexts={
            "025832": ThemeTacticalContext(
                fund_code="025832",
                theme_name="电网设备",
                concept_flow=TacticalSignal(
                    name="theme_concept_flow",
                    source="unit-test",
                    trade_date="20260514",
                    signal="confirmed_weakness",
                    summary="电网设备净流出",
                ),
            )
        },
    )


def _build_board_snapshot() -> dict[str, object]:
    return {
        "board_code": "BK0457",
        "board_name": "电网设备",
        "spot": {"pct_change": -2.80, "amount": 3.2e10, "turnover": 4.1, "amplitude": 3.6},
        "breadth": {"up": 10, "down": 85, "flat": 5, "count": 100},
        "errors": [],
    }


def _build_tracking_index_quote() -> IndexQuote:
    return IndexQuote(
        symbol="931994",
        name="电网设备主题",
        latest=3487.94,
        pct_change=-3.24,
        amount_yuan=9.3687159082e10,
        turnover_pct=None,
        amplitude_pct=4.68,
    )


def _build_position_report(fund_code: str, fund_name: str) -> PositionReport:
    return PositionReport(
        fund_code=fund_code,
        fund_name=fund_name,
        platform="alipay",
        fund_type="权益指数",
        shares=100.0,
        cost_amount=1000.0,
        cost_nav=1.0,
        current_nav=1.0,
        current_value=1000.0,
        pnl_amount=0.0,
        pnl_pct=0.0,
        weight=0.5,
        latest_nav_date=datetime(2026, 5, 13).date(),
        estimated_time=datetime(2026, 5, 14, 14, 50),
        managers=(),
        current_scale_billion=None,
        target_weight=0.35,
        period_returns={},
        top_holdings=(),
        note="",
    )


if __name__ == "__main__":
    unittest.main()
