from __future__ import annotations

import tushare as ts

from .tushare_private import create_tushare_pro


def init_tushare_pro():
    """Canonical workspace Tushare initializer."""

    return create_tushare_pro()


def sample_private_tushare_call(*, ts_code: str = "000001.SZ", index_limit: int = 5, bar_limit: int = 3) -> tuple[object, object]:
    """Run the standard private Tushare sample queries."""

    pro = init_tushare_pro()
    index_df = pro.index_basic(limit=index_limit)
    bar_df = ts.pro_bar(api=pro, ts_code=ts_code, limit=bar_limit)
    return index_df, bar_df
