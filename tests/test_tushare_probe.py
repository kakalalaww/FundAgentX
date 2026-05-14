from __future__ import annotations

import unittest
from unittest.mock import patch

import pandas as pd

from fund_agent.tushare_probe import format_tushare_probe_report, run_tushare_capability_probe


class _FakePro:
    def moneyflow(self, **_: object) -> pd.DataFrame:
        return pd.DataFrame([{"trade_date": "20250509", "ts_code": "000001.SZ", "net_mf_amount": 1.0}])

    def moneyflow_ths(self, **_: object) -> pd.DataFrame:
        return pd.DataFrame([{"trade_date": "20250509", "ts_code": "000001.SZ", "net_amount": 2.0}])

    def moneyflow_dc(self, **_: object) -> pd.DataFrame:
        return pd.DataFrame([{"trade_date": "20250509", "ts_code": "000001.SZ", "net_amount": 3.0}])

    def moneyflow_hsgt(self, **_: object) -> pd.DataFrame:
        return pd.DataFrame([{"trade_date": "20250509", "north_money": "100.0"}])

    def moneyflow_mkt_dc(self, **_: object) -> pd.DataFrame:
        return pd.DataFrame([{"trade_date": "20250509", "net_amount": -100.0}])

    def moneyflow_ind_ths(self, **_: object) -> pd.DataFrame:
        return pd.DataFrame([{"trade_date": "20250509", "industry": "电力设备", "net_amount": 5.0}])

    def moneyflow_cnt_ths(self, **_: object) -> pd.DataFrame:
        return pd.DataFrame([{"trade_date": "20250509", "name": "智能电网", "net_amount": 6.0}])

    def moneyflow_ind_dc(self, **_: object) -> pd.DataFrame:
        return pd.DataFrame()

    def margin_detail(self, **_: object) -> pd.DataFrame:
        return pd.DataFrame([{"trade_date": "20250509", "rzye": 1.0}])

    def hk_hold(self, **_: object) -> pd.DataFrame:
        return pd.DataFrame([{"trade_date": "20240816", "ratio": 3.36}])

    def top_list(self, **_: object) -> pd.DataFrame:
        return pd.DataFrame([{"trade_date": "20250509", "reason": "龙虎榜"}])

    def top_inst(self, **_: object) -> pd.DataFrame:
        return pd.DataFrame([{"trade_date": "20250509", "exalter": "机构专用"}])

    def stk_holdernumber(self, **_: object) -> pd.DataFrame:
        return pd.DataFrame([{"end_date": "20240930", "holder_num": 1000}])

    def top10_holders(self, **_: object) -> pd.DataFrame:
        return pd.DataFrame([{"end_date": "20240930", "holder_name": "汇金"}])

    def cyq_perf(self, **_: object) -> pd.DataFrame:
        return pd.DataFrame([{"trade_date": "20250509", "winner_rate": 78.11}])

    def cyq_chips(self, **_: object) -> pd.DataFrame:
        return pd.DataFrame([{"trade_date": "20250509", "price": 11.6, "percent": 2.44}])

    def fund_nav(self, **_: object) -> pd.DataFrame:
        return pd.DataFrame([{"nav_date": "20250506", "unit_nav": 1.51}])

    def fund_manager(self, **_: object) -> pd.DataFrame:
        return pd.DataFrame([{"name": "余海燕"}])

    def fund_portfolio(self, **_: object) -> pd.DataFrame:
        return pd.DataFrame([{"end_date": "20241231", "symbol": "601117.SH"}])

    def fund_share(self, **_: object) -> pd.DataFrame:
        return pd.DataFrame([{"trade_date": "20250509", "fd_share": 100.0}])

    def fund_daily(self, **_: object) -> pd.DataFrame:
        return pd.DataFrame([{"trade_date": "20250509", "amount": 123.0}])

    def ths_index(self, **_: object) -> pd.DataFrame:
        return pd.DataFrame([{"ts_code": "885311.TI", "name": "智能电网"}])

    def ths_member(self, **_: object) -> pd.DataFrame:
        return pd.DataFrame([{"ts_code": "885311.TI", "con_code": "000400.SZ"}])

    def rt_etf_sz_iopv(self, **_: object) -> pd.DataFrame:
        return pd.DataFrame([{"ts_code": "159915.SZ", "iopv": 1.0}])


class TushareProbeTest(unittest.TestCase):
    @patch("fund_agent.tushare_probe.init_tushare_pro", return_value=_FakePro())
    def test_run_tushare_capability_probe(self, _: object) -> None:
        result = run_tushare_capability_probe()
        self.assertEqual(result["probe_count"], 24)
        self.assertGreaterEqual(result["ok_count"], 24)
        self.assertEqual(result["failed_count"], 0)
        self.assertIn("stock_flow", result["categories"])

    @patch("fund_agent.tushare_probe.init_tushare_pro", return_value=_FakePro())
    def test_format_tushare_probe_report(self, _: object) -> None:
        payload = run_tushare_capability_probe()
        text = format_tushare_probe_report(payload)
        self.assertIn("probe_count: 24", text)
        self.assertIn("stock_moneyflow [stock_flow] ok", text)


if __name__ == "__main__":
    unittest.main()
