# CONVERSION — Strategy Spec (Conversion + Reverse Conversion)

## StrategyType

- `CONVERSION`

## Summary

`CONVERSION` is a put-call parity / synthetic-forward arbitrage using:
- the **underlying** (stock/ETF) and
- a **call + put** at the **same strike \(K\)** and **same expiry**.

We document **both directions**:
- **Conversion**: long underlying + long put + short call  → terminal value behaves like cash \(K\)
- **Reverse Conversion**: short underlying + short put + long call → terminal value behaves like \(-K\)

This is financing-style arbitrage. Fees, borrowing rates, and true stock execution price will matter later.

Global rules:
- `docs/CONVENTIONS.md` (bid/ask only for options, European, cash-settled options, contractSize=1000)
- `docs/strategies/COMMON_RULES.md` (scan all valid combinations; keep-all)

## Required Inputs (to be sourced)

### Options (available today)

From `latest_optionchain` (`GET /overview/get_optionchain`) at strike \(K\):
- **Call bid/ask + volume** from call orderbook top row
- **Put bid/ask + volume** from put orderbook top row

### Underlying / Spot (planned)

We need an executable underlying price \(S_0\).

Preferred (available now via service cache):
- Use `underlying_overview` (backed by `ClosingPrice/GetClosingPriceInfo/{insCode}`) via:
  - `GET /overview/get_underlying_overview_by_symbol?symbol_name=...`
  - This accepts **raw symbol** (resolved internally) or **insCode** (direct lookup)

Fallback:
- Use `pClosing_UA` as a proxy when underlying snapshot is not available yet (see `docs/CONVENTIONS.md`)

## Conversion (Long Underlying + Long Put + Short Call)

### Legs (same strike \(K\), same expiry)

- **BUY underlying** @ \(S_0\)  *(execution source TBD)*
- **BUY PUT(K)** @ Ask (`pMeOf`)
- **SELL CALL(K)** @ Bid (`pMeDem`)

### Net cashflow now (per 1 contract, in Rials)

- contractSize = 1000
- `net_debit = (S0 + P_ask - C_bid) * contractSize`

### Terminal value at expiry (cash-settled options, European)

Ignoring fees/financing:
- Terminal combined cash/asset behavior is equivalent to receiving **\(K\)** at expiry.

So we can define:
- `profit = (K * contractSize) - net_debit`

### Max profit / loss

Deterministic once executed:
- `max_profit = max(profit, 0)`
- `max_loss = max(-profit, 0)`

### Percent / yield (proposal)

If `net_debit > 0`:
- `profit_percent = profit / net_debit * 100`
- `ytm = profit / net_debit`
- `annualized_yield = ytm * (365 / remaining_days_to_expiry)`

If financing/fees later exist, we will adjust.

## Reverse Conversion (Short Underlying + Short Put + Long Call)

### Legs (same strike \(K\), same expiry)

- **SELL/SHORT underlying** @ \(S_0\) *(execution source TBD; requires shorting ability)*
- **SELL PUT(K)** @ Bid (`pMeDem`)
- **BUY CALL(K)** @ Ask (`pMeOf`)

### Net cashflow now

- `net_credit = (S0 + P_bid - C_ask) * contractSize`

### Terminal value at expiry

Ignoring fees/financing:
- Terminal behavior is equivalent to paying **\(K\)** at expiry.

So we can define:
- `profit = net_credit - (K * contractSize)`

### Yield / margin

Reverse conversion likely requires:
- borrowing stock / ability to short
- margin/capital rules

Until margin/capital rules exist, we can:
- compute `profit` and rank on it
- optionally **skip `ytm/annualized`** (recommended)

## Liquidity / Feasibility

Options:
- Require non-zero executable prices
- Require volumes >= `min_required_volume` (default 1)

Underlying:
- Needs an execution price source (currently placeholder `pClosing_UA`)

`max_contracts`:
- Options-only liquidity cap: `min(call_vol, put_vol)`
- If underlying liquidity is later added, include it too.

## Output Mapping (find_opportunities)

- `underlying_asset`
- `underlying_price`: `pClosing_UA` for now (later real underlying bid/ask)
- `max_profit`, `max_profit_percent`
- `max_loss`, `max_loss_percent`
- `ytm`, `annualized_yield` (policy differs by direction; see below)
- `contract_names`: `[calls_contract_name, puts_contract_name]` (+ underlying symbol in a separate field)
- `orderbook`: include call+put orderbooks + selected bid/ask rows + timestamps; include underlying price source metadata
- `strike_prices`: `[K]`
- `remaining_days_to_expiry`
- `expiry_date`
- `margin`: null (until margin formula exists)

## Ranking / Sorting Guidance (proposal)

Conversion:
- Primary: `annualized_yield` (desc)
- Secondary: `profit_percent` (desc)
- Tertiary: liquidity

Reverse conversion:
- Primary: `profit` (desc)
- Secondary: liquidity
- Yield likely skipped until margin exists

## Final questions for you (to finalize CONVERSION)

1) Confirm we should include **both** directions under `CONVERSION`:
   - conversion (long underlying + long put + short call)
   - reverse conversion (short underlying + short put + long call)
2) For now, is it OK to use `pClosing_UA` as \(S_0\) proxy until we implement the underlying endpoint/orderbook?
3) For **conversion**, do you want `ytm/annualized` like Long Box (since terminal is fixed \(K\))?
4) For **reverse conversion**, do you want to **skip ytm/annualized** until margin/capital rules exist? (recommended)

All confirmation questions are answered: ✅

- Include both conversion and reverse conversion ✅
- Use `pClosing_UA` as \(S_0\) proxy for now ✅
- Conversion computes `ytm/annualized_yield` like Long Box ✅
- Reverse conversion skips `ytm/annualized_yield` until margin/capital rules exist ✅


