from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ThemeRegistryEntry:
    fund_code: str
    theme_name: str
    board_code: str | None = None
    board_name: str | None = None
    ths_concept_codes: tuple[str, ...] = ()
    ths_industry_keywords: tuple[str, ...] = ()
    proxy_etf_code: str | None = None
    proxy_etf_name: str | None = None
    defensive: bool = False
    representative_stock_limit: int = 2


DEFAULT_THEME_REGISTRY: dict[str, ThemeRegistryEntry] = {
    "025832": ThemeRegistryEntry(
        fund_code="025832",
        theme_name="电网设备",
        board_code="BK0457",
        board_name="电网设备",
        ths_concept_codes=("885311.TI",),
        ths_industry_keywords=("电力设备",),
        proxy_etf_code="560390.SH",
        proxy_etf_name="电网设备ETF易方达",
    ),
    "021033": ThemeRegistryEntry(
        fund_code="021033",
        theme_name="新能源电池",
        ths_concept_codes=("885921.TI", "885710.TI"),
        ths_industry_keywords=("电力设备",),
        proxy_etf_code="159566.SZ",
        proxy_etf_name="储能电池ETF易方达",
    ),
    "000216": ThemeRegistryEntry(
        fund_code="000216",
        theme_name="黄金",
        ths_concept_codes=("885530.TI",),
        ths_industry_keywords=("贵金属",),
        proxy_etf_code="518880.SH",
        proxy_etf_name="黄金ETF华安",
        defensive=True,
        representative_stock_limit=0,
    ),
    "110020": ThemeRegistryEntry(
        fund_code="110020",
        theme_name="沪深300",
        proxy_etf_code="510310.SH",
        proxy_etf_name="沪深300ETF易方达",
        representative_stock_limit=0,
    ),
    "270042": ThemeRegistryEntry(
        fund_code="270042",
        theme_name="纳斯达克100",
        proxy_etf_code="159941.SZ",
        proxy_etf_name="纳指ETF广发",
        representative_stock_limit=0,
    ),
    "000834": ThemeRegistryEntry(
        fund_code="000834",
        theme_name="纳斯达克100",
        proxy_etf_code="159513.SZ",
        proxy_etf_name="纳斯达克100ETF大成",
        representative_stock_limit=0,
    ),
}


def get_theme_registry_entry(fund_code: str) -> ThemeRegistryEntry | None:
    return DEFAULT_THEME_REGISTRY.get((fund_code or "").strip())


def resolve_theme_name(fund_code: str, fallback: str = "") -> str:
    entry = get_theme_registry_entry(fund_code)
    if entry is not None:
        return entry.theme_name
    return fallback
