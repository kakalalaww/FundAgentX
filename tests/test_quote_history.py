from __future__ import annotations

from fund_agent.quote_history import build_quote_position_metrics, build_relative_alpha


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
    assert metrics.consecutive_down_days == 1
    assert metrics.consecutive_up_days == 0
    assert metrics.rsi14 is not None
    assert metrics.momentum_state in {"trend_continuation", "trend_weakening", "oversold_watch", "mixed", "high_level_chop", "below_medium_trend"}
    assert metrics.ma5 == 122.0
    assert metrics.ma10 == 119.5
    assert metrics.ma20 == 114.5
    assert metrics.high_20d == 125.0
    assert metrics.low_20d == 103.0
    assert metrics.amount_vs_5d_pct is not None
    assert metrics.amount_vs_5d_pct > 50.0


def test_build_relative_alpha_computes_20d_and_60d_spread() -> None:
    subject = []
    benchmark = []
    for index in range(70):
        subject.append({"date": f"2026-03-{index + 1:02d}", "close": 100.0 + index})
        benchmark.append({"date": f"2026-03-{index + 1:02d}", "close": 100.0 + index * 0.5})

    alpha = build_relative_alpha(subject, benchmark)
    metrics = build_quote_position_metrics(subject, symbol="TEST", name="测试指数", benchmark_rows=benchmark)

    assert alpha[20] is not None
    assert alpha[60] is not None
    assert alpha[20] > 0
    assert metrics.relative_alpha_20d_pct == alpha[20]
    assert metrics.relative_alpha_60d_pct == alpha[60]
    assert metrics.relative_alpha_state in {"positive_alpha", "neutral_alpha", "mild_negative_alpha", "negative_alpha_watch"}
