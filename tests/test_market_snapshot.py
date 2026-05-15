from __future__ import annotations

from datetime import datetime, timedelta
import unittest
from unittest.mock import Mock, patch

import pandas as pd

from fund_agent.decision_engine import evaluate_market_environment, evaluate_market_stage
from fund_agent.market_snapshot import BroadMarketClient, market_snapshot_to_dict
from fund_agent.models import BroadMarketSnapshot, IndexQuote, MarketBreadth, TacticalSignal, ThemeTacticalContext


class BroadMarketBreadthTest(unittest.TestCase):
    def test_fetch_market_breadth_aggregates_paginated_rows(self) -> None:
        client = BroadMarketClient(settings={"market_snapshot": {"breadth_page_size": 2, "per_host_retries": 1}})
        page1 = {
            "data": {
                "total": 3,
                "diff": [
                    {"f12": "000001", "f2": 10.0, "f3": 1.2, "f6": 1000},
                    {"f12": "000002", "f2": 10.0, "f3": -2.5, "f6": 2000},
                ],
            }
        }
        page2 = {
            "data": {
                "total": 3,
                "diff": [
                    {"f12": "000003", "f2": 10.0, "f3": 0.0, "f6": 3000},
                ],
            }
        }
        with patch.object(client, "_request_json", side_effect=[(page1, "https://example.test"), (page2, "https://example.test")]):
            breadth = client.fetch_market_breadth()

        self.assertEqual(breadth.total_count, 3)
        self.assertEqual(breadth.up_count, 1)
        self.assertEqual(breadth.down_count, 1)
        self.assertEqual(breadth.flat_count, 1)
        self.assertEqual(breadth.amount_total_yuan, 6000.0)

    def test_fetch_market_breadth_from_eastmoney_rejects_incomplete_pagination(self) -> None:
        client = BroadMarketClient(settings={"market_snapshot": {"breadth_page_size": 2, "per_host_retries": 1}})
        page1 = {
            "data": {
                "total": 5,
                "diff": [
                    {"f12": "000001", "f2": 10.0, "f3": 1.2, "f6": 1000},
                    {"f12": "000002", "f2": 10.0, "f3": -2.5, "f6": 2000},
                ],
            }
        }
        page2 = {"data": {"total": 5, "diff": []}}
        with patch.object(client, "_request_json", side_effect=[(page1, "https://example.test"), (page2, "https://example.test")]):
            with self.assertRaisesRegex(RuntimeError, "breadth pagination incomplete"):
                client.fetch_market_breadth_from_eastmoney()

    def test_fetch_market_breadth_accepts_high_coverage_partial_pagination(self) -> None:
        client = BroadMarketClient(settings={"market_snapshot": {"breadth_page_size": 2, "per_host_retries": 1, "breadth_min_coverage": 0.8}})
        page1 = {
            "data": {
                "total": 5,
                "diff": [
                    {"f12": "000001", "f2": 10.0, "f3": 1.2, "f6": 1000},
                    {"f12": "000002", "f2": 10.0, "f3": -2.5, "f6": 2000},
                ],
            }
        }
        page2 = {
            "data": {
                "total": 5,
                "diff": [
                    {"f12": "000003", "f2": 10.0, "f3": 0.0, "f6": 3000},
                    {"f12": "000004", "f2": 10.0, "f3": 3.0, "f6": 4000},
                ],
            }
        }
        page3 = {"data": {"total": 5, "diff": []}}
        with patch.object(client, "_request_json", side_effect=[(page1, "https://example.test"), (page2, "https://example.test"), (page3, "https://example.test")]):
            breadth = client.fetch_market_breadth_from_eastmoney()

        self.assertEqual(breadth.total_count, 4)
        self.assertTrue(any("partial_accepted" in item for item in breadth.warnings))

    def test_fetch_market_breadth_falls_back_to_tencent(self) -> None:
        client = BroadMarketClient(settings={"market_snapshot": {"tencent_page_size": 2, "per_host_retries": 1}})
        page1 = {
            "total": 3,
            "rank_list": [
                {"code": "sz000001", "name": "平安银行", "zdf": "1.10", "turnover": "10", "stock_type": "GP-A"},
                {"code": "sz300001", "name": "特锐德", "zdf": "-20.00", "turnover": "20", "stock_type": "GP-A-CYB"},
            ],
        }
        page2 = {
            "total": 3,
            "rank_list": [
                {"code": "bj430047", "name": "诺思兰德", "zdf": "0.00", "turnover": "30", "stock_type": "GP"},
            ],
        }
        with (
            patch.object(client, "fetch_market_breadth_from_eastmoney", side_effect=RuntimeError("eastmoney down")),
            patch.object(client, "_request_tencent_rank_page", side_effect=[page1, page2]),
        ):
            breadth = client.fetch_market_breadth()

        self.assertEqual(breadth.source, "tencent_rank_paged")
        self.assertEqual(breadth.total_count, 3)
        self.assertEqual(breadth.up_count, 1)
        self.assertEqual(breadth.down_count, 1)
        self.assertEqual(breadth.flat_count, 1)
        self.assertEqual(breadth.limit_up_count, 0)
        self.assertEqual(breadth.limit_down_count, 1)
        self.assertEqual(breadth.amount_total_yuan, 600000.0)
        self.assertTrue(any("market_breadth_fallback_used" in item for item in breadth.warnings))

    def test_fetch_index_quotes_falls_back_to_tencent(self) -> None:
        client = BroadMarketClient(settings={"market_snapshot": {"per_host_retries": 1}})
        tencent_fields = [""] * 44
        tencent_fields[1] = "上证指数"
        tencent_fields[3] = "4177.92"
        tencent_fields[32] = "-1.52"
        tencent_fields[37] = "149811680"
        tencent_fields[38] = "1.59"
        tencent_fields[43] = "1.91"
        with (
            patch.object(client, "_fetch_eastmoney_index_quote", side_effect=RuntimeError("eastmoney stock host down")),
            patch.object(
                client,
                "_request_tencent_quote_fields",
                return_value=tencent_fields,
            ),
        ):
            quotes, warnings = client.fetch_index_quotes()

        self.assertIn("上证", quotes)
        self.assertEqual(quotes["上证"].latest, 4177.92)
        self.assertEqual(quotes["上证"].pct_change, -1.52)
        self.assertEqual(quotes["上证"].amount_yuan, 1498116800000.0)
        self.assertTrue(any("fallback=tencent_quote" in item for item in warnings))

    def test_fetch_primary_quote_can_use_push2delay_host(self) -> None:
        client = BroadMarketClient(
            settings={
                "market_snapshot": {
                    "per_host_retries": 1,
                    "stock_hosts": ("https://push2delay.eastmoney.com/api/qt/stock/get",),
                }
            }
        )
        payload = {
            "data": {
                "f43": 348794,
                "f48": 93687159082.0,
                "f57": "931994",
                "f58": "电网设备主题",
                "f168": 444,
                "f170": -324,
                "f171": 468,
            }
        }
        with patch.object(client, "_request_json", return_value=(payload, "https://push2delay.eastmoney.com/api/qt/stock/get")):
            quote = client.fetch_index_quote_by_secid("电网设备主题", "2.931994", "931994")

        self.assertEqual(quote.symbol, "931994")
        self.assertEqual(quote.name, "电网设备主题")
        self.assertEqual(quote.latest, 3487.94)
        self.assertEqual(quote.pct_change, -3.24)
        self.assertEqual(quote.amount_yuan, 93687159082.0)
        self.assertEqual(quote.amplitude_pct, 4.68)

    def test_fetch_snapshot_attaches_tactical_signals(self) -> None:
        client = BroadMarketClient(settings={"market_snapshot": {"per_host_retries": 1}})
        with (
            patch.object(client, "fetch_index_quotes", return_value=({}, [])),
            patch.object(client, "fetch_market_breadth", side_effect=RuntimeError("skip breadth")),
            patch.object(client, "fetch_recent_total_amount_history", return_value={"20260513": 1.0}),
            patch("fund_agent.market_snapshot.has_tushare_credentials", return_value=True),
            patch.object(
                client,
                "fetch_tactical_signals",
                return_value=(
                    TacticalSignal(name="market_flow", source="unit-test", trade_date="20260514", signal="risk_off", summary="unit"),
                    {"025832": ThemeTacticalContext(fund_code="025832", theme_name="电网设备")},
                    [],
                ),
            ),
        ):
            snapshot = client.fetch_snapshot()

        self.assertIsNotNone(snapshot.market_flow)
        self.assertIn("025832", snapshot.theme_contexts)

    def test_fetch_snapshot_uses_cache_within_ttl(self) -> None:
        client = BroadMarketClient(settings={"market_snapshot": {"snapshot_cache_ttl_seconds": 30}})
        fixed_now = datetime(2026, 5, 14, 14, 52, 0)

        with (
            patch("fund_agent.market_snapshot.datetime") as dt_mock,
            patch.object(client, "fetch_index_quotes", return_value=({}, [])) as fetch_index_quotes,
            patch.object(client, "fetch_market_breadth", return_value=None),
            patch.object(client, "fetch_recent_total_amount_history", return_value={}),
            patch("fund_agent.market_snapshot.has_tushare_credentials", return_value=False),
        ):
            dt_mock.now.return_value = fixed_now
            first = client.fetch_snapshot()
            dt_mock.now.return_value = fixed_now + timedelta(seconds=5)
            second = client.fetch_snapshot()

        self.assertIs(first, second)
        self.assertEqual(fetch_index_quotes.call_count, 1)

    def test_fetch_snapshot_cache_expires(self) -> None:
        client = BroadMarketClient(settings={"market_snapshot": {"snapshot_cache_ttl_seconds": 1}})
        fixed_now = datetime(2026, 5, 14, 14, 52, 0)

        with (
            patch("fund_agent.market_snapshot.datetime") as dt_mock,
            patch.object(client, "fetch_index_quotes", return_value=({}, [])) as fetch_index_quotes,
            patch.object(client, "fetch_market_breadth", return_value=None),
            patch.object(client, "fetch_recent_total_amount_history", return_value={}),
            patch("fund_agent.market_snapshot.has_tushare_credentials", return_value=False),
        ):
            dt_mock.now.return_value = fixed_now
            client.fetch_snapshot()
            dt_mock.now.return_value = fixed_now + timedelta(seconds=2)
            client.fetch_snapshot()

        self.assertEqual(fetch_index_quotes.call_count, 2)

    def test_fetch_market_breadth_uses_cache_within_ttl(self) -> None:
        client = BroadMarketClient(settings={"market_snapshot": {"breadth_cache_ttl_seconds": 30}})
        fixed_now = datetime(2026, 5, 14, 14, 52, 0)
        breadth = Mock()
        breadth.warnings = ()

        with (
            patch("fund_agent.market_snapshot.datetime") as dt_mock,
            patch.object(client, "fetch_market_breadth_from_eastmoney", return_value=breadth) as fetch_eastmoney,
        ):
            dt_mock.now.return_value = fixed_now
            first = client.fetch_market_breadth()
            dt_mock.now.return_value = fixed_now + timedelta(seconds=5)
            second = client.fetch_market_breadth()

        self.assertIs(first, second)
        self.assertEqual(fetch_eastmoney.call_count, 1)

    def test_request_json_reuses_session(self) -> None:
        client = BroadMarketClient(settings={"market_snapshot": {"per_host_retries": 1}})
        response = Mock()
        response.json.return_value = {"data": {}}
        response.raise_for_status.return_value = None
        session = Mock()
        session.get.return_value = response

        with patch.object(client, "_new_session", return_value=session) as new_session:
            client._request_json(("https://example.test",), params={"pn": "1"})
            client._request_json(("https://example.test",), params={"pn": "2"})

        self.assertEqual(new_session.call_count, 1)

    def test_strategy_profile_thresholds_drive_market_flow_signal(self) -> None:
        client = BroadMarketClient(
            settings={
                "market_snapshot": {"per_host_retries": 1},
                "strategy_profile": {
                    "version": "unit-test-v2",
                    "market_flow_risk_on_yuan": 1.0,
                    "market_flow_risk_off_yuan": -1.0,
                    "northbound_risk_on_yi": 1.0,
                    "northbound_risk_off_yi": -1.0,
                },
            }
        )

        class _Frame:
            empty = False

            class _Row(dict):
                def get(self, key, default=None):
                    return super().get(key, default)

            @property
            def iloc(self):
                class _ILoc:
                    def __getitem__(self, index):
                        return _Frame._Row({"net_amount": 2.0, "net_amount_rate": 0.1, "buy_elg_amount": 1.0, "buy_lg_amount": 1.0, "trade_date": "20260514"})

                return _ILoc()

        signal = client._build_market_flow_signal(_Frame())
        self.assertIsNotNone(signal)
        self.assertEqual(signal.signal, "risk_on")

    def test_tushare_theme_signal_accepts_column_aliases(self) -> None:
        client = BroadMarketClient(settings={"market_snapshot": {"per_host_retries": 1}})
        entry = Mock()
        entry.ths_concept_codes = ("885311.TI",)
        entry.ths_industry_keywords = ("电力设备",)
        entry.theme_name = "电网设备"

        concept_signal = client._build_concept_flow_signal(
            entry,
            pd.DataFrame(
                [
                    {
                        "code": "885311.TI",
                        "concept_name": "智能电网",
                        "pct_chg": 1.2,
                        "net_mf_amount": 3.4,
                    }
                ]
            ),
        )
        industry_signal = client._build_industry_flow_signal(
            entry,
            pd.DataFrame(
                [
                    {
                        "name": "电力设备",
                        "pct_chg": -0.5,
                        "net_mf_amount": -2.0,
                    }
                ]
            ),
        )

        self.assertIsNotNone(concept_signal)
        self.assertEqual(concept_signal.metrics["ts_code"], "885311.TI")
        self.assertEqual(concept_signal.metrics["net_amount"], 3.4)
        self.assertIsNotNone(industry_signal)
        self.assertEqual(industry_signal.signal, "confirmed_weakness")

    def test_fetch_tactical_signals_uses_trade_date_for_market_moneyflow(self) -> None:
        client = BroadMarketClient(settings={"market_snapshot": {"per_host_retries": 1}})
        calls: dict[str, list[dict[str, object]]] = {
            "market": [],
            "hsgt": [],
            "concept": [],
            "industry": [],
        }

        class _Pro:
            def moneyflow_mkt_dc(self, **kwargs: object) -> pd.DataFrame:
                calls["market"].append(kwargs)
                return pd.DataFrame([{"trade_date": "20260514", "net_amount": -100.0}])

            def moneyflow_hsgt(self, **kwargs: object) -> pd.DataFrame:
                calls["hsgt"].append(kwargs)
                return pd.DataFrame([{"trade_date": "20260514", "north_money": 10.0}])

            def moneyflow_cnt_ths(self, **kwargs: object) -> pd.DataFrame:
                calls["concept"].append(kwargs)
                return pd.DataFrame()

            def moneyflow_ind_ths(self, **kwargs: object) -> pd.DataFrame:
                calls["industry"].append(kwargs)
                return pd.DataFrame()

        with patch("fund_agent.market_snapshot.init_tushare_pro", return_value=_Pro()):
            client.fetch_tactical_signals()

        self.assertIn("trade_date", calls["market"][0])
        self.assertNotIn("start_date", calls["market"][0])
        self.assertIn("start_date", calls["hsgt"][0])

    def test_decision_engine_classifies_high_volume_selloff(self) -> None:
        snapshot = BroadMarketSnapshot(
            generated_at=datetime(2026, 5, 15, 15, 1, 0),
            indices={
                "上证": IndexQuote("000001.SH", "上证指数", 4135.39, -1.02, 1.5e12, 1.52, 1.86),
                "深成": IndexQuote("399001.SZ", "深证成指", 15561.37, -1.17, 1.8e12, 3.5, 2.59),
                "创业板": IndexQuote("399006.SZ", "创业板指", 3929.06, -0.56, 8.8e11, 4.67, 3.35),
                "沪深300": IndexQuote("000300.SH", "沪深300", 4859.59, -1.12, 8.8e11, 0.84, 2.09),
                "科创50": IndexQuote("000688.SH", "科创50", 1696.26, -1.67, 1.9e11, 3.14, 5.79),
                "中证1000": IndexQuote("000852.SH", "中证1000", 8682.65, -1.09, 7.3e11, 3.59, 2.63),
            },
            breadth=MarketBreadth(5517, 1816, 3584, 117, 75, 48, 3.37e12, "unit-test"),
            total_amount_yuan=3.37e12,
            avg_5d_amount_yuan=2.75e12,
            amount_vs_5d_pct=22.38,
            market_flow=TacticalSignal(
                name="market_flow",
                source="unit-test",
                trade_date="20260515",
                signal="divergent",
                metrics={"net_amount": -1134.39e8},
                summary="main outflow",
            ),
        )

        environment = evaluate_market_environment(snapshot)
        stage = evaluate_market_stage(snapshot, environment)

        self.assertEqual(environment.state, "reduce_only")
        self.assertEqual(environment.label_cn, "只减不增")
        self.assertEqual(stage.stage, "risk_release_day_1")
        self.assertIn("new_theme_buy", environment.blocked_actions)

    def test_market_snapshot_dict_includes_decision_fields(self) -> None:
        snapshot = BroadMarketSnapshot(
            generated_at=datetime(2026, 5, 15, 15, 1, 0),
            indices={"沪深300": IndexQuote("000300.SH", "沪深300", 1.0, 1.0, 1e8, None, None)},
            breadth=MarketBreadth(10, 8, 2, 0, 1, 0, 1e8, "unit-test"),
            total_amount_yuan=1e8,
            avg_5d_amount_yuan=9e7,
            amount_vs_5d_pct=11.11,
        )
        environment = evaluate_market_environment(snapshot)
        stage = evaluate_market_stage(snapshot, environment)
        snapshot = BroadMarketSnapshot(
            generated_at=snapshot.generated_at,
            indices=snapshot.indices,
            breadth=snapshot.breadth,
            total_amount_yuan=snapshot.total_amount_yuan,
            avg_5d_amount_yuan=snapshot.avg_5d_amount_yuan,
            amount_vs_5d_pct=snapshot.amount_vs_5d_pct,
            environment=environment,
            stage=stage,
        )

        payload = market_snapshot_to_dict(snapshot)

        self.assertEqual(payload["environment"]["state"], environment.state)
        self.assertEqual(payload["stage"]["stage"], stage.stage)


if __name__ == "__main__":
    unittest.main()
