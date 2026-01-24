# SHORT_STRADDLE — Strategy Spec

## StrategyType

- `SHORT_STRADDLE`

## Summary (baseline definition)

- **Position**: Sell 1 call and sell 1 put at the **same strike \(K\)** and **same expiry** (credit).
- **View**: Volatility (expects the underlying to stay near \(K\)).
- **Risk**: Unbounded on upside; large on downside (worst as underlying \(\to 0\)).
- **Reward**: Limited to total premium received.

## Legs

- **Leg 1**: SELL CALL @ \(K\)
  - Execution: receive Bid (`pMeDem`) from call orderbook top row
- **Leg 2**: SELL PUT @ \(K\)
  - Execution: receive Bid (`pMeDem`) from put orderbook top row

## Inputs (from our app)

- **Option chain**: `GET /overview/get_optionchain` → `latest_optionchain`
- **Underlying price** (for now): `pClosing_UA` (constant)
- **Expiry**: `expiry_date` key (e.g. `"20251217"`)
- **Remaining days**: from overview (joined later)
- **Contract size**: 1000
- **Pricing**: per `docs/CONVENTIONS.md` (no mid)

Global rules:
- `docs/strategies/COMMON_RULES.md` (scan all valid strikes; keep-all)

## Computations (per 1 contract, in Rials)

Let:
- \(C_{bid}\) = Bid price for CALL(K) (sell)
- \(P_{bid}\) = Bid price for PUT(K) (sell)
- contractSize = 1000

### Net

- **net_credit** = \((C_{bid} + P_{bid}) \times contractSize\)

### Payoff / Risk (cash-settled, European)

Writer P/L at expiry (ignoring fees):
- \( \text{P/L} = \text{net\_credit} - \max(0, S_T - K) - \max(0, K - S_T) \)

Therefore:
- **max_profit** = net_credit
- **max_loss** = \(+\infty\) (unbounded on upside)
- **break_even_upper** = \(K + (C_{bid} + P_{bid})\)  (break-even is per-unit; cash fields are per-contract)
- **break_even_lower** = \(K - (C_{bid} + P_{bid})\)

Downside note (informational):
- Worst downside loss as \(S_T \to 0\) is \(K - \text{net\_credit}\) (finite), but upside is unbounded → overall max_loss is `inf`.

### Percent Metrics (needs your confirmation)

Since `max_loss` is unbounded, `max_profit/max_loss` is not useful.

Proposed:
- `max_profit_percent`: **null** (or 0)
- `max_loss_percent`: **inf**

### Yield Metrics / Margin (placeholder)

- `margin`: **null** until margin formula arrives
- `ytm` / `annualized_yield`: **skip for now** until we can compute yields vs required capital (margin)

## Liquidity / Feasibility

- Must have valid top-of-book bid prices (non-zero) for both call and put at strike \(K\)
- Both legs must have volume >= `min_required_volume` (default 1)
- `max_contracts = min(call_bid_volume, put_bid_volume)`

## Output Mapping (find_opportunities)

- `underlying_asset`
- `underlying_price`: `pClosing_UA`
- `max_profit`: `net_credit`
- `max_profit_percent`: null (proposal)
- `max_loss`: `inf`
- `max_loss_percent`: `inf`
- `ytm`: skipped for now
- `contract_names`: `[calls_contract_name, puts_contract_name]` (same strike)
- `orderbook`: include both orderbooks + chosen bid rows + timestamps
- `strike_prices`: `[K]`
- `remaining_days_to_expiry`
- `expiry_date`
- `margin`: null
- `RiskReward`: effectively 0 (reward/inf risk) or null; TBD

## Ranking / Sorting Guidance (needs your confirmation)

Since margin/yield is unknown and max loss is unbounded, a safe initial ranking:
- Primary: **highest premium** (`net_credit`)
- Secondary: **widest break-even band around spot**:
  - maximize `min(break_even_upper - underlying_price, underlying_price - break_even_lower)`
- Tertiary: liquidity (`max_contracts`)

## Final questions for you (to finalize this spec)

All confirmation questions are answered:

1) **Unbounded loss**: confirmed
   - `max_loss = inf`
   - `max_loss_percent = inf`
2) **max_profit_percent**: confirmed as **null** (recommended)
3) **Yield handling**: confirmed
   - skip `ytm/annualized_yield` until margin formula exists
4) **Ranking**: confirmed
   - Primary: highest premium (`net_credit`)
   - Secondary: widest break-even band around spot (maximize distance to nearest break-even)
   - Tertiary: liquidity (`max_contracts`)


