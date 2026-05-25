# Opportunity Output Schema (Unified)

This document defines the **canonical output format** for `find_opportunities` results across all strategies.

It is based on the user-required fields, plus a small set of optional fields that make implementation and debugging easier.

See also:
- `docs/CONVENTIONS.md` (pricing rules, settlement, contract size, yield day-count)
- `docs/strategies/COMMON_RULES.md` (keep-all, scan pairs, unbounded value representation)
- `docs/ARCHITECTURE.md` (where option chain + underlying data comes from)

## Units & Conventions

- **Prices**: Rials (as returned by TSETMC). If we present Tomans, that is formatting only.
- **Contract size**: 1000
  - All monetary fields in this schema (`net_debit`, `net_credit`, `max_profit`, `max_loss`, `margin`) are **per 1 contract totals** (i.e., already multiplied by `contract_size`).
- **Execution pricing**: BUY at Ask (`pMeOf`), SELL at Bid (`pMeDem`) from top-of-book only.
- **Unbounded values**: represented as `inf` (per confirmed global rule).
- **Yield**:
  - `ytm` is strategy-specific; for some strategies we intentionally skip it until margin exists.

## Schema (JSON)

### Required top-level fields (your required list)

- `underlying_asset` (string)
- `underlying_price` (number)
- `max_profit` (number | "inf")
- `max_profit_percent` (number | "inf" | null)
- `max_loss` (number | "inf")
- `max_loss_percent` (number | "inf" | null)
- `ytm` (number | null)
- `contract_names` (string[])
- `orderbook` (object[])  ← per-leg execution summary (see below)
- `strike_prices` (number[])
- `remaining_days_to_expiry` (number | null)
- `expiry_date` (string)
- `margin` (number | null)
- `margin_total` (number | null)
  - Total margin required if you open the opportunity at `max_contracts` size.
  - When available: `margin_total = margin * max_contracts`.
- `RiskReward` (number | "inf" | null)

### Recommended additional fields (optional but strongly suggested)

- `strategy_type` (string)  — one of our `StrategyType` values
- `timestamp` (string) — when the opportunity was computed (server time)
- `net_debit` (number | null) — if applicable
- `net_credit` (number | null) — if applicable
- `break_even` (number | null)
- `break_even_lower` (number | null)
- `break_even_upper` (number | null)
- `max_contracts` (number | null)
- `total_buy_commission` (number | null) — sum of commissions of BUY legs (per 1 contract, Rials)
- `total_sell_commission` (number | null) — sum of commissions of SELL legs (per 1 contract, Rials)
- `total_commission` (number | null) — total commission across all legs (per 1 contract, Rials)
- `moneyness` (string | null) — one of `"DeepITM"`, `"ITM"`, `"ATM"`, `"OTM"`, `"DeepOTM"`. Derived by the scanner from `strategy_type`, `underlying_price`, and `strike_prices` (per-strategy reference strike and call/put logic).

## Leg detail (`orderbook` entries) — confirmed format

`orderbook` must contain a **per-leg execution summary**, aligned by index with `contract_names`:

- `orderbook[i]` corresponds to `contract_names[i]`

Each entry:
- `leg_type` (string): `"UNDERLYING"` | `"CALL"` | `"PUT"`
- `side` (string): `"BUY"` | `"SELL"`
- `strike` (number | null): null for underlying legs
- `contract_name` (string): must match `contract_names[i]` for options
- `execution_price_type` (string): `"ASK"` | `"BID"` | `"CLOSE"`
  - Options: BUY→`ASK`, SELL→`BID`
  - Underlying: use `CLOSE` until we have a true underlying orderbook
- `execution_price` (number)
- `execution_volume` (number)
- `commission` (number | null)
  - Per-leg commission amount (Rials, per 1 contract)
- `margin` (number | null)
  - BUY legs: `0`
  - UNDERLYING legs: `0`
  - SELL CALL/PUT legs: computed (see `docs/CONVENTIONS.md`)
- `source` (object):
  - `insCode` (string | null)
  - `last_fetched_timestamp` (number | null)
  - `last_fetched_datetime` (string | null)
  - `last_changed_timestamp` (number | null)
  - `last_changed_datetime` (string | null)

Optional (future):
- If we later need full depth, we can add `orderbook_raw: []` alongside this.

## Example

```json
{
  "strategy_type": "BULL_CALL_SPREAD",
  "timestamp": "2025-12-31T12:00:00",
  "underlying_asset": "اهرم",
  "underlying_price": 25770,
  "expiry_date": "20251217",
  "remaining_days_to_expiry": 24,
  "strike_prices": [20000, 22000],
  "contract_names": ["ضهرم9017", "ضهرم9018"],
  "net_debit": 1234,
  "net_credit": null,
  "max_profit": 766,
  "max_profit_percent": 62.08,
  "max_loss": 1234,
  "max_loss_percent": 100,
  "ytm": 0.6208,
  "margin": null,
  "RiskReward": 0.62,
  "max_contracts": 1,
  "orderbook": [
    {
      "leg_type": "CALL",
      "side": "BUY",
      "strike": 20000,
      "contract_name": "ضهرم9017",
      "execution_price_type": "ASK",
      "execution_price": 6546,
      "execution_volume": 40,
      "source": {
        "insCode": "67985032880690191",
        "last_fetched_timestamp": 1767083919,
        "last_fetched_datetime": "2025/12/30T12:08:39",
        "last_changed_timestamp": 1767083919,
        "last_changed_datetime": "2025/12/30T12:08:39"
      }
    }
  ],
}
```

## Filters (planning requirement)

The opportunity list must be filterable by any combination of:
- strategy_type
- min/max profit_percent
- min/max loss_percent
- min/max remaining days to expiry
- min liquidity (`max_contracts`)
- strike relations constraints (strategy-specific)
- presence/absence of yield (ytm)


