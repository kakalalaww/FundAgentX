from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

from .tushare_init import init_tushare_pro


@dataclass(frozen=True)
class TushareProbeSpec:
    name: str
    category: str
    endpoint: str
    purpose: str
    priority: str
    params: dict[str, Any]


@dataclass
class TushareProbeResult:
    name: str
    category: str
    endpoint: str
    purpose: str
    priority: str
    params: dict[str, Any]
    ok: bool
    row_count: int | None
    columns: list[str]
    sample: list[dict[str, Any]]
    error: str | None


DEFAULT_TUSHARE_PROBE_SPECS: tuple[TushareProbeSpec, ...] = (
    TushareProbeSpec(
        name="stock_moneyflow",
        category="stock_flow",
        endpoint="moneyflow",
        purpose="个股超大单/大单/中单/小单买卖额与净流入",
        priority="high",
        params={"ts_code": "000001.SZ", "start_date": "20250506", "end_date": "20250509"},
    ),
    TushareProbeSpec(
        name="stock_moneyflow_ths",
        category="stock_flow",
        endpoint="moneyflow_ths",
        purpose="同花顺口径个股主力/大单/中单/小单净流入与5日净额",
        priority="high",
        params={"ts_code": "000001.SZ", "start_date": "20250506", "end_date": "20250509"},
    ),
    TushareProbeSpec(
        name="stock_moneyflow_dc",
        category="stock_flow",
        endpoint="moneyflow_dc",
        purpose="东财口径个股主力/超大单/大单/中单/小单净流入",
        priority="high",
        params={"ts_code": "000001.SZ", "start_date": "20250506", "end_date": "20250509"},
    ),
    TushareProbeSpec(
        name="market_moneyflow_hsgt",
        category="market_flow",
        endpoint="moneyflow_hsgt",
        purpose="沪股通/深股通/南北向资金流向",
        priority="high",
        params={"start_date": "20250506", "end_date": "20250509"},
    ),
    TushareProbeSpec(
        name="market_moneyflow_dc",
        category="market_flow",
        endpoint="moneyflow_mkt_dc",
        purpose="大盘主力资金净流入与超大单/大单/中单/小单结构",
        priority="high",
        params={"start_date": "20250506", "end_date": "20250509"},
    ),
    TushareProbeSpec(
        name="industry_moneyflow_ths",
        category="sector_flow",
        endpoint="moneyflow_ind_ths",
        purpose="同花顺行业资金流向",
        priority="high",
        params={"trade_date": "20250509"},
    ),
    TushareProbeSpec(
        name="concept_moneyflow_ths",
        category="sector_flow",
        endpoint="moneyflow_cnt_ths",
        purpose="同花顺概念板块资金流向",
        priority="high",
        params={"trade_date": "20250509"},
    ),
    TushareProbeSpec(
        name="board_moneyflow_dc",
        category="sector_flow",
        endpoint="moneyflow_ind_dc",
        purpose="东财行业/概念/地域板块资金流向",
        priority="medium",
        params={"trade_date": "20250509", "content_type": "行业"},
    ),
    TushareProbeSpec(
        name="margin_detail",
        category="leverage",
        endpoint="margin_detail",
        purpose="融资融券余额、买入、偿还、融券卖出等明细",
        priority="medium",
        params={"ts_code": "000001.SZ", "start_date": "20250506", "end_date": "20250509"},
    ),
    TushareProbeSpec(
        name="northbound_holdings",
        category="holding_structure",
        endpoint="hk_hold",
        purpose="沪深港通持股明细与持股比例",
        priority="medium",
        params={"ts_code": "600000.SH", "start_date": "20240815", "end_date": "20240820"},
    ),
    TushareProbeSpec(
        name="dragon_tiger_list",
        category="trading_behavior",
        endpoint="top_list",
        purpose="龙虎榜上榜记录、买卖净额、原因",
        priority="medium",
        params={"trade_date": "20250509"},
    ),
    TushareProbeSpec(
        name="dragon_tiger_institution",
        category="trading_behavior",
        endpoint="top_inst",
        purpose="龙虎榜营业部/机构席位明细",
        priority="medium",
        params={"trade_date": "20250509"},
    ),
    TushareProbeSpec(
        name="holder_number",
        category="holding_structure",
        endpoint="stk_holdernumber",
        purpose="股东户数变化",
        priority="medium",
        params={"ts_code": "300199.SZ", "start_date": "20240101", "end_date": "20241231"},
    ),
    TushareProbeSpec(
        name="top10_holders",
        category="holding_structure",
        endpoint="top10_holders",
        purpose="前十大股东与持股变化",
        priority="medium",
        params={"ts_code": "600000.SH", "start_date": "20240101", "end_date": "20241231"},
    ),
    TushareProbeSpec(
        name="chip_perf",
        category="positioning",
        endpoint="cyq_perf",
        purpose="筹码平均成本与胜率分布",
        priority="medium",
        params={"ts_code": "600000.SH", "start_date": "20250506", "end_date": "20250509"},
    ),
    TushareProbeSpec(
        name="chip_distribution",
        category="positioning",
        endpoint="cyq_chips",
        purpose="单日筹码价格分布",
        priority="medium",
        params={"ts_code": "600000.SH", "start_date": "20250509", "end_date": "20250509"},
    ),
    TushareProbeSpec(
        name="fund_nav",
        category="fund_core",
        endpoint="fund_nav",
        purpose="公募基金净值与复权净值",
        priority="high",
        params={"ts_code": "110020.OF", "start_date": "20250506", "end_date": "20250509"},
    ),
    TushareProbeSpec(
        name="fund_manager",
        category="fund_core",
        endpoint="fund_manager",
        purpose="基金经理履历与任职信息",
        priority="low",
        params={"ts_code": "110020.OF", "limit": 5},
    ),
    TushareProbeSpec(
        name="fund_portfolio",
        category="fund_core",
        endpoint="fund_portfolio",
        purpose="基金季度持仓明细",
        priority="medium",
        params={"ts_code": "110020.OF", "period": "20241231"},
    ),
    TushareProbeSpec(
        name="fund_share",
        category="fund_core",
        endpoint="fund_share",
        purpose="ETF份额变化",
        priority="medium",
        params={"ts_code": "510330.SH", "start_date": "20250506", "end_date": "20250509"},
    ),
    TushareProbeSpec(
        name="fund_daily",
        category="fund_core",
        endpoint="fund_daily",
        purpose="场内基金日线成交量、成交额、涨跌幅",
        priority="medium",
        params={"ts_code": "510330.SH", "start_date": "20250506", "end_date": "20250509"},
    ),
    TushareProbeSpec(
        name="ths_index",
        category="taxonomy",
        endpoint="ths_index",
        purpose="同花顺行业/概念指数清单",
        priority="medium",
        params={"exchange": "A", "type": "N"},
    ),
    TushareProbeSpec(
        name="ths_member",
        category="taxonomy",
        endpoint="ths_member",
        purpose="同花顺概念板块成分股",
        priority="medium",
        params={"ts_code": "885311.TI"},
    ),
    TushareProbeSpec(
        name="rt_etf_sz_iopv",
        category="intraday",
        endpoint="rt_etf_sz_iopv",
        purpose="深市ETF实时参考净值、申赎、成交额",
        priority="low",
        params={"ts_code": "159915.SZ"},
    ),
)


