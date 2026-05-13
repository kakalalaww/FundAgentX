# Fund Agent 全面升级执行蓝图

生成时间：2026-05-13  
适用仓库：`D:\fund-workspace`

## 1. 结论

当前这套 `fund_agent` 已经不是 MVP，而是一个可持续使用的本地投研底座。  
但它离“真正的长期可托管 agent”还差三层：

1. 状态层不完整  
   现在有持仓、pending orders、SQLite、报告，但还没有统一的“交易流水 -> 持仓演化 -> 目标仓位 -> 确认状态”闭环。
2. 编排层不完整  
   现在已有 `diagnose`、`briefing`、`rebalance`、`advisor`，但还不是“单次抓数、多份输出、共享上下文”的 session pipeline。
3. 决策层不完整  
   现在的建议主要来自持仓结构和阈值规则，市场阶段、主题轮动、执行约束、加仓冷却等还没有真正进入建议引擎。

这份文档的目标不是再列一堆想法，而是把后续升级拆成明确的工程执行顺序。

---

## 2. 当前基线

截至 2026-05-13，这个仓库已经具备：

- CSV 持仓账本分析
- SQLite 持仓导入导出与分析
- pending orders 导入
- `advisor` 统一报告
- 东方财富公开数据抓取
- 组合诊断、每日简报、再平衡建议
- 本地缓存 + 并发抓取提速
- PowerShell 脚本入口统一
- `pytest -q` 可直接通过

本轮已经实际验证：

- `python -m pytest -q`：`26 passed`
- `python -m fund_agent advisor --ledger data/holdings_20260513_held.csv --pending-orders data/pending_orders_20260513_midday.csv`
- `python -m fund_agent diagnose --db tmp-review\db\ledger.sqlite`
- `python -m fund_agent briefing --db tmp-review\db\ledger.sqlite`
- `python -m fund_agent advisor --ledger data/holdings_20260513_held.csv --pending-orders data/pending_orders_20260513_midday.csv --targets tmp-review\targets.generated.csv --market-state tmp-review\market_state.sample.json --fast`
- `python -m fund_agent session run --ledger data/holdings_20260513_held.csv --pending-orders data/pending_orders_20260513_midday.csv --targets tmp-review\targets.generated.csv --market-state tmp-review\market_state.sample.json --fast --output-dir tmp-review\session-fast`

性能改善已落地：

- `diagnose` 约 `2638ms -> 1194ms`
- `advisor` 约 `2134ms -> 1103ms`
- `session run` 已支持共享 confirmed report / snapshots 复用，避免 session 内重复组合分析
- `session_summary.json` 已输出 `analysis_mode`、`elapsed_ms`、`snapshot_count`、`blocked_action_count`、`actionable_buy_count`

---

## 3. 总目标

把当前仓库升级为：

**“本地优先、状态完整、可执行、可持续运行的个人基金投研与配置 Agent”**

升级后的 agent 需要满足 6 个要求：

1. 组合状态可信
2. 交易过程可追踪
3. 报告和建议可复现
4. 同一批数据可复用到多份输出
5. 建议能体现市场状态和执行约束
6. 日常使用尽量接近半自动运营

---

## 4. 核心升级路线

## Phase 1：状态层补完

### 目标

把“当前持仓快照”升级为“完整投资状态”。

### 必做内容

1. 增加交易流水模型
2. 增加确认状态模型
3. 增加目标仓位维护模型
4. 增加持仓演化计算

### 建议新增模块

- `fund_agent/transactions.py`
- `fund_agent/targets.py`
- `fund_agent/positions_state.py`

### 建议新增数据对象

- `TransactionRecord`
- `TargetProfile`
- `PositionState`
- `PortfolioState`

### 推荐字段

`TransactionRecord`

- `fund_code`
- `platform`
- `trade_type`
- `trade_date`
- `confirm_date`
- `amount`
- `shares`
- `nav`
- `fee`
- `status`
- `source`
- `note`

`TargetProfile`

- `fund_code`
- `target_weight_aggressive`
- `target_weight_balanced`
- `max_weight`
- `category`
- `theme`
- `cooldown_days`
- `allow_incremental_buy`
- `allow_trim`

