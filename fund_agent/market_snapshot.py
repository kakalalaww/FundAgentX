from __future__ import annotations

import json
import math
import time
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .config import load_settings
from .decision_engine import evaluate_market_environment, evaluate_market_stage
from .models import BroadMarketSnapshot, IndexQuote, MarketBreadth, MarketEnvironmentRating, MarketStage, TacticalSignal, ThemeTacticalContext
from .strategy import load_strategy_profile
from .theme_registry import DEFAULT_THEME_REGISTRY, ThemeRegistryEntry
from .tushare_init import init_tushare_pro
from .tushare_private import has_tushare_credentials


DEFAULT_INDEX_DEFS: dict[str, tuple[str, str]] = {
    "上证": ("1.000001", "000001.SH"),
    "深成": ("0.399001", "399001.SZ"),
    "创业板": ("0.399006", "399006.SZ"),
    "沪深300": ("1.000300", "000300.SH"),
    "科创50": ("1.000688", "000688.SH"),
    "中证1000": ("1.000852", "000852.SH"),
}

DEFAULT_STOCK_HOSTS: tuple[str, ...] = (
    "https://push2delay.eastmoney.com/api/qt/stock/get",
    "https://push2.eastmoney.com/api/qt/stock/get",
    "https://82.push2.eastmoney.com/api/qt/stock/get",
    "https://33.push2.eastmoney.com/api/qt/stock/get",
    "https://16.push2.eastmoney.com/api/qt/stock/get",
    "https://66.push2.eastmoney.com/api/qt/stock/get",
    "https://68.push2.eastmoney.com/api/qt/stock/get",
)

DEFAULT_BREADTH_HOSTS: tuple[str, ...] = (
    "https://82.push2.eastmoney.com/api/qt/clist/get",
    "https://push2.eastmoney.com/api/qt/clist/get",
    "https://33.push2.eastmoney.com/api/qt/clist/get",
)

DEFAULT_TENCENT_INDEX_DEFS: dict[str, str] = {
    "上证": "sh000001",
    "深成": "sz399001",
    "创业板": "sz399006",
    "沪深300": "sh000300",
    "科创50": "sh000688",
    "中证1000": "sh000852",
}

DEFAULT_TENCENT_RANK_URL = "https://proxy.finance.qq.com/cgi/cgi-bin/rank/hs/getBoardRankList"


