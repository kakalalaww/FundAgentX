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
        sample_size=len(recent_pct_changes),
    )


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
