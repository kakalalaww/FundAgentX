from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

import requests

from .models import QuotePositionMetrics
from .theme_registry import get_theme_registry_entry


class EastmoneyQuoteHistoryClient:
    def __init__(self, timeout: int = 15) -> None:
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Referer": "https://quote.eastmoney.com/",
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
                ),
            }
        )

    def fetch_metrics_by_secid(self, secid: str, *, symbol: str, name: str, end: date | None = None) -> QuotePositionMetrics:
        end_date = end or datetime.now().date()
        begin_date = end_date - timedelta(days=90)
        response = self.session.get(
            "https://push2his.eastmoney.com/api/qt/stock/kline/get",
            params={
                "secid": secid,
                "fields1": "f1,f2,f3,f4,f5,f6",
                "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
                "klt": "101",
                "fqt": "1",
                "beg": begin_date.strftime("%Y%m%d"),
                "end": end_date.strftime("%Y%m%d"),
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload: dict[str, Any] = response.json()
        data = payload.get("data") or {}
        rows = [_parse_kline_row(row) for row in data.get("klines", []) if isinstance(row, str)]
        rows = [row for row in rows if row is not None]
        if not rows:
            return QuotePositionMetrics(symbol=symbol, name=name, warning="history_unavailable")
        return build_quote_position_metrics(rows, symbol=symbol, name=str(data.get("name") or name))


def collect_quote_position_metrics(fund_codes: list[str]) -> tuple[dict[str, QuotePositionMetrics], list[str]]:
    client = EastmoneyQuoteHistoryClient()
    metrics: dict[str, QuotePositionMetrics] = {}
    warnings: list[str] = []
    for fund_code in fund_codes:
        entry = get_theme_registry_entry(fund_code)
        if entry is None:
            continue
        secid = entry.primary_quote_secid or entry.tracking_index_secid
        symbol = entry.primary_quote_code or entry.tracking_index_code
        name = entry.primary_quote_name or entry.tracking_index_name or entry.theme_name
        if not secid or not symbol:
            continue
        try:
            metrics[fund_code] = client.fetch_metrics_by_secid(secid, symbol=symbol, name=name)
        except Exception as exc:
            warnings.append(f"quote_history_unavailable:{fund_code}:{symbol}:{_compact_error(exc)}")
    return metrics, warnings


def build_quote_position_metrics(
    rows: list[dict[str, float | str]],
    *,
    symbol: str,
    name: str,
    benchmark_rows: list[dict[str, float | str]] | None = None,
) -> QuotePositionMetrics:
    latest = rows[-1]
    latest_close = _as_float(latest.get("close"))
    closes = [_as_float(row.get("close")) for row in rows if _as_float(row.get("close")) is not None]
    amounts = [_as_float(row.get("amount")) for row in rows if _as_float(row.get("amount")) is not None]
    pct_changes = [_as_float(row.get("pct_change")) for row in rows if _as_float(row.get("pct_change")) is not None]
    recent_pct_changes = [value for value in pct_changes[-20:] if value is not None]
    highs = [_as_float(row.get("high")) for row in rows[-20:] if _as_float(row.get("high")) is not None]
    lows = [_as_float(row.get("low")) for row in rows[-20:] if _as_float(row.get("low")) is not None]

    ma5 = _average(closes[-5:])
    ma10 = _average(closes[-10:])
    ma20 = _average(closes[-20:])
    high_20d = max(highs) if highs else None
    low_20d = min(lows) if lows else None
    amount_today = _as_float(latest.get("amount"))
    avg_amount_5d = _average(amounts[-6:-1]) if len(amounts) >= 6 else _average(amounts[:-1])
    today_pct = _as_float(latest.get("pct_change"))
    rank = None
    if today_pct is not None and recent_pct_changes:
        sorted_changes = sorted(recent_pct_changes)
        rank = 1 + sorted_changes.index(today_pct)

    alpha = build_relative_alpha(rows, benchmark_rows) if benchmark_rows else {}
    alpha20 = alpha.get(20)
    alpha60 = alpha.get(60)
    return QuotePositionMetrics(
        symbol=symbol,
        name=name,
        latest_close=latest_close,
        latest_pct_change=today_pct,
        latest_amount_yuan=amount_today,
        ma5=ma5,
        ma10=ma10,
        ma20=ma20,
        distance_to_ma5_pct=_distance_pct(latest_close, ma5),
        distance_to_ma10_pct=_distance_pct(latest_close, ma10),
        distance_to_ma20_pct=_distance_pct(latest_close, ma20),
        high_20d=high_20d,
        low_20d=low_20d,
        distance_to_20d_high_pct=_distance_pct(latest_close, high_20d),
        distance_to_20d_low_pct=_distance_pct(latest_close, low_20d),
        amount_vs_5d_pct=(amount_today / avg_amount_5d - 1.0) * 100.0 if amount_today is not None and avg_amount_5d else None,
        pct_change_rank_20d=rank,
        consecutive_up_days=_consecutive_days(pct_changes, positive=True),
        consecutive_down_days=_consecutive_days(pct_changes, positive=False),
        rsi14=_rsi(pct_changes[-14:]),
        momentum_state=_momentum_state(
            latest_pct=today_pct,
            distance_to_ma5=_distance_pct(latest_close, ma5),
            distance_to_ma10=_distance_pct(latest_close, ma10),
            distance_to_ma20=_distance_pct(latest_close, ma20),
            rsi14=_rsi(pct_changes[-14:]),
        ),
        negative_alpha_20d_pct=alpha20 if alpha20 is not None and alpha20 < 0 else None,
        relative_alpha_20d_pct=alpha20,
        relative_alpha_60d_pct=alpha60,
        relative_alpha_state=_relative_alpha_state(alpha20, alpha60, benchmark_rows is not None),
        sample_size=len(recent_pct_changes),
    )


def build_relative_alpha(
    subject_rows: list[dict[str, float | str]],
    benchmark_rows: list[dict[str, float | str]] | None,
    *,
    windows: tuple[int, ...] = (20, 60),
) -> dict[int, float | None]:
    if not benchmark_rows:
        return {window: None for window in windows}
    subject_by_date = {str(row.get("date")): row for row in subject_rows if row.get("date")}
    benchmark_by_date = {str(row.get("date")): row for row in benchmark_rows if row.get("date")}
    common_dates = sorted(set(subject_by_date).intersection(benchmark_by_date))
    result: dict[int, float | None] = {}
    for window in windows:
        if len(common_dates) < window + 1:
            result[window] = None
            continue
        start_date = common_dates[-window - 1]
        end_date = common_dates[-1]
        subject_return = _period_return_pct(subject_by_date[start_date], subject_by_date[end_date])
        benchmark_return = _period_return_pct(benchmark_by_date[start_date], benchmark_by_date[end_date])
        if subject_return is None or benchmark_return is None:
            result[window] = None
        else:
            result[window] = subject_return - benchmark_return
    return result


def _parse_kline_row(raw: str) -> dict[str, float | str] | None:
    parts = raw.split(",")
    if len(parts) < 11:
        return None
    return {
        "date": parts[0],
        "open": _to_float(parts[1]),
        "close": _to_float(parts[2]),
        "high": _to_float(parts[3]),
        "low": _to_float(parts[4]),
        "volume": _to_float(parts[5]),
        "amount": _to_float(parts[6]),
        "amplitude": _to_float(parts[7]),
        "pct_change": _to_float(parts[8]),
        "change": _to_float(parts[9]),
        "turnover": _to_float(parts[10]),
    }


def _average(values: list[float | None]) -> float | None:
    clean = [value for value in values if value is not None]
    if not clean:
        return None
    return sum(clean) / len(clean)


def _consecutive_days(values: list[float | None], *, positive: bool) -> int:
    count = 0
    for value in reversed(values):
        if value is None or value == 0:
            break
        if positive and value > 0:
            count += 1
            continue
        if not positive and value < 0:
            count += 1
            continue
        break
    return count


def _rsi(values: list[float | None]) -> float | None:
    clean = [value for value in values if value is not None]
    if len(clean) < 2:
        return None
    gains = [max(value, 0.0) for value in clean]
    losses = [abs(min(value, 0.0)) for value in clean]
    avg_gain = sum(gains) / len(gains)
    avg_loss = sum(losses) / len(losses)
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    rs = avg_gain / avg_loss
    return 100.0 - 100.0 / (1.0 + rs)


def _momentum_state(
    *,
    latest_pct: float | None,
    distance_to_ma5: float | None,
    distance_to_ma10: float | None,
    distance_to_ma20: float | None,
    rsi14: float | None,
) -> str:
    if latest_pct is None:
        return "unknown"
    if distance_to_ma5 is not None and distance_to_ma10 is not None and distance_to_ma5 >= 0 and distance_to_ma10 >= 0 and latest_pct > 0:
        return "trend_continuation"
    if distance_to_ma5 is not None and distance_to_ma10 is not None and distance_to_ma5 < 0 and distance_to_ma10 < 0 and latest_pct < 0:
        return "trend_weakening"
    if rsi14 is not None and rsi14 <= 30 and latest_pct < 0:
        return "oversold_watch"
    if rsi14 is not None and rsi14 >= 70 and latest_pct <= 0:
        return "high_level_chop"
    if distance_to_ma20 is not None and distance_to_ma20 < 0:
        return "below_medium_trend"
    return "mixed"


def _period_return_pct(start_row: dict[str, float | str], end_row: dict[str, float | str]) -> float | None:
    start_close = _as_float(start_row.get("close"))
    end_close = _as_float(end_row.get("close"))
    if start_close in (None, 0.0) or end_close is None:
        return None
    return (end_close / start_close - 1.0) * 100.0


def _relative_alpha_state(alpha20: float | None, alpha60: float | None, benchmark_available: bool) -> str:
    if not benchmark_available:
        return "benchmark_unavailable"
    values = [value for value in (alpha20, alpha60) if value is not None]
    if not values:
        return "insufficient_history"
    if alpha20 is not None and alpha20 <= -5.0:
        return "negative_alpha_watch"
    if alpha20 is not None and alpha60 is not None and alpha20 > 0 and alpha60 > 0:
        return "positive_alpha"
    if alpha20 is not None and alpha20 < 0:
        return "mild_negative_alpha"
    return "neutral_alpha"


def _distance_pct(value: float | None, base: float | None) -> float | None:
    if value is None or base in (None, 0.0):
        return None
    return (value / base - 1.0) * 100.0


def _to_float(value: str) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _as_float(value: object) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        return _to_float(value)
    return None


def _compact_error(exc: Exception, *, limit: int = 120) -> str:
    text = str(exc).replace("\n", " ")
    return text[:limit] + "..." if len(text) > limit else text
