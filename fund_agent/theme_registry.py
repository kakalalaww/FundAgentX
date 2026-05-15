from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ThemeRegistryEntry:
    fund_code: str
    theme_name: str
    primary_quote_code: str | None = None
    primary_quote_name: str | None = None
    primary_quote_secid: str | None = None
    primary_quote_kind: str = "tracking_index"
    tactical_priority: int = 50
    tracking_index_code: str | None = None
    tracking_index_name: str | None = None
    tracking_index_secid: str | None = None
    board_code: str | None = None
    board_name: str | None = None
    ths_concept_codes: tuple[str, ...] = ()
    ths_industry_keywords: tuple[str, ...] = ()
    proxy_etf_code: str | None = None
    proxy_etf_name: str | None = None
    forbidden_primary_substitutes: tuple[str, ...] = ()
    defensive: bool = False
    representative_stock_limit: int = 2


DEFAULT_THEME_REGISTRY: dict[str, ThemeRegistryEntry] = {
    "025832": ThemeRegistryEntry(
        fund_code="025832",
        theme_name="电网设备",
        primary_quote_code="931994",
        primary_quote_name="电网设备主题",
        primary_quote_secid="2.931994",
        primary_quote_kind="tracking_index",
        tactical_priority=10,
        tracking_index_code="931994",
        tracking_index_name="电网设备主题",
        tracking_index_secid="2.931994",
        board_code="BK0457",
        board_name="电网设备",
        ths_concept_codes=("885311.TI",),
        ths_industry_keywords=("电力设备",),
        proxy_etf_code="560390.SH",
        proxy_etf_name="电网设备ETF易方达",
        forbidden_primary_substitutes=("BK0457", "电网设备板块", "电力设备", "智能电网"),
    ),
    "021033": ThemeRegistryEntry(
        fund_code="021033",
        theme_name="新能源电池",
        primary_quote_code="159566",
        primary_quote_name="储能电池ETF易方达",
        primary_quote_secid="0.159566",
        primary_quote_kind="target_etf",
        tactical_priority=30,
        tracking_index_name="国证新能源电池指数",
        ths_concept_codes=("885921.TI", "885710.TI"),
        ths_industry_keywords=("电力设备",),
        proxy_etf_code="159566.SZ",
        proxy_etf_name="储能电池ETF易方达",
        forbidden_primary_substitutes=("储能板块", "电池板块", "电力设备"),
    ),
    "000216": ThemeRegistryEntry(
        fund_code="000216",
        theme_name="黄金",
        primary_quote_code="518880",
        primary_quote_name="华安黄金ETF",
        primary_quote_secid="1.518880",
        primary_quote_kind="target_etf",
        tactical_priority=40,
        ths_concept_codes=("885530.TI",),
        ths_industry_keywords=("贵金属",),
        proxy_etf_code="518880.SH",
        proxy_etf_name="黄金ETF华安",
        forbidden_primary_substitutes=("黄金概念", "贵金属板块"),
        defensive=True,
        representative_stock_limit=0,
    ),
    "110020": ThemeRegistryEntry(
        fund_code="110020",
        theme_name="沪深300",
        primary_quote_code="000300",
        primary_quote_name="沪深300指数",
        primary_quote_secid="1.000300",
        primary_quote_kind="tracking_index",
        tactical_priority=90,
        tracking_index_code="000300",
        tracking_index_name="沪深300指数",
        tracking_index_secid="1.000300",
        proxy_etf_code="510310.SH",
        proxy_etf_name="沪深300ETF易方达",
        forbidden_primary_substitutes=("沪深300ETF板块", "大盘蓝筹"),
        representative_stock_limit=0,
    ),
    "270042": ThemeRegistryEntry(
        fund_code="270042",
        theme_name="纳斯达克100",
        primary_quote_code="159941",
        primary_quote_name="纳指ETF广发",
        primary_quote_secid="0.159941",
        primary_quote_kind="proxy_etf",
        tactical_priority=60,
        tracking_index_code="NDX",
        tracking_index_name="纳斯达克100指数",
        proxy_etf_code="159941.SZ",
        proxy_etf_name="纳指ETF广发",
        forbidden_primary_substitutes=("A股科技板块", "半导体板块"),
        representative_stock_limit=0,
    ),
    "000834": ThemeRegistryEntry(
        fund_code="000834",
        theme_name="纳斯达克100",
        primary_quote_code="159513",
        primary_quote_name="纳斯达克100ETF大成",
        primary_quote_secid="0.159513",
        primary_quote_kind="proxy_etf",
        tactical_priority=60,
        tracking_index_code="NDX",
        tracking_index_name="纳斯达克100指数",
        proxy_etf_code="159513.SZ",
        proxy_etf_name="纳斯达克100ETF大成",
        forbidden_primary_substitutes=("A股科技板块", "半导体板块"),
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
