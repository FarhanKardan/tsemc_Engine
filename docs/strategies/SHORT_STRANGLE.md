# SHORT_STRANGLE — Strategy Spec

## StrategyType

- `SHORT_STRANGLE` (correct spelling)

## Summary (baseline definition)

**Definition: Short Strangle**

- **Position**: Sell 1 OTM call and sell 1 OTM put with the **same expiry** but **different strikes** (credit).
- **View**: Volatility (expects the underlying to stay within a range).
- **Risk**: Unbounded on upside; large on downside (worst as underlying \(\to 0\)).
- **Reward**: Limited to total premium received.

## Legs

Let \(K_p\) be the put strike and \(K_c\) be the call strike.

- **Leg 1**: SELL PUT @ \(K_p\)
  - Execution: receive Bid (`pMeDem`) from put orderbook top row
- **Leg 2**: SELL CALL @ \(K_c\)
  - Execution: receive Bid (`pMeDem`) from call orderbook top row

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
- \(C_{bid}\) = Bid price for CALL(\(K_c\)) (sell)
- \(P_{bid}\) = Bid price for PUT(\(K_p\)) (sell)
- contractSize = 1000

### Net

- **net_credit** = \((C_{bid} + P_{bid}) \times contractSize\)

### Payoff / Risk (cash-settled, European)

Writer P/L at expiry (ignoring fees):
- \( \text{P/L} = \text{net\_credit} - \max(0, S_T - K_c) - \max(0, K_p - S_T) \)

Therefore:
- **max_profit** = net_credit
- **max_loss** = \(+\infty\) (unbounded on upside)
- **break_even_upper** = \(K_c + (C_{bid} + P_{bid})\)  (break-even is per-unit; cash fields are per-contract)
- **break_even_lower** = \(K_p - (C_{bid} + P_{bid})\)

### Percent Metrics (confirmed)

- `max_profit_percent = null`
- `max_loss_percent = inf`
- `max_loss = inf`

### Yield Metrics / Margin (placeholder)

- `margin`: null until margin formula arrives
- `ytm` / `annualized_yield`: **skip** until we can compute yields vs required capital (margin)

## Liquidity / Feasibility

- Must have valid top-of-book bid prices (non-zero) for both legs
- Both legs must have volume >= `min_required_volume` (default 1)
- `max_contracts = min(call_bid_volume, put_bid_volume)`

## Output Mapping (find_opportunities)

- `underlying_asset`
- `underlying_price`: `pClosing_UA`
- `max_profit`: `net_credit`
- `max_profit_percent`: null
- `max_loss`: `inf`
- `max_loss_percent`: `inf`
- `ytm`: skipped
- `contract_names`: `[calls_contract_name(K_c), puts_contract_name(K_p)]`
- `orderbook`: include both orderbooks + chosen bid rows + timestamps
- `strike_prices`: `[K_p, K_c]`
- `remaining_days_to_expiry`
- `expiry_date`
- `margin`: null

## Ranking / Sorting Guidance (confirmed)

- premium → widest safe band → liquidity


