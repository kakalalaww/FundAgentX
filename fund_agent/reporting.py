from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from .models import AdvisorReport, PortfolioReport, RebalancePlan


def write_markdown_report(report: PortfolioReport, output_dir: str | Path) -> Path:
    target_dir = Path(output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = target_dir / f"portfolio_report_{timestamp}.md"
    output_path.write_text(_render_markdown(report), encoding="utf-8")
    return output_path


def write_rebalance_report(plan: RebalancePlan, output_dir: str | Path) -> Path:
    target_dir = Path(output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = target_dir / f"rebalance_plan_{timestamp}.md"
    output_path.write_text(_render_rebalance_markdown(plan), encoding="utf-8")
    return output_path


def write_briefing_report(markdown: str, output_dir: str | Path) -> Path:
    target_dir = Path(output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = target_dir / f"fund_briefing_{timestamp}.md"
    output_path.write_text(markdown, encoding="utf-8")
    return output_path


def write_advisor_report(report: AdvisorReport, output_dir: str | Path) -> Path:
    target_dir = Path(output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = target_dir / f"advisor_report_{timestamp}.md"
    output_path.write_text(_render_advisor_markdown(report), encoding="utf-8")
    return output_path


def write_trade_execution_report(result: Any, output_dir: str | Path) -> Path:
    target_dir = Path(output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    timestamp = result.effective_time.strftime("%Y%m%d_%H%M%S")
    output_path = target_dir / f"trade_execution_{timestamp}_{result.run_id}.md"
    output_path.write_text(_render_trade_execution_report(result), encoding="utf-8")
    return output_path


def write_execution_observability_report(result: Any, output_dir: str | Path) -> Path:
    target_dir = Path(output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    timestamp = result.effective_time.strftime("%Y%m%d_%H%M%S")
    output_path = target_dir / f"trade_execution_observability_{timestamp}_{result.run_id}.json"
    payload = {
        "run_id": result.run_id,
        "strategy_version": result.strategy_version,
        "portfolio_source_path": result.portfolio_source_path,
        "pending_orders_path": result.pending_orders_path,
        "targets_source_path": result.target_source_path,
        "transactions_source_path": result.transactions_source_path,
        "decision": result.decision,
        "confidence": result.confidence,
        "effective_time": result.effective_time.isoformat(sep=" "),
        "latest_execute_time": result.latest_execute_time,
        "order_rows": list(result.order_rows),
        "evidence_items": list(result.evidence_items),
        "invalidation_items": list(result.invalidation_items),
        "observability": {
            "strategy_version": result.observability.strategy_version,
            "block_stage": result.observability.block_stage,
            "data_sources": dict(result.observability.data_sources),
            "key_data_missing": list(result.observability.key_data_missing),
            "downgrade_reasons": list(result.observability.downgrade_reasons),
            "state_warnings": list(result.observability.state_warnings),
            "market_warnings": list(result.observability.market_warnings),
            "board_warnings": list(result.observability.board_warnings),
            "candidate_action_count": result.observability.candidate_action_count,
            "actionable_action_count": result.observability.actionable_action_count,
            "blocked_action_count": result.observability.blocked_action_count,
            "market_is_weak": result.observability.market_is_weak,
            "structure_is_crowded": result.observability.structure_is_crowded,
            "dominant_theme_weak": result.observability.dominant_theme_weak,
            "used_generated_targets": result.observability.used_generated_targets,
            "market_environment_state": result.observability.market_environment_state,
            "market_stage": result.observability.market_stage,
            "report_confidence": result.observability.report_confidence,
            "key_metrics": dict(result.observability.key_metrics),
        },
    }
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return output_path


def _render_markdown(report: PortfolioReport) -> str:
    lines: list[str] = []
    lines.append("# 基金组合诊断报告")
    lines.append("")
    lines.append(f"- 生成时间：{report.generated_at.strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"- 账本路径：`{report.ledger_path}`")
    lines.append("")
    lines.append("## 组合总览")
    lines.append("")
    lines.append(f"- 总成本：{report.total_cost:.2f}")
    lines.append(f"- 当前估算市值：{report.total_value:.2f}")
    lines.append(f"- 浮盈亏：{report.total_pnl_amount:.2f}")
    lines.append(f"- 浮盈亏比例：{report.total_pnl_pct:.2%}")
    lines.append("")
    lines.append("## 持仓明细")
    lines.append("")
    lines.append("| 基金代码 | 基金名称 | 类别 | 平台 | 仓位 | 成本 | 现值 | 浮盈亏 | 近1年 | 基金经理 |")
    lines.append("| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |")
    for item in report.positions:
        manager_text = " / ".join(item.managers) if item.managers else "未知"
        one_year = item.period_returns.get("1y")
        one_year_text = f"{one_year:.2f}%" if one_year is not None else "--"
        lines.append(
            "| "
            f"{item.fund_code} | {item.fund_name} | {item.fund_type} | {item.platform} | {item.weight:.2%} | "
            f"{item.cost_amount:.2f} | {item.current_value:.2f} | {item.pnl_pct:.2%} | {one_year_text} | {manager_text} |"
        )
    lines.append("")
    lines.append("## 类别分布")
    lines.append("")
    for name, weight in report.category_allocation.items():
        lines.append(f"- {name}: {weight:.2%}")
    lines.append("")
    lines.append("## 平台分布")
    lines.append("")
    for name, weight in report.platform_allocation.items():
        lines.append(f"- {name}: {weight:.2%}")
    lines.append("")
    lines.append("## 经理暴露")
    lines.append("")
    for name, weight in list(report.manager_allocation.items())[:10]:
        lines.append(f"- {name}: {weight:.2%}")
    lines.append("")
    lines.append("## 重仓股重叠")
    lines.append("")
    if report.stock_overlap:
        for stock, weight in report.stock_overlap:
            lines.append(f"- {stock}: {weight:.2%}")
    else:
        lines.append("- 当前模式下没有可用的重仓股穿透数据")
    lines.append("")
    lines.append("## 风险提示")
    lines.append("")
    if report.risk_flags:
        for flag in report.risk_flags:
            lines.append(f"- {flag}")
    else:
        lines.append("- 当前规则未触发显著集中度风险，但仍应结合真实投资周期复核")
    lines.append("")
    lines.append("## 行动建议")
    lines.append("")
    for suggestion in report.suggestions:
        lines.append(f"- {suggestion}")
    lines.append("")
    lines.append("## 备注")
    lines.append("")
    lines.append("- 盘中估值来自公开接口，只作跟踪参考，不等于最终确认净值")
    lines.append("- 若真实交易发生在支付宝、天天基金或券商平台，优先维护本地账本，不直接依赖平台私有接口")
    return "\n".join(lines)


def _render_rebalance_markdown(plan: RebalancePlan) -> str:
    lines: list[str] = []
    lines.append("# 基金再平衡方案")
    lines.append("")
    lines.append(f"- 生成时间：{plan.generated_at.strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"- 账本路径：`{plan.ledger_path}`")
    lines.append(f"- 当前估算市值：{plan.total_value:.2f}")
    lines.append(f"- 新增资金：{plan.new_cash:.2f}")
    lines.append(f"- 允许卖出：{'是' if plan.allow_sell else '否'}")
    lines.append("")
    lines.append("## 总结")
    lines.append("")
    for item in plan.summary:
        lines.append(f"- {item}")
    lines.append("")
    lines.append("## 动作明细")
    lines.append("")
    lines.append("| 基金代码 | 基金名称 | 当前仓位 | 目标仓位 | 偏离 | 当前市值 | 目标市值 | 建议买入 | 建议卖出 | 备注 |")
    lines.append("| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |")
    for item in plan.actions:
        lines.append(
            "| "
            f"{item.fund_code} | {item.fund_name} | {item.current_weight:.2%} | {item.target_weight:.2%} | "
            f"{item.drift:+.2%} | {item.current_value:.2f} | {item.target_value:.2f} | "
            f"{item.buy_amount:.2f} | {item.sell_amount:.2f} | {item.note} |"
        )
    return "\n".join(lines)


def _render_advisor_markdown(report: AdvisorReport) -> str:
    confirmed = report.confirmed_report
    expected = report.expected_report

    lines: list[str] = []
    lines.append("# 基金顾问总览")
    lines.append("")
    lines.append(f"- 生成时间：{report.generated_at.strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"- 组合来源：`{report.portfolio_source_path}`")
    lines.append(f"- 待确认订单：`{report.pending_orders_path or 'none'}`")
    lines.append(f"- 目标配置：`{report.target_source_path or 'none'}`")
    lines.append(f"- 交易流水：`{report.transactions_source_path or 'none'}`")
    lines.append(f"- 市场状态：`{report.market_state_path or 'none'}`")
    lines.append(f"- 目标风格：`{report.target_style}`")
    lines.append(f"- 分析模式：`{report.analysis_mode}`")
    lines.append("")
    lines.append("## 当前结论")
    lines.append("")
    lines.append(f"- 已确认总成本：{confirmed.total_cost:.2f}")
    lines.append(f"- 已确认估算市值：{confirmed.total_value:.2f}")
    lines.append(f"- 已确认浮盈亏比例：{confirmed.total_pnl_pct:.2%}")
    lines.append(f"- 待确认买入金额：{report.pending_buy_total:.2f}")
    lines.append(f"- 预期确认后总成本：{expected.total_cost:.2f}")
    lines.append(f"- 预期确认后估算市值：{expected.total_value:.2f}")
    lines.append(f"- 目标配置数量：{len(report.target_profiles)}")
    lines.append("")
    if report.diagnostics:
        lines.append("## 执行诊断")
        lines.append("")
        lines.append(f"- 持仓数量：{report.diagnostics.get('position_count', 0)}")
        lines.append(f"- 待确认订单数：{report.diagnostics.get('pending_order_count', 0)}")
        lines.append(f"- 交易记录数量：{report.diagnostics.get('transaction_count', 0)}")
        lines.append(f"- 被阻塞动作数：{report.diagnostics.get('blocked_action_count', 0)}")
        lines.append(f"- 可执行买入数：{report.diagnostics.get('actionable_buy_count', 0)}")
        lines.append(f"- 可执行卖出数：{report.diagnostics.get('actionable_sell_count', 0)}")
        missing_target_codes = report.diagnostics.get("missing_target_codes", [])
        if isinstance(missing_target_codes, list) and missing_target_codes:
            lines.append(f"- 缺失 target profile：`{', '.join(str(item) for item in missing_target_codes)}`")
        lines.append("")
    if report.market_state is not None:
        lines.append("## 市场状态")
        lines.append("")
        lines.append(f"- 日期：{report.market_state.as_of.isoformat()}")
        lines.append(f"- 阶段：{report.market_state.market_phase}")
        lines.append(f"- 轮动：{report.market_state.rotation_mode}")
        lines.append(f"- 风险偏好：{report.market_state.risk_bias}")
        lines.append(f"- 主线：{report.market_state.primary_theme or '--'}")
        lines.append(f"- 政策支持分：{report.market_state.policy_support_score:.2f}")
        lines.append("")
    if report.market_snapshot is not None:
        lines.append("## 市场快照")
        lines.append("")
        for label in ("上证", "深成", "创业板", "沪深300", "科创50", "中证1000"):
            quote = report.market_snapshot.indices.get(label)
            if quote is None:
                lines.append(f"- {label}: 数据缺失")
                continue
            lines.append(
                f"- {label}: {_fmt_pct_value(quote.pct_change)} | 成交额 {_fmt_amount_yi(quote.amount_yuan)} | "
                f"换手 {_fmt_pct_value(quote.turnover_pct)} | 振幅 {_fmt_pct_value(quote.amplitude_pct)}"
            )
        if report.market_snapshot.total_amount_yuan is not None:
            lines.append(
                f"- 两市成交额: {_fmt_amount_yi(report.market_snapshot.total_amount_yuan)} | "
                f"较5日均额 {_fmt_pct_value(report.market_snapshot.amount_vs_5d_pct)}"
            )
        else:
            lines.append("- 两市成交额: 数据缺失")
        if report.market_snapshot.breadth is not None:
            breadth = report.market_snapshot.breadth
            lines.append(
                f"- 全市场涨跌家数: 上涨 {breadth.up_count} / 下跌 {breadth.down_count} / 平盘 {breadth.flat_count} / "
                f"涨停 {breadth.limit_up_count} / 跌停 {breadth.limit_down_count} / 来源 {breadth.source}"
            )
        else:
            lines.append("- 全市场涨跌家数: 数据缺失")
        if report.market_snapshot.market_flow is not None:
            lines.append(
                f"- 主力资金面: {report.market_snapshot.market_flow.summary} | "
                f"交易日 {report.market_snapshot.market_flow.trade_date or '--'} | "
                f"信号 {report.market_snapshot.market_flow.signal}"
            )
        if report.market_snapshot.theme_contexts:
            lines.append("- 主题战术信号:")
            for fund_code, context in sorted(report.market_snapshot.theme_contexts.items()):
                chunks = [f"{fund_code} {context.theme_name}"]
                if context.concept_flow is not None:
                    chunks.append(
                        f"概念 {context.concept_flow.signal} "
                        f"({context.concept_flow.trade_date or '--'})"
                    )
                if context.industry_flow is not None:
                    chunks.append(
                        f"行业 {context.industry_flow.signal} "
                        f"({context.industry_flow.trade_date or '--'})"
                    )
                if context.market_flow is not None:
                    chunks.append(f"市场 {context.market_flow.signal}")
                if context.warnings:
                    chunks.append("告警 " + ",".join(context.warnings))
                lines.append("- " + " | ".join(chunks))
        if report.market_snapshot.warnings:
            lines.append("- 市场快照告警: " + " | ".join(report.market_snapshot.warnings))
        lines.append("")
    lines.append("## 待确认订单")
    lines.append("")
    if report.pending_orders:
        lines.append("| 基金代码 | 基金名称 | 平台 | 待确认买入 | 下单日期 | 备注 |")
        lines.append("| --- | --- | --- | ---: | --- | --- |")
        for item in report.pending_orders:
            lines.append(
                "| "
                f"{item.fund_code} | {item.fund_name or '--'} | {item.platform} | {item.pending_buy_amount:.2f} | "
                f"{item.order_date.isoformat() if item.order_date else '--'} | {item.note or '--'} |"
            )
    else:
        lines.append("- 当前没有待确认订单")
    lines.append("")
    lines.append("## 已确认风险提示")
    lines.append("")
    if confirmed.risk_flags:
        for item in confirmed.risk_flags:
            lines.append(f"- {item}")
    else:
        lines.append("- 当前规则未触发显著风险提示")
    lines.append("")
    lines.append("## 预期确认后风险提示")
    lines.append("")
    if expected.risk_flags:
        for item in expected.risk_flags:
            lines.append(f"- {item}")
    else:
        lines.append("- 预期结构下未触发显著风险提示")
    lines.append("")
    lines.append("## 预期确认后动作")
    lines.append("")
    if report.expected_rebalance_plan is None:
        lines.append("- 未生成预期再平衡方案")
    else:
        for item in report.expected_rebalance_plan.summary:
            lines.append(f"- {item}")
        actionable = [
            item
            for item in report.expected_rebalance_plan.actions
            if item.buy_amount > 0 or item.sell_amount > 0 or abs(item.drift) >= 0.01
        ]
        if actionable:
            lines.append("")
            lines.append("| 基金代码 | 基金名称 | 当前仓位 | 目标仓位 | 偏离 | 建议买入 | 建议卖出 | 备注 |")
            lines.append("| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |")
            for item in actionable:
                note = item.note
                if item.blocked_reason:
                    note = f"{note} | BLOCKED: {item.blocked_reason}"
                lines.append(
                    "| "
                    f"{item.fund_code} | {item.fund_name} | {item.current_weight:.2%} | {item.target_weight:.2%} | "
                    f"{item.drift:+.2%} | {item.buy_amount:.2f} | {item.sell_amount:.2f} | {note} |"
                )
    if report.execution_warnings:
        lines.append("")
        lines.append("## 执行约束告警")
        lines.append("")
        for item in report.execution_warnings:
            lines.append(f"- {item}")
    if report.warnings:
        lines.append("")
        lines.append("## 运行告警")
        lines.append("")
        for item in report.warnings:
            lines.append(f"- {item}")
    return "\n".join(lines)


def _render_trade_execution_report(result: Any) -> str:
    lines: list[str] = []
    lines.append("# 尾盘执行记录")
    lines.append("")
    lines.append(f"- run_id: `{result.run_id}`")
    lines.append(f"- effective_time: `{result.effective_time.strftime('%Y-%m-%d %H:%M:%S')}`")
    lines.append(f"- strategy_version: `{result.strategy_version}`")
    lines.append(f"- portfolio_source: `{result.portfolio_source_path}`")
    lines.append(f"- pending_orders_source: `{result.pending_orders_path or 'none'}`")
    lines.append(f"- targets_source: `{result.target_source_path or 'none'}`")
    lines.append(f"- transactions_source: `{result.transactions_source_path or 'none'}`")
    lines.append(f"- decision: `{result.decision}`")
    lines.append(f"- confidence: `{result.confidence}`")
    lines.append(f"- latest_execute_time: `{result.latest_execute_time}`")
    lines.append("")
    lines.append("## 执行结论")
    lines.append("")
    lines.append(result.markdown)
    lines.append("")
    lines.append("## 可观测性摘要")
    lines.append("")
    lines.append(f"- block_stage: `{result.observability.block_stage}`")
    lines.append(f"- key_data_missing: `{', '.join(result.observability.key_data_missing) or 'none'}`")
    lines.append(f"- downgrade_reasons: `{', '.join(result.observability.downgrade_reasons) or 'none'}`")
    lines.append(f"- blocked_action_count: `{result.observability.blocked_action_count}`")
    lines.append(f"- actionable_action_count: `{result.observability.actionable_action_count}`")
    lines.append(f"- market_is_weak: `{result.observability.market_is_weak}`")
    lines.append(f"- structure_is_crowded: `{result.observability.structure_is_crowded}`")
    lines.append(f"- dominant_theme_weak: `{result.observability.dominant_theme_weak}`")
    return "\n".join(lines)


def _fmt_amount_yi(value: float | None) -> str:
    if value is None:
        return "--"
    return f"{value / 1e8:.2f}亿"


def _fmt_pct_value(value: float | None) -> str:
    if value is None:
        return "--"
    return f"{value:.2f}%"
