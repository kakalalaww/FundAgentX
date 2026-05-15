from __future__ import annotations

from datetime import date, datetime, timedelta
import hashlib
import json
from pathlib import Path
import re
from typing import Any
from concurrent.futures import ThreadPoolExecutor

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .config import load_settings
from .datasource import EastmoneyClient
from .models import FundSnapshot
from .theme_registry import get_theme_registry_entry
from .tushare_init import init_tushare_pro
from .tushare_private import has_tushare_credentials


def _to_float(value: object, *, scale: float = 1.0) -> float | None:
    if value in (None, "", "-"):
        return None
    try:
        return float(value) * scale
    except (TypeError, ValueError):
        return None


def _first_existing_column(df: Any, candidates: tuple[str, ...]) -> str | None:
    columns = set(getattr(df, "columns", ()))
    for column in candidates:
        if column in columns:
            return column
    return None


def _sort_by_first_existing(df: Any, candidates: tuple[str, ...]) -> Any:
    column = _first_existing_column(df, candidates)
    if column is None:
        return df
    return df.sort_values(by=column, ascending=False)


def _row_get_str(row: Any, candidates: tuple[str, ...], default: str = "") -> str:
    for key in candidates:
        value = row.get(key) if hasattr(row, "get") else None
        if value not in (None, ""):
            return str(value)
    return default


def _row_get_float(row: Any, candidates: tuple[str, ...]) -> float | None:
    for key in candidates:
        value = row.get(key) if hasattr(row, "get") else None
        parsed = _to_float(value)
        if parsed is not None:
            return parsed
    return None


def _format_pct(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:.2f}%"


def _format_yi(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value / 1e8:.2f}亿"


def _format_wan_shou(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value / 1e4:.2f}万手"


def _average(values: list[float]) -> float | None:
    if not values:
        return None
    return sum(values) / len(values)


def build_history_compare(history_rows: list[dict[str, Any]]) -> dict[str, float | int | None]:
    if not history_rows:
        return {}

    ordered = sorted(history_rows, key=lambda item: item["date"])
    today = ordered[-1]
    prev5 = ordered[-6:-1]
    prev10 = ordered[-11:-1]

    avg5_amount = _average([float(item["amount"]) for item in prev5])
    avg10_amount = _average([float(item["amount"]) for item in prev10])
    avg5_volume = _average([float(item["volume"]) for item in prev5])
    avg10_volume = _average([float(item["volume"]) for item in prev10])
    avg5_turnover = _average([float(item["turnover"]) for item in prev5])
    avg10_turnover = _average([float(item["turnover"]) for item in prev10])

    def _delta(current: float, baseline: float | None) -> float | None:
        if baseline in (None, 0):
            return None
        return current / baseline - 1.0

    return {
        "sample_days": len(ordered),
        "today_close": float(today["close"]),
        "today_pct": float(today["pct_change"]),
        "today_amount": float(today["amount"]),
        "today_volume": float(today["volume"]),
        "today_turnover": float(today["turnover"]),
        "avg5_amount": avg5_amount,
        "avg10_amount": avg10_amount,
        "avg5_volume": avg5_volume,
        "avg10_volume": avg10_volume,
        "avg5_turnover": avg5_turnover,
        "avg10_turnover": avg10_turnover,
        "amount_vs_5d": _delta(float(today["amount"]), avg5_amount),
        "amount_vs_10d": _delta(float(today["amount"]), avg10_amount),
        "volume_vs_5d": _delta(float(today["volume"]), avg5_volume),
        "volume_vs_10d": _delta(float(today["volume"]), avg10_volume),
        "turnover_vs_5d": _delta(float(today["turnover"]), avg5_turnover),
        "turnover_vs_10d": _delta(float(today["turnover"]), avg10_turnover),
    }


