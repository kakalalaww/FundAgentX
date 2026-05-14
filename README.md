# Fund Agent Workspace

本项目不是通用“基金百科”，而是一个围绕 `D:\fund-workspace` 当前真实工作流构建的本地优先基金分析与交易执行基座。

它当前服务的目标很明确：

- 用本地账本维护真实持仓、待确认订单、目标仓位和交易流水
- 用公共数据源稳定抓基金估值、净值、经理、规模和重仓股
- 用公共市场数据和私有 Tushare 补大盘、广度、主题板块和资金强弱
- 产出可执行的组合诊断、简报、再平衡建议和尾盘执行指令
- 把“新线程先做什么、优先走什么链路、哪些能力只是已探测”固定下来，避免每次重新即兴发挥

## 当前定位

这个仓库当前不是：

- 支付宝私有接口爬虫
- 券商 Cookie 自动交易器
- 全量量化回测平台
- 什么都能做的泛金融智能体

这个仓库当前是：

- 本地真实输入驱动的基金分析工作区
- 尾盘执行和盘中观察有统一入口的实用工具箱
- 可以持续扩展但必须保持路由清晰的数据链路系统

## 先看这个

新线程或第一次进入工作区时，先跑：

```powershell
python -m fund_agent workspace-map --json
python -m fund_agent doctor --json
```

如果目标是同日尾盘执行，不要先手工拼 `briefing + theme-board + 主观综合`，直接走：

```powershell
python -m fund_agent trade-execution --simulate-time 14:52 --new-cash 2000 --fast
```

工作区固定能力地图见 [WORKSPACE_MAP.md](/D:/fund-workspace/WORKSPACE_MAP.md)。

## 项目现状概览

当前已经稳定落地的主能力：

- 本地账本校验与组合状态重建
- 基金估值、净值、经理、规模、重仓股抓取
- 组合诊断、集中度和重仓重叠分析
- 目标仓位生成、校验和再平衡规划
- 每日/盘中简报
- 已确认持仓 + 待确认订单 + 预期结构的一体化顾问总览
- 主题板块量能、广度、ETF代理、代表股确认
- 大盘指数、成交额、全市场广度抓取与回退
- 私有 Tushare 市场资金/北向/主题资金增强
- 严格尾盘执行统一入口

当前还没有正式进入主链路，但已经具备探测或后续扩展价值的能力：

- `moneyflow_dc`
- `fund_share`
- `ths_member`
- `ths_index`
- `top_inst`
- `cyq_perf`
- `cyq_chips`
- `stk_holdernumber`
- `top10_holders`
- `xalpha` 深度交易流水/回测增强

## 目录结构

核心目录：

- [fund_agent](/D:/fund-workspace/fund_agent)
  核心代码，CLI、数据抓取、状态管理、决策和报告都在这里
- [scripts](/D:/fund-workspace/scripts)
  PowerShell 入口脚本，适合日常直接调用
- [data](/D:/fund-workspace/data)
  本地持仓和待确认订单输入
- [tmp-review](/D:/fund-workspace/tmp-review)
  目标仓位、状态库和临时分析输出
- [skills](/D:/fund-workspace/skills)
  工作区本地 skill 树
- [prompt](/D:/fund-workspace/prompt)
  工作流专用提示词
- [reports](/D:/fund-workspace/reports)
  Markdown 报告和复盘归档
- [config](/D:/fund-workspace/config)
  工作区统一配置

关键文件：

- [config/fund_agent.settings.json](/D:/fund-workspace/config/fund_agent.settings.json)
  工作区统一配置真源
- [WORKSPACE_MAP.md](/D:/fund-workspace/WORKSPACE_MAP.md)
  新线程固定能力地图
- [AGENTS.md](/D:/fund-workspace/AGENTS.md)
  工作区级行为、风格和路由要求
- [fund_agent/cli.py](/D:/fund-workspace/fund_agent/cli.py)
  全部 CLI 子命令入口

## 安装与环境

基础环境：

- Python 3.11+
- Windows PowerShell

安装基础运行时：

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

一键初始化工作区环境：

```powershell
.\scripts\bootstrap.ps1 -Profile all
```

可选 profile：

- `base`
- `xalpha`
- `akshare`
- `all`

说明：

