# SHORT_CALL — Strategy Spec

## StrategyType

- `SHORT_CALL`

## Summary (baseline definition)

- **Position**: Sell a call option (single leg).
- **View**: Bearish to neutral (expects underlying to stay below strike).
- **Risk**: Unbounded (unlimited loss as underlying rises).
- **Reward**: Limited to premium received (credit).

## Legs

- **Leg 1**: SELL CALL @ strike \(K\)
  - **Execution**: receive Bid (`pMeDem`) from call orderbook top row (no mid)

## Inputs (from our app)

- **Option chain**: `GET /overview/get_optionchain` → `latest_optionchain`
- **Underlying price** (for now): `pClosing_UA` (constant)
- **Expiry**: `expiry_date` key (e.g. `"20251217"`)
- **Remaining days**: from overview (joined later) — store when available
- **Contract size**: 1000
- **Pricing**: per `docs/CONVENTIONS.md`

Global rules:
- `docs/strategies/COMMON_RULES.md` (scan all valid strikes; keep-all)

## Computations (per 1 contract, in Rials)

Let:
- \(C_{bid}\) = Bid price for CALL(K) (sell)
- contractSize = 1000

### Net

- **net_credit** = \(C_{bid} \times contractSize\)

### Payoff / Risk (cash-settled, European)

Payoff at expiry for the writer (ignoring fees):
- \( \text{P/L} = \text{net\_credit} - \max(0, S_T - K) \)

Therefore:
- **max_profit** = net_credit
- **max_loss** = \(+\infty\) (unbounded)
- **break_even** = \(K + C_{bid}\)  (break-even is per-unit; cash fields are per-contract)

### Percent Metrics (needs your confirmation for unbounded loss)

Because `max_loss` is unbounded, `max_profit_percent = max_profit/max_loss` is 0 and not very useful.

Proposed handling:
- `max_profit_percent`: **null** (or 0) + a flag indicating unbounded risk
- `max_loss_percent`: **inf** (unbounded) (per global unbounded representation rule)

### Yield Metrics / Margin (placeholder)

- `margin`: **null** until the margin formula arrives
- `ytm` / `annualized_yield`: **skip for now** until we can compute yields vs required capital (margin)

## Liquidity / Feasibility

- Must have valid top-of-book bid price (non-zero)
- Must have volume >= `min_required_volume` (default 1)
- `max_contracts = bid_volume`

## Output Mapping (find_opportunities)

- `underlying_asset`
- `underlying_price`: `pClosing_UA` (for now)
- `max_profit`: `net_credit`
- `max_profit_percent`: TBD (see confirmation)
- `max_loss`: `inf`
- `max_loss_percent`: `inf`
- `ytm`: skipped for now
- `contract_names`: `[calls_contract_name]`
- `orderbook`: include call orderbook snapshot + chosen bid row + timestamps
- `strike_prices`: `[K]`
- `remaining_days_to_expiry`
- `expiry_date`
- `margin`: null
- `RiskReward`: `0` or `inf`? (TBD — with unbounded loss, reward/risk tends to 0)

## Ranking / Sorting Guidance (needs your confirmation)

Since risk is unbounded and margin is unknown, a safe initial ranking is:
- Primary: **highest premium** (`max_profit` / `net_credit`)
- Secondary: **farthest break-even above spot**: `(break_even - underlying_price)` (bigger is safer)
- Tertiary: liquidity (`max_contracts`)

## Final questions for you (to finalize this spec)

All confirmation questions are answered:

1) **Unbounded loss**: confirmed
   - `max_loss = inf`
   - `max_loss_percent = inf`
2) **max_profit_percent**: confirmed as **null** (recommended)
3) **Ranking**: confirmed
   - Primary: highest premium (`net_credit`)
   - Secondary: biggest safety buffer `(break_even - underlying_price)`
   - Tertiary: liquidity (`max_contracts`)


