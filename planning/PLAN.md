# Option Strategy Planning

## Meta

- **version**: 1
- **created_at**: 2025-12-30
- **repo**: tsetmc
- **purpose**: Planning store for implementing option strategies + opportunity finder for Tehran market.
- **confirmed_conventions**: docs/CONVENTIONS.md

## Context

This plan is tied to the current repo workflow:

- Canonical API option chain: `GET /overview/get_optionchain` (Redis key: `latest_optionchain`).
- Overview: `GET /overview/get_overview` (Redis key: `overview`).
- Current implemented strategy: `strategies/long_box.py` used by `services/arbitrage_scanner_service.py`.
- Telegram formatting/sending: `telegram_handler/telegram_sender.py`.

Confirmed conventions live in `docs/CONVENTIONS.md`.
Deep architecture + schemas live in `planning/CONTEXT.md`.

## Option Chain Schema

Canonical option chain (from `/overview/get_optionchain`, Redis `latest_optionchain`):

```json
{
  "اهرم": {
    "20251217": {
      "13000": {
        "strike_price": 13000,
        "puts_contract_name": "طهرم9012",
        "calls_contract_name": "ضهرم9012",
        "put_orderbook": {"bestLimits": [], "last_update_timestamp": 0, "last_update_datetime": ""},
        "call_orderbook": {"bestLimits": [], "last_update_timestamp": 0, "last_update_datetime": ""},
        "puts_sell_price": 1,
        "puts_buy_price": 0,
        "calls_sell_price": 18239,
        "calls_buy_price": 18070
      }
    }
  }
}
```

Source of truth:
- `utils/instrument_utils.py:get_info_for_optionchain_item`
- `services/tsetmc_service.py:update_optionchain`

## Overview Schema

Overview is sourced from TSETMC option market watch endpoints and cached in Redis.

Shape (simplified):

```json
{
  "instrumentOptMarketWatch": [
    {
      "lval30_UA": "اهرم",
      "endDate": "20251217",
      "remainedDay": 24,
      "strikePrice": 20000,
      "insCode_P": "...",
      "insCode_C": "...",
      "lVal18AFC_P": "طهرم9017",
      "lVal18AFC_C": "ضهرm9017",
      "pMeDem_P": 95,
      "pMeOf_P": 106,
      "pMeDem_C": 6401,
      "pMeOf_C": 6546
    }
  ]
}
```

Stored/served by:
- `clients/tsetmc_client.py:get_overview`
- `services/tsetmc_service.py:process_queue` (writes Redis `overview`)
- `main.py:/overview/get_overview`

## Opportunity Output Schema (Target)

Target output for `find_opportunities` results (per opportunity):

- `underlying_asset`
- `underlying_price`
- `max_profit`
- `max_profit_percent`
- `max_loss`
- `max_loss_percent`
- `ytm`
- `contract_names: []`
- `orderbook: []`
- `strike_prices: []`
- `remaining_days_to_expiry`
- `expiry_date`
- `margin`
- `RiskReward`

Confirmed decisions:
- `underlying_price` uses `pClosing_UA` for now (keep as a constant so we can switch later).
- Execution pricing is top-of-book only: buy at Ask (`pMeOf`), sell at Bid (`pMeDem`) — no mid pricing.
- Contract size is 1000; orderbook prices are Rials. If we present Tomans, we will format accordingly.
- Margin is left null/empty until margin formula is provided.
- For unlimited max-profit strategies (e.g. LONG_CALL), represent `max_profit = inf` (or null + unlimited flag).
- Filtering must be supported across multiple fields.

## Strategy Types

- `LONG_CALL`
- `BULL_CALL_SPREAD`
- `BULL_PUT_SPREAD`
- `SHORT_PUT`
- `LONG_PUT`
- `BEAR_CALL_SPREAD`
- `BEAR_PUT_SPREAD`
- `SHORT_CALL`
- `STRADDLE`
- `STRANGLE`
- `INVERSE_IRON_CONDOR`
- `CONVERSION`
- `BOX`
- `SHORT_STRANGLE`
- `SHORT_STRADDLE`

