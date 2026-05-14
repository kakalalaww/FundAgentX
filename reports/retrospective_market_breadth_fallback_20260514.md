# Retrospective: fund market breadth fallback

## Metadata

- date: 2026-05-14
- task: fund market breadth fallback
- domain: tooling
- status: completed
- primary skill: fund-daily-briefing
- final route: fund-daily-briefing -> market_snapshot -> eastmoney primary -> tencent fallback
- source dir: D:\fund-workspace

## Route Summary

### Route History

- route history not recorded

### Misjudgment Points

- Initial market breadth design assumed Eastmoney full-market paged endpoint would stay stable enough for automated execution use.

### Reroute Triggers Or First Confirmation Signal

- Eastmoney clist full pagination kept failing in this runtime, while Tencent rank exposed total plus stable offset pagination.

## Effective Signals

- Live call to proxy.finance.qq.com getBoardRankList returned total=5515 and stable rank_list pages through offset=5400.
- fund_agent/market_snapshot.py Tencent paged breadth fallback plus live market-state fetch output

## Failed Paths And Cost

- Tried expanding Eastmoney push2 host variants and reusing akshare, but both still depended on unstable Eastmoney full-list access here.

## Reflection

- The faster route was to test alternate providers for full-pagination metadata before building a static code-universe batch-quote fallback.

## Self-Optimization Directions

- For future intraday breadth failures, probe Tencent paged rank endpoints immediately after Eastmoney pagination breaks.

## Skill Delta Candidates

- target=fund-daily-briefing; change_type=workflow-note; proposed_delta=for intraday breadth failures, probe Tencent paged rank endpoint before falling back to static code-universe batching; should_patch_now=no

## Updates Applied This Round

- none applied yet
