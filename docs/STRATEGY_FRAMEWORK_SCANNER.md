# Strategy Framework — Unified Scanner (Planning)

This doc defines the **scanner flow** that orchestrates strategies.

Related:
- `docs/ARCHITECTURE.md`
- `docs/OPPORTUNITY_SCHEMA.md`
- `docs/STRATEGY_FRAMEWORK_INTERFACE.md`
- `docs/strategies/` (specs)

## Responsibilities

The scanner is responsible for:
- selecting universe (symbols, expiries)
- loading inputs (option chain + underlying snapshots)
- calling strategies (which return **all opportunities**)
- filtering + sorting + (optional) top‑N selection
- outputs (CSV/logs/Telegram/API) later

Strategies are responsible only for generating correct opportunities.

## Inputs

- **Option chain**: `latest_optionchain`
- **Underlying**:
  - Prefer `underlying_overview` (via `get_underlying_overview_by_symbol`)
  - Fallback: `pClosing_UA` from overview
- **Overview**: used for remaining days to expiry and other per-expiry metadata
- **Config**:
  - `min_required_volume` (default 1)
  - `day_count` = 365
  - requested symbol
  - requested strategy_type
  - filters (min/max thresholds per field)
  - sorting keys
  - optional top‑N cap (if desired by caller)

## Flow (high-level)

1) Receive a request:
   - `symbol`
   - `strategy_type`
   - filters/sorting parameters

2) Load inputs for that symbol:
   - option chain: `latest_optionchain[symbol]`
   - overview: `overview` data for expiry metadata (days-to-expiry)
   - underlying snapshot:
     - prefer `underlying_overview` via `get_underlying_overview_by_symbol(symbol)`
     - fallback `pClosing_UA`

3) For the requested `symbol`, iterate expiries:
   - for each `expiry_date`:
     - resolve `underlying_price` (same for all expiries at scan time)
     - resolve `remaining_days_to_expiry`
     - build `expiry_slice = optionchain[symbol][expiry_date]`
     - call the single requested strategy:
       - `opps += strategy.find_opportunities(...)`

4) Post-process (per-strategy; no merging with other strategies):
   - filter opportunities by configured filters
   - sort opportunities (strategy default or overridden by request)
   - return **all** results after filtering/sorting (optionally cap top‑N if requested)

5) Output (later):
   - send Telegram / write CSV / store API response

## Filters (must support)

Filters are applied on the unified `Opportunity` fields, examples:
- `strategy_type in [...]`
- `max_profit_percent >= x`
- `annualized_yield >= y` (if present)
- `remaining_days_to_expiry` within range
- `max_contracts >= n`
- `max_loss_percent <= z` (if meaningful)

## Sorting (default)

Default sort order suggestion:
- `annualized_yield` desc (nulls last)
- `max_profit_percent` desc (nulls last)
- `max_profit` desc
- `max_contracts` desc

Strategies can provide a suggested sort, but scanner config can override.

## Dedupe (later)

When we implement alerting, define a stable dedupe key:
- `strategy_type:symbol:expiry:strikes:contract_names`

## Final confirmation questions (Step 4)

All confirmations are answered:

1) Iterate **(symbol, expiry)** ✅
2) Execute **one strategy per request**, filter/sort per-strategy, **no merge** ✅
3) Underlying price source: **underlying_overview preferred, fallback pClosing_UA** ✅