## Tasks

### PLAN-001 — Freeze and document canonical schemas (optionchain, overview, orderbook)
- **status**: `pending`
- **tags**: `schemas`, `docs`

Acceptance:
- `planning/CONTEXT.md` is updated if schema changes are discovered.
- We explicitly document which fields are used for pricing/volume (bid/ask) and timestamps.

### PLAN-002 — Define opportunity result model + required fields (your 'find opportunities' format)
- **status**: `pending`
- **depends_on**: `PLAN-001`
- **tags**: `output`, `models`

Deliverables:
- A single dataclass / pydantic model that represents an opportunity.
- Field-level rules: units, per-contract vs total, rounding, percent definitions.
- A stable serialization format (JSON for API + CSV for logs + Telegram summary).

### PLAN-002A — Lock conventions/constants (European/cash, pricing side, contract size, day-count, underlying field)
- **status**: `completed`
- **tags**: `constants`, `conventions`, `docs`

Confirmed:
- European, cash settlement
- contractSize=1000
- buy at Ask (pMeOf), sell at Bid (pMeDem), no mid
- min volume configurable (default 1)
- margin null for now
- underlying price field: pClosing_UA (constant)
- YTM + annualized yield, day-count=365 (constants)
- max_profit can be inf

### PLAN-003 — Create strategy framework (common leg/pricing helpers + StrategyType enum)
- **status**: `pending`
- **depends_on**: `PLAN-001`, `PLAN-002`
- **tags**: `framework`, `strategies`

Goal: every strategy implementation becomes small and consistent.

Includes:
- `StrategyType` enum (matching your list).
- Common helpers: pick bid/ask, validate liquidity, compute net debit/credit, compute payoff, compute risk/reward, compute percent metrics.
- Adapters: use canonical `latest_optionchain` input.

### SCAN-001 — Implement unified scanner: iterate `latest_optionchain` and run selected strategies
- **status**: `pending`
- **depends_on**: `PLAN-003`
- **tags**: `scanner`, `services`

Goal: stop having per-strategy bespoke chain fetchers when possible.

Acceptance:
- Scanner can run one or many strategies.
- Produces standardized opportunities matching PLAN-002 schema.
- Includes dedupe + persistence + Telegram hooks.

### STRAT-001 — Implement LONG_CALL opportunity finder
- **status**: `pending`
- **depends_on**: `PLAN-003`
- **tags**: `strategy`, `LONG_CALL`

Spec doc: `docs/strategies/LONG_CALL.md`

Global rules: `docs/strategies/COMMON_RULES.md`

Key conventions:
- European, cash-settled
- Buy at Ask (pMeOf), no mid pricing
- contractSize=1000
- min volume configurable (default 1)
- margin null

Confirmed decisions:
- Unbounded values represented as `inf`
- Ranking: lowest premium (net_debit), then closest break-even

### STRAT-002 — Implement LONG_PUT opportunity finder
- **status**: `pending`
- **depends_on**: `PLAN-003`
- **tags**: `strategy`, `LONG_PUT`

Spec doc: `docs/strategies/LONG_PUT.md`

Global rules: `docs/strategies/COMMON_RULES.md`

Key conventions:
- European, cash-settled
- Buy at Ask (pMeOf), no mid pricing
- contractSize=1000
- min volume configurable (default 1)
- margin null

### STRAT-003 — Implement SHORT_CALL opportunity finder
- **status**: `pending`
- **depends_on**: `PLAN-003`
- **tags**: `strategy`, `SHORT_CALL`

Spec doc: `docs/strategies/SHORT_CALL.md`

Global rules: `docs/strategies/COMMON_RULES.md`

Key conventions:
- European, cash-settled
- Sell at Bid (pMeDem), no mid pricing
- contractSize=1000
- min volume configurable (default 1)
- margin null for now

Notes:
- Yield metrics (ytm/annualized) are skipped until margin/capital formula is provided.
- Max loss is unbounded (inf).