- `requirements.txt` 是基础运行时
- `requirements-xalpha.txt` 和 `requirements-akshare.txt` 分别对应两个隔离增强环境
- `xalpha` 和 `akshare` 不能放在同一个解释器中，因为它们依赖的 `pandas` 主版本冲突
- 高权限数据源默认不强启，避免把主链路绑死在付费接口上

在增强环境里运行命令：

```powershell
.\scripts\run-profile.ps1 -Profile xalpha -Command "import xalpha; print(xalpha.__version__)"
.\scripts\run-profile.ps1 -Profile akshare -Command "import akshare; print(akshare.__version__)"
```

## 数据源与优先级

### P1 本地真实输入

来源：

- [data](/D:/fund-workspace/data)
- [tmp-review](/D:/fund-workspace/tmp-review)
- `tmp-review/state.db`

用途：

- 真实持仓
- 待确认订单
- 目标仓位
- 交易流水
- 状态重建

规则：

- 本地输入是唯一真实组合来源
- 外部数据只能增强，不能覆盖持仓真相

### P2 公共基金数据

当前主栈：

- `eastmoney_fundgz`
- `eastmoney_pingzhongdata`
- `eastmoney_fundf10`

用途：

- 盘中估值
- 最新净值
- 基金经理
- 规模
- 前十大重仓股

### P3 公共市场数据

当前主栈：

- 东方财富指数快照
- 东方财富全市场广度分页
- 东方财富主题板块/成分股

自动回退：

- 腾讯指数行情
- 腾讯排行广度

用途：

- 大盘指数
- 成交额
- 上涨/下跌家数
- 板块强弱
- 主题量能和广度

### P4 私有 Tushare

用途：

- 大盘主力资金
- 北向资金
- 主题概念资金
- 行业资金
- ETF 代理与代表股确认
- 能力探测

凭证相关环境变量：

- `TUSHARE_TOKEN`
- `TUSHARE_HTTP_URL`

工作区也支持本地私有配置：

- [config/tushare.private.json](/D:/fund-workspace/config/tushare.private.json)

### P5 可选增强

- `.venv-xalpha`
- `.venv-akshare`

用途：

- 研究增强
- 可选扩展
- 后续回测

## Tushare 接入现状

这部分必须看清楚，避免把“可探测”误当成“已接入交易链路”。

### 已进入交易判断主链路

- `moneyflow_mkt_dc`
  用途：判断大盘是否有主力承接
- `moneyflow_hsgt`
  用途：判断北向是否与大盘主力共振
- `moneyflow_cnt_ths`
  用途：判断概念主题资金是否确认强弱
- `moneyflow_ind_ths`
  用途：判断行业主题资金是否一致

### 已进入辅助确认

- `moneyflow_ths`
  用途：代表股是否真有主力，不只是指数拖动
- `fund_daily`
  用途：用场内 ETF 代理主题活跃度和成交额

### 已探测但未进入主链路

- `moneyflow_dc`
- `fund_share`
- `ths_member`
- `ths_index`
- `top_inst`
- `cyq_perf`
- `cyq_chips`
- `stk_holdernumber`
- `top10_holders`

这些端点有价值，但现在不能被当作尾盘交易硬开关。

## 账本与状态文件

示例文件：

- [data/holdings.sample.csv](/D:/fund-workspace/data/holdings.sample.csv)
- [data/holdings.template.csv](/D:/fund-workspace/data/holdings.template.csv)

持仓账本必填列：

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

工作区当前常用输入：

- [data/holdings_20260513_held.csv](/D:/fund-workspace/data/holdings_20260513_held.csv)
- [data/pending_orders_20260513_midday.csv](/D:/fund-workspace/data/pending_orders_20260513_midday.csv)
- [tmp-review/targets.generated.csv](/D:/fund-workspace/tmp-review/targets.generated.csv)
- [tmp-review/state.db](/D:/fund-workspace/tmp-review/state.db)

## 常用工作流

### 1. 新线程自检

```powershell
python -m fund_agent workspace-map --json
python -m fund_agent doctor --json
```

### 2. 组合诊断

```powershell
python -m fund_agent diagnose --ledger data/holdings.sample.csv
.\scripts\diagnose.ps1 -Ledger data/holdings.sample.csv
```

### 3. 每日/盘中简报