def build_fund_board_link(snapshot: FundSnapshot, constituents: list[dict[str, Any]]) -> dict[str, Any]:
    board_pct_by_code = {
        str(item["code"]): float(item["pct_change"])
        for item in constituents
        if item.get("code") and item.get("pct_change") is not None
    }
    board_amount_by_code = {
        str(item["code"]): float(item["amount"])
        for item in constituents
        if item.get("code") and item.get("amount") is not None
    }
    board_turnover_by_code = {
        str(item["code"]): float(item["turnover"])
        for item in constituents
        if item.get("code") and item.get("turnover") is not None
    }

    matches: list[dict[str, Any]] = []
    matched_weight = 0.0
    weighted_pct_contribution = 0.0

    for holding in snapshot.top_holdings:
        pct_change = board_pct_by_code.get(holding.stock_code)
        if pct_change is None:
            continue
        matched_weight += holding.nav_weight_pct
        weighted_pct_contribution += holding.nav_weight_pct * pct_change / 100.0
        matches.append(
            {
                "stock_code": holding.stock_code,
                "stock_name": holding.stock_name,
                "fund_weight_pct": holding.nav_weight_pct,
                "board_pct_change": pct_change,
                "board_amount": board_amount_by_code.get(holding.stock_code),
                "board_turnover": board_turnover_by_code.get(holding.stock_code),
            }
        )

    matches.sort(key=lambda item: item["fund_weight_pct"], reverse=True)
    return {
        "fund_code": snapshot.code,
        "fund_name": snapshot.name,
        "matched_top_holdings": matches,
        "matched_weight_pct": matched_weight,
        "approx_weighted_pct_contribution": weighted_pct_contribution,
    }


def build_representative_stock_flow(
    snapshot: FundSnapshot,
    constituents: list[dict[str, Any]],
    *,
    stock_flow_rows: dict[str, dict[str, Any]],
    limit: int = 2,
) -> dict[str, Any]:
    if not snapshot.top_holdings or not constituents or not stock_flow_rows or limit <= 0:
        return {"items": [], "matched_weight_pct": 0.0}

    constituent_codes = {str(item.get("code") or "") for item in constituents}
    items: list[dict[str, Any]] = []
    matched_weight = 0.0
    for holding in snapshot.top_holdings:
        if holding.stock_code not in constituent_codes:
            continue
        flow = stock_flow_rows.get(holding.stock_code)
        if not flow:
            continue
        matched_weight += holding.nav_weight_pct
        items.append(
            {
                "stock_code": holding.stock_code,
                "stock_name": holding.stock_name,
                "fund_weight_pct": holding.nav_weight_pct,
                "trade_date": str(flow.get("trade_date") or ""),
                "pct_change": _to_float(flow.get("pct_change")),
                "net_amount": _to_float(flow.get("net_amount")),
                "net_d5_amount": _to_float(flow.get("net_d5_amount")),
                "buy_lg_amount": _to_float(flow.get("buy_lg_amount")),
                "buy_md_amount": _to_float(flow.get("buy_md_amount")),
                "buy_sm_amount": _to_float(flow.get("buy_sm_amount")),
            }
        )
        if len(items) >= limit:
            break
    return {"items": items, "matched_weight_pct": matched_weight}


