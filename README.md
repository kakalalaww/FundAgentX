# Fund Agent MVP

本项目是一个本地优先的基金投资分析 Agent 基座，目标不是硬爬支付宝，而是把真正稳定、可复用的部分先做实：

- 本地账本：记录你的真实持仓、份额、成本和平台
- 公共数据：抓取基金估值、净值、基金经理、规模、重仓股
- 组合诊断：看收益、集中度、风格暴露和重仓股重叠
- 报告输出：生成可归档的 Markdown 报告

## 设计原则

- 不依赖支付宝私有接口
- 先做本地账本，再决定是否补 OCR/自动同步
- 盘中估值只作参考，最终净值以收盘后更新为准
- 第一版用轻依赖，后续再决定是否接 `xalpha`

## 环境

- Python 3.11+
- Windows PowerShell 已验证可运行

## 安装

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

一键初始化工作区环境：

```powershell
.\scripts\bootstrap.ps1 -Profile all
```

说明：

- `requirements.txt` 是基础运行时
- `requirements-xalpha.txt` 和 `requirements-akshare.txt` 分别对应两个隔离的增强环境
- `xalpha` 和 `akshare` 不能放在同一个解释器里，因为它们要求的 `pandas` 主版本冲突
- 高权限数据源不默认安装也不默认启用，避免把整个系统绑死在付费接口上

## 账本格式

示例文件：[data/holdings.sample.csv](/D:/fund-workspace/data/holdings.sample.csv)

必填列：

- `fund_code`
- `shares` 或 `cost_nav`
- `cost_amount`

可选列：

- `platform`
- `fund_name`
- `buy_date`
- `target_weight`
- `manual_category`
- `note`

说明：

- 如果没有 `shares`，但有 `cost_amount + cost_nav`，程序会自动反推份额
- `manual_category` 可以覆盖程序基于基金名称的自动分类

## 用法

生成组合诊断报告：

```powershell
python -m fund_agent diagnose --ledger data/holdings.sample.csv
```

生成再平衡方案：

```powershell
python -m fund_agent rebalance --ledger data/holdings.sample.csv --new-cash 1000
```

校验账本：

```powershell
python -m fund_agent validate-ledger --ledger data/holdings.template.csv
```

做环境与技能自检：

```powershell
python -m fund_agent doctor --live
```

在指定增强环境里执行 Python：

```powershell
.\scripts\run-profile.ps1 -Profile xalpha -Command "import xalpha; print(xalpha.__version__)"
.\scripts\run-profile.ps1 -Profile akshare -Command "import akshare; print(akshare.__version__)"
```

生成每日简报：

```powershell
python -m fund_agent briefing --ledger data/holdings.sample.csv
```

生成统一顾问总览（已确认持仓 + 待确认订单 + 预期结构 + 后续动作）：

```powershell
python -m fund_agent advisor --ledger data/holdings_20260513_held.csv --pending-orders data/pending_orders_20260513_midday.csv
.\scripts\advisor.ps1 -Ledger data/holdings_20260513_held.csv -PendingOrders data/pending_orders_20260513_midday.csv
```

生成交易流水模板：

```powershell
python -m fund_agent transactions template --output data/transactions.template.csv
.\scripts\transactions-template.ps1 -Output data/transactions.template.csv
```

生成目标仓位模板：

```powershell
python -m fund_agent targets init --ledger data/holdings_20260513_held.csv --style aggressive --output data/targets.generated.csv
.\scripts\targets-init.ps1 -Ledger data/holdings_20260513_held.csv -Style aggressive -Output data/targets.generated.csv
```

重建组合状态：

```powershell
python -m fund_agent state rebuild --ledger data/holdings_20260513_held.csv --targets data/targets.generated.csv --target-style aggressive --json
```

运行共享快照的多报告 session：

```powershell
python -m fund_agent session run --ledger data/holdings_20260513_held.csv --pending-orders data/pending_orders_20260513_midday.csv --targets data/targets.generated.csv --output-dir reports
.\scripts\session-run.ps1 -Ledger data/holdings_20260513_held.csv -PendingOrders data/pending_orders_20260513_midday.csv -Targets data/targets.generated.csv -OutputDir reports
```