```powershell
python -m fund_agent briefing --ledger data/holdings_20260513_held.csv --fast
.\scripts\briefing.ps1 -Ledger data/holdings_20260513_held.csv -Fast
```

### 4. 顾问总览

```powershell
python -m fund_agent advisor --ledger data/holdings_20260513_held.csv --pending-orders data/pending_orders_20260513_midday.csv --fast
.\scripts\advisor.ps1 -Ledger data/holdings_20260513_held.csv -PendingOrders data/pending_orders_20260513_midday.csv -Fast
```

### 5. 尾盘执行

```powershell
python -m fund_agent trade-execution --simulate-time 14:52 --new-cash 2000 --fast
.\scripts\trade-execution.ps1 -SimulateTime 14:52 -NewCash 2000 -Fast
```

执行规则要点：

- 默认优先尝试工作区现成输入
- 当前时间 `>= 15:00 Asia/Shanghai` 时自动降级为 `只做计划不执行`
- 关键实时字段缺失且会影响方向判断时自动降级为 `只做计划不执行`
- 可用 `--simulate-time HH:MM` 做盘中模拟
- 可用 `--focus-funds 025832,021033` 或 `--focus-boards BK0457` 指定重点对象
- 每次执行都会产出一份 Markdown 执行记录和一份 observability JSON
- 可用 `--write-db tmp-review/state.db` 把执行 run 元数据写回 SQLite 状态库

执行落盘示例：

```powershell
python -m fund_agent trade-execution --simulate-time 14:52 --new-cash 2000 --fast --output-dir reports --write-db tmp-review/state.db
```

产出物包括：

- `run_id`
- `reports/trade_execution_*.md`
- `reports/trade_execution_observability_*.json`

其中 observability 文件会记录：

- 使用了哪些数据源
- 缺了哪些关键字段
- 为什么降级
- 最终阻断阶段 `block_stage`
- 关键权重和市场指标

### 6. 主题板块确认

```powershell
python -m fund_agent theme-board --board BK0457 --fund-code 025832
.\scripts\theme-board.ps1 -Board BK0457 -FundCode 025832
```

### 7. 再平衡

```powershell
python -m fund_agent rebalance --ledger data/holdings_20260513_held.csv --targets tmp-review/targets.generated.csv --new-cash 2000
.\scripts\rebalance.ps1 -Ledger data/holdings_20260513_held.csv -Targets tmp-review/targets.generated.csv -NewCash 2000
```

### 8. 共享快照多报告

```powershell
python -m fund_agent session run --ledger data/holdings_20260513_held.csv --pending-orders data/pending_orders_20260513_midday.csv --targets tmp-review/targets.generated.csv --fast --output-dir reports
.\scripts\session-run.ps1 -Ledger data/holdings_20260513_held.csv -PendingOrders data/pending_orders_20260513_midday.csv -Targets tmp-review/targets.generated.csv -OutputDir reports
```

### 9. 目标仓位与交易流水维护

```powershell
python -m fund_agent targets init --ledger data/holdings_20260513_held.csv --style aggressive --output tmp-review/targets.generated.csv
python -m fund_agent targets validate --input tmp-review/targets.generated.csv
python -m fund_agent transactions template --output data/transactions.template.csv
python -m fund_agent state rebuild --ledger data/holdings_20260513_held.csv --targets tmp-review/targets.generated.csv --json
```

### 10. SQLite 账本

```powershell
python -m fund_agent ledger-db init --db tmp-review/state.db
python -m fund_agent ledger-db import-csv --db tmp-review/state.db --ledger data/holdings_20260513_held.csv
python -m fund_agent ledger-db stats --db tmp-review/state.db
```

### 11. 执行复盘闭环

先跑尾盘执行，把 run metadata 写回状态库：

```powershell
python -m fund_agent trade-execution --simulate-time 14:52 --new-cash 2000 --fast --write-db tmp-review/state.db
```

下单后、确认后、次日验证时，分别用 `execution-review` 追加复盘事件：

