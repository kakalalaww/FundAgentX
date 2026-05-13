from __future__ import annotations

import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .config import load_settings
from .models import FundHolding, FundSnapshot


class EastmoneyClient:
    """Thin wrapper around public Eastmoney fund endpoints."""

    def __init__(self, timeout: int = 15) -> None:
        self.timeout = timeout
        settings = load_settings()
        self.cache_dir = Path(settings.get("cache_dir", ".cache")) / "eastmoney"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        data_sources = settings.get("data_sources", {}) if isinstance(settings, dict) else {}
        self.max_workers = int(data_sources.get("max_workers", 6))
        self.detail_cache_ttl_seconds = int(data_sources.get("detail_cache_ttl_seconds", 1800))
        self.top_holdings_cache_ttl_seconds = int(data_sources.get("top_holdings_cache_ttl_seconds", 21600))
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Referer": "https://fund.eastmoney.com/",
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
                ),
            }
        )
        retry = Retry(
            total=3,
            backoff_factor=0.5,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=frozenset(["GET"]),
            raise_on_status=False,
        )
        adapter = HTTPAdapter(max_retries=retry)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)

    def fetch_snapshot(self, code: str, *, fast: bool = False) -> FundSnapshot:
        code = self._normalize_code(code)
        quote = self._fetch_quote(code)
        detail_text = self._get_text_cached(
            f"https://fund.eastmoney.com/pingzhongdata/{code}.js",
            ttl_seconds=self.detail_cache_ttl_seconds,
            cache_key=f"detail-{code}",
        )

        name = quote["name"]
        fund_type = guess_fund_type(name)
        managers = tuple(item.get("name", "") for item in self._extract_json_assignment(detail_text, "Data_currentFundManager") if item.get("name"))
        scale_payload = self._extract_json_assignment(detail_text, "Data_fluctuationScale", default={})
        scale_series = scale_payload.get("series", []) if isinstance(scale_payload, dict) else []
        current_scale = None
        if scale_series:
            last_entry = scale_series[-1]
            try:
                current_scale = float(last_entry.get("y"))
            except (TypeError, ValueError, AttributeError):
                current_scale = None

        buy_rate_pct = self._extract_float_var(detail_text, "fund_Rate")
        min_purchase = self._extract_float_var(detail_text, "fund_minsg")
        history = self._parse_cumulative_history(self._extract_json_assignment(detail_text, "Data_ACWorthTrend", default=[]))
        period_returns = {
            "1m": self._extract_float_var(detail_text, "syl_1y"),
            "3m": self._extract_float_var(detail_text, "syl_3y"),
            "6m": self._extract_float_var(detail_text, "syl_6y"),
            "1y": self._extract_float_var(detail_text, "syl_1n"),
        }
        top_holdings = () if fast else tuple(self.fetch_top_holdings(code))

        return FundSnapshot(
            code=code,
            name=name,
            fund_type=fund_type,
            latest_nav_date=date.fromisoformat(quote["jzrq"]),
            latest_nav=float(quote["dwjz"]),
            estimated_nav=float(quote["gsz"]) if quote.get("gsz") else None,
            estimated_change_pct=float(quote["gszzl"]) if quote.get("gszzl") else None,
            estimated_time=datetime.fromisoformat(quote["gztime"]) if quote.get("gztime") else None,
            managers=managers,
            current_scale_billion=current_scale,
            buy_rate_pct=buy_rate_pct,
            min_purchase=min_purchase,
            period_returns=period_returns,
            cumulative_nav_history=history,
            top_holdings=top_holdings,
        )

    def fetch_top_holdings(self, code: str, topn: int = 10) -> list[FundHolding]:
        text = self._get_text_cached(
            f"https://fundf10.eastmoney.com/FundArchivesDatas.aspx?type=jjcc&code={code}&topline={topn}&year=&month=",
            ttl_seconds=self.top_holdings_cache_ttl_seconds,
            cache_key=f"top-holdings-{code}-{topn}",
        )
        match = re.search(r'content:"(.*?)",arryear:', text, flags=re.S)
        if not match:
            return []

        try:
            html = json.loads(f"\"{match.group(1)}\"")
        except json.JSONDecodeError:
            return []

        soup = BeautifulSoup(html, "html.parser")
        rows = soup.select("table tbody tr")
        holdings: list[FundHolding] = []
        for row in rows:
            cols = [cell.get_text(strip=True) for cell in row.find_all("td")]
            if len(cols) < 8:
                continue
            stock_code = cols[1]
            stock_name = cols[2]
            nav_weight_raw = cols[6].replace("%", "")
            try:
                nav_weight_pct = float(nav_weight_raw)
            except ValueError:
                continue
            holdings.append(
                FundHolding(
                    stock_code=stock_code,
                    stock_name=stock_name,
                    nav_weight_pct=nav_weight_pct,
                )
            )
        return holdings

    def _fetch_quote(self, code: str) -> dict[str, str]:
        text = self._get_text(f"https://fundgz.1234567.com.cn/js/{code}.js")
        payload = text.removeprefix("jsonpgz(").removesuffix(");")
        data: dict[str, Any] = json.loads(payload)
        required_fields = ("fundcode", "name", "jzrq", "dwjz")
        for field in required_fields:
            if field not in data or str(data[field]).strip() == "":
                raise ValueError(f"quote payload missing required field: {field}")
        return {
            "fundcode": str(data["fundcode"]),
            "name": str(data["name"]),
            "jzrq": str(data["jzrq"]),
            "dwjz": str(data["dwjz"]),
            "gsz": str(data.get("gsz", "") or ""),
            "gszzl": str(data.get("gszzl", "") or ""),
            "gztime": str(data.get("gztime", "") or ""),
        }

    def _get_text(self, url: str) -> str:
        response = self.session.get(url, timeout=self.timeout)
        response.raise_for_status()
        response.encoding = "utf-8"
        return response.text

    def _get_text_cached(self, url: str, *, ttl_seconds: int, cache_key: str) -> str:
        cache_path = self.cache_dir / f"{cache_key}-{_short_hash(url)}.txt"
        if ttl_seconds > 0 and cache_path.exists():
            age_seconds = datetime.now().timestamp() - cache_path.stat().st_mtime
            if age_seconds <= ttl_seconds:
                return cache_path.read_text(encoding="utf-8")
        text = self._get_text(url)
        cache_path.write_text(text, encoding="utf-8")
        return text

    def fetch_snapshots(self, codes: list[str], *, fast: bool = False) -> dict[str, FundSnapshot]:
        normalized = sorted({self._normalize_code(code) for code in codes})
        if not normalized:
            return {}
        with ThreadPoolExecutor(max_workers=min(self.max_workers, len(normalized))) as executor:
            pairs = executor.map(lambda code: (code, self.fetch_snapshot(code, fast=fast)), normalized)
            return dict(pairs)

    @staticmethod
    def _extract_json_assignment(text: str, name: str, default: object | None = None) -> object:
        match = re.search(rf"{re.escape(name)}\s*=\s*(.*?);", text, flags=re.S)
        if not match:
            if default is not None:
                return default
            raise KeyError(f"variable not found: {name}")
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            if default is not None:
                return default
            raise

    @staticmethod
    def _extract_float_var(text: str, name: str) -> float | None:
        match = re.search(rf'{re.escape(name)}\s*=\s*"([^"]*)"', text)
        if not match:
            return None
        raw = match.group(1).strip()
        if not raw or raw == "--":
            return None
        try:
            return float(raw)
        except ValueError:
            return None

    @staticmethod
    def _normalize_code(code: str) -> str:
        digits = "".join(ch for ch in code if ch.isdigit())
        if not digits:
            raise ValueError(f"invalid fund code: {code!r}")
        return digits.zfill(6)

    @staticmethod
    def _parse_cumulative_history(points: object) -> tuple[tuple[date, float], ...]:
        if not isinstance(points, list):
            return ()
        values: list[tuple[date, float]] = []
        for item in points:
            if not isinstance(item, list) or len(item) < 2:
                continue
            ts, nav = item[0], item[1]
            try:
                point_date = datetime.fromtimestamp(ts / 1000).date()
                point_nav = float(nav)
            except (TypeError, ValueError, OSError):
                continue
            values.append((point_date, point_nav))
        return tuple(values)


def guess_fund_type(name: str) -> str:
    upper_name = name.upper()
    if "REIT" in upper_name:
        return "REITs"
    if "货币" in name:
        return "货币"
    if "QDII" in upper_name:
        return "QDII"
    if any(token in name for token in ("黄金", "原油", "商品")):
        return "商品"
    if "债" in name:
        return "债券"
    if any(token in upper_name for token in ("ETF", "LOF")) or "指数" in name:
        return "权益指数"
    if "混合" in name:
        return "混合"
    if "股票" in name:
        return "权益主动"
    return "未知"


def _short_hash(value: str) -> str:
    return hashlib.sha1(value.encode("utf-8")).hexdigest()[:12]
