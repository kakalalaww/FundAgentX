# Tail-Close Fund Decision Manual

## Scope

Use this manual when the user wants to exploit the end-of-day price formation of a fund rather than chase intraday noise.

Best fit:

- ETF or LOF tactical sleeve
- OTC passive or thematic funds with clear proxy behavior

Lower-confidence fit:

- active equity funds

## Stage 1: Pre-open to 14:30

No action by default. Build an estimate.

### Objective

Approximate the likely end-of-day NAV or close-equivalent outcome before it is fixed.

### Inputs

- benchmark index quote for passive index/thematic funds
- top holdings and their real-time move
- relevant sector or industry ETF
- board breadth and board amount
- recent estimate-vs-realized error
- market state: liquidity stress, broad trend, and internal dispersion

### Required outputs by 14:30

- estimated end-of-day value range
- confidence level: high / medium / low
- classification of the day:
  - healthy pullback
  - liquidity washout
  - euphoric extension
  - internal distribution
  - thesis damage

## Stage 2: 14:30 to 15:00

This is the only execution window that matters for the system.

### Action A: Buy or add

Execute only if all are true:

- the day is delivering the discount that the plan wanted
- the move is not driven by thesis damage
- core names are not structurally breaking
- estimated edge is still positive after uncertainty discount

### Action B: Reduce or exit

Execute if any of these trigger:

- logic invalidation
- structure break
- risk budget breach
- emotional overshoot with clear distribution traits

### Action C: Switch

Execute only when:

- current holding is showing structural weakness
- replacement shows stronger resilience or trend quality
- the two are valid substitutes for the capital role
- settlement path does not trap capital at the wrong time

### Action D: No trade

Default when:

- estimate confidence is low
- active fund real holdings are too uncertain
- the move is event-distorted and not interpretable
- the user is reacting to boredom rather than edge

## Stage 3: Post-close

After the real NAV or close is known, do not stop at PnL.

Record:

- estimated value range
- realized result
- estimate error
- source of error
- whether the action followed the framework
- what would be repeated next time

## Hard Rules

- No trade is a first-class outcome.
- Do not confuse a red day with a buy signal.
- Do not confuse a green board with confirmation if core weighted names are weak.
- For passive index/thematic funds, the benchmark index is the primary price signal. Sector/theme boards are secondary evidence only.
- For `025832 天弘中证电网设备主题指数A`, check `931994 电网设备主题（中证电网设备主题指数）` before `BK0457 电网设备`.
- If the primary index route fails but a validated ETF proxy is available, label the primary quote as missing and use the ETF proxy as lower-grade evidence. Do not let a tool failure become a fact failure.
- Tail-close output must cover every current holding in the order table and must include a per-fund primary/proxy quote matrix.
- For active funds, intraday precision is lower than it looks.
- Use fixed `BK` board codes once validated in this workspace.
