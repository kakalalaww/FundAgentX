from __future__ import annotations

from datetime import datetime

from .models import FundSnapshot, LedgerPosition


def render_daily_briefing(
    positions: list[LedgerPosition],
    snapshots: dict[str, FundSnapshot],
    *,
    source_name: str,
) -> str:
    rows = []
    for position in positions:
        snapshot = snapshots[position.fund_code]
        rows.append((position, snapshot))

    rows.sort(
        key=lambda item: abs(item[1].estimated_change_pct) if item[1].estimated_change_pct is not None else 0.0,
        reverse=True,
    )

    lines: list[str] = []
    lines.append("# 基金每日简报")
    lines.append("")
    lines.append(f"- 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"- 数据来源：`{source_name}`")
    lines.append("")
    lines.append("## 快照")
    lines.append("")
    lines.append("| 基金代码 | 基金名称 | 类型 | 估算涨跌 | 估算净值 | 最新净值日 | 近1月 | 近1年 | 经理 | 预警 |")
    lines.append("| --- | --- | --- | ---: | ---: | --- | ---: | ---: | --- | --- |")

    for _, snapshot in rows:
        manager_text = " / ".join(snapshot.managers) if snapshot.managers else "未知"
        one_month = snapshot.period_returns.get("1m")
        one_year = snapshot.period_returns.get("1y")
        lines.append(
            "| "
            f"{snapshot.code} | {snapshot.name} | {snapshot.fund_type} | "
            f"{_fmt_pct(snapshot.estimated_change_pct)} | {_fmt_float(snapshot.active_nav)} | "
            f"{snapshot.latest_nav_date.isoformat()} | {_fmt_pct(one_month)} | {_fmt_pct(one_year)} | "
            f"{manager_text} | {', '.join(_build_alerts(snapshot)) or '正常'} |"
        )

    lines.append("")
    lines.append("## 重点观察")
    lines.append("")
    for _, snapshot in rows[: min(5, len(rows))]:
        top_holdings = ", ".join(
            f"{item.stock_name} {item.nav_weight_pct:.2f}%"
            for item in snapshot.top_holdings[:3]
        ) or "暂无持仓明细"
        lines.append(
            f"- {snapshot.name}({snapshot.code})："
            f"估算涨跌 {_fmt_pct(snapshot.estimated_change_pct)}，"
            f"近1年 {_fmt_pct(snapshot.period_returns.get('1y'))}，"
            f"规模 {_fmt_float(snapshot.current_scale_billion)} 亿，"
            f"前三持仓 {top_holdings}"
        )

    lines.append("")
    lines.append("## 备注")
    lines.append("")
    lines.append("- 盘中估值只用于跟踪，不等于最终确认净值。")
    lines.append("- 真正的买卖动作仍应结合你的账本、目标仓位和回撤承受能力。")
    return "\n".join(lines)


def _build_alerts(snapshot: FundSnapshot) -> list[str]:
    alerts: list[str] = []
    if snapshot.estimated_change_pct is not None and snapshot.estimated_change_pct <= -1.5:
        alerts.append("盘中回撤较大")
    if snapshot.period_returns.get("1y") is not None and snapshot.period_returns["1y"] <= -15:
        alerts.append("近1年偏弱")
    if snapshot.current_scale_billion is not None and snapshot.current_scale_billion >= 300:
        alerts.append("大体量基金")
    if not snapshot.top_holdings:
        alerts.append("缺少持仓穿透")
    return alerts


def _fmt_pct(value: float | None) -> str:
    if value is None:
        return "--"
    return f"{value:.2f}%"


def _fmt_float(value: float | None) -> str:
    if value is None:
        return "--"
    return f"{value:.4f}" if value < 10 else f"{value:.2f}"
