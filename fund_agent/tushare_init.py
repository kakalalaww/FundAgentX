from __future__ import annotations

import tushare as ts

from .tushare_private import create_tushare_pro, resolve_tushare_http_url, resolve_tushare_token


def init_tushare_pro():
    """Canonical workspace Tushare initializer.

    Standard calling convention:
    - read token/http_url from config/tushare.private.json first
    - create pro via ts.pro_api(token)
    - always set pro._DataApi__http_url before any request

    Do not call ts.pro_api(...) directly in workflow modules. Import this
    function instead so the private HTTP endpoint is never skipped.
    """

    return create_tushare_pro()


def init_tushare_pro_with_private_endpoint(*, token: str | None = None, http_url: str | None = None):
    """Explicit equivalent of the private endpoint sample provided by support."""

    resolved_token = resolve_tushare_token(token)
    resolved_http_url = resolve_tushare_http_url(http_url)
    pro = ts.pro_api(resolved_token)
    pro._DataApi__http_url = resolved_http_url
    return pro


def sample_private_tushare_call(*, ts_code: str = "000001.SZ", index_limit: int = 5, bar_limit: int = 3) -> tuple[object, object]:
    """Run the standard private Tushare sample queries."""

    pro = init_tushare_pro()
    index_df = pro.index_basic(limit=index_limit)
    bar_df = ts.pro_bar(api=pro, ts_code=ts_code, limit=bar_limit)
    return index_df, bar_df