class EastmoneyBoardClient:
    def __init__(self, timeout: int = 15) -> None:
        self.timeout = timeout
        settings = load_settings()
        cache_root = Path(settings.get("cache_dir", ".cache"))
        self.cache_dir = cache_root / "board_watch"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        market_settings = settings.get("market_snapshot", {}) if isinstance(settings, dict) else {}
        self.spot_cache_ttl_seconds = int(market_settings.get("board_spot_cache_ttl_seconds", 60))
        self.constituents_cache_ttl_seconds = int(market_settings.get("board_constituents_cache_ttl_seconds", 180))
        self.history_cache_ttl_seconds = int(market_settings.get("board_history_cache_ttl_seconds", 1800))
        self.listing_cache_ttl_seconds = int(market_settings.get("board_listing_cache_ttl_seconds", 1800))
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

    def resolve_board(self, symbol: str) -> tuple[str, str]:
        symbol = symbol.strip()
        if re.fullmatch(r"BK\d{4,}", symbol, flags=re.IGNORECASE):
            code = symbol.upper()
            return code, code

        board = self.fetch_board_listing()
        exact = [item for item in board if item["board_name"] == symbol]
        if exact:
            item = exact[0]
            return str(item["board_code"]), str(item["board_name"])

        contains = [item for item in board if symbol in str(item["board_name"])]
        if len(contains) == 1:
            item = contains[0]
            return str(item["board_code"]), str(item["board_name"])
        if len(contains) > 1:
            suggestions = ", ".join(str(item["board_name"]) for item in contains[:8])
            raise ValueError(f"board name is ambiguous: {symbol}. candidates: {suggestions}")
        raise ValueError(f"board not found: {symbol}")

    def fetch_board_listing(self) -> list[dict[str, Any]]:
        data = self._get_json_cached(
            "https://17.push2.eastmoney.com/api/qt/clist/get",
            params={
                "pn": "1",
                "pz": "500",
                "po": "1",
                "np": "1",
                "ut": "bd1d9ddb04089700cf9c27f6f7426281",
                "fltt": "2",
                "invt": "2",
                "fid": "f3",
                "fs": "m:90 t:2 f:!50",
                "fields": (
                    "f1,f2,f3,f4,f5,f6,f7,f8,f9,f10,f12,f13,f14,f15,f16,f17,f18,"
                    "f20,f21,f23,f24,f25,f26,f22,f33,f11,f62,f128,f136,f115,f152,"
                    "f124,f107,f104,f105,f140,f141,f207,f208,f209,f222"
                ),
            },
            ttl_seconds=self.listing_cache_ttl_seconds,
            cache_key="board-listing",
        )
        rows = data.get("data", {}).get("diff", []) or []
        result: list[dict[str, Any]] = []
        for item in rows:
            result.append(
                {
                    "board_code": str(item.get("f12", "")),
                    "board_name": str(item.get("f14", "")),
                    "pct_change": _to_float(item.get("f3"), scale=0.01),
                    "turnover": _to_float(item.get("f8"), scale=0.01),
                    "up_count": int(item.get("f104", 0) or 0),
                    "down_count": int(item.get("f105", 0) or 0),
                    "leader_name": str(item.get("f128", "")),
                    "leader_pct_change": _to_float(item.get("f136"), scale=0.01),
                }
            )
        return result

    def fetch_board_spot(self, board_code: str) -> dict[str, Any]:
        data = self._get_json_cached(
            "https://91.push2.eastmoney.com/api/qt/stock/get",
            params={
                "fields": "f43,f44,f45,f46,f47,f48,f170,f171,f168,f169",
                "mpi": "1000",
                "invt": "2",
                "fltt": "1",
                "secid": f"90.{board_code}",
            },
            ttl_seconds=self.spot_cache_ttl_seconds,
            cache_key=f"board-spot-{board_code}",
        )
        payload = data.get("data", {}) or {}
        return {
            "latest": _to_float(payload.get("f43"), scale=0.01),
            "high": _to_float(payload.get("f44"), scale=0.01),
            "low": _to_float(payload.get("f45"), scale=0.01),
            "open": _to_float(payload.get("f46"), scale=0.01),
            "volume": _to_float(payload.get("f47")),
            "amount": _to_float(payload.get("f48")),
            "pct_change": _to_float(payload.get("f170"), scale=0.01),
            "amplitude": _to_float(payload.get("f171"), scale=0.01),
            "turnover": _to_float(payload.get("f168"), scale=0.01),
            "change": _to_float(payload.get("f169"), scale=0.01),
        }

    def fetch_board_constituents(self, board_code: str) -> list[dict[str, Any]]:
        data = self._get_json_cached(
            "https://29.push2.eastmoney.com/api/qt/clist/get",
            params={
                "pn": "1",
                "pz": "500",
                "po": "1",
                "np": "1",
                "ut": "bd1d9ddb04089700cf9c27f6f7426281",
                "fltt": "2",
                "invt": "2",
                "fid": "f3",
                "fs": f"b:{board_code} f:!50",
                "fields": (
                    "f1,f2,f3,f4,f5,f6,f7,f8,f9,f10,f12,f13,f14,f15,f16,f17,f18,"
                    "f20,f21,f23,f24,f25,f22,f11,f62,f128,f136,f115,f152,f45"
                ),
            },
            ttl_seconds=self.constituents_cache_ttl_seconds,
            cache_key=f"board-constituents-{board_code}",
        )
        rows = data.get("data", {}).get("diff", []) or []
        result: list[dict[str, Any]] = []
        for item in rows:
            result.append(
                {
                    "code": str(item.get("f12", "")),
                    "name": str(item.get("f14", "")),
                    "latest_price": _to_float(item.get("f2"), scale=0.01),
                    "pct_change": _to_float(item.get("f3"), scale=0.01),
                    "change": _to_float(item.get("f4"), scale=0.01),
                    "volume": _to_float(item.get("f5")),
                    "amount": _to_float(item.get("f6")),
                    "amplitude": _to_float(item.get("f7"), scale=0.01),
                    "turnover": _to_float(item.get("f8"), scale=0.01),
                    "pe_dynamic": _to_float(item.get("f9")),
                    "high": _to_float(item.get("f15"), scale=0.01),
                    "low": _to_float(item.get("f16"), scale=0.01),
                    "open": _to_float(item.get("f17"), scale=0.01),
                    "preclose": _to_float(item.get("f18"), scale=0.01),
                    "pb": _to_float(item.get("f23")),
                }
            )
        return result

    def fetch_board_history(
        self,
        board_code: str,
        *,
        start_date: str,
        end_date: str,
    ) -> list[dict[str, Any]]:
        data = self._get_json_cached(
            "http://7.push2his.eastmoney.com/api/qt/stock/kline/get",
            params={
                "secid": f"90.{board_code}",
                "fields1": "f1,f2,f3,f4,f5,f6",
                "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
                "klt": "101",
                "fqt": "0",
                "beg": start_date,
                "end": end_date,
                "smplmt": "10000",
                "lmt": "1000000",
            },
            ttl_seconds=self.history_cache_ttl_seconds,
            cache_key=f"board-history-{board_code}-{start_date}-{end_date}",
        )
        klines = data.get("data", {}).get("klines", []) or []
        result: list[dict[str, Any]] = []
        for row in klines:
            (
                row_date,
                open_price,
                close_price,
                high_price,
                low_price,
                volume,
                amount,
                amplitude,
                pct_change,
                change,
                turnover,
            ) = row.split(",")
            result.append(
                {
                    "date": row_date,
                    "open": float(open_price),
                    "close": float(close_price),
                    "high": float(high_price),
                    "low": float(low_price),
                    "pct_change": float(pct_change),
                    "change": float(change),
                    "volume": float(volume),
                    "amount": float(amount),
                    "amplitude": float(amplitude),
                    "turnover": float(turnover),
                }
            )
        return result

    def build_snapshot(
        self,
        symbol: str,
        *,
        fund_code: str | None = None,
        fund_snapshot: FundSnapshot | None = None,
        lookback_days: int = 45,
    ) -> dict[str, Any]:
        board_code, board_name = self.resolve_board(symbol)
        errors: list[str] = []
        spot: dict[str, Any] = {}
        constituents: list[dict[str, Any]] = []
        history: list[dict[str, Any]] = []

        end_date = date.today()
        start_date = end_date - timedelta(days=lookback_days)

        with ThreadPoolExecutor(max_workers=3) as executor:
            spot_future = executor.submit(self.fetch_board_spot, board_code)
            constituents_future = executor.submit(self.fetch_board_constituents, board_code)
            history_future = executor.submit(
                self.fetch_board_history,
                board_code,
                start_date=start_date.strftime("%Y%m%d"),
                end_date=end_date.strftime("%Y%m%d"),
            )

        try:
            spot = spot_future.result()
        except requests.RequestException as exc:
            errors.append(f"spot_unavailable: {exc}")
        except Exception as exc:
            errors.append(f"spot_unavailable: {exc}")

        try:
            constituents = constituents_future.result()
        except requests.RequestException as exc:
            errors.append(f"constituents_unavailable: {exc}")
        except Exception as exc:
            errors.append(f"constituents_unavailable: {exc}")

        try:
            history = history_future.result()
        except requests.RequestException as exc:
            errors.append(f"history_unavailable: {exc}")
        except Exception as exc:
            errors.append(f"history_unavailable: {exc}")

        ranked_by_amount = sorted(
            constituents,
            key=lambda item: (item["amount"] or 0.0),
            reverse=True,
        )
        ranked_by_volume = sorted(
            constituents,
            key=lambda item: (item["volume"] or 0.0),
            reverse=True,
        )
        ranked_by_pct = sorted(
            constituents,
            key=lambda item: (item["pct_change"] if item["pct_change"] is not None else -999.0),
            reverse=True,
        )

        snapshot: dict[str, Any] = {
            "board_code": board_code,
            "board_name": board_name,
            "errors": errors,
            "spot": spot,
            "breadth": {
                "count": len(constituents),
                "up": sum(1 for item in constituents if (item["pct_change"] or 0.0) > 0),
                "down": sum(1 for item in constituents if (item["pct_change"] or 0.0) < 0),
                "flat": sum(1 for item in constituents if (item["pct_change"] or 0.0) == 0),
                "limit_up": sum(1 for item in constituents if (item["pct_change"] or 0.0) >= 9.9),
                "limit_down": sum(1 for item in constituents if (item["pct_change"] or 0.0) <= -9.9),
            },
            "history_compare": build_history_compare(history),
            "top_amount": ranked_by_amount[:10],
            "top_volume": ranked_by_volume[:10],
            "best": ranked_by_pct[:10],
            "worst": list(reversed(ranked_by_pct[-10:])),
        }

        if fund_code:
            resolved_fund_snapshot = fund_snapshot or EastmoneyClient().fetch_snapshot(fund_code)
            snapshot["fund_snapshot"] = {
                "fund_code": resolved_fund_snapshot.code,
                "fund_name": resolved_fund_snapshot.name,
                "estimated_change_pct": resolved_fund_snapshot.estimated_change_pct,
                "estimated_nav": resolved_fund_snapshot.estimated_nav,
                "latest_nav": resolved_fund_snapshot.latest_nav,
                "top_holdings_count": len(resolved_fund_snapshot.top_holdings),
            }
            if constituents:
                snapshot["fund_link"] = build_fund_board_link(resolved_fund_snapshot, constituents)
            self._attach_tushare_theme_context(snapshot, resolved_fund_snapshot, constituents, errors)
        return snapshot

    def _attach_tushare_theme_context(
        self,
        snapshot: dict[str, Any],
        fund_snapshot: FundSnapshot,
        constituents: list[dict[str, Any]],
        errors: list[str],
    ) -> None:
        entry = get_theme_registry_entry(fund_snapshot.code)
        if entry is None or not has_tushare_credentials():
            return

        pro = init_tushare_pro()
        today = date.today().strftime("%Y%m%d")
        tushare_block: dict[str, Any] = {
            "theme_name": entry.theme_name,
            "board_code": entry.board_code,
            "board_name": entry.board_name,
        }

        try:
            concept_df = self._fetch_latest_tushare_frame(
                pro.moneyflow_cnt_ths,
                date_param_style="trade_date",
                max_lookback_days=7,
            )
            if entry.ths_concept_codes:
                code_column = _first_existing_column(concept_df, ("ts_code", "code", "concept_code", "index_code"))
                if code_column is None:
                    matched = None
                else:
                    matched = concept_df[concept_df[code_column].astype(str).isin(entry.ths_concept_codes)]
                if matched is not None and not matched.empty:
                    row = _sort_by_first_existing(matched, ("net_amount", "net_mf_amount", "net_buy_amount")).iloc[0]
                    tushare_block["concept_flow"] = {
                        "trade_date": str(row.get("trade_date") or ""),
                        "ts_code": _row_get_str(row, ("ts_code", "code", "concept_code", "index_code")),
                        "name": _row_get_str(row, ("name", "concept_name")),
                        "pct_change": _row_get_float(row, ("pct_change", "pct_chg", "change_pct")),
                        "net_amount": _row_get_float(row, ("net_amount", "net_mf_amount", "net_buy_amount")),
                        "lead_stock": _row_get_str(row, ("lead_stock", "leading_stock")),
                    }
        except Exception as exc:
            errors.append(f"tushare_concept_flow_unavailable: {exc}")

        try:
            industry_df = self._fetch_latest_tushare_frame(
                pro.moneyflow_ind_ths,
                date_param_style="trade_date",
                max_lookback_days=7,
            )
            if entry.ths_industry_keywords:
                industry_column = _first_existing_column(industry_df, ("industry", "name", "industry_name", "index_name"))
                if industry_column is None:
                    matched = None
                else:
                    matched = industry_df[industry_df[industry_column].astype(str).apply(lambda value: any(keyword in value for keyword in entry.ths_industry_keywords))]
                if matched is not None and not matched.empty:
                    row = _sort_by_first_existing(matched, ("net_amount", "net_mf_amount", "net_buy_amount")).iloc[0]
                    tushare_block["industry_flow"] = {
                        "trade_date": str(row.get("trade_date") or ""),
                        "ts_code": _row_get_str(row, ("ts_code", "code", "index_code")),
                        "industry": _row_get_str(row, ("industry", "name", "industry_name", "index_name")),
                        "pct_change": _row_get_float(row, ("pct_change", "pct_chg", "change_pct")),
                        "net_amount": _row_get_float(row, ("net_amount", "net_mf_amount", "net_buy_amount")),
                        "lead_stock": _row_get_str(row, ("lead_stock", "leading_stock")),
                    }
        except Exception as exc:
            errors.append(f"tushare_industry_flow_unavailable: {exc}")

        if entry.proxy_etf_code:
            try:
                etf_df = pro.fund_daily(ts_code=entry.proxy_etf_code, start_date=today, end_date=today)
                if etf_df is not None and not etf_df.empty:
                    row = etf_df.iloc[0]
                    tushare_block["proxy_etf_flow"] = {
                        "trade_date": str(row.get("trade_date") or ""),
                        "ts_code": entry.proxy_etf_code,
                        "name": entry.proxy_etf_name,
                        "pct_chg": _to_float(row.get("pct_chg")),
                        "vol": _to_float(row.get("vol")),
                        "amount": _to_float(row.get("amount")),
                    }
            except Exception as exc:
                errors.append(f"tushare_proxy_etf_unavailable: {exc}")

        representative_limit = entry.representative_stock_limit
        if representative_limit > 0 and constituents and fund_snapshot.top_holdings:
            try:
                candidate_codes = [holding.stock_code for holding in fund_snapshot.top_holdings[: max(5, representative_limit * 3)]]
                stock_flow_rows: dict[str, dict[str, Any]] = {}
                for stock_code in candidate_codes:
                    market_suffix = ".SH" if stock_code.startswith("6") else ".SZ" if stock_code[:1] in {"0", "3"} else ""
                    if not market_suffix:
                        continue
                    ts_code = f"{stock_code}{market_suffix}"
                    stock_df = pro.moneyflow_ths(ts_code=ts_code, start_date=today, end_date=today)
                    if stock_df is None or stock_df.empty:
                        continue
                    row = stock_df.iloc[0].to_dict()
                    stock_flow_rows[stock_code] = row
                representative = build_representative_stock_flow(
                    fund_snapshot,
                    constituents,
                    stock_flow_rows=stock_flow_rows,
                    limit=representative_limit,
                )
                if representative["items"]:
                    tushare_block["representative_flow"] = representative
            except Exception as exc:
                errors.append(f"tushare_representative_flow_unavailable: {exc}")

        snapshot["tushare_theme_context"] = tushare_block

    @staticmethod
    def _fetch_latest_tushare_frame(call: Any, *, date_param_style: str, max_lookback_days: int) -> Any:
        last_frame: Any = None
        for offset in range(0, max_lookback_days + 1):
            trade_date = (date.today() - timedelta(days=offset)).strftime("%Y%m%d")
            if date_param_style == "range":
                frame = call(start_date=trade_date, end_date=trade_date)
            elif date_param_style == "trade_date":
                frame = call(trade_date=trade_date)
            else:
                raise ValueError(f"unsupported tushare date_param_style: {date_param_style}")
            last_frame = frame
            if frame is not None and not frame.empty:
                return frame
        return last_frame

    def _get_json(self, url: str, *, params: dict[str, str]) -> dict[str, Any]:
        response = self.session.get(url, params=params, timeout=self.timeout)
        response.raise_for_status()
        return response.json()

    def _get_json_cached(
        self,
        url: str,
        *,
        params: dict[str, str],
        ttl_seconds: int,
        cache_key: str,
    ) -> dict[str, Any]:
        cache_path = self.cache_dir / f"{cache_key}-{_short_hash(url, params)}.json"
        if ttl_seconds > 0 and cache_path.exists():
            age_seconds = datetime.now().timestamp() - cache_path.stat().st_mtime
            if age_seconds <= ttl_seconds:
                return json.loads(cache_path.read_text(encoding="utf-8"))
        payload = self._get_json(url, params=params)
        cache_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return payload


