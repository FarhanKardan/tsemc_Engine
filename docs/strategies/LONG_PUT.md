# LONG_PUT — Strategy Spec

## StrategyType

- `LONG_PUT`

## Summary (baseline definition)

- **Position**: Buy a put option (single leg).
- **View**: Bearish (expects underlying to fall).
- **Risk**: Limited to premium paid (debit).
- **Reward**: Limited (max when underlying goes to 0).

## Legs

- **Leg 1**: BUY PUT @ strike \(K\)
  - **Execution**: pay Ask (`pMeOf`) from put orderbook top row (no mid)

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
- \(P_{ask}\) = Ask price for PUT(K) (buy)
- contractSize = 1000

### Net

- **net_debit** = \(P_{ask} \times contractSize\)

### Payoff / Risk (cash-settled, European)

- **max_loss** = net_debit
- **max_profit** = \((K - P_{ask}) \times contractSize\)  (achieved as underlying \(\to 0\))
- **break_even** = \(K - P_{ask}\)  (break-even is per-unit; cash fields are per-contract)

### Percent Metrics (debit convention)

- `max_profit_percent = (max_profit / net_debit) * 100`
- `max_loss_percent = (max_loss / net_debit) * 100` → **always 100**

### Yield Metrics (debit convention)

Since max profit is bounded, we can compute:
- `ytm = max_profit / net_debit`
- `annualized_yield = ytm * (365 / remaining_days_to_expiry)`

## Liquidity / Feasibility

- Must have valid top-of-book ask price (non-zero)
- Must have volume >= `min_required_volume` (default 1)
- `max_contracts = ask_volume`

## Output Mapping (find_opportunities)

- `underlying_asset`
- `underlying_price`: `pClosing_UA` (for now)
- `max_profit`, `max_profit_percent`
- `max_loss`, `max_loss_percent`
- `ytm`, `annualized_yield`
- `contract_names`: `[puts_contract_name]`
- `orderbook`: include put orderbook snapshot + chosen ask row + timestamps
- `strike_prices`: `[K]`
- `remaining_days_to_expiry`
- `expiry_date`
- `margin`: null
- `RiskReward`: `max_profit / max_loss`

## Ranking / Sorting Guidance (needs your confirmation)

Proposal (mirrors `LONG_CALL`, adapted for bearish):
- Primary: **Cheapest premium** (lowest `net_debit`)
- Secondary: **Closest break-even** (lowest `(underlying_price - break_even)`), ties broken by higher liquidity (`max_contracts`)

## Final questions for you (to finalize this spec)

All confirmation questions are answered:

1) **Formulas**: confirmed (cash-settled, European)
   - `net_debit = put_ask`
   - `max_profit = K - net_debit`
   - `break_even = K - net_debit`
   - `ytm = max_profit / net_debit`
   - `annualized_yield = ytm * (365 / remaining_days_to_expiry)`
2) **Ranking**: confirmed
   - Primary: cheapest premium (lowest `net_debit`)
   - Secondary: closest break-even (lowest `(underlying_price - break_even)`), then liquidity


