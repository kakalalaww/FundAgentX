from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from .config import load_settings
from .tushare_private import has_tushare_credentials


SKILL_PURPOSES: dict[str, str] = {
    "fund-core-knowledge": "基金产品、交易规则、费用、合规和路由基线",
    "fund-portfolio-diagnosis": "组合诊断、集中度、重仓重叠和结构风险",
    "fund-rebalance-planner": "目标仓位偏离、新资金部署和再平衡规划",
    "fund-daily-briefing": "增强版每日/盘中基金简报：组合层、损益归因、主口径矩阵、成本线、仓位纪律、风险暴露和 QDII 专项",
    "fund-ledger-maintenance": "账本清洗、字段校验、模板和规范化",
    "fund-tactical-allocation": "尾盘执行、弱换强、主题轮动和战术配置",
}

PROMPT_PURPOSES: dict[str, str] = {
    "综合分析核心prompt.md": "完整盘中/盘后综合分析的总提示词",
    "交易执行prompt.md": "严格尾盘执行动作生成，只保留动作、证据、失效条件",
    "近期市场阶段分析prompt.md": "分析近 5/10/20 个交易日市场阶段",
    "轮动与高低切判断prompt.md": "判断主线延续、缩圈抱团或高低切轮动",
    "资金叙事主线识别prompt.md": "识别市场当前资金叙事主线",
    "政策主题扫描prompt.md": "政策主题扫描和板块影响解释",
    "新建仓方向筛选prompt.md": "筛选适合新建仓的方向和载体",
    "观察池优先级更新prompt.md": "更新 A/B/C 观察池优先级",
    "周复盘与下周计划prompt.md": "周度复盘和下周执行计划",
}

SCRIPT_PURPOSES: dict[str, str] = {
    "advisor.ps1": "统一顾问总览",
    "bootstrap.ps1": "初始化基础/增强运行环境",
    "briefing.ps1": "基金简报",
    "diagnose.ps1": "组合诊断",
    "doctor.ps1": "工作区健康检查",
    "rebalance.ps1": "再平衡规划",
    "run-profile.ps1": "切换到增强虚拟环境执行命令",
    "scheduled-briefing.ps1": "计划任务简报入口",
    "scheduled-rebalance.ps1": "计划任务再平衡入口",
    "session-run.ps1": "共享快照多报告输出",
    "targets-init.ps1": "从持仓生成目标仓位模板",
    "theme-board.ps1": "主题板块量能/广度/代表股穿透",
    "trade-execution.ps1": "严格尾盘执行入口",
    "transactions-template.ps1": "交易流水模板",
    "tushare-check.ps1": "私有 Tushare 联通验证",
    "validate-ledger.ps1": "账本校验",
    "workspace-map.ps1": "打印工作区能力地图",
}