def run_tushare_capability_probe() -> dict[str, Any]:
    pro = init_tushare_pro()
    results = [_run_single_probe(pro, spec) for spec in DEFAULT_TUSHARE_PROBE_SPECS]
    ok_count = sum(1 for item in results if item.ok)
    failed_count = len(results) - ok_count

    categories: dict[str, dict[str, int]] = {}
    for item in results:
        bucket = categories.setdefault(item.category, {"ok": 0, "failed": 0})
        bucket["ok" if item.ok else "failed"] += 1

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "probe_count": len(results),
        "ok_count": ok_count,
        "failed_count": failed_count,
        "categories": categories,
        "results": [asdict(item) for item in results],
    }


def format_tushare_probe_report(payload: dict[str, Any]) -> str:
    lines = [
        f"generated_at: {payload.get('generated_at', '')}",
        f"probe_count: {payload.get('probe_count', 0)}",
        f"ok_count: {payload.get('ok_count', 0)}",
        f"failed_count: {payload.get('failed_count', 0)}",
        "categories:",
    ]

    categories = payload.get("categories", {}) if isinstance(payload, dict) else {}
    for name in sorted(categories):
        item = categories.get(name, {})
        lines.append(f"- {name}: ok={item.get('ok', 0)} failed={item.get('failed', 0)}")

    lines.append("results:")
    for item in payload.get("results", []):
        status = "ok" if item.get("ok") else "failed"
        row_count = item.get("row_count")
        lines.append(
            f"- {item.get('name')} [{item.get('category')}] {status} "
            f"endpoint={item.get('endpoint')} rows={row_count if row_count is not None else 'n/a'} "
            f"priority={item.get('priority')}"
        )
        lines.append(f"  purpose: {item.get('purpose')}")
        lines.append(f"  columns: {', '.join(item.get('columns', [])) if item.get('columns') else '-'}")
        if item.get("error"):
            lines.append(f"  error: {item['error']}")
    return "\n".join(lines)


def _run_single_probe(pro: Any, spec: TushareProbeSpec) -> TushareProbeResult:
    try:
        handler = getattr(pro, spec.endpoint)
        df = handler(**spec.params)
        if df is None:
            return TushareProbeResult(
                name=spec.name,
                category=spec.category,
                endpoint=spec.endpoint,
                purpose=spec.purpose,
                priority=spec.priority,
                params=spec.params,
                ok=True,
                row_count=None,
                columns=[],
                sample=[],
                error=None,
            )

        columns = [str(column) for column in list(df.columns)[:12]]
        sample = []
        if len(df.index):
            sample = [_normalize_record(record) for record in df.head(1).to_dict(orient="records")]
        return TushareProbeResult(
            name=spec.name,
            category=spec.category,
            endpoint=spec.endpoint,
            purpose=spec.purpose,
            priority=spec.priority,
            params=spec.params,
            ok=True,
            row_count=len(df.index),
            columns=columns,
            sample=sample,
            error=None,
        )
    except Exception as exc:
        return TushareProbeResult(
            name=spec.name,
            category=spec.category,
            endpoint=spec.endpoint,
            purpose=spec.purpose,
            priority=spec.priority,
            params=spec.params,
            ok=False,
            row_count=None,
            columns=[],
            sample=[],
            error=str(exc),
        )


def _normalize_record(record: dict[str, Any]) -> dict[str, Any]:
    return {str(key): _normalize_scalar(value) for key, value in record.items()}


def _normalize_scalar(value: Any) -> Any:
    if isinstance(value, float) and math.isnan(value):
        return None
    return value
