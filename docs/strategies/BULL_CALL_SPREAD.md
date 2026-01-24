# BULL_CALL_SPREAD — Strategy Spec

## StrategyType

- `BULL_CALL_SPREAD`

## Summary (baseline definition)

- **Position**: Buy a call at a lower strike \(K1\), sell a call at a higher strike \(K2\), same expiry.
- **View**: Bullish (expects underlying to rise moderately).
- **Risk**: Limited.
- **Reward**: Limited.

## Legs (to confirm)

- **Leg 1**: BUY CALL @ \(K1\)
  - **Execution**: pay Ask (`pMeOf`) from call orderbook top row
- **Leg 2**: SELL CALL @ \(K2\) where \(K2 > K1\)
  - **Execution**: receive Bid (`pMeDem`) from call orderbook top row

## Inputs (from our app)

- **Option chain**: `GET /overview/get_optionchain` → `latest_optionchain`
- **Underlying price** (for now): `pClosing_UA` (keep as constant)
- **Expiry**: `expiry_date` key (e.g. `"20251217"`)
- **Remaining days**: from overview (will be joined later) — for now we store it when available
- **Contract size**: 1000
- **Pricing**: no mid; BUY at Ask, SELL at Bid (per `docs/CONVENTIONS.md`)

## Computations (per 1 contract, in Rials)

Let:
- \(C1_{ask}\) = Ask price for CALL(K1)
- \(C2_{bid}\) = Bid price for CALL(K2)
- \(W = K2 - K1\) (strike width)
- contractSize = 1000

### Net

- **net_debit** = \((C1_{ask} - C2_{bid}) \times contractSize\)

### Payoff / Risk

- **max_loss** = net_debit
- **max_profit** = \((W - (C1_{ask} - C2_{bid})) \times contractSize\)
- **break_even** = \(K1 + (C1_{ask} - C2_{bid})\)  (break-even is per-unit; cash fields are per-contract)

### Percent Metrics (needs your confirmation)

- **Debit ratio convention** (confirmed):
  - `max_profit_percent = (max_profit / net_debit) * 100`
  - `max_loss_percent = (max_loss / net_debit) * 100`

### Yield Metrics (needs your confirmation)

We will compute:
- `ytm` and `annualized_yield` (day-count 365 constant)

- **Definition (confirmed)**:
  - Treat as defined-return at expiry:
    - `ytm = max_profit / net_debit`
    - `annualized_yield = ytm * (365 / remaining_days_to_expiry)`

## Liquidity / Feasibility

- Both legs must have valid top-of-book prices (non-zero)
- Both legs must have volume >= `min_required_volume` (default 1)
- `max_contracts = min(vol_leg1, vol_leg2)`

## Output Mapping (find_opportunities)

- `underlying_asset`: underlying symbol (e.g. `"اهرم"`)
- `underlying_price`: `pClosing_UA` (for now)
- `max_profit`, `max_profit_percent`
- `max_loss`, `max_loss_percent`
- `ytm` (+ `annualized_yield` field to be added to schema)
- `contract_names`: `[call(K1).calls_contract_name, call(K2).calls_contract_name]`
- `orderbook`: include both call orderbook snapshots + chosen bid/ask row + timestamps
- `strike_prices`: `[K1, K2]`
- `remaining_days_to_expiry`
- `expiry_date`
- `margin`: null
- `RiskReward`: define as `max_profit / max_loss` (or your preferred formula)

## Filters (examples we will support)

- min `max_profit_percent`
- min `ytm` or min `annualized_yield`
- min `remaining_days_to_expiry`
- min liquidity (`max_contracts`)
- strike width constraints (\(K2-K1\))

## Questions for you (to finalize this spec)

All confirmation questions are answered:

1) **Percent metrics**: percent vs net_debit (debit paid)
2) **YTM/annualized**: based on max_profit over net_debit, annualized with 365-day basis
3) **Validity filtering**: do not hard-exclude; keep all candidates and let sorting/filtering push odd ones down
4) **Strike pairing**: scan all pairs \(K1 < K2\)

## Ranking / Sorting Guidance

We will keep all computed candidates but prefer sorting/filtering on meaningful metrics, for example:
- `annualized_yield` (descending)
- then `max_profit_percent` (descending)
- then liquidity (`max_contracts`, descending)



