# BEAR_PUT_SPREAD — Strategy Spec

## StrategyType

- `BEAR_PUT_SPREAD`

## Summary (baseline definition)

- **Position**: Buy a put at a higher strike \(K1\), sell a put at a lower strike \(K2\), same expiry, where \(K1 > K2\).
- **View**: Bearish (expects underlying to fall, but not necessarily crash).
- **Risk**: Limited (net debit paid).
- **Reward**: Limited.

## Legs

- **Leg 1**: BUY PUT @ \(K1\) (higher strike)
  - **Execution**: pay Ask (`pMeOf`) from put orderbook top row
- **Leg 2**: SELL PUT @ \(K2\) where \(K2 < K1\)
  - **Execution**: receive Bid (`pMeDem`) from put orderbook top row

## Inputs (from our app)

- **Option chain**: `GET /overview/get_optionchain` → `latest_optionchain`
- **Underlying price** (for now): `pClosing_UA` (constant)
- **Expiry**: `expiry_date` key (e.g. `"20251217"`)
- **Remaining days**: from overview (joined later) — store when available
- **Contract size**: 1000
- **Pricing**: no mid; BUY at Ask, SELL at Bid (per `docs/CONVENTIONS.md`)

Global rules:
- `docs/strategies/COMMON_RULES.md` (scan all valid strike pairs; keep-all)

## Computations (per 1 contract, in Rials)

Let:
- \(P1_{ask}\) = Ask price for PUT(K1) (buy)
- \(P2_{bid}\) = Bid price for PUT(K2) (sell)
- \(W = K1 - K2\) (strike width, positive)
- contractSize = 1000

### Net

- **net_debit** = \((P1_{ask} - P2_{bid}) \times contractSize\)

### Payoff / Risk

- **max_loss** = net_debit
- **max_profit** = \((W - (P1_{ask} - P2_{bid})) \times contractSize\)
- **break_even** = \(K1 - (P1_{ask} - P2_{bid})\)  (break-even is per-unit; cash fields are per-contract)

### Percent Metrics (debit convention)

**Confirmed debit convention** (same as `BULL_CALL_SPREAD`):
- `max_profit_percent = (max_profit / net_debit) * 100`
- `max_loss_percent = (max_loss / net_debit) * 100`

### Yield Metrics (debit convention)

**Confirmed** (same as `BULL_CALL_SPREAD`):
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
- `ytm` and `annualized_yield`
- `contract_names`: `[put(K1).puts_contract_name, put(K2).puts_contract_name]`
- `orderbook`: include both put orderbook snapshots + chosen bid/ask row + timestamps
- `strike_prices`: `[K1, K2]`
- `remaining_days_to_expiry`
- `expiry_date`
- `margin`: null
- `RiskReward`: `max_profit / max_loss`

## Ranking / Sorting Guidance

Suggested default sort:
- `annualized_yield` (descending)
- then `max_profit_percent` (descending)
- then liquidity (`max_contracts`, descending)

## Final confirmation questions (should be quick)

All confirmation questions are answered:

1) **Debit strategy**: yes — use the same percent + YTM formulas as `BULL_CALL_SPREAD`
2) **Global rules**: confirmed — scan all valid strike pairs and keep all candidates (see `docs/strategies/COMMON_RULES.md`)


