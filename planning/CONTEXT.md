# Project Context (tsetmc)

This document is a **working context snapshot** of the repository so we can implement new option strategies consistently and without re-learning the wiring each time.

## Current Architecture (High-Level)

- **FastAPI app**: `main.py`
  - `GET /overview/get_overview`: returns cached overview data (from Redis)
  - `GET /overview/get_optionchain`: returns cached option chain (`latest_optionchain`) (from Redis)
  - `GET /overview/update`, `GET /orderbook/update`, `GET /utils/process_queue`: queue + process background fetches
- **Background processing / cache**: `services/tsetmc_service.py`
  - Pulls overview and orderbooks via `clients/tsetmc_client.py`
  - Stores **overview** and **latest_optionchain** in Redis
- **Arbitrage scanning** (currently Long Box): `services/arbitrage_scanner_service.py`
  - Fetches overview, groups by symbol/expiry, then for each expiry:
    - fetches an option chain (via `services/option_chain_service.py`)
    - normalizes it into the input expected by `strategies/long_box.py`
    - if profitable, sends Telegram + writes CSV + deduplicates via Redis
- **Telegram formatting/sending**: `telegram_handler/telegram_sender.py`

## Canonical Option Chain Format (API)

The API endpoint `GET /overview/get_optionchain` returns `latest_optionchain` with this nested shape:

- Top-level: **underlying symbol** (e.g. `"اهرم"`)
- Second-level: **expiry date** (e.g. `"20251217"`) (this is `endDate` from overview)
- Third-level: **strike price** as **string key** (e.g. `"13000"`)
- Value: info object (derived by `utils/instrument_utils.get_info_for_optionchain_item`)

Fields per strike:

- `strike_price` (int)
- `puts_contract_name` (str)
- `calls_contract_name` (str)
- `put_orderbook` (dict, raw TSETMC BestLimits + timestamps)
- `call_orderbook` (dict, raw TSETMC BestLimits + timestamps)
- `puts_sell_price` / `puts_buy_price` (numbers from overview top-of-book)
- `calls_sell_price` / `calls_buy_price` (numbers from overview top-of-book)

Source of truth:

- `utils/instrument_utils.py:get_info_for_optionchain_item`
- `services/tsetmc_service.py:update_optionchain`
- `main.py:/overview/get_optionchain`

## Orderbook Format (TSETMC BestLimits)

Orderbooks are the raw response of:

- `GET http://cdn.tsetmc.com/api/BestLimits/{insCode}`

Key structure:

- `bestLimits`: list of levels (top-of-book is index 0)
  - Bid (buyer): `pMeDem` price, `qTitMeDem` volume
  - Ask (seller): `pMeOf` price, `qTitMeOf` volume

## Overview Format (TSETMC Option Market Watch)

Overview is aggregated from:

- `GET http://cdn.tsetmc.com/api/Instrument/GetInstrumentOptionMarketWatch/{0|1|2}`

Stored in Redis key `"overview"` by `services/tsetmc_service.py:process_queue`.

Each item includes (non-exhaustive):

- Underlying name: `lval30_UA` (e.g. `"اهرم"`)
- Expiry: `endDate` (e.g. `"20251217"`)
- Remaining days: `remainedDay` (int)
- Strike price: `strikePrice` (int)
- Contract names: `lVal18AFC_P` / `lVal18AFC_C`
- Option best bid/ask: `pMeDem_P`, `pMeOf_P`, `pMeDem_C`, `pMeOf_C`
- Instrument codes: `insCode_P`, `insCode_C`

## Current Strategy Integration Pattern

There are currently **two data paths**:

1. **Scanner path (Long Box)**: `services/arbitrage_scanner_service.py`

   - Fetch per-expiry chain via `OptionChainFetcher.get_option_chain()`
   - Normalize to the structure expected by `strategies/long_box.py`:
     - `Call_ob.bestLimits[0]` uses `pMeDem/qTitMeDem` (bid) and `pMeOf/qTitMeOf` (ask)
     - same for `Put_ob`
   - Strategy returns a `LongBoxOpportunity` dataclass used for CSV + Telegram.

2. **API path (latest_optionchain)**: `services/tsetmc_service.py:update_optionchain`
   - Derived from overview + fetched orderbooks
   - Exposed via FastAPI

When adding new strategies, we should decide whether:

- Strategies operate directly on `latest_optionchain` schema (recommended), or
- We keep writing per-strategy normalizers like the current scanner does.

## “Find Opportunities” Output Contract (Target)

User-provided target fields for opportunities (to be implemented later):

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

## Confirmed Conventions (as of 2025-12-30)

These are also captured in `docs/CONVENTIONS.md`:

- **Option style**: European
- **Settlement**: Cash
- **Contract size**: 1000
- **Pricing**: buy at Ask (`pMeOf`), sell at Bid (`pMeDem`), no mid-pricing
- **Liquidity**: min volume configurable, default 1; multi-leg max contracts is min leg volume
- **Margin**: keep empty/null until margin formula is provided
- **Underlying price**:
  - Prefer `underlying_overview` (closingPriceInfo) when available (see `docs/CONVENTIONS.md`)
  - Fallback: `pClosing_UA`
- **YTM/annualization**: include YTM + annualized yield, day-count 365 (keep constants)
- **Unlimited max profit**: represent as `inf`/unbounded
- **Strategy enums**: use user-provided `StrategyType` values as-is
- **Filtering**: must support filtering by multiple fields