```powershell
python -m fund_agent execution-review --db tmp-review/state.db --run-id tradeexec-20260514-145200 --fund-code 025832 --review-stage placed --order-status placed --actual-action buy --actual-amount 1000 --trade-date 2026-05-14
python -m fund_agent execution-review --db tmp-review/state.db --run-id tradeexec-20260514-145200 --fund-code 025832 --review-stage confirmed --order-status confirmed --actual-shares 720.15 --actual-nav 1.3886 --confirm-date 2026-05-15 --synced-transaction
python -m fund_agent execution-review --db tmp-review/state.db --run-id tradeexec-20260514-145200 --fund-code 025832 --review-stage next_day --order-status reviewed --next-day-pnl-pct 1.25 --thesis-verdict mixed --misjudgment-reason \"市场整体仍偏弱，主题承接不够\" --verification-note \"次日验证保留仓位纪律，但不应扩大金额\"
```

## 命令矩阵

### 自检类

- `python -m fund_agent workspace-map`
- `python -m fund_agent doctor --json`
- `python -m fund_agent xalpha-status --json`
- `python -m fund_agent tushare-check --json`
- `python -m fund_agent tushare-probe --json`

### 组合类

- `python -m fund_agent diagnose`
- `python -m fund_agent briefing`
- `python -m fund_agent advisor`
- `python -m fund_agent rebalance`
- `python -m fund_agent session run`
- `python -m fund_agent trade-execution`

### 市场类

- `python -m fund_agent market-state fetch --json`
- `python -m fund_agent theme-board --board <BK code>`
- `python -m fund_agent fund --code <fund code>`

### 状态维护类

- `python -m fund_agent validate-ledger`
- `python -m fund_agent targets init`
- `python -m fund_agent targets validate`
- `python -m fund_agent transactions template`
- `python -m fund_agent state rebuild`
- `python -m fund_agent ledger-db ...`
- `python -m fund_agent execution-review`
- `python -m fund_agent ocr-normalize`

## 私有 Tushare 初始化

统一初始化方式：

```python
from fund_agent.tushare_init import init_tushare_pro

pro = init_tushare_pro()
```

标准验证样例：

```python
from fund_agent.tushare_init import sample_private_tushare_call

index_df, bar_df = sample_private_tushare_call()
print(index_df)
print(bar_df)
```

如果怀疑是私有 endpoint 没有被正确写入，先核对：

```python
pro._DataApi__http_url = "http://118.89.66.41:8010/"
```

## 已配置的工作区技能

- `fund-core-knowledge`
  基金产品类型、交易规则、费用、合规和路由基线
- `fund-portfolio-diagnosis`
  组合诊断、集中度和重仓重叠分析
- `fund-rebalance-planner`
  目标仓位偏离和加减仓规划
- `fund-daily-briefing`
  每日/盘中基金观察简报
- `fund-ledger-maintenance`
  账本模板、字段校验和规范化
- `fund-tactical-allocation`
  进攻型基金配置、尾盘决策、弱换强和盘后复盘

## 配置真源

统一配置文件：[config/fund_agent.settings.json](/D:/fund-workspace/config/fund_agent.settings.json)

当前已经固化的关键设置：

- 公共数据源优先级：`fundgz -> pingzhongdata -> fundf10`
- 可选增强：`xalpha`、`akshare`
- 可选高级连接器：`ifind`、`xtick`、`tushare`
- 市场快照广度分页与回退配置
- 风险阈值：单基金、前三大、单类别、单股票穿透暴露
- 工作区本地 skill 清单
- 用户画像和输出偏好

## 速度与稳定性原则

- 优先统一入口，减少重复抓取
- 盘中速度优先时使用 `--fast`
- 全市场广度优先东财分页，失败自动回退腾讯
- 基金详情和板块历史优先命中本地缓存
- 高价值决策信号优先接入，不追求一次性接全所有端点

## 已知边界

- 盘中基金估值只是参考，不代表最终净值
- 场外基金 15:00 后不能伪装成“今天执行”
- 关键字段缺失时必须降级为 `只做计划不执行`
- Probe-only 的 Tushare 端点不能当交易执行硬开关
- `xalpha` / `akshare` 目前仍是增强环境，不是主链路基础依赖

## 后续升级方向

- 把 `fund_share` 和 `ths_member` 真正接入主题确认链路
- 继续完善 Tushare probe-only 到 active 的接入闭环
- 扩展 SQLite 账本与交易流水使用面
- 评估 `xalpha` 在交易流水和回测中的实际引入方式
- 补日报、周报、阶段复盘自动化
