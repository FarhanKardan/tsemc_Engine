# Strategy Framework — Pricing & Liquidity Helpers (Planning)

This doc defines the **shared helper rules** used by all strategies to:
- read executable prices/volumes from raw BestLimits
- enforce liquidity constraints
- decide when a leg/candidate is not executable

Related:
- `docs/CONVENTIONS.md`
- `docs/STRATEGY_FRAMEWORK_MODELS.md`
- `docs/OPPORTUNITY_SCHEMA.md`

## 1) BestLimits extraction (top-of-book only)

Input: a raw BestLimits dict:
- `bestLimits`: list
- top-of-book row: `bestLimits[0]`

Fields:
- Ask (seller): `pMeOf` price, `qTitMeOf` volume
- Bid (buyer): `pMeDem` price, `qTitMeDem` volume

## 2) Executable price/volume by side (confirmed)

For an option leg:
- **BUY** → executable price = `pMeOf`, executable volume = `qTitMeOf`
- **SELL** → executable price = `pMeDem`, executable volume = `qTitMeDem`

## 3) Not-executable rule (confirmed)

If any required raw BestLimits data is missing or not tradable, the leg is **not executable**.

A leg is **not executable** if any of the following is true:
- BestLimits blob is missing / null
- `bestLimits` is missing / not a list / empty
- top-of-book price is missing, zero, or non-positive
- top-of-book volume is missing, zero, or non-positive

When a required leg is not executable:
- **Skip the candidate** (do not produce an Opportunity for it)

Rationale:
- Prevents fake opportunities based on non-executable prices.

## 4) Liquidity constraint (confirmed)

- Configurable `min_required_volume`, default = 1
- A candidate is only valid if each leg has `execution_volume >= min_required_volume`
- For multi-leg strategies:
  - `max_contracts = min(execution_volume across legs)`

## 5) Output representation for legs

Even though we compute from BestLimits, the final opportunity output uses:
- `orderbook: []` as **per-leg execution summaries** (see `docs/OPPORTUNITY_SCHEMA.md`)

We do **not** output raw BestLimits blobs in the Opportunity schema.


