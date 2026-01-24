# BULL_PUT_SPREAD — Strategy Spec

## StrategyType

- `BULL_PUT_SPREAD`

## Summary (baseline definition)

- **Position**: Sell a put at a higher strike \(K1\), buy a put at a lower strike \(K2\), same expiry, where \(K1 > K2\).
- **View**: Bullish to neutral (expects underlying to stay above \(K1\)).
- **Risk**: Limited.
- **Reward**: Limited (credit received).

## Legs (to confirm)

- **Leg 1**: SELL PUT @ \(K1\) (higher strike)
  - **Execution**: receive Bid (`pMeDem`) from put orderbook top row
- **Leg 2**: BUY PUT @ \(K2\) where \(K2 < K1\)
  - **Execution**: pay Ask (`pMeOf`) from put orderbook top row

## Inputs (from our app)

- **Option chain**: `GET /overview/get_optionchain` → `latest_optionchain`
- **Underlying price** (for now): `pClosing_UA` (keep as constant)
- **Expiry**: `expiry_date` key (e.g. `"20251217"`)
- **Remaining days**: from overview (will be joined later) — store when available
- **Contract size**: 1000
- **Pricing**: no mid; BUY at Ask, SELL at Bid (per `docs/CONVENTIONS.md`)

## Computations (per 1 contract, in Rials)

Let:
- \(P1_{bid}\) = Bid price for PUT(K1)  (sell)
- \(P2_{ask}\) = Ask price for PUT(K2)  (buy)
- \(W = K1 - K2\) (strike width, positive)
- contractSize = 1000

### Net

- **net_credit** = \((P1_{bid} - P2_{ask}) \times contractSize\)

### Payoff / Risk

- **max_profit** = net_credit
- **max_loss** = \((W - (P1_{bid} - P2_{ask})) \times contractSize\)
- **break_even** = \(K1 - (P1_{bid} - P2_{ask})\)  (break-even is per-unit; cash fields are per-contract)

> Note: If `net_credit` is negative, this “bull put spread” becomes a net-debit position; we will **still keep it** and let sorting/filtering push it down (same philosophy as you confirmed).

### Percent Metrics (needs your confirmation for CREDIT strategies)

**Confirmed (Option A)**:
- `max_profit_percent = (max_profit / max_loss) * 100`
- `max_loss_percent = 100`

### Yield Metrics (needs your confirmation)

**Confirmed**: skip `ytm` and `annualized_yield` for now until margin/capital formula is available.
When margin is implemented, we will define yield as a function of required capital (margin) and time-to-expiry.

## Liquidity / Feasibility

- Both legs must have valid top-of-book prices (non-zero)
- Both legs must have volume >= `min_required_volume` (default 1)
- `max_contracts = min(vol_leg1, vol_leg2)`

## Output Mapping (find_opportunities)

- `underlying_asset`: underlying symbol (e.g. `"اهرم"`)
- `underlying_price`: `pClosing_UA` (for now)
- `max_profit`, `max_profit_percent`
- `max_loss`, `max_loss_percent`
- `ytm` (+ `annualized_yield`)
- `contract_names`: `[put(K1).puts_contract_name, put(K2).puts_contract_name]`
- `orderbook`: include both put orderbook snapshots + chosen bid/ask row + timestamps
- `strike_prices`: `[K1, K2]`
- `remaining_days_to_expiry`
- `expiry_date`
- `margin`: null
- `RiskReward`: define as `max_profit / max_loss` (or your preferred formula)

## Filters (examples we will support)

- min `annualized_yield`
- min `max_profit_percent`
- max `max_loss` (absolute)
- min liquidity (`max_contracts`)
- strike width constraints (\(K1-K2\))

## Questions for you (to finalize this spec)

All confirmation questions are answered:

1) **Percent metrics**: `max_profit_percent = max_profit/max_loss * 100`
2) **YTM/annualized**: skip until margin formula exists
3) **Strike pairing**: scan all pairs \(K1 > K2\)
4) **Keep-all**: do not hard-exclude cases like `net_credit <= 0` (they will sort to the bottom)

## Ranking / Sorting Guidance

Since yield is skipped for now, initial ranking suggestions:
- `max_profit_percent` (descending)
- then `max_profit` (descending)
- then liquidity (`max_contracts`, descending)


