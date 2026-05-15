from __future__ import annotations

from unittest.mock import Mock, patch

from fund_agent.qdii_market import collect_qdii_market_snapshot


def _response(payload: dict) -> Mock:
    response = Mock()
    response.raise_for_status.return_value = None
    response.json.return_value = payload
    return response


def test_collect_qdii_market_snapshot_fetches_index_fx_and_discount() -> None:
    payloads = [
        _response({"data": {"f43": 2663522, "f170": 88, "f86": 1778788800}}),
        _response({"data": {"f43": 68079, "f170": 30, "f86": 1778840777}}),
        _response({"data": {"f43": 68415, "f170": 2, "f86": 1778807710}}),
    ]
    completed = Mock()
    completed.stdout = (
        '[{"code":"159941","iopv":1.5154,"discount":-3.21,"updated_at":"2026-05-15 15:34:12+08:00"},'
        '{"code":"159513","iopv":1.6905,"discount":-2.51,"updated_at":"2026-05-15 15:34:27+08:00"}]'
    ).encode("utf-8")

    with (
        patch("fund_agent.qdii_market.requests.get", side_effect=payloads),
        patch("fund_agent.qdii_market.Path.exists", return_value=True),
        patch("fund_agent.qdii_market.subprocess.run", return_value=completed),
    ):
        snapshot = collect_qdii_market_snapshot(["270042", "000834"])

    assert snapshot.nasdaq100_latest == 26635.22
    assert snapshot.nasdaq100_pct_change == 0.88
    assert snapshot.usdcnh_latest == 6.8079
    assert snapshot.usdcnh_pct_change == 0.30
    assert snapshot.usdcny_mid_latest == 6.8415
    assert snapshot.usdcny_mid_pct_change == 0.02
    assert snapshot.etf_iopv_by_fund["270042"] == 1.5154
    assert snapshot.etf_discount_pct_by_fund["000834"] == -2.51
