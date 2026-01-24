# SHORT_PUT — Strategy Spec

## StrategyType

- `SHORT_PUT`

## Summary (baseline definition)

- **Position**: Sell a put option (single leg).
- **View**: Bullish to neutral (expects underlying to stay above strike).
- **Risk**: Large but bounded for cash-settled options (worst at underlying \(\to 0\)).
- **Reward**: Limited to premium received (credit).

## Legs

- **Leg 1**: SELL PUT @ strike \(K\)
  - **Execution**: receive Bid (`pMeDem`) from put orderbook top row (no mid)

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
- \(P_{bid}\) = Bid price for PUT(K) (sell)
- contractSize = 1000

### Net

- **net_credit** = \(P_{bid} \times contractSize\)

### Payoff / Risk (cash-settled, European)

Payoff at expiry for the writer (ignoring fees):
- \( \text{P/L} = \text{net\_credit} - \max(0, K - S_T) \)

Therefore:
- **max_profit** = net_credit
- **max_loss** = \((K - P_{bid}) \times contractSize\) (worst case \(S_T \to 0\))
- **break_even** = \(K - P_{bid}\)  (break-even is per-unit; cash fields are per-contract)

> Note: If `net_credit` is 0 or very small, the trade is unattractive but we keep it (global keep-all).

### Percent Metrics (proposal)

To match other credit strategies:
- `max_profit_percent = (max_profit / max_loss) * 100`
- `max_loss_percent = 100`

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
- `max_profit`, `max_profit_percent`
- `max_loss`, `max_loss_percent`
- `ytm`: skipped for now
- `contract_names`: `[puts_contract_name]`
- `orderbook`: include put orderbook snapshot + chosen bid row + timestamps
- `strike_prices`: `[K]`
- `remaining_days_to_expiry`
- `expiry_date`
- `margin`: null
- `RiskReward`: `max_profit / max_loss`

## Ranking / Sorting Guidance (needs your confirmation)

Proposal (credit single-leg):
- Primary: **highest `max_profit_percent`**
- Secondary: **largest distance to break-even**: `(underlying_price - break_even)` (bigger is safer)
- Tertiary: liquidity (`max_contracts`)

## Final questions for you (to finalize this spec)

All confirmation questions are answered:

1) **Percent metrics**: confirmed
   - `max_profit_percent = max_profit/max_loss * 100`
   - `max_loss_percent = 100`
2) **Yield handling**: confirmed
   - skip `ytm`/`annualized_yield` until margin formula exists
3) **Ranking**: confirmed
   - Primary: highest `max_profit_percent`
   - Secondary: biggest safety buffer `(underlying_price - break_even)`
   - Tertiary: liquidity (`max_contracts`)


