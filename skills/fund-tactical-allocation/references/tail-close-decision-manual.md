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
- For active funds, intraday precision is lower than it looks.
- Use fixed `BK` board codes once validated in this workspace.
