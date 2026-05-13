from __future__ import annotations

from .models import MarketState, PortfolioReport


def extend_suggestions_with_market_state(
    report: PortfolioReport,
    market_state: MarketState | None,
) -> list[str]:
    suggestions = list(report.suggestions)
    if market_state is None:
        return suggestions

    if market_state.market_phase == "risk_on":
        suggestions.append("当前市场偏风险偏好，可保留高景气主线敞口，但新资金仍需遵守仓位纪律。")
    elif market_state.market_phase == "risk_off":
        suggestions.append("当前市场偏风险收缩，新资金优先控制回撤，不宜无差别扩张高波动主题。")

    if market_state.rotation_mode == "high_low_switch":
        suggestions.append("当前更像高低切环境，旧主线若已高位拥挤，新增资金应谨慎追高。")
    elif market_state.rotation_mode == "trend_continuation":
        suggestions.append("当前主线延续特征更强，可继续保留高 conviction 方向，但避免超配进一步失控。")

    if market_state.primary_theme:
        suggestions.append(f"当前主线主题关注 `{market_state.primary_theme}`，组合建议应围绕主线有效性而非单纯均衡。")
    return suggestions