COMMAND_CATALOG: tuple[dict[str, str], ...] = (
    {
        "name": "workspace-map",
        "category": "self_check",
        "entrypoint": "python -m fund_agent workspace-map",
        "script": "scripts/workspace-map.ps1",
        "purpose": "输出工作区工具、数据源、默认路由和禁止即兴发挥规则",
    },
    {
        "name": "doctor",
        "category": "self_check",
        "entrypoint": "python -m fund_agent doctor --json",
        "script": "scripts/doctor.ps1",
        "purpose": "检查运行时、技能、环境变量、脚本和网络可用性",
    },
    {
        "name": "trade-execution",
        "category": "execution",
        "entrypoint": "python -m fund_agent trade-execution --simulate-time 14:52 --new-cash 2000 --fast",
        "script": "scripts/trade-execution.ps1",
        "purpose": "同日尾盘交易执行的统一严入口",
    },
    {
        "name": "advisor",
        "category": "portfolio",
        "entrypoint": "python -m fund_agent advisor --ledger <path> --pending-orders <path>",
        "script": "scripts/advisor.ps1",
        "purpose": "已确认持仓、待确认订单和预期结构的一体化总览",
    },
    {
        "name": "briefing",
        "category": "portfolio",
        "entrypoint": "python -m fund_agent briefing --fast",
        "script": "scripts/briefing.ps1",
        "purpose": "增强版每日/盘中基金简报，默认读取最新持仓、待确认订单和目标配置",
    },
    {
        "name": "diagnose",
        "category": "portfolio",
        "entrypoint": "python -m fund_agent diagnose --ledger <path>",
        "script": "scripts/diagnose.ps1",
        "purpose": "组合收益、集中度和重仓重叠分析",
    },
    {
        "name": "rebalance",
        "category": "portfolio",
        "entrypoint": "python -m fund_agent rebalance --ledger <path> --targets <path> --new-cash 2000",
        "script": "scripts/rebalance.ps1",
        "purpose": "目标仓位偏离和新资金部署规划",
    },
    {
        "name": "theme-board",
        "category": "market",
        "entrypoint": "python -m fund_agent theme-board --board <BK code> --fund-code <fund code>",
        "script": "scripts/theme-board.ps1",
        "purpose": "主题板块强弱、量能、ETF代理和代表股确认",
    },
    {
        "name": "market-state fetch",
        "category": "market",
        "entrypoint": "python -m fund_agent market-state fetch --json",
        "script": "",
        "purpose": "抓取大盘指数、成交额、广度和 Tushare 战术信号",
    },
    {
        "name": "session run",
        "category": "portfolio",
        "entrypoint": "python -m fund_agent session run --fast",
        "script": "scripts/session-run.ps1",
        "purpose": "用同一份市场快照输出 briefing/advisor/rebalance",
    },
    {
        "name": "targets init",
        "category": "state",
        "entrypoint": "python -m fund_agent targets init --ledger <path> --output <path>",
        "script": "scripts/targets-init.ps1",
        "purpose": "从当前持仓生成目标仓位模板",
    },
    {
        "name": "targets validate",
        "category": "state",
        "entrypoint": "python -m fund_agent targets validate --input <path>",
        "script": "",
        "purpose": "校验目标仓位是否符合规则",
    },
    {
        "name": "transactions template",
        "category": "state",
        "entrypoint": "python -m fund_agent transactions template --output <path>",
        "script": "scripts/transactions-template.ps1",
        "purpose": "生成交易流水模板",
    },
    {
        "name": "execution-review",
        "category": "state",
        "entrypoint": "python -m fund_agent execution-review --db <path> --run-id <id> --fund-code <code> --review-stage next_day --order-status reviewed",
        "script": "",
        "purpose": "记录执行结果、确认结果、次日验证和误判原因",
    },
    {
        "name": "state rebuild",
        "category": "state",
        "entrypoint": "python -m fund_agent state rebuild --ledger <path> --targets <path> --json",
        "script": "",
        "purpose": "从持仓、待确认、交易流水、目标仓位重建组合状态",
    },
    {
        "name": "ledger-db",
        "category": "state",
        "entrypoint": "python -m fund_agent ledger-db stats --db <path>",
        "script": "",
        "purpose": "SQLite 账本初始化、导入、导出和统计",
    },
    {
        "name": "validate-ledger",
        "category": "state",
        "entrypoint": "python -m fund_agent validate-ledger --ledger <path>",
        "script": "scripts/validate-ledger.ps1",
        "purpose": "快速校验持仓账本",
    },
    {
        "name": "tushare-check",
        "category": "connector",
        "entrypoint": "python -m fund_agent tushare-check --json",
        "script": "scripts/tushare-check.ps1",
        "purpose": "验证私有 Tushare 的 token/http_url/pro_bar 可用性",
    },
    {
        "name": "tushare-probe",
        "category": "connector",
        "entrypoint": "python -m fund_agent tushare-probe --json",
        "script": "",
        "purpose": "探测当前 Tushare 端点能力覆盖面",
    },
    {
        "name": "xalpha-status",
        "category": "connector",
        "entrypoint": "python -m fund_agent xalpha-status --json",
        "script": "",
        "purpose": "查看可选 xalpha 增强环境是否就绪",
    },
    {
        "name": "ocr-normalize",
        "category": "state",
        "entrypoint": "python -m fund_agent ocr-normalize --input <path> --output <path>",
        "script": "",
        "purpose": "把 OCR 草稿标准化为账本 CSV",
    },
)

