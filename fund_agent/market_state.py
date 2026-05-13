from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from .models import MarketState


def load_market_state(path: str | Path) -> MarketState:
    json_path = Path(path)
    if not json_path.exists():
        raise FileNotFoundError(f"market state file not found: {json_path}")
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    return MarketState(
        as_of=date.fromisoformat(payload["as_of"]),
        market_phase=str(payload.get("market_phase", "neutral")),
        rotation_mode=str(payload.get("rotation_mode", "mixed")),
        risk_bias=str(payload.get("risk_bias", "neutral")),
        primary_theme=str(payload.get("primary_theme", "")),
        secondary_themes=tuple(payload.get("secondary_themes", []) or []),
        policy_support_score=float(payload.get("policy_support_score", 0.0) or 0.0),
        theme_strength_map={str(k): float(v) for k, v in (payload.get("theme_strength_map", {}) or {}).items()},
        note=str(payload.get("note", "")),
    )


def write_market_state(path: str | Path, market_state: MarketState) -> Path:
    json_path = Path(path)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "as_of": market_state.as_of.isoformat(),
        "market_phase": market_state.market_phase,
        "rotation_mode": market_state.rotation_mode,
        "risk_bias": market_state.risk_bias,
        "primary_theme": market_state.primary_theme,
        "secondary_themes": list(market_state.secondary_themes),
        "policy_support_score": market_state.policy_support_score,
        "theme_strength_map": market_state.theme_strength_map,
        "note": market_state.note,
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return json_path