### STRAT-004 — Implement SHORT_PUT opportunity finder
- **status**: `pending`
- **depends_on**: `PLAN-003`
- **tags**: `strategy`, `SHORT_PUT`

Spec doc: `docs/strategies/SHORT_PUT.md`

Global rules: `docs/strategies/COMMON_RULES.md`

Key conventions:
- European, cash-settled
- Sell at Bid (pMeDem), no mid pricing
- contractSize=1000
- min volume configurable (default 1)
- margin null for now

Notes:
- Yield metrics (ytm/annualized) are skipped until margin/capital formula is provided.

### STRAT-005 — Implement BULL_CALL_SPREAD opportunity finder
- **status**: `pending`
- **depends_on**: `PLAN-003`
- **tags**: `strategy`, `BULL_CALL_SPREAD`

Spec doc: `docs/strategies/BULL_CALL_SPREAD.md`

Key conventions:
- European, cash-settled
- Buy at Ask (pMeOf), sell at Bid (pMeDem), no mid pricing
- contractSize=1000
- min volume configurable (default 1)

### STRAT-006 — Implement BEAR_CALL_SPREAD opportunity finder
- **status**: `pending`
- **depends_on**: `PLAN-003`
- **tags**: `strategy`, `BEAR_CALL_SPREAD`

Spec doc: `docs/strategies/BEAR_CALL_SPREAD.md`

Global rules: `docs/strategies/COMMON_RULES.md`

Key conventions:
- European, cash-settled
- Buy at Ask (pMeOf), sell at Bid (pMeDem), no mid pricing
- contractSize=1000
- min volume configurable (default 1)
- margin null for now

Notes:
- Yield metrics (ytm/annualized) are skipped until margin/capital formula is provided.

### STRAT-007 — Implement BULL_PUT_SPREAD opportunity finder
- **status**: `pending`
- **depends_on**: `PLAN-003`
- **tags**: `strategy`, `BULL_PUT_SPREAD`

Spec doc: `docs/strategies/BULL_PUT_SPREAD.md`

Key conventions:
- European, cash-settled
- Buy at Ask (pMeOf), sell at Bid (pMeDem), no mid pricing
- contractSize=1000
- min volume configurable (default 1)
- margin null for now

Notes:
- Yield metrics (ytm/annualized) are skipped until margin/capital formula is provided.

### STRAT-008 — Implement BEAR_PUT_SPREAD opportunity finder
- **status**: `pending`
- **depends_on**: `PLAN-003`
- **tags**: `strategy`, `BEAR_PUT_SPREAD`

Spec doc: `docs/strategies/BEAR_PUT_SPREAD.md`

Global rules: `docs/strategies/COMMON_RULES.md`

Key conventions:
- European, cash-settled
- Buy at Ask (pMeOf), sell at Bid (pMeDem), no mid pricing
- contractSize=1000
- min volume configurable (default 1)
- margin null for now

Debit strategy yield:
- ytm = max_profit/net_debit
- annualized_yield = ytm * (365 / remaining_days_to_expiry)

### STRAT-009 — Implement STRADDLE opportunity finder
- **status**: `pending`
- **depends_on**: `PLAN-003`
- **tags**: `strategy`, `STRADDLE`

Spec doc: `docs/strategies/STRADDLE.md`

Global rules: `docs/strategies/COMMON_RULES.md`

Key conventions:
- European, cash-settled
- Buy at Ask (pMeOf), no mid pricing
- contractSize=1000
- min volume configurable (default 1)
- margin null

Notes:
- STRADDLE is confirmed as **long straddle** (short version is `SHORT_STRADDLE`).
- Yield metrics (ytm/annualized) are skipped unless scenario-based yield is later defined.

### STRAT-010 — Implement STRANGLE opportunity finder
- **status**: `pending`
- **depends_on**: `PLAN-003`
- **tags**: `strategy`, `STRANGLE`

Spec doc: `docs/strategies/STRANGLE.md`

Global rules: `docs/strategies/COMMON_RULES.md`

