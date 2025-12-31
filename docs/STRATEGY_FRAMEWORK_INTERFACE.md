# Strategy Framework — Strategy Interface (Planning)

This doc defines the **contract** each strategy implementation must follow.

Related:
- `docs/STRATEGY_FRAMEWORK_MODELS.md`
- `docs/STRATEGY_FRAMEWORK_PRICING.md`
- `docs/OPPORTUNITY_SCHEMA.md`
- `docs/strategies/` (per-strategy math/specs)

## Goal

- Each strategy produces **all opportunities** for a given input universe.
- The scanner (not the strategy) is responsible for:
  - filtering
  - sorting
  - returning top‑N
  - dedupe / notifications / persistence

## Inputs

### Option chain (canonical)

- `latest_optionchain` from `GET /overview/get_optionchain`
- Shape: `optionchain[underlying_symbol][expiry_date][strike] -> strike_info`

### Underlying snapshot (preferred)

- `underlying_overview` from `GET /overview/get_underlying_overview`
- Canonical key: `insCode`
- Convenience lookup: `get_underlying_overview_by_symbol(symbol_or_inscode)`

Strategies should accept `underlying_price` (S0) already resolved by the scanner, so strategies do not re-implement lookup logic.

### Config

Common config (scanner-provided):
- `min_required_volume` (default 1)
- `day_count` = 365
- any strategy-specific constraints (strike relations, etc.)

## Output

Each strategy returns a list of **Opportunity** objects that conform to:
- `docs/OPPORTUNITY_SCHEMA.md`

Important:
- `orderbook: []` is **per-leg execution summary**, not raw BestLimits.
- Unbounded values use `inf` where permitted by schema.

## Suggested function signature (implementation target)

Pseudo:

```python
def find_opportunities(
    underlying_asset: str,
    expiry_date: str,
    strikes: dict,              # the expiry slice of latest_optionchain
    underlying_price: float,    # resolved by scanner
    remaining_days_to_expiry: int | None,
    config: dict,               # includes min_required_volume etc.
) -> list[Opportunity]:
    ...
```

Notes:
- Scanner calls this per `(symbol, expiry)` and aggregates results.
- Strategies should be pure (no IO), deterministic, and fast.

## Candidate enumeration rules

- Use strategy spec constraints (e.g., `K_p < S0 < K_c` for strangles).
- Use global rules from `docs/strategies/COMMON_RULES.md`:
  - scan all valid combinations for the strategy
  - keep-all candidates **except** those that are **not executable** (pricing doc)

## Executability

From `docs/STRATEGY_FRAMEWORK_PRICING.md`:
- If any required leg has missing/zero price or volume → **skip candidate**

## What strategies should NOT do

- No direct Redis access
- No HTTP calls
- No filtering “top‑N”
- No sending Telegram / writing CSV


