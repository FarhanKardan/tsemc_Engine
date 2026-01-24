# BEAR_CALL_SPREAD — Strategy Spec

## StrategyType

- `BEAR_CALL_SPREAD`

## Summary (baseline definition)

- **Position**: Sell a call at a lower strike \(K1\), buy a call at a higher strike \(K2\), same expiry, where \(K2 > K1\).
- **View**: Bearish to neutral (expects underlying to stay below \(K1\)).
- **Risk**: Limited.
- **Reward**: Limited (credit received).

## Legs (to confirm)

- **Leg 1**: SELL CALL @ \(K1\) (lower strike)
  - **Execution**: receive Bid (`pMeDem`) from call orderbook top row
- **Leg 2**: BUY CALL @ \(K2\) where \(K2 > K1\)
  - **Execution**: pay Ask (`pMeOf`) from call orderbook top row

## Inputs (from our app)

- **Option chain**: `GET /overview/get_optionchain` → `latest_optionchain`
- **Underlying price** (for now): `pClosing_UA` (keep as constant)
- **Expiry**: `expiry_date` key (e.g. `"20251217"`)
- **Remaining days**: from overview (will be joined later) — store when available
- **Contract size**: 1000
- **Pricing**: no mid; BUY at Ask, SELL at Bid (per `docs/CONVENTIONS.md`)

## Computations (per 1 contract, in Rials)

Let:
- \(C1_{bid}\) = Bid price for CALL(K1) (sell)
- \(C2_{ask}\) = Ask price for CALL(K2) (buy)
- \(W = K2 - K1\) (strike width, positive)
- contractSize = 1000

### Net

- **net_credit** = \((C1_{bid} - C2_{ask}) \times contractSize\)

### Payoff / Risk

- **max_profit** = net_credit
- **max_loss** = \((W - (C1_{bid} - C2_{ask})) \times contractSize\)
- **break_even** = \(K1 + (C1_{bid} - C2_{ask})\)  (break-even is per-unit; cash fields are per-contract)

> Note: If `net_credit` is negative, this “bear call spread” becomes a net-debit position; we will **still keep it** and let sorting/filtering push it down (same philosophy you confirmed).

### Percent Metrics (proposal)

**Confirmed** (credit spread convention, consistent with `BULL_PUT_SPREAD`):
- `max_profit_percent = (max_profit / max_loss) * 100`
- `max_loss_percent = 100`

### Yield Metrics (needs your confirmation)

**Confirmed**: skip `ytm` and `annualized_yield` until the margin/capital formula exists.

## Liquidity / Feasibility

- Both legs must have valid top-of-book prices (non-zero)
- Both legs must have volume >= `min_required_volume` (default 1)
- `max_contracts = min(vol_leg1, vol_leg2)`

## Output Mapping (find_opportunities)

- `underlying_asset`: underlying symbol (e.g. `"اهرم"`)
- `underlying_price`: `pClosing_UA` (for now)
- `max_profit`, `max_profit_percent`
- `max_loss`, `max_loss_percent`
- `ytm` (+ `annualized_yield`) — likely skipped until margin formula
- `contract_names`: `[call(K1).calls_contract_name, call(K2).calls_contract_name]`
- `orderbook`: include both call orderbook snapshots + chosen bid/ask row + timestamps
- `strike_prices`: `[K1, K2]`
- `remaining_days_to_expiry`
- `expiry_date`
- `margin`: null
- `RiskReward`: define as `max_profit / max_loss`

## Filters (examples we will support)

- min `max_profit_percent`
- max `max_loss` (absolute)
- min liquidity (`max_contracts`)
- strike width constraints (\(K2-K1\))

## Questions for you (to finalize this spec)

All confirmation questions are answered:

1) **Percent metrics**: `max_profit_percent = max_profit/max_loss * 100`, `max_loss_percent = 100`
2) **Yield**: skip until margin formula exists
3) **Strike pairing**: scan all pairs \(K2 > K1\) (global default)
4) **Keep-all**: do not hard-exclude `net_credit <= 0` (global default)

## Global Defaults

This strategy follows global defaults from `docs/strategies/COMMON_RULES.md`:
- scan all strike pairs that satisfy the strategy’s strike relation
- keep all candidates and rely on sorting/filtering