### CLI 建议

```powershell
python -m fund_agent transactions import --db data/ledger.db --input data/transactions.csv
python -m fund_agent targets init --ledger data/holdings_20260513_held.csv --output data/targets_20260513.csv
python -m fund_agent targets validate --input data/targets_20260513.csv
python -m fund_agent state rebuild --db data/ledger.db
```

### 代码落点

- 在 [fund_agent/models.py](/D:/fund-workspace/fund_agent/models.py) 增加交易与目标类
- 在 [fund_agent/ledger_db.py](/D:/fund-workspace/fund_agent/ledger_db.py) 外另开交易表，不要硬塞进当前持仓表
- 在 [fund_agent/portfolio_workflow.py](/D:/fund-workspace/fund_agent/portfolio_workflow.py) 里引入 `PortfolioState`

### 验收标准

- 能从流水重建当前组合
- 能区分 confirmed / pending / canceled
- `advisor` 能识别某只基金“为什么变成当前仓位”
- `rebalance` 不再只依赖账本里手填的 `target_weight`

### 风险

- 如果一开始就做太复杂的会计模型，会拖慢推进
- 第一版应优先支持“买入型”流水和简单确认状态

---

## Phase 2：目标仓位工作流产品化

### 目标

让 `target_weight` 不再是零散手工字段，而是明确的维护流程。

### 必做内容

1. 初始化目标仓位模板
2. aggressive / balanced 双目标体系
3. 仓位约束校验
4. 缺失目标检测

### 推荐规则

- 单基金上限优先继承当前配置阈值
- 主主题允许高权重，但必须有上限
- 双纳指产品允许并存，但风险看合并暴露
- 若 thesis intact 且权重过高，默认“停止加仓”，不是直接“清仓”

### CLI 建议

```powershell
python -m fund_agent targets init --ledger data/holdings_20260513_held.csv --style aggressive --output data/targets_aggressive.csv
python -m fund_agent targets init --ledger data/holdings_20260513_held.csv --style balanced --output data/targets_balanced.csv
python -m fund_agent targets validate --input data/targets_aggressive.csv
python -m fund_agent advisor --ledger data/holdings_20260513_held.csv --pending-orders data/pending_orders_20260513_midday.csv --targets data/targets_aggressive.csv
```

### 代码落点

- 新增 `fund_agent/targets.py`
- 在 [fund_agent/planning.py](/D:/fund-workspace/fund_agent/planning.py) 中改为接受目标配置对象，而不是只看 position 里的 `target_weight`

### 验收标准

- `advisor` 默认能指出哪些基金缺目标
- `rebalance` 能基于 aggressive / balanced 切换输出
- 目标总和、单基金上限、主题暴露能自动校验

---

## Phase 3：Session Pipeline

### 目标

把多命令分散执行升级为单次 session 编排。

### 核心思想

同一批 holdings、pending orders、snapshots、board context 不应该被多次重复拉取和重复计算。

### 必做内容

1. 构建一次性 session context
2. 共享市场快照和基金快照
3. 一次运行产出多份结果
4. 所有结果进入同一 session 目录

### 建议新增模块

- `fund_agent/session_run.py`
- `fund_agent/session_cache.py`

### 建议输出

- `session_summary.json`
- `advisor_report_*.md`
- `portfolio_report_*.md`
- `fund_briefing_*.md`
- `rebalance_plan_*.md`

### CLI 建议

```powershell
python -m fund_agent session run --ledger data/holdings_20260513_held.csv --pending-orders data/pending_orders_20260513_midday.csv --output-dir reports
python -m fund_agent session run --db data/ledger.db --mode close --with-briefing --with-advisor --with-rebalance
```

### 代码落点

- 基于 [fund_agent/portfolio_workflow.py](/D:/fund-workspace/fund_agent/portfolio_workflow.py) 向上封一层
- 基于 [fund_agent/datasource.py](/D:/fund-workspace/fund_agent/datasource.py) 继续复用批量抓取和缓存

### 验收标准