ROUTING_MATRIX: tuple[dict[str, str], ...] = (
    {
        "intent": "新线程启动与自检",
        "preferred": "python -m fund_agent workspace-map --json",
        "fallback": "python -m fund_agent doctor --json",
        "note": "先识别工作区内有什么，再决定调用什么，禁止直接靠记忆即兴拼链路",
    },
    {
        "intent": "同日尾盘执行",
        "preferred": "python -m fund_agent trade-execution --simulate-time 14:52 --new-cash 2000 --fast",
        "fallback": "briefing + theme-board + 人工综合",
        "note": "只有统一入口跑不通时才允许降级到手工拼接",
    },
    {
        "intent": "日常盘中简报",
        "preferred": "python -m fund_agent briefing --fast",
        "fallback": "python -m fund_agent session run --fast",
        "note": "默认自动读取最新持仓、待确认订单和目标配置；报告必须含组合层、损益归因、主口径矩阵、成本线、仓位纪律、风险暴露和 QDII 专项",
    },
    {
        "intent": "组合结构与预期状态",
        "preferred": "python -m fund_agent advisor --ledger <path> --pending-orders <path>",
        "fallback": "python -m fund_agent diagnose --ledger <path>",
        "note": "有待确认订单时优先 advisor，没有待确认订单时才退回 diagnose",
    },
    {
        "intent": "主题/板块强弱确认",
        "preferred": "python -m fund_agent theme-board --board <BK code> --fund-code <fund code>",
        "fallback": "market-state fetch + 手动查基金估值",
        "note": "优先固定 BK 代码，不要反复用中文名模糊匹配",
    },
    {
        "intent": "Tushare 能力与权限确认",
        "preferred": "python -m fund_agent tushare-probe --json",
        "fallback": "python -m fund_agent tushare-check --json",
        "note": "先区分端点是否可用，再区分是否已经真正进入交易链路",
    },
)

NO_IMPROVISE_RULES: tuple[str, ...] = (
    "新线程先跑 workspace-map 或 doctor，再决定链路，不要直接手工拼数据源。",
    "日报/简报不能只看基金估值；必须逐只覆盖主口径矩阵、确认/待确认/确认后结构、成本线、仓位纪律、趋势量能和 QDII 专项。",
    "同日尾盘执行优先走 trade-execution，禁止默认拆成 briefing/theme-board/人工分析后再伪装成统一结论。",
    "probe-only 的 Tushare 端点不能充当当日执行硬开关，除非已经明确接入主链路。",
    "本地账本、待确认订单、目标仓位是唯一真实持仓来源，外部数据只能增强，不能覆盖真实仓位输入。",
    "当关键实时字段缺失会影响方向判断时，默认降级为只做计划不执行。",
    "trade-execution 产出的 run_id、执行报告和 observability 文件要保留，并用 execution-review 回写确认和次日验证。",
)

BRIEFING_CONTRACT: tuple[dict[str, object], ...] = (
    {
        "section": "组合层总览",
        "required_fields": [
            "confirmed_total_cost",
            "confirmed_total_value",
            "pending_buy_total",
            "expected_total_cost",
            "expected_total_value",
            "daily_portfolio_pnl",
            "daily_portfolio_return_pct",
            "daily_pnl_vs_confirmed_cost_pct",
        ],
    },
    {
        "section": "今日损益归因",
        "required_fields": [
            "fund_estimated_return_pct",
            "fund_estimated_pnl",
            "net_pnl_contribution_pct",
            "loss_only_contribution_pct",
            "current_weight",
            "cost_line_status",
        ],
    },
    {
        "section": "主口径与趋势量能矩阵",
        "required_fields": [
            "primary_quote",
            "proxy_quote",
            "primary_return_pct",
            "primary_amount",
            "ma5_distance",
            "ma10_distance",
            "ma20_distance",
            "distance_to_20d_high",
            "distance_to_20d_low",
            "pct_change_rank_20d",
            "amount_vs_5d_pct",
            "evidence_grade",
        ],
        "primary_matrix": {
            "025832": "931994 电网设备主题 + 560390；BK0457 仅辅助",
            "110020": "000300 沪深300 + 510310",
            "000216": "518880 华安黄金ETF",
            "021033": "159566 储能电池ETF易方达",
            "270042": "159941 纳指ETF广发，C级代理",
            "000834": "159513 纳斯达克100ETF大成，C级代理",
        },
    },
    {
        "section": "成本线与仓位纪律",
        "required_fields": [
            "confirmed_nav",
            "estimated_nav",
            "cost_nav",
            "confirmed_distance_to_cost_pct",
            "estimated_distance_to_cost_pct",
            "break_status_first_or_consecutive_or_intraday",
            "current_weight",
            "target_weight",
            "target_drift",
            "new_cash_eligibility",
        ],
        "rule": "Do not call a position confirmed below cost when only the intraday estimate is below cost.",
    },
    {
        "section": "已确认 vs 待确认 vs 确认后结构",
        "required_fields": [
            "confirmed_value",
            "confirmed_weight",
            "pending_buy",
            "expected_value",
            "expected_weight",
            "expected_target_drift",
        ],
    },
    {
        "section": "风险暴露拆分",
        "required_fields": [
            "a_share_equity",
            "theme_growth_new_energy_chain",
            "broad_index",
            "gold_commodity_defense",
            "nasdaq_qdii_usd_assets",
            "025832_021033_correlation_note",
        ],
    },
    {
        "section": "QDII 专项",
        "required_fields": [
            "nasdaq100_latest_and_return",
            "usdcnh_or_usdcny_midpoint",
            "proxy_etf_return_and_amount",
            "etf_iopv",
            "etf_premium_or_discount",
            "proxy_vs_real_nav_caveat",
        ],
        "rule": "Use actual values when available; mark as supplemental only when the source is unavailable.",
    },
)

