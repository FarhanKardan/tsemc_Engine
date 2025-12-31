# Strategy Framework — Models (Planning)

This doc defines the **common internal models** we will use to implement strategies consistently.

It is *implementation-oriented* but still part of planning: once confirmed, we can implement these models as dataclasses/Pydantic models.

Related:
- Output schema: `docs/OPPORTUNITY_SCHEMA.md`
- Conventions: `docs/CONVENTIONS.md`
- Strategy specs: `docs/strategies/`

## 1) Internal Models (for computation)

### 1.1 InstrumentType

- `UNDERLYING`
- `CALL`
- `PUT`

### 1.2 Side

- `BUY`
- `SELL`

### 1.3 Leg (internal)

Fields (planning-level):
- `instrument_type`: InstrumentType
- `side`: Side
- `expiry_date`: string
- `strike`: number | null (null for underlying)
- `contract_name`: string | null (null for underlying)
- `insCode`: string | null (if available)
- `best_limits_blob`: object | null
  - This is the raw BestLimits dict (optional internal retention)
- `price`: number
  - The chosen executable price for this leg, derived from raw BestLimits:
    - BUY → Ask (`pMeOf`)
    - SELL → Bid (`pMeDem`)
- `volume`: number
  - The chosen executable volume, derived from BestLimits top row:
    - BUY → `qTitMeOf`
    - SELL → `qTitMeDem`

### 1.4 Position (internal)

Fields:
- `strategy_type`: StrategyType
- `underlying_asset`: string
- `expiry_date`: string
- `legs`: Leg[]
- `underlying_price`: number (from `underlying_overview` preferred; fallback `pClosing_UA`)
- `remaining_days_to_expiry`: number | null
- Derived fields used by strategies (optional):
  - `net_debit`: number | null
  - `net_credit`: number | null
  - `break_even`: number | null
  - `break_even_lower`: number | null
  - `break_even_upper`: number | null

## 2) Output Model (Opportunity)

We will output **exactly** the schema in:
- `docs/OPPORTUNITY_SCHEMA.md`

Implementation note:
- Internally we can keep numeric infinities, but output should follow the schema decisions:
  - `inf` is allowed where specified
  - `orderbook` is a per-leg execution summary aligned by index with `contract_names`

## 3) Mapping: Position → Opportunity (rules)

Given a computed internal `Position`, produce an `Opportunity`:

- `underlying_asset` ← position.underlying_asset
- `underlying_price` ← position.underlying_price
- `expiry_date` ← position.expiry_date
- `remaining_days_to_expiry` ← position.remaining_days_to_expiry
- `contract_names` ← `[leg.contract_name for leg in legs if contract_name != null]`
- `strike_prices`:
  - collect strikes from legs (unique, sorted) (for 1-strike strategies keep single K)
- `orderbook`:
  - per-leg execution summaries aligned with `contract_names` in the same order
  - each entry includes (leg_type, side, strike, contract_name, execution_price_type, execution_price, execution_volume, source metadata)
- `margin`:
  - null until margin formula exists

Other computed fields (`max_profit`, `max_loss`, yields, etc.) come directly from each strategy spec.

## Confirmation questions (Step 1)

1) Do you confirm the internal `Leg` should store the extracted executable `price`/`volume` for computation (BUY→ask, SELL→bid)?
2) Do you confirm the final output `orderbook: []` is a per-leg execution summary aligned with `contract_names[]` (not raw BestLimits)?


