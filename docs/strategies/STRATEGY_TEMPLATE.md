# Strategy Spec Template

## StrategyType

- `...`

## Summary

- **Market view**: ...
- **Volatility view**: ...
- **Goal**: ...

## Legs

Describe each leg using this schema:
- **instrument**: CALL / PUT
- **side**: BUY / SELL
- **strike relation**: ATM / OTM / ITM / K1 < K2 / etc.
- **expiry**: same expiry? (usually yes)
- **execution price rule**: BUY at Ask (`pMeOf`), SELL at Bid (`pMeDem`) per `docs/CONVENTIONS.md`

## Inputs (from our API)

- **Option chain source**: `GET /overview/get_optionchain` (`latest_optionchain`)
- **Underlying price**: `pClosing_UA` (for now; constant)
- **Expiry fields**: `expiry_date`, `remaining_days_to_expiry`
- **Orderbook**: use `bestLimits[0]` only

## Computations

Define formulas in *per-contract* and *total* terms:
- **net_debit / net_credit**
- **max_profit**
- **max_loss**
- **break-even(s)**
- **profit_percent** and **loss_percent** definitions
- **ytm** + **annualized_yield** (day-count 365 constant)
- **RiskReward**

## Liquidity / Feasibility Rules

- Minimum required volume per leg: configurable (default 1)
- `max_contracts = min(volumes across legs)`
- Exclude opportunities where any required price is missing/zero

## Output Mapping (find_opportunities schema)

- `underlying_asset`
- `underlying_price`
- `max_profit`, `max_profit_percent`
- `max_loss`, `max_loss_percent`
- `ytm` (+ annualized)
- `contract_names: []`
- `orderbook: []` (include the exact bid/ask used, volume, timestamps)
- `strike_prices: []`
- `remaining_days_to_expiry`
- `expiry_date`
- `margin` (null until formula exists)
- `RiskReward`

## Filters

Define which filters make sense (examples):
- min profit %
- max loss %
- min remaining days
- min liquidity
- strike distance constraints

## Edge Cases

- Empty orderbooks
- Zero prices
- Discontinuous strikes
- Very low remaining days