- 同一轮 session 不重复抓取同一基金详情
- 同一轮 session 能同时产出 2-4 份报告
- 用户默认用 `session run` 而不是手动串联多个命令

### 性能目标

- 6 只基金规模的 `session run` 目标控制在 `1.2s ~ 1.8s` 常态
- 热缓存下尽量压到 `1s` 左右

---

## Phase 4：市场上下文进入决策引擎

### 目标

把你已有的 prompt、板块、轮动分析能力真正接入建议逻辑。

### 当前问题

现在市场分析和组合建议仍偏“两张皮”：

- 市场分析在 `prompt/`
- 板块数据在 `theme-board`
- 组合建议在 `analysis/planning`

它们还没有真正汇流。

### 必做内容

1. 定义市场状态对象
2. 定义主题强弱评分
3. 定义“主线延续 / 高低切 / 抱团”状态
4. 在再平衡时把这些状态转成权重调整规则

### 建议新增模块

- `fund_agent/market_state.py`
- `fund_agent/theme_scoring.py`
- `fund_agent/decision_engine.py`

### 市场状态建议字段

- `market_phase`
- `primary_theme`
- `secondary_themes`
- `rotation_mode`
- `risk_bias`
- `policy_support_score`
- `theme_strength_map`

### 决策示例

- 若主线未坏但仓位已高：停止加仓，不急于卖
- 若主题走弱且资金切出：新现金不再分配
- 若高低切明确：已有高位主题只做观察，不继续放大
- 若市场偏防守：新增资金优先补低波动或非高相关资产

### CLI 建议

```powershell
python -m fund_agent market-state build --input data/market_context_20260513.json
python -m fund_agent advisor --ledger data/holdings_20260513_held.csv --pending-orders data/pending_orders_20260513_midday.csv --market-state data/market_state_20260513.json
```

### 验收标准

- `advisor` 报告里明确区分“结构问题”和“市场问题”
- 对同一组持仓，在不同市场状态下建议会发生合理变化

---

## Phase 5：执行规则引擎

### 目标

让 agent 从“会分析”升级成“会约束执行”。

### 必做内容

1. 单基金加仓冷却
2. 同主题总暴露约束
3. 单日新增资金上限
4. pending 未确认前禁止重复建议
5. 盈利后分批止盈规则

### 建议新增模块

- `fund_agent/execution_rules.py`
- `fund_agent/order_guard.py`

### 规则示例

- 同一基金 2 个交易日内已有 pending buy，则默认不再继续建议买入
- 单主题暴露超过阈值，则新现金只能分配给非同主题资产
- 单基金盈利超过某阈值且仓位高于目标上限时，只给 partial trim，不给全退
- 对于 thesis intact 的主主题，若高位波动大但未破结构，只提示“暂停加仓”

### 验收标准

- `advisor` 不再出现与 pending orders 冲突的建议
- 建议里明确写出“为什么不能继续买”

---

## Phase 6：自动化运营节奏

### 目标

把工具升级成长期运行的工作流。

### 建议节奏

1. 午间
   - 生成 `briefing`
   - 更新 watchlist / board snapshot
2. 收盘后
   - 生成 `advisor`
   - 生成 `portfolio report`
   - 若有目标仓位则生成 `rebalance`
3. 周末
   - 生成周复盘
   - 生成下周执行计划

### 建议命令

```powershell
python -m fund_agent session run --db data/ledger.db --mode midday
python -m fund_agent session run --db data/ledger.db --mode close
python -m fund_agent weekly-review --db data/ledger.db
```

### Windows 自动化建议

- 保留现有 PowerShell 脚本
- 增加任务计划导入脚本
- 每种模式一个明确入口，不要把所有逻辑塞进一个 `.ps1`

### 验收标准

- 用户不需要每天手动敲多个命令
- 每天固定时间自动产出关键报告

---

## 5. 性能优化专项

这一块单独列，因为你已经明确感觉“每次跑都有点慢”。

## 当前已完成

