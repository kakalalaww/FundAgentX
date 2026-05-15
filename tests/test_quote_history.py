from __future__ import annotations

from fund_agent.quote_history import build_quote_position_metrics


def test_build_quote_position_metrics_uses_recent_20d_rank_and_volume() -> None:
    rows = []
    for index in range(25):
        close = 100.0 + index
        rows.append(
            {
                "date": f"2026-05-{index + 1:02d}",
                "open": close - 0.5,
                "close": close,
                "high": close + 1.0,
                "low": close - 2.0,
                "amount": 1000.0 + index * 10.0,
                "pct_change": float(index - 12),
            }
        )
    rows[-1]["pct_change"] = -30.0
    rows[-1]["amount"] = 2000.0

    metrics = build_quote_position_metrics(rows, symbol="931994", name="电网设备主题")

    assert metrics.symbol == "931994"
    assert metrics.latest_close == 124.0
    assert metrics.latest_pct_change == -30.0
    assert metrics.sample_size == 20
    assert metrics.pct_change_rank_20d == 1
    assert metrics.ma5 == 122.0
    assert metrics.ma10 == 119.5
    assert metrics.ma20 == 114.5
    assert metrics.high_20d == 125.0
    assert metrics.low_20d == 103.0
    assert metrics.amount_vs_5d_pct is not None
    assert metrics.amount_vs_5d_pct > 50.0
