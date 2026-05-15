from __future__ import annotations

import contextlib
import io
import json
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

import requests

from .models import QDIIMarketSnapshot
from .theme_registry import get_theme_registry_entry


def collect_qdii_market_snapshot(fund_codes: list[str]) -> QDIIMarketSnapshot:
    warnings: list[str] = []
    nasdaq_latest, nasdaq_pct, nasdaq_time, nasdaq_warnings = _fetch_eastmoney_quote("100.NDX", price_scale=100.0)
    warnings.extend(f"nasdaq100_{item}" for item in nasdaq_warnings)
    usdcnh_latest, usdcnh_pct, fx_time, usdcnh_warnings = _fetch_eastmoney_quote("133.USDCNH", price_scale=10000.0)
    warnings.extend(f"usdcnh_{item}" for item in usdcnh_warnings)
    usdcny_mid_latest, usdcny_mid_pct, mid_time, usdcny_warnings = _fetch_eastmoney_quote("120.USDCNYC", price_scale=10000.0)
    warnings.extend(f"usdcny_mid_{item}" for item in usdcny_warnings)
    etf_discount, etf_iopv, etf_updated, etf_warnings = _fetch_etf_iopv_discount(fund_codes)
    warnings.extend(etf_warnings)
    return QDIIMarketSnapshot(
        nasdaq100_latest=nasdaq_latest,
        nasdaq100_pct_change=nasdaq_pct,
        nasdaq100_time=nasdaq_time,
        usdcnh_latest=usdcnh_latest,
        usdcnh_pct_change=usdcnh_pct,
        usdcny_mid_latest=usdcny_mid_latest,
        usdcny_mid_pct_change=usdcny_mid_pct,
        fx_time=fx_time or mid_time,
        etf_discount_pct_by_fund=etf_discount,
        etf_iopv_by_fund=etf_iopv,
        etf_updated_at_by_fund=etf_updated,
        warnings=tuple(warnings),
    )


def _fetch_eastmoney_quote(secid: str, *, price_scale: float) -> tuple[float | None, float | None, datetime | None, list[str]]:
    warnings: list[str] = []
    for host in (
        "https://push2delay.eastmoney.com/api/qt/stock/get",
        "https://push2.eastmoney.com/api/qt/stock/get",
    ):
        try:
            response = requests.get(
                host,
                params={"secid": secid, "fields": "f43,f57,f58,f60,f86,f170,f171"},
                timeout=12,
                headers={
                    "Referer": "https://quote.eastmoney.com/",
                    "User-Agent": (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
                    ),
                },
            )
            response.raise_for_status()
            payload: dict[str, Any] = response.json()
            data = payload.get("data") or {}
            if not data:
                warnings.append(f"{secid}:empty_data:{host}")
                continue
            return (
                _scaled_float(data.get("f43"), price_scale),
                _scaled_float(data.get("f170"), 100.0),
                _timestamp_from_epoch(data.get("f86")),
                warnings,
            )
        except Exception as exc:
            warnings.append(f"{secid}:{_compact_error(exc)}")
    return None, None, None, warnings


def _fetch_etf_iopv_discount(
    fund_codes: list[str],
) -> tuple[dict[str, float | None], dict[str, float | None], dict[str, str], list[str]]:
    qdii_proxy_codes: dict[str, str] = {}
    for fund_code in fund_codes:
        entry = get_theme_registry_entry(fund_code)
        if entry is None or fund_code not in {"270042", "000834"}:
            continue
        proxy_code = _normalize_code(entry.proxy_etf_code)
        if proxy_code:
            qdii_proxy_codes[fund_code] = proxy_code
    if not qdii_proxy_codes:
        return {}, {}, {}, []

    ak_python = Path.cwd() / ".venv-akshare" / "Scripts" / "python.exe"
    if not ak_python.exists():
        return {}, {}, {}, ["qdii_etf_iopv_unavailable:.venv-akshare missing"]

    script = r'''
import contextlib
import io
import json
import sys

import akshare as ak

codes = set(sys.argv[1:])
with contextlib.redirect_stderr(io.StringIO()):
    df = ak.fund_etf_spot_em()
rows = []
for _, row in df.iterrows():
    code = str(row.get("代码", "")).strip()
    if code in codes:
        rows.append({
            "code": code,
            "iopv": row.get("IOPV实时估值"),
            "discount": row.get("基金折价率"),
            "updated_at": str(row.get("更新时间", "")),
        })
print(json.dumps(rows, ensure_ascii=False))
'''
    try:
        completed = subprocess.run(
            [str(ak_python), "-c", script, *sorted(set(qdii_proxy_codes.values()))],
            cwd=str(Path.cwd()),
            capture_output=True,
            timeout=90,
            check=True,
        )
        rows = json.loads(_decode_subprocess_output(completed.stdout).strip() or "[]")
    except Exception as exc:
        return {}, {}, {}, [f"qdii_etf_iopv_unavailable:{_compact_error(exc)}"]

    row_by_code = {str(row.get("code", "")): row for row in rows if isinstance(row, dict)}
    discount_by_fund: dict[str, float | None] = {}
    iopv_by_fund: dict[str, float | None] = {}
    updated_by_fund: dict[str, str] = {}
    missing: list[str] = []
    for fund_code, proxy_code in qdii_proxy_codes.items():
        row = row_by_code.get(proxy_code)
        if row is None:
            missing.append(f"{fund_code}:{proxy_code}")
            continue
        discount_by_fund[fund_code] = _safe_float(row.get("discount"))
        iopv_by_fund[fund_code] = _safe_float(row.get("iopv"))
        updated_by_fund[fund_code] = str(row.get("updated_at") or "")
    warnings = [f"qdii_etf_iopv_missing:{','.join(missing)}"] if missing else []
    return discount_by_fund, iopv_by_fund, updated_by_fund, warnings


def _scaled_float(value: object, scale: float) -> float | None:
    raw = _safe_float(value)
    if raw is None:
        return None
    return raw / scale


def _safe_float(value: object) -> float | None:
    try:
        if value is None or value == "-":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _timestamp_from_epoch(value: object) -> datetime | None:
    raw = _safe_float(value)
    if raw is None or raw <= 0:
        return None
    try:
        return datetime.fromtimestamp(raw)
    except (OSError, ValueError):
        return None


def _normalize_code(value: str | None) -> str | None:
    if not value:
        return None
    digits = "".join(ch for ch in value if ch.isdigit())
    return digits or None


def _decode_subprocess_output(value: bytes | str) -> str:
    if isinstance(value, str):
        return value
    for encoding in ("utf-8", "gbk", "cp936"):
        with contextlib.suppress(UnicodeDecodeError):
            return value.decode(encoding)
    return value.decode("utf-8", errors="replace")


def _compact_error(exc: Exception, *, limit: int = 120) -> str:
    text = str(exc).replace("\n", " ")
    return text[:limit] + "..." if len(text) > limit else text
