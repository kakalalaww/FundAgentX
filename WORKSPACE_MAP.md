# Fund Workspace Map

这份文档是 `D:\fund-workspace` 的固定能力地图，用来解决新线程不知道：

- 我们有哪些工具
- 工具在哪里
- 应该先调用什么
- 哪些数据源是主链路
- 哪些 Tushare 能力只是已探测但还没进执行链路

## 新线程固定开局

先做下面两步，再决定后续动作：

```powershell
python -m fund_agent workspace-map --json
python -m fund_agent doctor --json
```

如果目标是同日尾盘动作，直接进入统一入口：

```powershell
python -m fund_agent trade-execution --simulate-time 14:52 --new-cash 2000 --fast
```

不要跳过这一步后直接即兴拼 `briefing + theme-board + 手工脑补`。

## 统一入口

### 1. 自检与能力识别

- `python -m fund_agent workspace-map --json`
  作用：打印工作区工具、脚本、技能、数据层、默认路由和禁止即兴发挥规则
- `python -m fund_agent doctor --json`
  作用：检查运行时、脚本、技能、环境变量、网络和可选增强环境

### 2. 交易执行

- `python -m fund_agent trade-execution --simulate-time 14:52 --new-cash 2000 --fast`
- `.\scripts\trade-execution.ps1 -SimulateTime 14:52 -NewCash 2000 -Fast`

这是尾盘执行唯一优先入口。

建议正式执行时加上：

- `--output-dir reports`
- `--write-db tmp-review/state.db`

这样会同步落地：

- 执行 Markdown 记录
- observability JSON
- SQLite 中的 execution run 元数据

### 3. 盘中简报与结构分析

- `python -m fund_agent briefing --ledger <path> --fast`
- `python -m fund_agent advisor --ledger <path> --pending-orders <path>`
- `python -m fund_agent diagnose --ledger <path>`
- `python -m fund_agent rebalance --ledger <path> --targets <path> --new-cash 2000`

### 4. 主题/板块确认

- `python -m fund_agent theme-board --board BK0457 --fund-code 025832`

优先用固定 `BK` 代码，不要反复用中文名模糊搜索。

### 5. 状态维护

- `python -m fund_agent targets init --ledger <path> --output <path>`
- `python -m fund_agent targets validate --input <path>`
- `python -m fund_agent transactions template --output <path>`
- `python -m fund_agent state rebuild --ledger <path> --targets <path> --json`
- `python -m fund_agent ledger-db stats --db <path>`
- `python -m fund_agent execution-review --db <path> --run-id <id> --fund-code <code> --review-stage next_day --order-status reviewed`

## 数据层优先级

### P1 本地真实输入

位置：

- [data](/D:/fund-workspace/data)
- [tmp-review](/D:/fund-workspace/tmp-review)
- [config/fund_agent.settings.json](/D:/fund-workspace/config/fund_agent.settings.json)

用途：

- 持仓账本
- 待确认订单
- 目标仓位
- 交易流水
- SQLite 状态库

规则：

- 这是唯一真实持仓来源
- 外部公共/私有数据只能增强，不允许覆盖真实仓位输入

### P2 公共基金数据

主链路：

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

主链路：

- 东方财富指数快照
- 东方财富全市场广度分页
- 东方财富主题板块/成分股

自动回退：

- 腾讯指数行情
- 腾讯全市场排行广度

用途：

- 大盘指数
- 成交额
- 上涨/下跌家数
- 板块强弱
- 主题量能和广度

### P4 私有 Tushare 数据

只有在凭证可用时才启用。

当前已进入主交易链路的端点：

- `moneyflow_mkt_dc`
- `moneyflow_hsgt`
- `moneyflow_cnt_ths`
- `moneyflow_ind_ths`

当前已进入辅助分析但不是执行硬开关的端点：

- `moneyflow_ths`
- `fund_daily`

当前只是已探测，还未进入主链路的端点：

- `moneyflow_dc`
- `fund_share`
- `ths_member`
- `ths_index`
- `top_inst`
- `cyq_perf`
- `cyq_chips`
- `stk_holdernumber`
- `top10_holders`

### P5 可选增强环境

- `.venv-xalpha`
- `.venv-akshare`

用途：

- 研究增强
- 可选扩展
- 后续回测

它们不是当前交易执行主链路。

## Tushare 接入分层

### 第一优先，已接入执行判断

- `moneyflow_mkt_dc`
  作用：判断大盘是否有主力承接
- `moneyflow_hsgt`
  作用：判断北向是否共振

### 第二优先，已接入主题确认

- `moneyflow_cnt_ths`
  作用：判断概念层主题资金是否流入/流出
- `moneyflow_ind_ths`
  作用：判断行业层资金是否一致

### 第三优先，已接入辅助确认

- `moneyflow_ths`
  作用：代表股是否真有主力，不只是指数拖动

### 第四优先，已接入辅助确认

- `fund_daily`
  作用：用场内 ETF 代理主题活跃度和成交额

### 已探测未接入

- `moneyflow_dc`
- `fund_share`
- `ths_member`
- `ths_index`
- `top_inst`
- `cyq_perf`
- `cyq_chips`
- `stk_holdernumber`
- `top10_holders`

这些数据有价值，但现在不能被新线程误认为“已经是交易执行开关”。

## 默认路由

### 新线程启动与自检

优先：

```powershell
python -m fund_agent workspace-map --json
```

回退：

```powershell
python -m fund_agent doctor --json
```

### 同日尾盘执行

优先：

```powershell
python -m fund_agent trade-execution --simulate-time 14:52 --new-cash 2000 --fast
```

只有统一入口跑不通时，才允许降级到：

- `briefing`
- `theme-board`
- 人工综合

### 盘中简报

优先：

```powershell
python -m fund_agent briefing --ledger <path> --fast
```

如果要同一份市场快照下同时产出多份报告，再走：

```powershell
python -m fund_agent session run --ledger <path> --pending-orders <path> --targets <path> --fast
```

### 组合结构与预期状态

有待确认订单：

```powershell
python -m fund_agent advisor --ledger <path> --pending-orders <path>
```

没有待确认订单：

```powershell
python -m fund_agent diagnose --ledger <path>
```

## 禁止即兴发挥

- 新线程先看 `workspace-map` 或 `doctor`，不要直接拍脑袋拼链路
- 同日尾盘动作优先走 `trade-execution`
- `trade-execution` 生成的 `run_id`、执行报告和 observability 文件要保留，并在确认后/次日用 `execution-review` 回写闭环
- Probe-only 的 Tushare 端点不能直接拿来当交易硬开关
- 关键实时字段缺失且会影响方向判断时，必须降级为 `只做计划不执行`
- 本地账本与待确认订单是组合真相，外部数据只做增强

## 速度优化原则

- 优先统一入口，减少重复抓取
- 盘中优先 `--fast`
- 广度抓取优先东财，失败自动回退腾讯
- 详情和板块历史优先命中本地缓存
- 高价值决策信号优先接入，不追求一次性接全所有端点