def _short_hash(url: str, params: dict[str, str]) -> str:
    raw = url + "?" + "&".join(f"{key}={params[key]}" for key in sorted(params))
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def format_board_snapshot(snapshot: dict[str, Any]) -> str:
    lines: list[str] = []
    spot = snapshot.get("spot", {})
    breadth = snapshot["breadth"]
    history = snapshot["history_compare"]

    lines.append("Board Snapshot")
    lines.append(f"board: {snapshot['board_name']} ({snapshot['board_code']})")
    if spot:
        lines.append(
            "today:"
            f" pct={_format_pct(spot.get('pct_change'))}"
            f" amount={_format_yi(spot.get('amount'))}"
            f" volume={_format_wan_shou(spot.get('volume'))}"
            f" turnover={_format_pct(spot.get('turnover'))}"
            f" amplitude={_format_pct(spot.get('amplitude'))}"
        )
    else:
        lines.append("today: board spot unavailable")
    lines.append(
        "breadth:"
        f" up={breadth['up']}"
        f" down={breadth['down']}"
        f" flat={breadth['flat']}"
        f" limit_up={breadth['limit_up']}"
        f" limit_down={breadth['limit_down']}"
        f" total={breadth['count']}"
    )

    if history:
        lines.append(
            "history_compare:"
            f" amount_vs_5d={_format_pct((history.get('amount_vs_5d') or 0.0) * 100.0)}"
            f" amount_vs_10d={_format_pct((history.get('amount_vs_10d') or 0.0) * 100.0)}"
            f" volume_vs_5d={_format_pct((history.get('volume_vs_5d') or 0.0) * 100.0)}"
            f" turnover_vs_5d={_format_pct((history.get('turnover_vs_5d') or 0.0) * 100.0)}"
        )

    lines.append("top_amount:")
    if snapshot["top_amount"]:
        for item in snapshot["top_amount"][:5]:
            lines.append(
                f"- {item['code']} {item['name']}"
                f" pct={_format_pct(item['pct_change'])}"
                f" amount={_format_yi(item['amount'])}"
                f" turnover={_format_pct(item['turnover'])}"
            )
    else:
        lines.append("- board constituents unavailable")

    if "fund_snapshot" in snapshot:
        fund_snapshot = snapshot["fund_snapshot"]
        lines.append(
            "fund_snapshot:"
            f" fund={fund_snapshot['fund_name']}({fund_snapshot['fund_code']})"
            f" est_pct={_format_pct(fund_snapshot['estimated_change_pct'])}"
            f" est_nav={fund_snapshot['estimated_nav'] if fund_snapshot['estimated_nav'] is not None else 'n/a'}"
        )

    if "fund_link" in snapshot:
        fund_link = snapshot["fund_link"]
        lines.append(
            "fund_link:"
            f" fund={fund_link['fund_name']}({fund_link['fund_code']})"
            f" matched_weight={_format_pct(fund_link['matched_weight_pct'])}"
            f" approx_top_holdings_contrib={_format_pct(fund_link['approx_weighted_pct_contribution'])}"
        )
        for item in fund_link["matched_top_holdings"][:5]:
            lines.append(
                f"- {item['stock_code']} {item['stock_name']}"
                f" fund_weight={_format_pct(item['fund_weight_pct'])}"
                f" board_pct={_format_pct(item['board_pct_change'])}"
                f" amount={_format_yi(item['board_amount'])}"
            )

    if "tushare_theme_context" in snapshot:
        ctx = snapshot["tushare_theme_context"]
        lines.append("tushare_theme_context:")
        lines.append(f"- theme={ctx.get('theme_name', '--')}")
        concept_flow = ctx.get("concept_flow")
        if concept_flow:
            lines.append(
                f"- 概念资金: {concept_flow.get('name', '--')} "
                f"trade_date={concept_flow.get('trade_date', '--')} "
                f"pct={_format_pct(concept_flow.get('pct_change'))} "
                f"net={concept_flow.get('net_amount', 'n/a')}亿 "
                f"lead={concept_flow.get('lead_stock', '--')}"
            )
        industry_flow = ctx.get("industry_flow")
        if industry_flow:
            lines.append(
                f"- 行业资金: {industry_flow.get('industry', '--')} "
                f"trade_date={industry_flow.get('trade_date', '--')} "
                f"pct={_format_pct(industry_flow.get('pct_change'))} "
                f"net={industry_flow.get('net_amount', 'n/a')}亿 "
                f"lead={industry_flow.get('lead_stock', '--')}"
            )
        proxy_flow = ctx.get("proxy_etf_flow")
        if proxy_flow:
            lines.append(
                f"- ETF代理: {proxy_flow.get('name', '--')}({proxy_flow.get('ts_code', '--')}) "
                f"trade_date={proxy_flow.get('trade_date', '--')} "
                f"pct={_format_pct(proxy_flow.get('pct_chg'))} "
                f"amount={proxy_flow.get('amount', 'n/a')}"
            )
        representative = ctx.get("representative_flow", {})
        items = representative.get("items", [])
        for item in items[:5]:
            lines.append(
                f"- 代表股资金: {item['stock_code']} {item['stock_name']}"
                f" fund_weight={_format_pct(item['fund_weight_pct'])}"
                f" pct={_format_pct(item['pct_change'])}"
                f" net={item['net_amount'] if item['net_amount'] is not None else 'n/a'}"
                f" d5={item['net_d5_amount'] if item['net_d5_amount'] is not None else 'n/a'}"
            )

    if snapshot.get("errors"):
        lines.append("errors:")
        for item in snapshot["errors"]:
            lines.append(f"- {item}")

    return "\n".join(lines)