PERFORMANCE_PRIORITIES: tuple[str, ...] = (
    "同一任务优先调用统一入口，减少重复网络抓取和重复推理。",
    "盘中速度优先时使用 --fast，跳过低价值慢路径，例如重仓股穿透。",
    "大盘广度优先东财分页，失败自动回退腾讯排行，避免单源失效。",
    "基金详情和板块历史使用本地缓存，减少重复请求和公共源限流风险。",
    "Tushare 优先承担高价值决策信号，不先把所有端点都塞进执行硬开关。",
)


def build_workspace_map() -> dict[str, Any]:
    settings = load_settings()
    workspace_root = (Path.cwd() / settings.get("workspace_root", ".")).resolve()
    scripts_root = workspace_root / "scripts"
    prompts_root = workspace_root / "prompt"
    skills_root = workspace_root / settings["skills"]["root"]
    data_root = workspace_root / settings.get("data_dir", "data")
    reports_root = workspace_root / settings.get("report_dir", "reports")
    cache_root = workspace_root / settings.get("cache_dir", ".cache")
    tmp_review_root = workspace_root / "tmp-review"

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "workspace": {
            "root": str(workspace_root),
            "locations": {
                "cli_entrypoint": str((workspace_root / "fund_agent" / "cli.py").resolve()),
                "scripts_root": str(scripts_root.resolve()),
                "skills_root": str(skills_root.resolve()),
                "prompt_root": str(prompts_root.resolve()),
                "data_root": str(data_root.resolve()),
                "tmp_review_root": str(tmp_review_root.resolve()),
                "reports_root": str(reports_root.resolve()),
                "cache_root": str(cache_root.resolve()),
                "settings": str((workspace_root / "config" / "fund_agent.settings.json").resolve()),
                "workspace_doc": str((workspace_root / "WORKSPACE_MAP.md").resolve()),
                "agents_doc": str((workspace_root / "AGENTS.md").resolve()),
            },
        },
        "startup": {
            "required_first_steps": [
                {
                    "step": 1,
                    "command": "python -m fund_agent workspace-map --json",
                    "purpose": "先识别工作区有哪些固定工具、数据层和默认路由",
                },
                {
                    "step": 2,
                    "command": "python -m fund_agent doctor --json",
                    "purpose": "再确认运行时、技能、环境变量、脚本和网络状态",
                },
                {
                    "step": 3,
                    "command": "python -m fund_agent trade-execution --simulate-time 14:52 --new-cash 2000 --fast",
                    "purpose": "如果目标是同日尾盘动作，直接走统一执行入口",
                },
            ],
            "no_improvise_rules": list(NO_IMPROVISE_RULES),
        },
        "default_inputs": {
            "latest_held_ledger": _path_status(_latest_matching_file(data_root, "holdings_*_held.csv")),
            "latest_pending_orders": _path_status(_latest_matching_file(data_root, "pending_orders_*.csv")),
            "generated_targets": _path_status(tmp_review_root / "targets.generated.csv"),
            "state_db": _path_status(tmp_review_root / "state.db"),
        },
        "briefing_contract": list(BRIEFING_CONTRACT),
        "commands": _build_command_entries(workspace_root),
        "scripts": _build_script_entries(scripts_root),
        "skills": _build_skill_entries(skills_root, settings["skills"]["required"]),
        "prompt_pack": _build_prompt_entries(prompts_root),
        "data_layers": {
            "priority_stack": [
                {
                    "order": 1,
                    "name": "local_truth",
                    "status": "active",
                    "sources": [
                        str(data_root.resolve()),
                        str(tmp_review_root.resolve()),
                        str((tmp_review_root / "state.db").resolve()),
                    ],
                    "used_for": "真实持仓、待确认订单、目标仓位、交易流水和状态重建",
                },
                {
                    "order": 2,
                    "name": "public_fund_stack",
                    "status": "active",
                    "sources": list(settings.get("data_sources", {}).get("default_public_stack", [])),
                    "used_for": "基金估值、净值、经理、规模、前十大重仓股",
                },
                {
                    "order": 3,
                    "name": "public_market_stack",
                    "status": "active",
                    "sources": [
                        "eastmoney_push2_index_quote",
                        "eastmoney_clist_breadth",
                        "eastmoney_board_watch",
                        "tencent_quote_fallback",
                        "tencent_rank_fallback",
                    ],
                    "used_for": "大盘指数、市场广度、主题板块量能和成分股分布",
                },
                {
                    "order": 4,
                    "name": "private_tushare_stack",
                    "status": "active" if has_tushare_credentials() else "configured_but_unavailable_without_credentials",
                    "sources": list(settings.get("data_sources", {}).get("optional_premium_connectors", [])),
                    "used_for": "市场资金、北向、主题资金、ETF代理、代表股确认和能力探测",
                },
                {
                    "order": 5,
                    "name": "optional_enhancers",
                    "status": "available_optional",
                    "sources": sorted(settings.get("data_sources", {}).get("optional_public_enhancers", {}).keys()),
                    "used_for": "研究增强、后续回测和扩展，不替代主交易链路",
                },
            ],
            "speed_principles": list(PERFORMANCE_PRIORITIES),
        },
        "tushare_integration": {
            "integrated_execution_gate": [
                {
                    "endpoint": "moneyflow_mkt_dc",
                    "priority": "P1",
                    "status": "active",
                    "used_by": [
                        "fund_agent.market_snapshot.BroadMarketClient.fetch_tactical_signals",
                        "fund_agent.trade_execution.run_trade_execution",
                    ],
                    "decision_value": "判断大盘是否有主力承接/风险偏好是否 risk_on 或 risk_off",
                },
                {
                    "endpoint": "moneyflow_hsgt",
                    "priority": "P1",
                    "status": "active",
                    "used_by": [
                        "fund_agent.market_snapshot.BroadMarketClient.fetch_tactical_signals",
                        "fund_agent.trade_execution.run_trade_execution",
                    ],
                    "decision_value": "判断北向是否与大盘主力共振",
                },
                {
                    "endpoint": "moneyflow_cnt_ths",
                    "priority": "P2",
                    "status": "active",
                    "used_by": [
                        "fund_agent.market_snapshot.BroadMarketClient.fetch_tactical_signals",
                        "fund_agent.trade_execution._dominant_theme_is_weak",
                        "fund_agent.board_watch.EastmoneyBoardClient._attach_tushare_theme_context",
                    ],
                    "decision_value": "判断主题概念层资金是否确认强弱",
                },
                {
                    "endpoint": "moneyflow_ind_ths",
                    "priority": "P2",
                    "status": "active",
                    "used_by": [
                        "fund_agent.market_snapshot.BroadMarketClient.fetch_tactical_signals",
                        "fund_agent.board_watch.EastmoneyBoardClient._attach_tushare_theme_context",
                    ],
                    "decision_value": "判断行业层资金是否与主题方向一致",
                },
            ],
            "integrated_auxiliary": [
                {
                    "endpoint": "moneyflow_ths",
                    "priority": "P3",
                    "status": "active_auxiliary",
                    "used_by": [
                        "fund_agent.board_watch.EastmoneyBoardClient._attach_tushare_theme_context",
                    ],
                    "decision_value": "在 theme-board 里确认代表股是否真有主力流入",
                },
                {
                    "endpoint": "fund_daily",
                    "priority": "P4",
                    "status": "active_auxiliary",
                    "used_by": [
                        "fund_agent.board_watch.EastmoneyBoardClient._attach_tushare_theme_context",
                    ],
                    "decision_value": "用场内 ETF 代理主题强弱、成交额和活跃度",
                },
            ],
            "probe_only": [
                {
                    "endpoint": "moneyflow",
                    "priority": "P3",
                    "status": "verified_available_probe_only",
                    "decision_value": "交易所口径个股超大单/大单/中单/小单净流入，适合个股验证和代表股穿透",
                },
                {
                    "endpoint": "moneyflow_dc",
                    "priority": "P3",
                    "status": "verified_available_probe_only",
                    "decision_value": "东方财富口径个股主力流向，尚未进入主链路",
                },
                {
                    "endpoint": "moneyflow_ind_dc",
                    "priority": "P3",
                    "status": "verified_available_probe_only",
                    "decision_value": "东财行业/概念/地域板块资金流向，适合板块研究和主题侧证",
                },
                {
                    "endpoint": "margin_detail",
                    "priority": "medium",
                    "status": "verified_available_probe_only",
                    "decision_value": "融资融券余额和买卖偿还结构，适合杠杆情绪和个股热度观察",
                },
                {
                    "endpoint": "hk_hold",
                    "priority": "medium",
                    "status": "verified_available_probe_only",
                    "decision_value": "沪深港通持股比例与持股变化，适合北向持仓结构研究",
                },
                {
                    "endpoint": "top_list",
                    "priority": "medium",
                    "status": "verified_available_probe_only",
                    "decision_value": "龙虎榜上榜记录与净买额，适合短线异动和游资行为复盘",
                },
                {
                    "endpoint": "fund_nav",
                    "priority": "P4",
                    "status": "verified_available_probe_only",
                    "decision_value": "公募基金净值与复权净值，适合补齐基金历史净值研究",
                },
                {
                    "endpoint": "fund_manager",
                    "priority": "low",
                    "status": "verified_available_probe_only",
                    "decision_value": "基金经理履历与任职信息，适合基金经理背景和任职切换研究",
                },
                {
                    "endpoint": "fund_portfolio",
                    "priority": "medium",
                    "status": "verified_available_probe_only",
                    "decision_value": "基金季度持仓明细，适合季度持仓穿透和重仓股对照",
                },
                {
                    "endpoint": "fund_share",
                    "priority": "P4",
                    "status": "verified_available_probe_only",
                    "decision_value": "ETF 份额变化，尚未接入主链路",
                },
                {
                    "endpoint": "ths_member",
                    "priority": "P2",
                    "status": "verified_available_probe_only",
                    "decision_value": "同花顺概念成分股映射，尚未接入主链路",
                },
                {
                    "endpoint": "ths_index",
                    "priority": "P2",
                    "status": "verified_available_probe_only",
                    "decision_value": "同花顺概念/行业索引表，尚未接入主链路",
                },
                {
                    "endpoint": "top_inst",
                    "priority": "low",
                    "status": "verified_available_probe_only",
                    "decision_value": "机构席位结构，更适合周度/阶段性判断",
                },
                {
                    "endpoint": "cyq_perf",
                    "priority": "low",
                    "status": "verified_available_probe_only",
                    "decision_value": "筹码平均成本和胜率，更适合阶段性结构判断",
                },
                {
                    "endpoint": "cyq_chips",
                    "priority": "low",
                    "status": "verified_available_probe_only",
                    "decision_value": "单日筹码分布，更适合结构分析",
                },
                {
                    "endpoint": "stk_holdernumber",
                    "priority": "low",
                    "status": "verified_available_probe_only",
                    "decision_value": "股东户数变化，更适合周度/季度观察",
                },
                {
                    "endpoint": "top10_holders",
                    "priority": "low",
                    "status": "verified_available_probe_only",
                    "decision_value": "前十大股东结构，更适合阶段性观察",
                },
            ],
            "permission_blocked": [
                {
                    "endpoint": "rt_etf_sz_iopv",
                    "priority": "low",
                    "status": "permission_denied",
                    "decision_value": "深市 ETF 实时参考净值与申赎数据，当前账号无权限，不应进入默认链路",
                }
            ],
        },
        "routing_matrix": list(ROUTING_MATRIX),
    }