Key conventions:
- European, cash-settled
- Buy at Ask (pMeOf), no mid pricing
- contractSize=1000
- min volume configurable (default 1)
- margin null

Confirmed decisions:
- STRANGLE is **long strangle** (short version is `SHORT_STRANGLE`).
- Strike constraint enforced: `K_p < S0 < K_c`.
- Yield metrics (ytm/annualized) are skipped.

### STRAT-011 — Implement SHORT_STRADDLE opportunity finder
- **status**: `pending`
- **depends_on**: `PLAN-003`
- **tags**: `strategy`, `SHORT_STRADDLE`

Spec doc: `docs/strategies/SHORT_STRADDLE.md`

Global rules: `docs/strategies/COMMON_RULES.md`

Key conventions:
- European, cash-settled
- Sell at Bid (pMeDem), no mid pricing
- contractSize=1000
- min volume configurable (default 1)
- margin null for now

Notes:
- Yield metrics (ytm/annualized) are skipped until margin/capital formula is provided.
- Max loss is unbounded (inf).
- max_profit_percent is null.

### STRAT-012 — Implement SHORT_STRANGLE opportunity finder
- **status**: `pending`
- **depends_on**: `PLAN-003`
- **tags**: `strategy`, `SHORT_STRANGLE`

Spec doc: `docs/strategies/SHORT_STRANGLE.md`

Global rules: `docs/strategies/COMMON_RULES.md`

Key conventions:
- European, cash-settled
- Sell at Bid (pMeDem), no mid pricing
- contractSize=1000
- min volume configurable (default 1)
- margin null for now

Notes:
- Yield metrics (ytm/annualized) are skipped until margin/capital formula is provided.
- Max loss is unbounded (inf).
- Strike constraint enforced: `K_p < S0 < K_c`.
- max_profit_percent is null.

### STRAT-013 — Implement CONVERSION (put-call parity arb) opportunity finder
- **status**: `pending`
- **depends_on**: `PLAN-003`
- **tags**: `strategy`, `CONVERSION`

Spec doc: `docs/strategies/CONVERSION.md`

Global rules: `docs/strategies/COMMON_RULES.md`

Key conventions:
- European, cash-settled options
- Options: buy at Ask (pMeOf), sell at Bid (pMeDem), no mid pricing
- contractSize=1000
- min volume configurable (default 1)
- margin null for now

Notes:
- Underlying execution price source is a placeholder for now (use `pClosing_UA` constant) and will be replaced by an underlying endpoint/orderbook.
- Reverse conversion likely needs margin/shorting rules.

### STRAT-014 — Implement BOX (long box / short box) opportunity finder using canonical chain
- **status**: `pending`
- **depends_on**: `PLAN-003`
- **tags**: `strategy`, `BOX`

Spec doc: `docs/strategies/BOX.md`

Key conventions:
- European, cash-settled
- Use bid/ask only (no mid)
- contractSize=1000
- min volume configurable (default 1)

Notes:
- Long box matches existing `strategies/long_box.py` logic.
- Short box yield likely skipped until margin/capital rule is defined.

### STRAT-015 — Implement INVERSE_IRON_CONDOR (a.k.a inverse iron butterfly variant) opportunity finder
- **status**: `pending`
- **depends_on**: `PLAN-003`
- **tags**: `strategy`, `INVERSE_IRON_CONDOR`

Spec doc: `docs/strategies/INVERSE_IRON_CONDOR.md`

Global rules: `docs/strategies/COMMON_RULES.md`

Key conventions:
- European, cash-settled options
- Use bid/ask only (no mid)
- contractSize=1000
- min volume configurable (default 1)
- margin null (debit)

Open decisions:
- Confirm strike constraint (K2 < S0 < K3)
- Decide whether to compute ytm/annualized (A) or skip (B)

### QA-001 — Add unit tests for each strategy payoff + pricing selection (bid/ask) + liquidity constraints
- **status**: `pending`
- **depends_on**: `PLAN-003`
- **tags**: `tests`, `qa`
