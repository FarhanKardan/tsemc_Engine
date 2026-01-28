# INVERSE_IRON_CONDOR — Strategy Spec

## StrategyType

- `INVERSE_IRON_CONDOR`

## Summary (baseline definition)

**Assumed definition (to confirm): Long Iron Condor (a.k.a. inverse iron condor)**  
This is a **defined-risk long-volatility** structure:

- **Position**: Long put spread + long call spread (debit)
- **View**: Volatility (expects a move outside the inner strikes)
- **Risk**: Limited to net debit
- **Reward**: Limited (capped by wing widths)

Global rules:
- `docs/CONVENTIONS.md` (bid/ask only, European, cash-settled options, contractSize=1000)
- `docs/strategies/COMMON_RULES.md` (scan all valid combinations; keep-all)

## Strikes (4 strikes)

We use 4 strikes with order:

\[
K_1 < K_2 < K_3 < K_4
\]

Interpretation:
- Put spread uses \(K_1, K_2\)
- Call spread uses \(K_3, K_4\)

## Legs (same expiry)

### Put side (long put spread)
- **BUY PUT @ \(K_2\)** at Ask (`pMeOf`)
- **SELL PUT @ \(K_1\)** at Bid (`pMeDem`)

### Call side (long call spread)
- **BUY CALL @ \(K_3\)** at Ask (`pMeOf`)
- **SELL CALL @ \(K_4\)** at Bid (`pMeDem`)

## Inputs (from our app)

- **Option chain**: `GET /overview/get_optionchain` → `latest_optionchain`
- **Underlying price** (for now): `pClosing_UA` (constant)
- **Expiry**: `expiry_date` key
- **Remaining days**: from overview (joined later)

## Computations (per 1 contract, in Rials)

Let:
- \(P_2^{ask}\) = PUT(\(K_2\)) ask (buy)
- \(P_1^{bid}\) = PUT(\(K_1\)) bid (sell)
- \(C_3^{ask}\) = CALL(\(K_3\)) ask (buy)
- \(C_4^{bid}\) = CALL(\(K_4\)) bid (sell)
- contractSize = 1000

Wing widths:
- \(W_p = K_2 - K_1\)
- \(W_c = K_4 - K_3\)

### Net debit

- `net_debit = ((P2_ask - P1_bid) + (C3_ask - C4_bid)) * contractSize`

### Max loss / Max profit

- **max_loss** = `net_debit`

Profit depends on which side wins:
- If \(S_T \le K_1\): put spread reaches \(W_p\), call spread ~0
  - profit = \(W_p - net_debit\)
- If \(S_T \ge K_4\): call spread reaches \(W_c\), put spread ~0
  - profit = \(W_c - net_debit\)
- If \(K_2 \le S_T \le K_3\): both spreads ~0
  - profit = \(-net_debit\)

Define overall max profit:
- `max_profit = (max(W_p, W_c) - ((P2_ask - P1_bid) + (C3_ask - C4_bid))) * contractSize`

### Break-evens

- **break_even_lower** = \(K_2 - ((P2_ask - P1_bid) + (C3_ask - C4_bid))\)  (break-even is per-unit; cash fields are per-contract)
- **break_even_upper** = \(K_3 + ((P2_ask - P1_bid) + (C3_ask - C4_bid))\)

### Percent Metrics (debit convention)

- `max_profit_percent = (max_profit / net_debit) * 100` (if `net_debit > 0`)
- `max_loss_percent = 100`

### Yield Metrics (needs your confirmation)

This is a debit strategy with bounded max profit.

Options:
- **A)** compute `ytm = max_profit/net_debit` and annualize with 365-day basis
- **B)** skip yield (like straddles/strangles) and rank on max_profit_percent + break-evens

## Liquidity / Feasibility

- All 4 legs must have non-zero executable prices
- All 4 legs must meet min volume (`min_required_volume`, default 1)
- `max_contracts = min(4 leg volumes)`

## Strike constraints (needs your confirmation)

To keep it “inverse iron condor” around spot, we likely want:
- inner strikes straddle spot: \(K_2 < S_0 < K_3\)
- wings outside: \(K_1 < K_2\) and \(K_4 > K_3\)

We will scan all valid combinations that satisfy your chosen constraints.

## Output Mapping (find_opportunities)

- `underlying_asset`
- `underlying_price`: `pClosing_UA`
- `max_profit`, `max_profit_percent`
- `max_loss`, `max_loss_percent`
- `ytm` (annualized; if you choose to compute it)
- `contract_names`: 4 option contract names (2 puts + 2 calls)
- `orderbook`: 4 orderbooks + selected bid/ask rows + timestamps
- `strike_prices`: `[K1, K2, K3, K4]`
- `remaining_days_to_expiry`
- `expiry_date`
- `margin`: null (debit strategy)

## Ranking / Sorting Guidance (proposal)

Suggested ranking:
- Primary: `max_profit_percent` (desc)
- Secondary: `max_profit` (desc)
- Tertiary: liquidity (`max_contracts`)

## Final questions for you (to finalize)

1) Confirm definition/legs above are exactly what you mean by `INVERSE_IRON_CONDOR`.
2) Confirm strike constraint: do you require **\(K_2 < S_0 < K_3\)**?
3) Yield: choose **A** (compute ytm/annualized from max_profit/net_debit) or **B** (skip yield).

All confirmation questions are answered: ✅

- Definition/legs: confirmed ✅
- Strike constraint: require \(K_2 < S_0 < K_3\) ✅
- Yield: choose **A** ✅
  - `ytm = max_profit / net_debit` (when `net_debit > 0`)
  - `ytm = (max_profit / net_debit) * (365 / remaining_days_to_expiry)`


