# STRANGLE — Strategy Spec

## StrategyType

- `STRANGLE` (correct spelling)

## Summary (baseline definition)

**Definition: Long Strangle**

- **Position**: Buy 1 OTM call and buy 1 OTM put with the **same expiry** but **different strikes**.
- **View**: Volatility (expects a big move up or down).
- **Risk**: Limited to total premium paid (debit).
- **Reward**: Unbounded on upside; bounded on downside (cash-settled, \(S_T \ge 0\)).

## Legs

Let \(K_p\) be the put strike and \(K_c\) be the call strike.

- **Leg 1**: BUY PUT @ \(K_p\)
  - Execution: pay Ask (`pMeOf`) from put orderbook top row
- **Leg 2**: BUY CALL @ \(K_c\)
  - Execution: pay Ask (`pMeOf`) from call orderbook top row

## Strike relationship (confirmed)

- **Required**: \(K_p < S_0 < K_c\)

Enumeration:
- Scan all strike combinations that satisfy the constraint above (global “all pairs” rule applies within the valid set).

## Inputs (from our app)

- **Option chain**: `GET /overview/get_optionchain` → `latest_optionchain`
- **Underlying price** (for now): `pClosing_UA` (constant)
- **Expiry**: `expiry_date` key (e.g. `"20251217"`)
- **Remaining days**: from overview (joined later)
- **Contract size**: 1000
- **Pricing**: per `docs/CONVENTIONS.md` (no mid)

Global rules:
- `docs/strategies/COMMON_RULES.md` (scan all valid combinations; keep-all)

## Computations (per 1 contract, in Rials)

Let:
- \(C_{ask}\) = Ask price for CALL(\(K_c\))
- \(P_{ask}\) = Ask price for PUT(\(K_p\))
- contractSize = 1000

### Net

- **net_debit** = \((C_{ask} + P_{ask}) \times contractSize\)

### Payoff / Risk (cash-settled, European)

P/L at expiry (ignoring fees):
- \( \text{P/L} = \max(0, S_T - K_c) + \max(0, K_p - S_T) - \text{net\_debit} \)

Therefore:
- **max_loss** = net_debit
- **max_profit** = \(+\infty\) (unbounded on upside)
- **break_even_upper** = \(K_c + (C_{ask} + P_{ask})\)  (break-even is per-unit; cash fields are per-contract)
- **break_even_lower** = \(K_p - (C_{ask} + P_{ask})\)

### Percent Metrics

- `max_loss_percent = 100`
- `max_profit_percent = inf`

### Yield Metrics

Skip `ytm/annualized_yield` (same as `STRADDLE`) unless you later want scenario-based yield.

## Liquidity / Feasibility

- Must have valid top-of-book ask prices (non-zero) for both legs
- Both legs must have volume >= `min_required_volume` (default 1)
- `max_contracts = min(call_ask_volume, put_ask_volume)`

## Output Mapping (find_opportunities)

- `underlying_asset`
- `underlying_price`: `pClosing_UA`
- `max_profit`: `inf`
- `max_profit_percent`: `inf`
- `max_loss`: `net_debit`
- `max_loss_percent`: 100
- `ytm`: skipped
- `contract_names`: `[calls_contract_name(K_c), puts_contract_name(K_p)]`
- `orderbook`: include both orderbooks + chosen ask rows + timestamps
- `strike_prices`: `[K_p, K_c]`
- `remaining_days_to_expiry`
- `expiry_date`
- `margin`: null

## Ranking / Sorting Guidance (confirmed)

- lowest total premium (`net_debit`)
- then closest break-evens to spot
- then liquidity (`max_contracts`)


