from __future__ import annotations

from typing import Any

from .config import load_settings
from .models import StrategyProfile


def load_strategy_profile(settings: dict[str, Any] | None = None) -> StrategyProfile:
    resolved = settings or load_settings()
    raw = resolved.get("strategy_profile", {}) if isinstance(resolved, dict) else {}
    return StrategyProfile(
        version=str(raw.get("version", "fund-workspace-v1")),
        execution_cutoff_hour=int(raw.get("execution_cutoff_hour", 15)),
        latest_execute_time=str(raw.get("latest_execute_time", "14:56 Asia/Shanghai")),
        crowded_top3_weight=float(raw.get("crowded_top3_weight", 0.82)),
        crowded_single_fund_weight=float(raw.get("crowded_single_fund_weight", 0.40)),
        focus_fund_min_weight=float(raw.get("focus_fund_min_weight", 0.08)),
        market_flow_risk_on_yuan=float(raw.get("market_flow_risk_on_yuan", 5e10)),
        market_flow_risk_off_yuan=float(raw.get("market_flow_risk_off_yuan", -5e10)),
        northbound_risk_on_yi=float(raw.get("northbound_risk_on_yi", 50.0)),
        northbound_risk_off_yi=float(raw.get("northbound_risk_off_yi", -50.0)),
    )