class BroadMarketClient:
    def __init__(self, settings: dict[str, Any] | None = None) -> None:
        resolved = settings or load_settings()
        self.strategy_profile = load_strategy_profile(resolved)
        market_settings = resolved.get("market_snapshot", {}) if isinstance(resolved, dict) else {}
        self.timeout = int(market_settings.get("request_timeout_seconds", 15))
        self.page_size = int(market_settings.get("breadth_page_size", 200))
        self.pause_seconds = int(market_settings.get("breadth_request_pause_ms", 25)) / 1000.0
        self.per_host_retries = int(market_settings.get("per_host_retries", 2))
        self.trust_env_proxy = bool(market_settings.get("trust_env_proxy", False))
        self.stock_hosts = tuple(market_settings.get("stock_hosts", DEFAULT_STOCK_HOSTS))
        self.breadth_hosts = tuple(market_settings.get("breadth_hosts", DEFAULT_BREADTH_HOSTS))
        self.tencent_page_size = min(200, max(1, int(market_settings.get("tencent_page_size", 200))))
        self.tencent_pause_seconds = int(market_settings.get("tencent_request_pause_ms", 0)) / 1000.0
        self.tencent_rank_url = str(market_settings.get("tencent_rank_url", DEFAULT_TENCENT_RANK_URL))
        self.snapshot_cache_ttl_seconds = max(0, int(market_settings.get("snapshot_cache_ttl_seconds", 30)))
        self.breadth_cache_ttl_seconds = max(0, int(market_settings.get("breadth_cache_ttl_seconds", 20)))
        self.breadth_min_coverage = float(market_settings.get("breadth_min_coverage", 0.995))
        self.index_defs = dict(DEFAULT_INDEX_DEFS)
        self.tencent_index_defs = dict(DEFAULT_TENCENT_INDEX_DEFS)
        self._snapshot_cached_at: datetime | None = None
        self._snapshot_cached_value: BroadMarketSnapshot | None = None
        self._breadth_cached_at: datetime | None = None
        self._breadth_cached_value: MarketBreadth | None = None
        self._sessions: dict[str, requests.Session] = {}

    def fetch_snapshot(self) -> BroadMarketSnapshot:
        now = datetime.now()
        if self.snapshot_cache_ttl_seconds > 0 and self._snapshot_cached_value is not None and self._snapshot_cached_at is not None:
            if (now - self._snapshot_cached_at).total_seconds() <= self.snapshot_cache_ttl_seconds:
                return self._snapshot_cached_value

        warnings: list[str] = []
        indices, index_warnings = self.fetch_index_quotes()
        warnings.extend(index_warnings)

        breadth: MarketBreadth | None = None
        try:
            breadth = self.fetch_market_breadth()
            warnings.extend(breadth.warnings)
        except Exception as exc:  # pragma: no cover - exercised via warning assertions
            warnings.append(f"market_breadth_unavailable: {exc}")

        amount_history: dict[str, float] = {}
        try:
            amount_history = self.fetch_recent_total_amount_history(days=5)
        except Exception as exc:  # pragma: no cover - exercised via warning assertions
            warnings.append(f"amount_history_unavailable: {exc}")

        market_flow: TacticalSignal | None = None
        theme_contexts: dict[str, ThemeTacticalContext] = {}
        if has_tushare_credentials():
            try:
                market_flow, theme_contexts, flow_warnings = self.fetch_tactical_signals()
                warnings.extend(flow_warnings)
            except Exception as exc:  # pragma: no cover - exercised via warning assertions
                warnings.append(f"tactical_signals_unavailable: {exc}")

        total_amount_yuan = breadth.amount_total_yuan if breadth is not None else self._sum_exchange_amount(indices)
        avg_5d_amount_yuan = self._average(list(amount_history.values()))
        amount_vs_5d_pct = None
        if total_amount_yuan is not None and avg_5d_amount_yuan not in (None, 0.0):
            amount_vs_5d_pct = (total_amount_yuan / avg_5d_amount_yuan - 1.0) * 100.0

        snapshot = BroadMarketSnapshot(
            generated_at=now,
            indices=indices,
            breadth=breadth,
            total_amount_yuan=total_amount_yuan,
            avg_5d_amount_yuan=avg_5d_amount_yuan,
            amount_vs_5d_pct=amount_vs_5d_pct,
            market_flow=market_flow,
            previous_5d_amount_yuan=amount_history,
            theme_contexts=theme_contexts,
            warnings=tuple(warnings),
            source_tag="live",
        )
        environment = evaluate_market_environment(snapshot)
        stage = evaluate_market_stage(snapshot, environment)
        snapshot = replace(snapshot, environment=environment, stage=stage)
        if self.snapshot_cache_ttl_seconds > 0:
            self._snapshot_cached_at = now
            self._snapshot_cached_value = snapshot
        return snapshot

    def fetch_tactical_signals(self) -> tuple[TacticalSignal | None, dict[str, ThemeTacticalContext], list[str]]:
        pro = init_tushare_pro()
        warnings: list[str] = []

        market_df, market_trade_date = self._fetch_latest_tushare_frame(
            pro.moneyflow_mkt_dc,
            date_param_style="trade_date",
            max_lookback_days=7,
        )
        market_flow = self._build_market_flow_signal(market_df)
        if market_trade_date and market_trade_date != _days_ago(0):
            warnings.append(f"market_moneyflow_lagged_to:{market_trade_date}")

        hsgt_df, hsgt_trade_date = self._fetch_latest_tushare_frame(
            pro.moneyflow_hsgt,
            date_param_style="range",
            max_lookback_days=7,
        )
        northbound_signal = self._build_hsgt_signal(hsgt_df)
        if northbound_signal is None:
            warnings.append("northbound_flow_unavailable")
        elif hsgt_trade_date and hsgt_trade_date != _days_ago(0):
            warnings.append(f"northbound_flow_lagged_to:{hsgt_trade_date}")

        concept_df, concept_trade_date = self._fetch_latest_tushare_frame(
            pro.moneyflow_cnt_ths,
            date_param_style="trade_date",
            max_lookback_days=7,
        )
        industry_df, industry_trade_date = self._fetch_latest_tushare_frame(
            pro.moneyflow_ind_ths,
            date_param_style="trade_date",
            max_lookback_days=7,
        )
        if concept_trade_date and concept_trade_date != _days_ago(0):
            warnings.append(f"concept_flow_lagged_to:{concept_trade_date}")
        if industry_trade_date and industry_trade_date != _days_ago(0):
            warnings.append(f"industry_flow_lagged_to:{industry_trade_date}")

        theme_contexts: dict[str, ThemeTacticalContext] = {}
        for fund_code, entry in DEFAULT_THEME_REGISTRY.items():
            concept_signal = self._build_concept_flow_signal(entry, concept_df)
            industry_signal = self._build_industry_flow_signal(entry, industry_df)
            theme_warnings: list[str] = []
            if entry.ths_concept_codes and concept_signal is None:
                theme_warnings.append("concept_flow_unavailable")
            if entry.ths_industry_keywords and industry_signal is None:
                theme_warnings.append("industry_flow_unavailable")
            merged_market_signal = self._merge_market_and_hsgt_signal(market_flow, northbound_signal)
            theme_contexts[fund_code] = ThemeTacticalContext(
                fund_code=fund_code,
                theme_name=entry.theme_name,
                board_code=entry.board_code,
                board_name=entry.board_name,
                market_flow=merged_market_signal,
                concept_flow=concept_signal,
                industry_flow=industry_signal,
                warnings=tuple(theme_warnings),
            )

        return self._merge_market_and_hsgt_signal(market_flow, northbound_signal), theme_contexts, warnings

    def fetch_index_quotes(self) -> tuple[dict[str, IndexQuote], list[str]]:
        quotes: dict[str, IndexQuote] = {}
        warnings: list[str] = []
        for label, (secid, ts_code) in self.index_defs.items():
            primary_exc: Exception | None = None
            tencent_symbol = self.tencent_index_defs.get(label)
            try:
                quotes[label] = self._fetch_eastmoney_index_quote(label, secid, ts_code)
                continue
            except Exception as exc:
                primary_exc = exc
                if not tencent_symbol:
                    warnings.append(f"index_unavailable:{label}: {primary_exc}")
                    continue

            try:
                quotes[label] = self._fetch_tencent_index_quote(label, tencent_symbol, ts_code)
                warnings.append(
                    "index_primary_source_failed:"
                    f"{label}: {_compact_error(primary_exc)}; fallback=tencent_quote"
                )
            except Exception as fallback_exc:
                warnings.append(
                    "index_unavailable:"
                    f"{label}: primary={_compact_error(primary_exc)}; "
                    f"fallback={_compact_error(fallback_exc)}"
                )
        return quotes, warnings

    def fetch_index_quote_by_secid(self, label: str, secid: str, symbol: str | None = None) -> IndexQuote:
        return self._fetch_eastmoney_index_quote(label, secid, symbol or secid)

    def fetch_market_breadth(self) -> MarketBreadth:
        now = datetime.now()
        if self.breadth_cache_ttl_seconds > 0 and self._breadth_cached_value is not None and self._breadth_cached_at is not None:
            if (now - self._breadth_cached_at).total_seconds() <= self.breadth_cache_ttl_seconds:
                return self._breadth_cached_value

        try:
            breadth = self.fetch_market_breadth_from_eastmoney()
        except Exception as primary_exc:
            try:
                breadth = self.fetch_market_breadth_from_tencent()
                breadth = replace(
                    breadth,
                    warnings=breadth.warnings
                    + (
                        "market_breadth_fallback_used:"
                        f" primary=eastmoney_clist_paged:{_compact_error(primary_exc)};"
                        " fallback=tencent_rank_paged",
                    ),
                )
            except Exception as fallback_exc:
                raise RuntimeError(
                    "primary=eastmoney_clist_paged:"
                    f"{_compact_error(primary_exc)} | "
                    "fallback=tencent_rank_paged:"
                    f"{_compact_error(fallback_exc)}"
                ) from fallback_exc

        if self.breadth_cache_ttl_seconds > 0:
            self._breadth_cached_at = now
            self._breadth_cached_value = breadth
        return breadth

    def fetch_market_breadth_from_eastmoney(self) -> MarketBreadth:
        params = {
            "pz": str(self.page_size),
            "po": "1",
            "np": "1",
            "ut": "bd1d9ddb04089700cf9c27f6f7426281",
            "fltt": "2",
            "invt": "2",
            "fid": "f3",
            "fs": "m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23",
            "fields": "f2,f3,f6,f12,f14",
        }
        payload, preferred_host = self._request_json(self.breadth_hosts, params={**params, "pn": "1"})
        data = payload.get("data", {}) or {}
        total = int(data.get("total", 0) or 0)
        diff = list(data.get("diff", []) or [])
        all_rows = diff[:]
        seen_codes = {str(item.get("f12", "") or "") for item in all_rows if str(item.get("f12", "") or "")}

        page_count = max(1, math.ceil(total / self.page_size)) if total else 1
        for pn in range(2, page_count + 1):
            if total and len(seen_codes) >= total:
                break
            page_payload, preferred_host = self._request_json(
                (preferred_host,) + tuple(host for host in self.breadth_hosts if host != preferred_host),
                params={**params, "pn": str(pn)},
            )
            page_rows = list((page_payload.get("data", {}) or {}).get("diff", []) or [])
            if not page_rows:
                break
            all_rows.extend(page_rows)
            for row in page_rows:
                code = str(row.get("f12", "") or "")
                if code:
                    seen_codes.add(code)
            if self.pause_seconds > 0:
                time.sleep(self.pause_seconds)

        deduped_rows = self._dedupe_rows(all_rows)
        warnings: list[str] = []
        if total and len(deduped_rows) < total:
            coverage = len(deduped_rows) / total
            if coverage < self.breadth_min_coverage:
                raise RuntimeError(f"breadth pagination incomplete: rows={len(deduped_rows)} total={total}")
            warnings.append(f"breadth_pagination_partial_accepted: rows={len(deduped_rows)} total={total} coverage={coverage:.4f}")

        up_count = 0
        down_count = 0
        flat_count = 0
        limit_up_count = 0
        limit_down_count = 0
        amount_total_yuan = 0.0
        valid_count = 0

        for item in deduped_rows:
            price = item.get("f2")
            pct_change = _safe_float(item.get("f3"))
            if price in (None, "", "-", 0):
                continue
            valid_count += 1
            if pct_change is None or pct_change == 0:
                flat_count += 1
            elif pct_change > 0:
                up_count += 1
            else:
                down_count += 1

            if pct_change is not None and pct_change >= 9.9:
                limit_up_count += 1
            if pct_change is not None and pct_change <= -9.9:
                limit_down_count += 1

            amount_total_yuan += _safe_float(item.get("f6")) or 0.0

        return MarketBreadth(
            total_count=valid_count,
            up_count=up_count,
            down_count=down_count,
            flat_count=flat_count,
            limit_up_count=limit_up_count,
            limit_down_count=limit_down_count,
            amount_total_yuan=amount_total_yuan,
            source="eastmoney_clist_paged",
            warnings=tuple(warnings),
        )

    def fetch_market_breadth_from_tencent(self) -> MarketBreadth:
        first_page = self._request_tencent_rank_page(offset=0)
        total = int(_safe_float(first_page.get("total")) or 0)
        all_rows = list(first_page.get("rank_list", []) or [])
        seen_codes = {str(item.get("code", "") or "").lower() for item in all_rows if str(item.get("code", "") or "")}

        page_count = max(1, math.ceil(total / self.tencent_page_size)) if total else 1
        for page_index in range(1, page_count):
            if total and len(seen_codes) >= total:
                break
            offset = page_index * self.tencent_page_size
            page = self._request_tencent_rank_page(offset=offset)
            page_rows = list(page.get("rank_list", []) or [])
            if not page_rows:
                break
            all_rows.extend(page_rows)
            for row in page_rows:
                code = str(row.get("code", "") or "").lower()
                if code:
                    seen_codes.add(code)
            if self.tencent_pause_seconds > 0:
                time.sleep(self.tencent_pause_seconds)

        deduped_rows = self._dedupe_tencent_rows(all_rows)
        warnings: list[str] = []
        if total and len(deduped_rows) < total:
            coverage = len(deduped_rows) / total
            if coverage < self.breadth_min_coverage:
                raise RuntimeError(f"tencent breadth pagination incomplete: rows={len(deduped_rows)} total={total}")
            warnings.append(f"tencent_breadth_pagination_partial_accepted: rows={len(deduped_rows)} total={total} coverage={coverage:.4f}")

        up_count = 0
        down_count = 0
        flat_count = 0
        limit_up_count = 0
        limit_down_count = 0
        amount_total_yuan = 0.0
        valid_count = 0

        for item in deduped_rows:
            pct_change = _safe_float(item.get("zdf"))
            if pct_change is None:
                continue

            valid_count += 1
            if pct_change > 0:
                up_count += 1
            elif pct_change < 0:
                down_count += 1
            else:
                flat_count += 1

            limit_pct = self._infer_tencent_limit_pct(item)
            if pct_change >= limit_pct - 0.1:
                limit_up_count += 1
            if pct_change <= -(limit_pct - 0.1):
                limit_down_count += 1

            amount_total_yuan += (_safe_float(item.get("turnover")) or 0.0) * 10000.0

        return MarketBreadth(
            total_count=valid_count,
            up_count=up_count,
            down_count=down_count,
            flat_count=flat_count,
            limit_up_count=limit_up_count,
            limit_down_count=limit_down_count,
            amount_total_yuan=amount_total_yuan,
            source="tencent_rank_paged",
            warnings=tuple(warnings),
        )

    def fetch_recent_total_amount_history(self, *, days: int = 5) -> dict[str, float]:
        if not has_tushare_credentials():
            raise RuntimeError("private tushare credentials are not configured")

        pro = init_tushare_pro()
        today = datetime.now().strftime("%Y%m%d")
        start_date = (datetime.now().date()).strftime("%Y%m%d")
        trade_cal = pro.trade_cal(exchange="", start_date=_days_ago(20), end_date=today, fields="cal_date,is_open")
        if trade_cal is None or trade_cal.empty:
            raise RuntimeError("trade calendar returned no rows")

        open_days = [str(item) for item in trade_cal[trade_cal["is_open"] == 1]["cal_date"].tolist()]
        selected_days = [day for day in open_days if day < start_date][-days:]
        if not selected_days:
            raise RuntimeError("no previous open days were available for amount history")

        history: dict[str, float] = {}
        for trade_date in selected_days:
            daily = pro.daily(trade_date=trade_date, fields="ts_code,amount")
            if daily is None or daily.empty:
                raise RuntimeError(f"daily quote returned no rows for {trade_date}")
            history[trade_date] = float(daily["amount"].fillna(0).sum()) * 1000.0
        return history

    def _request_json(
        self,
        hosts: tuple[str, ...],
        *,
        params: dict[str, str],
    ) -> tuple[dict[str, Any], str]:
        errors: list[str] = []
        session = self._get_session("https://quote.eastmoney.com/")
        for host in hosts:
            for attempt in range(1, self.per_host_retries + 1):
                try:
                    response = session.get(host, params=params, timeout=self.timeout)
                    response.raise_for_status()
                    return response.json(), host
                except Exception as exc:
                    errors.append(f"{host}#attempt{attempt}: {exc}")
        raise RuntimeError(" | ".join(errors))

    def _fetch_eastmoney_index_quote(self, label: str, secid: str, ts_code: str) -> IndexQuote:
        payload, _ = self._request_json(
            self.stock_hosts,
            params={
                "secid": secid,
                "fields": "f43,f48,f57,f58,f168,f170,f171",
            },
        )
        data = payload.get("data", {}) or {}
        return IndexQuote(
            symbol=ts_code,
            name=str(data.get("f58", "") or label),
            latest=_scaled_float(data.get("f43"), 100.0),
            pct_change=_scaled_float(data.get("f170"), 100.0),
            amount_yuan=_safe_float(data.get("f48")),
            turnover_pct=_scaled_float(data.get("f168"), 100.0),
            amplitude_pct=_scaled_float(data.get("f171"), 100.0),
        )

    def _fetch_tencent_index_quote(self, label: str, tencent_symbol: str, ts_code: str) -> IndexQuote:
        fields = self._request_tencent_quote_fields(tencent_symbol)
        return IndexQuote(
            symbol=ts_code,
            name=fields[1] or label,
            latest=_field_float(fields, 3),
            pct_change=_field_float(fields, 32),
            amount_yuan=_field_float(fields, 37, scale=10000.0),
            turnover_pct=_field_float(fields, 38),
            amplitude_pct=_field_float(fields, 43),
        )

    def _request_tencent_rank_page(self, *, offset: int) -> dict[str, Any]:
        session = self._get_session("https://gu.qq.com/")
        response = session.get(
            self.tencent_rank_url,
            params={
                "_appver": "11.17.0",
                "board_code": "aStock",
                "sort_type": "price",
                "direct": "down",
                "offset": str(offset),
                "count": str(self.tencent_page_size),
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        data = payload.get("data", {}) or {}
        if not data:
            raise RuntimeError(f"tencent rank payload missing data at offset={offset}")
        return data

    def _request_tencent_quote_fields(self, symbol: str) -> list[str]:
        session = self._get_session("https://gu.qq.com/")
        response = session.get(f"https://qt.gtimg.cn/q={symbol}", timeout=self.timeout)
        response.raise_for_status()
        response.encoding = "gbk"
        text = response.text.strip()
        if "=" not in text:
            raise RuntimeError(f"unexpected tencent quote payload: {text[:120]}")
        payload = text.split("=", 1)[1].strip().strip("\";")
        fields = payload.split("~")
        if len(fields) < 44:
            raise RuntimeError(f"tencent quote payload too short for {symbol}: fields={len(fields)}")
        return fields

    def _get_session(self, referer: str) -> requests.Session:
        cached = self._sessions.get(referer)
        if cached is not None:
            return cached
        created = self._new_session(referer=referer)
        self._sessions[referer] = created
        return created

    def _new_session(self, *, referer: str = "https://quote.eastmoney.com/") -> requests.Session:
        session = requests.Session()
        session.trust_env = self.trust_env_proxy
        session.headers.update(
            {
                "Referer": referer,
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
                ),
            }
        )
        retry = Retry(
            total=1,
            backoff_factor=0.2,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=frozenset(["GET"]),
            raise_on_status=False,
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        return session

    @staticmethod
    def _dedupe_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        deduped: list[dict[str, Any]] = []
        seen_codes: set[str] = set()
        for item in rows:
            code = str(item.get("f12", "") or "")
            if code and code in seen_codes:
                continue
            if code:
                seen_codes.add(code)
            deduped.append(item)
        return deduped

    @staticmethod
    def _dedupe_tencent_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        deduped: list[dict[str, Any]] = []
        seen_codes: set[str] = set()
        for item in rows:
            code = str(item.get("code", "") or "").lower()
            if code and code in seen_codes:
                continue
            if code:
                seen_codes.add(code)
            deduped.append(item)
        return deduped

    @staticmethod
    def _infer_tencent_limit_pct(row: dict[str, Any]) -> float:
        code = str(row.get("code", "") or "").lower()
        stock_type = str(row.get("stock_type", "") or "").upper()
        name = str(row.get("name", "") or "").upper().replace(" ", "")

        if name.startswith("*ST") or name.startswith("ST"):
            return 5.0
        if code.startswith("bj"):
            return 30.0
        if "KCB" in stock_type or "CYB" in stock_type or code.startswith("sh688") or code.startswith("sz300"):
            return 20.0
        return 10.0

    @staticmethod
    def _sum_exchange_amount(indices: dict[str, IndexQuote]) -> float | None:
        sse = indices.get("上证")
        szse = indices.get("深成")
        if sse is None or szse is None:
            return None
        if sse.amount_yuan is None or szse.amount_yuan is None:
            return None
        return sse.amount_yuan + szse.amount_yuan

    @staticmethod
    def _average(values: list[float]) -> float | None:
        if not values:
            return None
        return sum(values) / len(values)

    def _build_market_flow_signal(self, df: Any) -> TacticalSignal | None:
        if df is None or df.empty:
            return None
        row = df.iloc[0]
        net_amount = _safe_float(row.get("net_amount"))
        net_rate = _safe_float(row.get("net_amount_rate"))
        buy_elg_amount = _safe_float(row.get("buy_elg_amount"))
        buy_lg_amount = _safe_float(row.get("buy_lg_amount"))
        signal = "neutral"
        if net_amount is not None:
            if net_amount <= self.strategy_profile.market_flow_risk_off_yuan:
                signal = "risk_off"
            elif net_amount >= self.strategy_profile.market_flow_risk_on_yuan:
                signal = "risk_on"
        summary = (
            f"大盘主力净流入 {_fmt_yi(net_amount)}，净占比 {_fmt_pct(net_rate)}，"
            f"超大单 {_fmt_yi(buy_elg_amount)}，大单 {_fmt_yi(buy_lg_amount)}"
        )
        return TacticalSignal(
            name="market_moneyflow_mkt_dc",
            source="tushare_moneyflow_mkt_dc",
            trade_date=str(row.get("trade_date") or ""),
            as_of=datetime.now(),
            signal=signal,
            summary=summary,
            metrics={
                "net_amount": net_amount,
                "net_amount_rate": net_rate,
                "buy_elg_amount": buy_elg_amount,
                "buy_lg_amount": buy_lg_amount,
                "close_sh": _safe_float(row.get("close_sh")),
                "close_sz": _safe_float(row.get("close_sz")),
                "pct_change_sh": _safe_float(row.get("pct_change_sh")),
                "pct_change_sz": _safe_float(row.get("pct_change_sz")),
            },
        )

    def _build_hsgt_signal(self, df: Any) -> TacticalSignal | None:
        if df is None or df.empty:
            return None
        row = df.iloc[0]
        north_money = _row_get_float(row, ("north_money", "northbound_money", "ggt_ss", "ggt_sz"))
        south_money = _row_get_float(row, ("south_money", "southbound_money"))
        signal = "neutral"
        if north_money is not None:
            if north_money <= self.strategy_profile.northbound_risk_off_yi:
                signal = "risk_off"
            elif north_money >= self.strategy_profile.northbound_risk_on_yi:
                signal = "risk_on"
        return TacticalSignal(
            name="northbound_moneyflow_hsgt",
            source="tushare_moneyflow_hsgt",
            trade_date=str(row.get("trade_date") or ""),
            as_of=datetime.now(),
            signal=signal,
            summary=f"北向 {north_money if north_money is not None else 'n/a'} 亿，南向 {south_money if south_money is not None else 'n/a'} 亿",
            metrics={
                "north_money": north_money,
                "south_money": south_money,
                "hgt": _row_get_float(row, ("hgt", "sh_hgt")),
                "sgt": _row_get_float(row, ("sgt", "sz_hgt")),
            },
        )

    @staticmethod
    def _build_concept_flow_signal(entry: ThemeRegistryEntry, df: Any) -> TacticalSignal | None:
        if df is None or df.empty or not entry.ths_concept_codes:
            return None
        code_column = _first_existing_column(df, ("ts_code", "code", "concept_code", "index_code"))
        if code_column is None:
            return None
        subset = df[df[code_column].astype(str).isin(entry.ths_concept_codes)]
        if subset.empty:
            return None
        row = _sort_by_first_existing(subset, ("net_amount", "net_mf_amount", "net_buy_amount")).iloc[0]
        net_amount = _row_get_float(row, ("net_amount", "net_mf_amount", "net_buy_amount"))
        pct_change = _row_get_float(row, ("pct_change", "pct_chg", "change_pct"))
        signal = _classify_theme_signal(net_amount=net_amount, pct_change=pct_change)
        return TacticalSignal(
            name="theme_concept_flow",
            source="tushare_moneyflow_cnt_ths",
            trade_date=str(row.get("trade_date") or ""),
            as_of=datetime.now(),
            signal=signal,
            summary=(
                f"{_row_get_str(row, ('name', 'concept_name'), entry.theme_name)} 概念净流入 {net_amount if net_amount is not None else 'n/a'} 亿，"
                f"涨跌 {pct_change if pct_change is not None else 'n/a'}%"
            ),
            metrics={
                "ts_code": _row_get_str(row, ("ts_code", "code", "concept_code", "index_code")),
                "net_amount": net_amount,
                "pct_change": pct_change,
                "lead_stock": _row_get_str(row, ("lead_stock", "leading_stock")),
                "company_num": _row_get_float(row, ("company_num", "stock_num")),
                "net_buy_amount": _row_get_float(row, ("net_buy_amount", "buy_amount")),
                "net_sell_amount": _row_get_float(row, ("net_sell_amount", "sell_amount")),
            },
        )

    @staticmethod
    def _build_industry_flow_signal(entry: ThemeRegistryEntry, df: Any) -> TacticalSignal | None:
        if df is None or df.empty or not entry.ths_industry_keywords:
            return None
        industry_column = _first_existing_column(df, ("industry", "name", "industry_name", "index_name"))
        if industry_column is None:
            return None
        subset = df[df[industry_column].astype(str).apply(lambda value: any(keyword in value for keyword in entry.ths_industry_keywords))]
        if subset.empty:
            return None
        row = _sort_by_first_existing(subset, ("net_amount", "net_mf_amount", "net_buy_amount")).iloc[0]
        net_amount = _row_get_float(row, ("net_amount", "net_mf_amount", "net_buy_amount"))
        pct_change = _row_get_float(row, ("pct_change", "pct_chg", "change_pct"))
        signal = _classify_theme_signal(net_amount=net_amount, pct_change=pct_change)
        return TacticalSignal(
            name="theme_industry_flow",
            source="tushare_moneyflow_ind_ths",
            trade_date=str(row.get("trade_date") or ""),
            as_of=datetime.now(),
            signal=signal,
            summary=(
                f"{_row_get_str(row, ('industry', 'name', 'industry_name', 'index_name'), entry.theme_name)} 行业净流入 {net_amount if net_amount is not None else 'n/a'} 亿，"
                f"涨跌 {pct_change if pct_change is not None else 'n/a'}%"
            ),
            metrics={
                "ts_code": _row_get_str(row, ("ts_code", "code", "index_code")),
                "net_amount": net_amount,
                "pct_change": pct_change,
                "lead_stock": _row_get_str(row, ("lead_stock", "leading_stock")),
                "company_num": _row_get_float(row, ("company_num", "stock_num")),
                "net_buy_amount": _row_get_float(row, ("net_buy_amount", "buy_amount")),
                "net_sell_amount": _row_get_float(row, ("net_sell_amount", "sell_amount")),
            },
        )

    @staticmethod
    def _fetch_latest_tushare_frame(call: Any, *, date_param_style: str, max_lookback_days: int) -> tuple[Any, str | None]:
        last_frame: Any = None
        last_trade_date: str | None = None
        for offset in range(0, max_lookback_days + 1):
            trade_date = _days_ago(offset)
            if date_param_style == "range":
                frame = call(start_date=trade_date, end_date=trade_date)
            elif date_param_style == "trade_date":
                frame = call(trade_date=trade_date)
            else:
                raise ValueError(f"unsupported tushare date_param_style: {date_param_style}")
            last_frame = frame
            last_trade_date = trade_date
            if frame is not None and not frame.empty:
                return frame, trade_date
        return last_frame, last_trade_date

    @staticmethod
    def _merge_market_and_hsgt_signal(
        market_flow: TacticalSignal | None,
        hsgt_signal: TacticalSignal | None,
    ) -> TacticalSignal | None:
        if market_flow is None and hsgt_signal is None:
            return None
        if market_flow is None:
            return hsgt_signal
        if hsgt_signal is None:
            return market_flow

        merged_metrics = dict(market_flow.metrics)
        merged_metrics.update({f"hsgt_{key}": value for key, value in hsgt_signal.metrics.items()})
        signal = market_flow.signal
        if market_flow.signal == "risk_on" and hsgt_signal.signal == "risk_on":
            signal = "risk_on_confirmed"
        elif market_flow.signal == "risk_off" and hsgt_signal.signal == "risk_off":
            signal = "risk_off_confirmed"
        elif market_flow.signal != hsgt_signal.signal:
            signal = "divergent"
        return TacticalSignal(
            name="market_flow_composite",
            source="tushare_moneyflow_mkt_dc+hsgt",
            trade_date=market_flow.trade_date or hsgt_signal.trade_date,
            as_of=datetime.now(),
            signal=signal,
            summary=f"{market_flow.summary}；{hsgt_signal.summary}",
            metrics=merged_metrics,
            warnings=market_flow.warnings + hsgt_signal.warnings,
        )


def format_market_snapshot(snapshot: BroadMarketSnapshot) -> str:
    lines: list[str] = []
    lines.append("Market Snapshot")
    lines.append(f"generated_at: {snapshot.generated_at.strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("indices:")
    for label in ("上证", "深成", "创业板", "沪深300", "科创50", "中证1000"):
        quote = snapshot.indices.get(label)
        if quote is None:
            lines.append(f"- {label}: unavailable")
            continue
        lines.append(
            f"- {label}: pct={_fmt_pct(quote.pct_change)} latest={_fmt_float(quote.latest)} "
            f"amount={_fmt_yi(quote.amount_yuan)} turnover={_fmt_pct(quote.turnover_pct)} "
            f"amplitude={_fmt_pct(quote.amplitude_pct)}"
        )
    if snapshot.total_amount_yuan is not None:
        lines.append(
            "amount:"
            f" total={_fmt_yi(snapshot.total_amount_yuan)}"
            f" avg5={_fmt_yi(snapshot.avg_5d_amount_yuan)}"
            f" vs_5d={_fmt_pct(snapshot.amount_vs_5d_pct)}"
        )
    else:
        lines.append("amount: unavailable")
    if snapshot.breadth is not None:
        lines.append(
            "breadth:"
            f" source={snapshot.breadth.source}"
            f" up={snapshot.breadth.up_count}"
            f" down={snapshot.breadth.down_count}"
            f" flat={snapshot.breadth.flat_count}"
            f" limit_up={snapshot.breadth.limit_up_count}"
            f" limit_down={snapshot.breadth.limit_down_count}"
            f" total={snapshot.breadth.total_count}"
        )
    else:
        lines.append("breadth: unavailable")
    if snapshot.market_flow is not None:
        lines.append(
            "market_flow:"
            f" trade_date={snapshot.market_flow.trade_date or 'n/a'}"
            f" signal={snapshot.market_flow.signal}"
            f" summary={snapshot.market_flow.summary}"
        )
    if snapshot.environment is not None:
        lines.append(
            "environment:"
            f" state={snapshot.environment.state}"
            f" label={snapshot.environment.label_cn}"
            f" score={snapshot.environment.score}"
            f" confidence={snapshot.environment.confidence}"
        )
    if snapshot.stage is not None:
        lines.append(
            "stage:"
            f" stage={snapshot.stage.stage}"
            f" label={snapshot.stage.label_cn}"
        )
    if snapshot.theme_contexts:
        lines.append("theme_contexts:")
        for fund_code, context in sorted(snapshot.theme_contexts.items()):
            fragments = [f"{fund_code}:{context.theme_name}"]
            if context.concept_flow is not None:
                fragments.append(f"concept={context.concept_flow.signal}")
            if context.industry_flow is not None:
                fragments.append(f"industry={context.industry_flow.signal}")
            if context.warnings:
                fragments.append(f"warnings={','.join(context.warnings)}")
            lines.append("- " + " ".join(fragments))
    if snapshot.warnings:
        lines.append("warnings:")
        for item in snapshot.warnings:
            lines.append(f"- {item}")
    return "\n".join(lines)


def market_snapshot_to_dict(snapshot: BroadMarketSnapshot) -> dict[str, Any]:
    indices = {
        label: asdict(quote)
        for label, quote in snapshot.indices.items()
    }
    breadth = asdict(snapshot.breadth) if snapshot.breadth is not None else None
    market_flow = _serialize_tactical_signal(snapshot.market_flow)
    theme_contexts = {fund_code: _serialize_theme_context(context) for fund_code, context in snapshot.theme_contexts.items()}
    return {
        "generated_at": snapshot.generated_at.isoformat(sep=" "),
        "indices": indices,
        "breadth": breadth,
        "total_amount_yuan": snapshot.total_amount_yuan,
        "avg_5d_amount_yuan": snapshot.avg_5d_amount_yuan,
        "amount_vs_5d_pct": snapshot.amount_vs_5d_pct,
        "market_flow": market_flow,
        "previous_5d_amount_yuan": snapshot.previous_5d_amount_yuan,
        "theme_contexts": theme_contexts,
        "warnings": list(snapshot.warnings),
        "source_tag": snapshot.source_tag,
        "environment": asdict(snapshot.environment) if snapshot.environment is not None else None,
        "stage": asdict(snapshot.stage) if snapshot.stage is not None else None,
    }


def _deserialize_tactical_signal(payload: dict[str, Any] | None) -> TacticalSignal | None:
    if not payload:
        return None
    as_of_raw = payload.get("as_of")
    as_of = datetime.fromisoformat(str(as_of_raw)) if as_of_raw else None
    return TacticalSignal(
        name=str(payload.get("name", "")),
        source=str(payload.get("source", "")),
        trade_date=str(payload.get("trade_date") or "") or None,
        as_of=as_of,
        signal=str(payload.get("signal", "neutral")),
        summary=str(payload.get("summary", "")),
        metrics=dict(payload.get("metrics", {}) or {}),
        warnings=tuple(str(item) for item in (payload.get("warnings", []) or [])),
    )


def _deserialize_theme_context(payload: dict[str, Any]) -> ThemeTacticalContext:
    return ThemeTacticalContext(
        fund_code=str(payload.get("fund_code", "")),
        theme_name=str(payload.get("theme_name", "")),
        board_code=str(payload.get("board_code") or "") or None,
        board_name=str(payload.get("board_name") or "") or None,
        market_flow=_deserialize_tactical_signal(payload.get("market_flow")),
        concept_flow=_deserialize_tactical_signal(payload.get("concept_flow")),
        industry_flow=_deserialize_tactical_signal(payload.get("industry_flow")),
        representative_flow=_deserialize_tactical_signal(payload.get("representative_flow")),
        proxy_etf_flow=_deserialize_tactical_signal(payload.get("proxy_etf_flow")),
        warnings=tuple(str(item) for item in (payload.get("warnings", []) or [])),
    )


def _deserialize_environment(payload: dict[str, Any] | None) -> MarketEnvironmentRating | None:
    if not payload:
        return None
    return MarketEnvironmentRating(
        state=str(payload.get("state", "")),
        label_cn=str(payload.get("label_cn", "")),
        score=int(payload.get("score", 0) or 0),
        liquidity_score=int(payload.get("liquidity_score", 0) or 0),
        sentiment_score=int(payload.get("sentiment_score", 0) or 0),
        trend_score=int(payload.get("trend_score", 0) or 0),
        flow_score=int(payload["flow_score"]) if payload.get("flow_score") is not None else None,
        confidence=str(payload.get("confidence", "medium")),
        reasons=tuple(str(item) for item in (payload.get("reasons", []) or [])),
        blocked_actions=tuple(str(item) for item in (payload.get("blocked_actions", []) or [])),
        allowed_actions=tuple(str(item) for item in (payload.get("allowed_actions", []) or [])),
    )


def _deserialize_stage(payload: dict[str, Any] | None) -> MarketStage | None:
    if not payload:
        return None
    return MarketStage(
        stage=str(payload.get("stage", "")),
        label_cn=str(payload.get("label_cn", "")),
        day_count=int(payload["day_count"]) if payload.get("day_count") is not None else None,
        basis=tuple(str(item) for item in (payload.get("basis", []) or [])),
        next_confirmation_needed=tuple(str(item) for item in (payload.get("next_confirmation_needed", []) or [])),
    )


def load_market_snapshot(path: str | Path) -> BroadMarketSnapshot:
    json_path = Path(path)
    if not json_path.exists():
        raise FileNotFoundError(f"market snapshot file not found: {json_path}")
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    indices = {
        str(label): IndexQuote(**quote)
        for label, quote in (payload.get("indices", {}) or {}).items()
    }
    breadth_payload = payload.get("breadth")
    breadth = MarketBreadth(**breadth_payload) if breadth_payload else None
    market_flow = _deserialize_tactical_signal(payload.get("market_flow"))
    theme_contexts = {
        str(fund_code): _deserialize_theme_context(context)
        for fund_code, context in (payload.get("theme_contexts", {}) or {}).items()
    }
    previous_amount = {
        str(k): float(v)
        for k, v in (payload.get("previous_5d_amount_yuan", {}) or {}).items()
    }
    return BroadMarketSnapshot(
        generated_at=datetime.fromisoformat(str(payload["generated_at"])),
        indices=indices,
        breadth=breadth,
        total_amount_yuan=_safe_float(payload.get("total_amount_yuan")),
        avg_5d_amount_yuan=_safe_float(payload.get("avg_5d_amount_yuan")),
        amount_vs_5d_pct=_safe_float(payload.get("amount_vs_5d_pct")),
        market_flow=market_flow,
        previous_5d_amount_yuan=previous_amount,
        theme_contexts=theme_contexts,
        warnings=tuple(str(item) for item in (payload.get("warnings", []) or [])),
        source_tag=str(payload.get("source_tag", "file")),
        environment=_deserialize_environment(payload.get("environment")),
        stage=_deserialize_stage(payload.get("stage")),
    )


def write_market_snapshot(path: str | Path, snapshot: BroadMarketSnapshot) -> Path:
    json_path = Path(path)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(market_snapshot_to_dict(snapshot), ensure_ascii=False, indent=2), encoding="utf-8")
    return json_path


def _days_ago(days: int) -> str:
    return (datetime.now().date()).fromordinal(datetime.now().date().toordinal() - days).strftime("%Y%m%d")


def _safe_float(value: object) -> float | None:
    if value in (None, "", "-"):
        return None
    try:
        return float(value)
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
        parsed = _safe_float(value)
        if parsed is not None:
            return parsed
    return None


def _scaled_float(value: object, scale: float) -> float | None:
    parsed = _safe_float(value)
    if parsed is None:
        return None
    return parsed / scale


def _field_float(fields: list[str], index: int, *, scale: float = 1.0) -> float | None:
    if index >= len(fields):
        return None
    value = _safe_float(fields[index])
    if value is None:
        return None
    return value * scale


def _compact_error(exc: Exception, limit: int = 220) -> str:
    text = " ".join(str(exc).split())
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."


def _classify_theme_signal(*, net_amount: float | None, pct_change: float | None) -> str:
    if net_amount is None and pct_change is None:
        return "neutral"
    if net_amount is not None and pct_change is not None:
        if net_amount > 0 and pct_change > 0:
            return "confirmed_strength"
        if net_amount < 0 and pct_change < 0:
            return "confirmed_weakness"
        return "divergent"
    if net_amount is not None:
        return "flow_positive" if net_amount > 0 else "flow_negative" if net_amount < 0 else "neutral"
    assert pct_change is not None
    return "price_positive" if pct_change > 0 else "price_negative" if pct_change < 0 else "neutral"


def _fmt_pct(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:.2f}%"


def _fmt_float(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:.2f}"


def _fmt_yi(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value / 1e8:.2f}亿"


def _today() -> str:
    return datetime.now().strftime("%Y%m%d")


def _serialize_tactical_signal(signal: TacticalSignal | None) -> dict[str, Any] | None:
    if signal is None:
        return None
    payload = asdict(signal)
    if signal.as_of is not None:
        payload["as_of"] = signal.as_of.isoformat(sep=" ")
    return payload


def _serialize_theme_context(context: ThemeTacticalContext) -> dict[str, Any]:
    return {
        "fund_code": context.fund_code,
        "theme_name": context.theme_name,
        "board_code": context.board_code,
        "board_name": context.board_name,
        "market_flow": _serialize_tactical_signal(context.market_flow),
        "concept_flow": _serialize_tactical_signal(context.concept_flow),
        "industry_flow": _serialize_tactical_signal(context.industry_flow),
        "representative_flow": _serialize_tactical_signal(context.representative_flow),
        "proxy_etf_flow": _serialize_tactical_signal(context.proxy_etf_flow),
        "warnings": list(context.warnings),
    }