需要更快的盘中查看时，可加 `--fast`：

```powershell
python -m fund_agent advisor --ledger data/holdings_20260513_held.csv --pending-orders data/pending_orders_20260513_midday.csv --targets data/targets.generated.csv --fast
python -m fund_agent session run --ledger data/holdings_20260513_held.csv --pending-orders data/pending_orders_20260513_midday.csv --targets data/targets.generated.csv --market-state data/market_state_20260513.json --fast --output-dir reports
```

`--fast` 模式当前会保留估值、净值、经理、收益率和执行建议，跳过较慢且盘中价值较低的重仓股穿透抓取。

查看某个行业/主题板块的量能、涨跌分布、核心成交和基金映射：

```powershell
python -m fund_agent theme-board --board BK0457 --fund-code 025832
.\scripts\theme-board.ps1 -Board BK0457 -FundCode 025832
```

指定输出目录：

```powershell
python -m fund_agent diagnose --ledger data/holdings.sample.csv --output-dir reports
```

查看单只基金快照：

```powershell
python -m fund_agent fund --code 161725
```

## 当前能力

- 基金盘中估值与最新净值
- 基金经理与最新规模
- 近 1 月 / 3 月 / 6 月 / 1 年收益率
- 前十大重仓股解析
- 组合收益、仓位权重、平台分布、类别分布
- 重仓股重叠暴露
- 规则化风险提示
- 目标仓位再平衡规划
- 交易流水模板与状态重建
- aggressive / balanced 目标仓位工作流
- 每日基金简报
- 已确认 / 待确认 / 预期结构一体化顾问总览
- 单次 session 多报告输出
- session 级共享快照复用
- `--fast` 轻量分析模式
- `session_summary.json` 耗时与动作诊断
- 主题板块量能 / 广度 / 核心成交穿透

## 已配置的技能方向

- `fund-core-knowledge`：做基金产品类型、交易规则、费用、筛选、风险与合规基线问答
- `fund-portfolio-diagnosis`：做组合诊断、集中度和重仓股重叠分析
- `fund-rebalance-planner`：做目标仓位偏离和加减仓规划
- `fund-daily-briefing`：做每日/盘中基金观察简报
- `fund-ledger-maintenance`：做账本模板、字段校验和规范化
- `fund-tactical-allocation`：做进攻型基金配置、尾盘决策、弱换强和盘后复盘

## 统一设置

统一配置文件：[config/fund_agent.settings.json](/D:/fund-workspace/config/fund_agent.settings.json)

目前已经把这些设置固化进去：

- 公共数据源优先级：`fundgz -> pingzhongdata -> fundf10`
- 可选增强：`xalpha`、`akshare`
- 可选增强运行方式：分离虚拟环境 `.venv-xalpha`、`.venv-akshare`
- 可选高级连接器：`ifind`、`xtick`、`tushare`
- 默认关闭：支付宝私有同步、券商 Cookie 自动化
- 风险阈值：单基金、前三大、单类别、单股票穿透暴露
- 工作区本地 Skills 根路径与必备技能清单

## 能力吸收映射

- `real-time-fund` / `FundVal-Live`：吸收了盘中估值、前十大重仓、观察列表和简报思路
- `agent-fund-analysis-skill`：吸收了单基金快照与报告化输出思路
- `china-fund-analysis`：吸收了组合分类和轻量标签化思路
- `fund-strategy` / `investool`：吸收了目标仓位、资金分配和规则化规划思路
- `xalpha`：保留为下一阶段的交易流水和回测增强方向，当前基座先不强绑重依赖

## 可选增强依赖

- `xalpha==0.12.3`
- `akshare==1.18.60`

这两个版本是我按 2026-05-08 当前 PyPI 状态固定的。因为依赖冲突，它们被拆进不同的虚拟环境里管理。

## 下一步建议

- 加一层 SQLite 账本
- 接 `xalpha` 做交易明细和策略回测
- 加 OCR 导入支付宝截图
- 加日报 / 周报 / 再平衡提醒
