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

指数基金尾盘执行必须先确认跟踪指数口径，再看板块辅助口径。特别是：

- `025832 天弘中证电网设备主题指数A` 的主口径是 `931994 电网设备主题（中证电网设备主题指数）`
- `BK0457 电网设备` 只能作为东财板块辅助观察，不能替代 `931994`
- 当前持仓的完整主口径矩阵在 `docs/trade_execution_contract.md`，包括沪深300、黄金、储能电池和两个纳指 QDII 袖子
- 若本地板块/成分股接口失败，必须降级到东财 Web/WAP/push2 快照或浏览器核验，不能把接口失败当作判断终点

完整执行契约见 [docs/trade_execution_contract.md](/D:/fund-workspace/docs/trade_execution_contract.md)。新线程涉及尾盘交易、数据源异常或手动订单录入时，必须按这份契约核对主口径、数据降级、Tushare 时效和 15:00 截止规则。

本轮对话暴露的问题和 prompt v2 升级记录见 [docs/conversation_review_20260515_prompt_upgrade.md](/D:/fund-workspace/docs/conversation_review_20260515_prompt_upgrade.md)。如果新线程再次遇到“接口拿不到、板块和指数口径冲突、是否用代理 ETF”的问题，先按这份复盘里的规则处理。

若实时接口抖动，优先先固化同一份市场快照再执行：

```powershell
python -m fund_agent market-state fetch --output reports\market_snapshot_tail_close.json --json
python -m fund_agent trade-execution --simulate-time 14:52 --new-cash 2000 --fast --market-snapshot reports\market_snapshot_tail_close.json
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
- `python -m fund_agent market-state fetch --output reports\market_snapshot_tail_close.json --json`
- `python -m fund_agent trade-execution --simulate-time 14:52 --new-cash 2000 --fast --market-snapshot reports\market_snapshot_tail_close.json`
- `.\scripts\trade-execution.ps1 -SimulateTime 14:52 -NewCash 2000 -Fast`
- `.\scripts\trade-execution.ps1 -SimulateTime 14:52 -NewCash 2000 -Fast -MarketSnapshot reports\market_snapshot_tail_close.json`

这是尾盘执行唯一优先入口。

建议正式执行时加上：

- `--output-dir reports`
- `--write-db tmp-review/state.db`

这样会同步落地：

- 执行 Markdown 记录
- observability JSON
- SQLite 中的 execution run 元数据

### 3. 盘中简报与结构分析

- `python -m fund_agent briefing --fast`
- `python -m fund_agent briefing --ledger <path> --pending-orders <path> --targets <path> --fast`
- `python -m fund_agent advisor --ledger <path> --pending-orders <path>`
- `python -m fund_agent diagnose --ledger <path>`
- `python -m fund_agent rebalance --ledger <path> --targets <path> --new-cash 2000`

`briefing` 现在是增强版默认入口，必须输出：

- 组合层总览：已确认总成本/市值、今日组合涨跌幅、今日估算盈亏、今日亏损占本金比例、待确认买入、确认后预估结构
- 今日损益归因：每只基金今日估算涨跌、估算盈亏、净损益贡献、亏损贡献、当前权重、成本线状态
- 主口径与趋势量能矩阵：每只基金的主口径、场内代理、涨跌幅、成交额、MA5/MA10/MA20、20日高低位置、20日异常排名、成交额较5日均额
- 成本线与仓位纪律：确认净值/估算净值/成本净值、确认距成本线、估算距成本线、是否确认跌破或盘中估算跌破、首次/连续/再度跌破状态、当前权重、目标权重、偏离目标、是否继续吃新钱
- 已确认 vs 待确认 vs 确认后结构：尤其要反映当天手动加仓和在途订单
- 风险暴露拆分：A股权益、主题成长/新能源链、宽基、黄金/商品、纳指/QDII美元资产；`025832` 与 `021033` 必须标注相关性，不得当成完全独立分散
- QDII 专项：`270042/000834` 必须补场内代理，并标出纳指100、美元离岸人民币或美元人民币中间价、ETF IOPV、ETF折溢价、代理偏离真实NAV判断；不能只写“需补充核验”

如果这些章节缺失，视为工具链缺陷，不允许把报告当成完整分析。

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

当前已验证可用，但暂未进入主交易链路的端点：

- `moneyflow`
- `moneyflow_dc`
- `moneyflow_ind_dc`
- `margin_detail`
- `hk_hold`
- `top_list`
- `fund_share`
- `fund_nav`
- `fund_manager`
- `fund_portfolio`
- `ths_member`
- `ths_index`
- `top_inst`
- `cyq_perf`
- `cyq_chips`
- `stk_holdernumber`
- `top10_holders`

当前已验证但权限不足的端点：

- `rt_etf_sz_iopv`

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

- `moneyflow`
- `moneyflow_dc`
- `moneyflow_ind_dc`
- `margin_detail`
- `hk_hold`
- `top_list`
- `fund_nav`
- `fund_manager`
- `fund_portfolio`
- `fund_share`
- `ths_member`
- `ths_index`
- `top_inst`
- `cyq_perf`
- `cyq_chips`
- `stk_holdernumber`
- `top10_holders`

这些数据都已在当前私有 Tushare 里验证可调，但现在不能被新线程误认为“已经是交易执行开关”。

### 已验证但权限不足

- `rt_etf_sz_iopv`

这个端点当前返回权限不足，不应进入任何默认链路。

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
python -m fund_agent briefing --fast
```

默认会自动读取最新持仓、最新待确认订单和目标配置。若需要固定输入，使用：

```powershell
python -m fund_agent briefing --ledger <path> --pending-orders <path> --targets <path> --fast
```

如果要同一份市场快照下同时产出多份报告，再走：

```powershell
python -m fund_agent session run --fast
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
- 同日尾盘动作优先走 `trade-execution`，但工具失败不是事实失败；必须围绕同一决策问题按执行契约换路取证
- `trade-execution` 生成的 `run_id`、执行报告和 observability 文件要保留，并在确认后/次日用 `execution-review` 回写闭环
- Probe-only 的 Tushare 端点不能直接拿来当交易硬开关
- 关键实时字段缺失且会影响方向判断时，先尝试同源 Web/WAP/push2、浏览器或等价公开源；只有主口径在合理路径下仍不可得，才降级为 `只做计划不执行`
- 本地账本与待确认订单是组合真相，外部数据只做增强

## 速度优化原则

- 优先统一入口，减少重复抓取
- 盘中优先 `--fast`
- 广度抓取优先东财，失败自动回退腾讯
- 详情和板块历史优先命中本地缓存
- 高价值决策信号优先接入，不追求一次性接全所有端点
