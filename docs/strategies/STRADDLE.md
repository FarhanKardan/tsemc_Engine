# STRADDLE — Strategy Spec

## StrategyType

- `STRADDLE`

## Summary (baseline definition)

**Assumed definition (to confirm): Long Straddle**

- **Position**: Buy 1 call and buy 1 put at the **same strike \(K\)** and **same expiry**.
- **View**: Volatility (expects a big move up or down).
- **Risk**: Limited to total premium paid (debit).
- **Reward**: Unbounded on the upside; bounded on the downside (cash-settled, \(S_T \ge 0\)).

## Legs

- **Leg 1**: BUY CALL @ \(K\)
  - Execution: pay Ask (`pMeOf`) from call orderbook top row
- **Leg 2**: BUY PUT @ \(K\)
  - Execution: pay Ask (`pMeOf`) from put orderbook top row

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
- \(C_{ask}\) = Ask price for CALL(K)
- \(P_{ask}\) = Ask price for PUT(K)
- contractSize = 1000

### Net

- **net_debit** = \((C_{ask} + P_{ask}) \times contractSize\)

### Payoff / Risk (cash-settled, European)

Payoff at expiry (ignoring fees):
- \( \text{P/L} = \max(0, S_T - K) + \max(0, K - S_T) - \text{net\_debit} \)

Therefore:
- **max_loss** = net_debit
- **max_profit** = \(+\infty\) (unbounded on upside)
- **break_even_upper** = \(K + (C_{ask} + P_{ask})\)  (break-even is per-unit; cash fields are per-contract)
- **break_even_lower** = \(K - (C_{ask} + P_{ask})\)

Downside note (informational):
- Profit on downside is capped by \(K - \text{net\_debit}\) as \(S_T \to 0\)

### Percent Metrics

- `max_loss_percent = (max_loss / net_debit) * 100` → always 100
- `max_profit_percent = inf` (unbounded) (per global unbounded rule)

### Yield Metrics

Because max profit is unbounded, `ytm` based on max profit is not meaningful.
We will **skip** `ytm/annualized_yield` unless you define a specific scenario-based yield metric.

## Liquidity / Feasibility

- Must have valid top-of-book ask prices (non-zero) for both call and put at strike \(K\)
- Both legs must have volume >= `min_required_volume` (default 1)
- `max_contracts = min(call_ask_volume, put_ask_volume)`

## Output Mapping (find_opportunities)

- `underlying_asset`
- `underlying_price`: `pClosing_UA`
- `max_profit`: `inf`
- `max_profit_percent`: `inf`
- `max_loss`: `net_debit`
- `max_loss_percent`: 100
- `ytm`: skipped for now
- `contract_names`: `[calls_contract_name, puts_contract_name]` (same strike)
- `orderbook`: include both orderbooks + chosen ask rows + timestamps
- `strike_prices`: `[K]`
- `remaining_days_to_expiry`
- `expiry_date`
- `margin`: null
- `RiskReward`: unbounded / not well-defined (suggest null or inf; TBD)

## Ranking / Sorting Guidance (needs your confirmation)

Since this is volatility-driven and max profit is unbounded, suggested ranking:
- Primary: **cheapest total premium** (lowest `net_debit`)
- Secondary: **tightest break-even band vs spot**:
  - minimize `max(break_even_upper - underlying_price, underlying_price - break_even_lower)`
- Tertiary: liquidity (`max_contracts`)

## Final questions for you (to finalize this spec)

All confirmation questions are answered:

1) **Definition**: confirmed — `STRADDLE` means **Long Straddle** (buy call + buy put, same strike \(K\), same expiry). The short version is `SHORT_STRADDLE`.
2) **Yield**: confirmed — skip `ytm/annualized_yield` for now (unless later you want scenario-based yield).
3) **Ranking**: confirmed — cheapest premium first, then closest break-evens to spot, then liquidity.


