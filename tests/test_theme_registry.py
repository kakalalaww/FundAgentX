from __future__ import annotations

from fund_agent.theme_registry import DEFAULT_THEME_REGISTRY


def test_current_holdings_have_primary_quote_mapping() -> None:
    current_codes = {"025832", "110020", "000216", "021033", "270042", "000834"}

    missing = []
    for code in current_codes:
        entry = DEFAULT_THEME_REGISTRY.get(code)
        if entry is None or not (entry.primary_quote_secid or entry.tracking_index_secid):
            missing.append(code)

    assert missing == []


def test_current_holdings_tracking_matrix_is_exact() -> None:
    expected = {
        "025832": ("931994", "电网设备主题", "2.931994", "tracking_index", "560390.SH", "电网设备ETF易方达"),
        "110020": ("000300", "沪深300指数", "1.000300", "tracking_index", "510310.SH", "沪深300ETF易方达"),
        "000216": ("518880", "华安黄金ETF", "1.518880", "target_etf", "518880.SH", "黄金ETF华安"),
        "021033": ("159566", "储能电池ETF易方达", "0.159566", "target_etf", "159566.SZ", "储能电池ETF易方达"),
        "270042": ("159941", "纳指ETF广发", "0.159941", "proxy_etf", "159941.SZ", "纳指ETF广发"),
        "000834": ("159513", "纳斯达克100ETF大成", "0.159513", "proxy_etf", "159513.SZ", "纳斯达克100ETF大成"),
    }

    for fund_code, matrix in expected.items():
        entry = DEFAULT_THEME_REGISTRY[fund_code]
        assert (
            entry.primary_quote_code,
            entry.primary_quote_name,
            entry.primary_quote_secid,
            entry.primary_quote_kind,
            entry.proxy_etf_code,
            entry.proxy_etf_name,
        ) == matrix


def test_025832_uses_tracking_index_not_board_as_primary() -> None:
    entry = DEFAULT_THEME_REGISTRY["025832"]

    assert entry.primary_quote_code == "931994"
    assert entry.primary_quote_name == "电网设备主题"
    assert entry.primary_quote_secid == "2.931994"
    assert entry.primary_quote_kind == "tracking_index"
    assert entry.board_code == "BK0457"
    assert entry.board_name == "电网设备"
    assert entry.primary_quote_code != entry.board_code
    assert entry.primary_quote_name != entry.board_name
    assert "BK0457" in entry.forbidden_primary_substitutes


def test_forbidden_substitutes_are_not_primary_codes() -> None:
    for entry in DEFAULT_THEME_REGISTRY.values():
        primary_values = {entry.primary_quote_code, entry.primary_quote_name, entry.tracking_index_code, entry.tracking_index_name}
        for forbidden in entry.forbidden_primary_substitutes:
            assert forbidden not in primary_values


def test_tactical_theme_priority_beats_broad_index_priority() -> None:
    electric_grid = DEFAULT_THEME_REGISTRY["025832"]
    csi300 = DEFAULT_THEME_REGISTRY["110020"]

    assert electric_grid.tactical_priority < csi300.tactical_priority
