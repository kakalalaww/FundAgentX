from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any

from .config import load_settings
from .models import FundSnapshot, LedgerPosition, PortfolioReport, PositionReport
from .strategy import load_strategy_profile
from .theme_registry import resolve_theme_name


class PortfolioAnalyzer:
    def __init__(self, settings: dict[str, Any] | None = None) -> None:
        resolved = settings or load_settings()
        profile = load_strategy_profile(resolved)
        thresholds = resolved.get("risk_thresholds", {}) if isinstance(resolved, dict) else {}
        self.single_fund_weight_warn = float(thresholds.get("single_fund_weight_warn", 0.40))
        self.top3_weight_warn = float(thresholds.get("top3_weight_warn", profile.crowded_top3_weight))
        self.single_category_warn = float(thresholds.get("single_category_warn", 0.70))
        self.single_stock_overlap_warn = float(thresholds.get("single_stock_overlap_warn", 0.12))

    def analyze(
        self,
        positions: list[LedgerPosition],
        snapshots: dict[str, FundSnapshot],
        *,
        ledger_path: str,
    ) -> PortfolioReport:
        reports: list[PositionReport] = []
        total_cost = 0.0
        total_value = 0.0

        for position in positions:
            snapshot = snapshots[position.fund_code]
            current_nav = snapshot.active_nav
            current_value = position.shares * current_nav
            pnl_amount = current_value - position.cost_amount
            pnl_pct = pnl_amount / position.cost_amount if position.cost_amount else 0.0
            fund_type = position.manual_category or snapshot.fund_type

            reports.append(
                PositionReport(
                    fund_code=position.fund_code,
                    fund_name=position.fund_name or snapshot.name,
                    platform=position.platform,
                    fund_type=fund_type,
                    shares=position.shares,
                    cost_amount=position.cost_amount,
                    cost_nav=position.cost_nav,
                    current_nav=current_nav,
                    current_value=current_value,
                    pnl_amount=pnl_amount,
                    pnl_pct=pnl_pct,
                    weight=0.0,
                    latest_nav_date=snapshot.latest_nav_date,
                    estimated_time=snapshot.estimated_time,
                    managers=snapshot.managers,
                    current_scale_billion=snapshot.current_scale_billion,
                    target_weight=position.target_weight,
                    period_returns=snapshot.period_returns,
                    top_holdings=snapshot.top_holdings,
                    note=position.note,
                    target_style="aggressive",
                    category=position.manual_category or fund_type,
                    theme=resolve_theme_name(position.fund_code, fallback=position.manual_category or ""),
                )
            )
            total_cost += position.cost_amount
            total_value += current_value

        reports.sort(key=lambda item: item.current_value, reverse=True)
        for report in reports:
            report.weight = report.current_value / total_value if total_value else 0.0

        total_pnl_amount = total_value - total_cost
        total_pnl_pct = total_pnl_amount / total_cost if total_cost else 0.0
        category_allocation = self._aggregate_text_metric(reports, "fund_type")
        platform_allocation = self._aggregate_text_metric(reports, "platform")
        manager_allocation = self._manager_allocation(reports)
        stock_overlap = self._stock_overlap(reports)
        risk_flags = self._build_risk_flags(reports, category_allocation, stock_overlap)
        suggestions = self._build_suggestions(reports, category_allocation, stock_overlap)

        return PortfolioReport(
            generated_at=datetime.now(),
            ledger_path=ledger_path,
            total_cost=total_cost,
            total_value=total_value,
            total_pnl_amount=total_pnl_amount,
            total_pnl_pct=total_pnl_pct,
            positions=reports,
            category_allocation=category_allocation,
            platform_allocation=platform_allocation,
            manager_allocation=manager_allocation,
            stock_overlap=stock_overlap,
            risk_flags=risk_flags,
            suggestions=suggestions,
        )

    @staticmethod
    def _aggregate_text_metric(reports: list[PositionReport], attr: str) -> dict[str, float]:
        bucket: dict[str, float] = defaultdict(float)
        for report in reports:
            key = getattr(report, attr) or "未分类"
            bucket[key] += report.weight
        return dict(sorted(bucket.items(), key=lambda item: item[1], reverse=True))

    @staticmethod
    def _manager_allocation(reports: list[PositionReport]) -> dict[str, float]:
        bucket: dict[str, float] = defaultdict(float)
        for report in reports:
            if not report.managers:
                bucket["未知经理"] += report.weight
                continue
            shared_weight = report.weight / len(report.managers)
            for manager in report.managers:
                bucket[manager] += shared_weight
        return dict(sorted(bucket.items(), key=lambda item: item[1], reverse=True))

    @staticmethod
    def _stock_overlap(reports: list[PositionReport]) -> list[tuple[str, float]]:
        bucket: dict[str, float] = defaultdict(float)
        names: dict[str, str] = {}
        for report in reports:
            for holding in report.top_holdings:
                exposure = report.weight * holding.nav_weight_pct / 100
                bucket[holding.stock_code] += exposure
                names[holding.stock_code] = holding.stock_name
        ranked = sorted(bucket.items(), key=lambda item: item[1], reverse=True)
        return [(f"{names[code]}({code})", weight) for code, weight in ranked[:10]]

    def _build_risk_flags(
        self,
        reports: list[PositionReport],
        category_allocation: dict[str, float],
        stock_overlap: list[tuple[str, float]],
    ) -> list[str]:
        flags: list[str] = []
        if not reports:
            return flags

        largest = reports[0].weight
        top_three = sum(item.weight for item in reports[:3])
        largest_category = max(category_allocation.values(), default=0.0)
        top_stock = stock_overlap[0][1] if stock_overlap else 0.0

        if len(reports) < 3:
            flags.append("持仓基金数量少于 3，只靠单主题或单赛道承压时回撤会更明显。")
        if largest >= self.single_fund_weight_warn:
            flags.append(f"单只基金仓位 {largest:.1%}，集中度偏高。")
        if top_three >= self.top3_weight_warn:
            flags.append(f"前三大基金合计仓位 {top_three:.1%}，组合过于头重。")
        if largest_category >= self.single_category_warn:
            flags.append(f"单一类别仓位 {largest_category:.1%}，风格暴露过重。")
        if top_stock >= self.single_stock_overlap_warn:
            flags.append(f"重仓股穿透后，单一股票累计暴露约 {top_stock:.1%}，存在隐性重复持仓。")
        return flags

    def _build_suggestions(
        self,
        reports: list[PositionReport],
        category_allocation: dict[str, float],
        stock_overlap: list[tuple[str, float]],
    ) -> list[str]:
        suggestions: list[str] = [
            "盘中估值只用于跟踪，不直接代替最终净值和复盘结论。",
        ]

        largest = reports[0].weight if reports else 0.0
        largest_category_name, largest_category_weight = next(iter(category_allocation.items()), ("", 0.0))

        if largest >= self.single_fund_weight_warn:
            suggestions.append("把单只基金设置成上限仓位，后续补仓或定投优先看其他类别，避免继续抬高集中度。")
        if largest_category_weight >= self.single_category_warn:
            suggestions.append(f"当前以 `{largest_category_name}` 为主仓，后续应补齐低相关类别，别让风格只押一个方向。")
        if stock_overlap and stock_overlap[0][1] >= self.single_stock_overlap_warn:
            suggestions.append("新买基金前先看前十大重仓股重叠，避免表面上买了多只基金，底层其实还是同一批资产。")
        if all(report.fund_type not in {"债券", "货币", "REITs"} for report in reports):
            suggestions.append("当前组合缺少稳定器资产，后续如果要做再平衡，可以考虑预留一部分低波动仓位。")
        if len(reports) < 3:
            suggestions.append("基金数量太少时，分析意义会被单个赛道放大，先把账本补全再看长期配置结论。")

        return suggestions
