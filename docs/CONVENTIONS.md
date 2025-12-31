# Conventions & Constants (Tehran Options Planner)

This document captures **confirmed assumptions** for strategy evaluation and opportunity scanning.
These are intentionally centralized so we can change them later via constants.

## Market / Contract Conventions

- **Option style**: European (exercise only at expiry)
- **Settlement**: Cash-settled
- **Contract size**: `1000`
  - P/L in the orderbook is priced in **Rials**
  - When showing “Toman” values, we may divide by `10` (or format accordingly)

## Underlying Price Source

- Prefer **underlying snapshots** from `underlying_overview` (via `TsetmcService`) when available
  - `GET /overview/get_underlying_overview_by_symbol?symbol_name=...` should work for **raw symbol** and **insCode**
  - Under the hood this is backed by:
    - `TsetmcClient.search_underlying(symbol)` → insCode
    - `TsetmcClient.fetch_underlying(insCode)` → `closingPriceInfo`
- Fallback to overview’s **`pClosing_UA`** when underlying snapshot is not available yet
- Keep the chosen underlying-price field as a **constant** so we can switch later (e.g., which field inside `closingPriceInfo` we treat as “current price”)

## Execution / Pricing Rules (No Theoretical “Mid”)

- **Buying legs** use **Ask** (seller price): `pMeOf`
- **Selling legs** use **Bid** (buyer price): `pMeDem`
- **No mid pricing** (only executable top-of-book)

## Liquidity Rules

- Minimum required volume is **configurable**, default **`1`**
- For multi-leg strategies, `max_contracts = min(volume across all legs)`

## Fees & Slippage

- Not included for now

## Margin

- Margin is required for short options / some spreads
- We will leave `margin` **empty/null for now** until the CFA team provides the formula

## Yield / Annualization

- We need both:
  - **YTM** (actual yield to maturity) and
  - **Annualized yield**
- Day-count convention: **365**
- Keep all time/annualization parameters as **constants**

## Unlimited Max Profit Strategies

- For strategies like `LONG_CALL`, treat:
  - `max_profit = inf` (or `null` + a separate “unlimited” flag in outputs)

## StrategyType Enum

- Use your enum values **exactly** (no renaming/spelling changes)

## Conversion Strategy

- We will have access to underlying spot later
- For now, assume **no rate/financing assumptions** until defined

## Filtering Requirements

- The scanner must support filtering opportunities by **different fields**
  (e.g., profit %, max loss %, days-to-expiry, liquidity, etc.)


