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

- We include commissions in opportunity outputs:
  - Per-leg: `orderbook[i].commission` (Rials, per 1 contract)
  - Totals: `total_buy_commission`, `total_sell_commission`, `total_commission` (Rials, per 1 contract)
- Commission rates are configured per underlying symbol via `app_config.commissions_by_symbol`, with env var defaults when missing.
- **PNL**: Mark-to-market PnL per 1 contract: `pnl = position_value - cost - total_commission` (debit) or `position_value + net_credit - total_commission` (credit), where `position_value` is the sum of leg values at current bid (long) / ask (short); margin is not subtracted.

## Margin

- Margin is required for short options / some spreads.
- We compute `Opportunity.margin` as the **sum of per-leg margins** across `orderbook[]`:
  - BUY legs: `0`
  - UNDERLYING legs: `0`
  - SELL option legs (CALL/PUT): computed per the margin formula below (per contract, Rials)

### Margin formula (per SELL option leg)

Inputs:
- \(S_0\): underlying price (Rials)
- \(K\): strike price (Rials)
- premium: option execution price for this SELL leg (Rials, top-of-book BID)
- contractSize: `1000`
- mulC: `10000`

Steps (matches Excel rows 6–10):
- \(l =\)
  - CALL: \(|\min(S_0 - K, 0)| \times 1000\)
  - PUT:  \(|\min(K - S_0, 0)| \times 1000\)
- \(mulA = (0.2 \times 1000 \times S_0) - l\)
- \(mulB = (0.1 \times 1000 \times K)\)
- \(margin_{leg} = (((\max(mulA, mulB) / 10000) + 1) \times 10000) + premium \times 1000\)

## Yield / Annualization

- We output a single yield field:
  - **YTM** (annualized)
- Day-count convention: **365**
- Annualization: \(ytm = raw\_yield * (365 / remaining\_days\_to\_expiry)\)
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


