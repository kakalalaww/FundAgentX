# Prompt Index

## V2 基线

2026-05-15 后，本目录 prompt 已升级为 v2 基线。使用任何交易、组合、主题、轮动、新仓或周复盘 prompt 前，默认先按工作区规则自检：

```powershell
python -m fund_agent workspace-map --json
python -m fund_agent doctor --json
```

若任务是当日尾盘交易，优先使用统一入口：

```powershell
python -m fund_agent trade-execution --simulate-time 14:52 --new-cash 2000 --fast
```

核心修正见：

- [docs/trade_execution_contract.md](/D:/fund-workspace/docs/trade_execution_contract.md)
- [docs/conversation_review_20260515_prompt_upgrade.md](/D:/fund-workspace/docs/conversation_review_20260515_prompt_upgrade.md)

通用硬规则：

- 工具失败不是事实失败；缺数前必须换路取证。
- 当前持仓必须逐只分析主口径/场内代理矩阵。
- `025832 天弘中证电网设备主题指数A` 必须先看 `931994 电网设备主题（中证电网设备主题指数）`，再看 `560390 电网设备ETF易方达` 和 `BK0457 电网设备`。
- 场内 ETF 代理是 C 级证据：可以支持方向判断，不能单独支持激进新增风险。
- No Trade 输出也必须覆盖全部当前持仓。
- 日报/简报不能只输出基金估算涨跌；必须包含组合层总览、今日损益归因、主口径与趋势量能矩阵、成本线与仓位纪律、已确认 vs 待确认 vs 确认后结构、风险暴露拆分、QDII 专项。
- 新线程质检日报能力时，优先运行 `python -m fund_agent briefing --fast`，并检查报告是否覆盖 `025832/110020/000216/021033/270042/000834` 全部主口径矩阵。

## 核心执行

- [综合分析核心prompt.md](/D:/fund-workspace/prompt/综合分析核心prompt.md)
  用途：完整盘中/盘后综合分析，按 8 节结构输出。

- [交易执行prompt.md](/D:/fund-workspace/prompt/交易执行prompt.md)
  用途：尾盘或盘中快速生成交易执行指令，只保留动作、证据、失效条件。

## 市场环境

- [近期市场阶段分析prompt.md](/D:/fund-workspace/prompt/近期市场阶段分析prompt.md)
  用途：分析最近 `5/10/20` 个交易日市场所处阶段、风格主导与组合含义。

- [轮动与高低切判断prompt.md](/D:/fund-workspace/prompt/轮动与高低切判断prompt.md)
  用途：判断当前是主线延续、缩圈抱团还是高低切轮动，用于决定抱主线还是等切换。

## 主题与资金

- [资金叙事主线识别prompt.md](/D:/fund-workspace/prompt/资金叙事主线识别prompt.md)
  用途：识别市场资金当前最愿意“讲故事”的方向，并区分真主线、强支线和伪强题材。

- [政策主题扫描prompt.md](/D:/fund-workspace/prompt/政策主题扫描prompt.md)
  用途：抓取并解释近期国家政策、部委表态对板块和基金配置的实际影响。

## 新仓与观察池

- [新建仓方向筛选prompt.md](/D:/fund-workspace/prompt/新建仓方向筛选prompt.md)
  用途：在当前市场和现有组合基础上，筛出最值得新建仓的方向与载体。

- [观察池优先级更新prompt.md](/D:/fund-workspace/prompt/观察池优先级更新prompt.md)
  用途：把当前市场、政策、叙事和候选方向整理成 A/B/C 三级观察池。

## 周度复盘

- [周复盘与下周计划prompt.md](/D:/fund-workspace/prompt/周复盘与下周计划prompt.md)
  用途：周五收盘后或周末做组合复盘、市场阶段判断和下周执行计划。