- 并发抓取基金快照
- 详情和重仓股 TTL 缓存
- CLI / PowerShell 来源统一
- `pytest` 路径修复
- session 级 confirmed report 复用
- `advisor` / `session run` 可切 `--fast` 轻量模式
- `advisor` 执行诊断与阻塞动作统计
- `session_summary.json` 会话级耗时和动作摘要

## 下一步还能继续做的优化

### 1. Session 级快照复用

不要让 `advisor`、`briefing`、`diagnose` 在同一次运行里各自拉快照。

### 2. Board 数据缓存

`theme-board` 相关接口也应做 TTL 缓存，尤其是历史 K 线和成分股列表。

### 3. 报告渲染前移优化

先算结构化结果，再按需渲染 Markdown。  
如果只是命令行看摘要，不必总是先渲染完整报告。

### 4. 数据粒度分层

把数据分成：

- 高频：估值 quote
- 中频：基金详情
- 低频：前十大重仓

不同粒度不同 TTL，不要统一处理。

### 5. 统一命令的 fast mode

例如：

```powershell
python -m fund_agent advisor --ledger data/holdings_20260513_held.csv --pending-orders data/pending_orders_20260513_midday.csv --fast
```

`--fast` 模式下可考虑：

- 不拉历史净值
- 不算完整 top holdings overlap
- 只给摘要和动作

### 6. 结果缓存索引

如果 holdings 文件没变化、pending orders 没变化、缓存未失效，则允许直接复用最近一次结构化分析结果。

---

## 6. 代码目录建议演进

建议逐步演进为：

```text
fund_agent/
  analysis.py
  planning.py
  briefing.py
  datasource.py
  reporting.py
  portfolio_workflow.py
  session_run.py
  transactions.py
  targets.py
  positions_state.py
  market_state.py
  decision_engine.py
  execution_rules.py
  order_guard.py
  models.py
```

原则：

- `analysis` 负责结构分析
- `planning` 负责偏离修正
- `decision_engine` 负责把市场状态和执行规则纳入建议
- `session_run` 负责多产物编排

---

## 7. 推荐执行顺序

按收益和依赖关系，建议严格按这个顺序做：

1. 交易流水模型
2. 目标仓位工作流
3. 持仓状态重建
4. session pipeline
5. 市场状态模型
6. 决策引擎
7. 执行规则引擎
8. 自动化运营

不要先做重前端、消息推送或花哨展示。  
这个阶段真正限制 agent 质量的，不是 UI，而是状态和决策链条。

---

## 8. 每阶段验收矩阵

## M1：状态闭环

- 能导入交易流水
- 能重建 confirmed / pending 状态
- 能识别持仓来源

## M2：目标闭环

- 能生成 aggressive / balanced 目标
- 能校验目标约束
- `advisor` 能稳定给再平衡动作

## M3：编排闭环

- 单次 `session run` 产出多份报告
- 多报告共享同一批快照
- 运行时延继续下降

## M4：决策闭环

- 市场状态进入建议逻辑
- 建议不再只是静态持仓诊断

## M5：执行闭环

- 建议受 pending、冷却、暴露和止盈规则约束

## M6：运营闭环

- 固定时点自动产出
- 周期性复盘和计划稳定可用

---

## 9. 立即可执行的下一轮任务

如果现在继续开发，下一轮不要散开做，直接收口为这一个 sprint：

### Sprint：状态层闭环

目标：

- 增加交易流水导入
- 增加目标仓位文件
- 增加持仓状态重建
- 让 `advisor` 能在有 targets 时直接产出可执行建议

建议交付：

- `fund_agent/transactions.py`
- `fund_agent/targets.py`
- `fund_agent/positions_state.py`
- 新命令：
  - `transactions import`
  - `targets init`
  - `targets validate`
  - `state rebuild`

验收：

- 从一份 holdings + pending + transactions + targets 输入，生成完整 advisor 报告

---

## 10. 最终判断

你现在已经有了一个能工作的 fund toolchain。  
下一阶段真正决定上限的，不是再补几个命令，而是把它升级成：

- 有状态
- 有目标
- 有上下文
- 有约束
- 有编排

这 5 层补齐以后，它才算真正从“分析工具”升级成“长期可托管的 fund agent”。