def format_workspace_map_text(payload: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append("Fund Agent Workspace Map")
    lines.append(f"workspace_root: {payload['workspace']['root']}")
    lines.append("")
    lines.append("Startup:")
    for item in payload["startup"]["required_first_steps"]:
        lines.append(f"- step {item['step']}: {item['command']} -> {item['purpose']}")
    lines.append("")
    lines.append("Canonical Routes:")
    for item in payload["routing_matrix"]:
        lines.append(
            f"- {item['intent']}: prefer `{item['preferred']}`"
            + (f"; fallback `{item['fallback']}`" if item.get("fallback") else "")
        )
        lines.append(f"  note: {item['note']}")
    lines.append("")
    lines.append("Tools:")
    for item in payload["commands"]:
        script_note = f" | script={item['script_path']}" if item.get("script_path") else ""
        lines.append(f"- {item['name']} [{item['category']}]: {item['purpose']} | cli={item['entrypoint']}{script_note}")
    lines.append("")
    lines.append("Data Layers:")
    for item in payload["data_layers"]["priority_stack"]:
        lines.append(
            f"- P{item['order']} {item['name']} ({item['status']}): {item['used_for']} | "
            f"sources={', '.join(item['sources'])}"
        )
    lines.append("")
    lines.append("Tushare Integration:")
    for group_name in ("integrated_execution_gate", "integrated_auxiliary", "probe_only"):
        lines.append(f"- {group_name}:")
        for item in payload["tushare_integration"][group_name]:
            lines.append(
                f"  {item['endpoint']} [{item['priority']}] {item['status']} -> {item['decision_value']}"
            )
    lines.append("")
    lines.append("No Improvisation:")
    for item in payload["startup"]["no_improvise_rules"]:
        lines.append(f"- {item}")
    return "\n".join(lines)


def _build_command_entries(workspace_root: Path) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for item in COMMAND_CATALOG:
        script_rel = item.get("script", "")
        script_path = (workspace_root / script_rel).resolve() if script_rel else None
        entries.append(
            {
                "name": item["name"],
                "category": item["category"],
                "purpose": item["purpose"],
                "entrypoint": item["entrypoint"],
                "script_path": str(script_path) if script_path is not None and script_path.exists() else "",
            }
        )
    return entries


def _build_script_entries(scripts_root: Path) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for path in sorted(scripts_root.glob("*.ps1")):
        entries.append(
            {
                "name": path.name,
                "path": str(path.resolve()),
                "exists": path.exists(),
                "purpose": SCRIPT_PURPOSES.get(path.name, ""),
            }
        )
    return entries


def _build_skill_entries(skills_root: Path, required_skills: list[str]) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for name in required_skills:
        skill_root = skills_root / name
        entries.append(
            {
                "name": name,
                "path": str(skill_root.resolve()),
                "exists": skill_root.exists(),
                "skill_md": str((skill_root / "SKILL.md").resolve()),
                "purpose": SKILL_PURPOSES.get(name, ""),
            }
        )
    return entries


def _build_prompt_entries(prompts_root: Path) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for name, purpose in PROMPT_PURPOSES.items():
        path = prompts_root / name
        entries.append(
            {
                "name": name,
                "path": str(path.resolve()),
                "exists": path.exists(),
                "purpose": purpose,
            }
        )
    return entries


def _latest_matching_file(root: Path, pattern: str) -> Path | None:
    matches = sorted(root.glob(pattern), key=lambda item: item.stat().st_mtime, reverse=True)
    return matches[0] if matches else None


def _path_status(path: Path | None) -> dict[str, Any]:
    if path is None:
        return {"path": "", "exists": False}
    return {"path": str(path.resolve()), "exists": path.exists()}
