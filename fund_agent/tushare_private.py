from __future__ import annotations

import importlib
import json
import os
from pathlib import Path
from typing import Any

import requests


DEFAULT_TUSHARE_HTTP_URL = "http://118.89.66.41:8010/"
WORKSPACE_TUSHARE_CONFIG_PATH = Path("config") / "tushare.private.json"


def _load_workspace_tushare_config() -> dict[str, Any]:
    config_path = Path.cwd() / WORKSPACE_TUSHARE_CONFIG_PATH
    if not config_path.exists():
        return {}
    with config_path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    return payload if isinstance(payload, dict) else {}


def has_tushare_credentials() -> bool:
    config = _load_workspace_tushare_config()
    return bool(config.get("token") or os.getenv("TUSHARE_TOKEN"))


def resolve_tushare_token(token: str | None = None) -> str:
    config = _load_workspace_tushare_config()
    resolved = token or config.get("token") or os.getenv("TUSHARE_TOKEN")
    if not resolved:
        raise ValueError("TUSHARE_TOKEN is not configured")
    return resolved


def resolve_tushare_http_url(http_url: str | None = None) -> str:
    config = _load_workspace_tushare_config()
    return http_url or config.get("http_url") or os.getenv("TUSHARE_HTTP_URL") or DEFAULT_TUSHARE_HTTP_URL


def _load_tushare() -> Any:
    try:
        return importlib.import_module("tushare")
    except ImportError as exc:
        raise RuntimeError("tushare is not installed in the current runtime") from exc


def create_tushare_pro(*, token: str | None = None, http_url: str | None = None) -> Any:
    """Canonical workspace initializer for the private Tushare endpoint."""

    ts = _load_tushare()
    pro = ts.pro_api(resolve_tushare_token(token))
    pro._DataApi__http_url = resolve_tushare_http_url(http_url)
    return pro


def check_tushare_connection(
    *,
    ts_code: str = "000001.SZ",
    index_limit: int = 5,
    bar_limit: int = 3,
    token: str | None = None,
    http_url: str | None = None,
) -> dict[str, Any]:
    ts = _load_tushare()
    resolved_token = resolve_tushare_token(token)
    pro = create_tushare_pro(token=resolved_token, http_url=http_url)

    index_df = pro.index_basic(limit=index_limit)
    daily_df = pro.daily(ts_code=ts_code, limit=bar_limit)
    result: dict[str, Any] = {
        "ok": False,
        "http_url": pro._DataApi__http_url,
        "index_basic_rows": len(index_df.index),
        "index_basic_preview": index_df.head(index_limit).to_dict(orient="records"),
        "daily_rows": len(daily_df.index),
        "daily_preview": daily_df.head(bar_limit).to_dict(orient="records"),
        "pro_bar_ts_code": ts_code,
        "pro_bar_rows": 0,
        "pro_bar_preview": [],
    }

    if len(index_df.index) == 0 or len(daily_df.index) == 0:
        result["error"] = "private Tushare returned empty datasets"
        result["raw_probe"] = {
            "index_basic": _raw_http_probe(
                api_name="index_basic",
                token=resolved_token,
                http_url=pro._DataApi__http_url,
                params={"limit": index_limit},
            ),
            "daily": _raw_http_probe(
                api_name="daily",
                token=resolved_token,
                http_url=pro._DataApi__http_url,
                params={"ts_code": ts_code, "limit": bar_limit},
            ),
        }
        return result

    try:
        bar_df = ts.pro_bar(api=pro, ts_code=ts_code, limit=bar_limit)
    except Exception as exc:
        result["error"] = f"ts.pro_bar failed: {exc}"
        return result

    result["pro_bar_rows"] = 0 if bar_df is None else len(bar_df.index)
    result["pro_bar_preview"] = [] if bar_df is None else bar_df.head(bar_limit).to_dict(orient="records")
    result["ok"] = result["pro_bar_rows"] > 0
    if not result["ok"]:
        result["error"] = "ts.pro_bar returned no rows"
    return result


def _raw_http_probe(*, api_name: str, token: str, http_url: str, params: dict[str, Any]) -> dict[str, Any]:
    payload = {
        "api_name": api_name,
        "token": token,
        "params": params,
        "fields": "",
    }
    try:
        response = requests.post(http_url, json=payload, timeout=20)
        result: dict[str, Any] = {
            "status_code": response.status_code,
        }
        content_type = response.headers.get("Content-Type", "")
        if "json" in content_type.lower():
            try:
                body = response.json()
            except ValueError:
                result["text_snippet"] = response.text[:200]
            else:
                result["code"] = body.get("code")
                result["msg"] = body.get("msg")
        else:
            result["text_snippet"] = response.text[:200]
        return result
    except requests.RequestException as exc:
        return {"error": str(exc)}
