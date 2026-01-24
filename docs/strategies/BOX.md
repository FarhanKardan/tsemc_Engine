# BOX — Strategy Spec (Long Box + Short Box)

## StrategyType

- `BOX`

## Summary

`BOX` refers to the **box spread** family:

- **Long Box**: pay a net debit now to receive a fixed payoff at expiry (\(K_2-K_1\)).
- **Short Box**: receive a net credit now in exchange for paying a fixed amount at expiry (\(K_2-K_1\)).

This is the core “risk-free / financing” style arbitrage and is already implemented (long box) in `strategies/long_box.py`.

Global rules:
- `docs/CONVENTIONS.md` (bid/ask only, European, cash-settled, contractSize=1000)
- `docs/strategies/COMMON_RULES.md` (scan all pairs; keep-all)

---

## Long Box (START HERE)

### Legs (for strikes \(K_1 < K_2\), same expiry)

This is: **Bull Call Spread + Bear Put Spread** (both long):

- **Buy CALL @ \(K_1\)** at Ask (`pMeOf`)
- **Sell CALL @ \(K_2\)** at Bid (`pMeDem`)
- **Buy PUT @ \(K_2\)** at Ask (`pMeOf`)
- **Sell PUT @ \(K_1\)** at Bid (`pMeDem`)

### Inputs (from our API)

- Use `latest_optionchain` from `GET /overview/get_optionchain`
- For each strike you need:
  - call orderbook top row for bid/ask + volume
  - put orderbook top row for bid/ask + volume

### Computations (per 1 contract, in Rials)

Let:
- \(C_1^{ask}\) = CALL(\(K_1\)) ask (buy)
- \(C_2^{bid}\) = CALL(\(K_2\)) bid (sell)
- \(P_2^{ask}\) = PUT(\(K_2\)) ask (buy)
- \(P_1^{bid}\) = PUT(\(K_1\)) bid (sell)
- \(W = K_2 - K_1\)
- contractSize = 1000

**Net cost (debit)**:
- `net_debit = ((C1_ask + P2_ask) - (C2_bid + P1_bid)) * contractSize`

**Fixed payoff at expiry** (cash-settled, European):
- payoff = \(W\)

**Guaranteed profit** (per contract):
- `profit = (W * contractSize) - net_debit`

✅ **Confirmed**: The Long Box legs and core formulas above match the current behavior you want (and match `strategies/long_box.py`).

**Max profit / loss** (deterministic once executed):
- `max_profit = max(profit, 0)`
- `max_loss = max(-profit, 0)`

**Profit percent** (debit convention):
- If `net_debit > 0`:
  - `profit_percent = profit / net_debit * 100`
  - `max_profit_percent = max_profit / net_debit * 100`
  - `max_loss_percent = max_loss / net_debit * 100`
- Else:
  - keep computed values but expect them to sort to bottom (global keep-all)

**Yield** (since payoff is fixed):
- If `net_debit > 0`:
  - `ytm = profit / net_debit`
  - `annualized_yield = ytm * (365 / remaining_days_to_expiry)`

✅ **Confirmed**: Long Box should compute `ytm` and `annualized_yield` as above.

### Liquidity / Feasibility

- All 4 legs must have non-zero executable prices
- Liquidity:
  - `max_contracts = min(volumes of the 4 chosen top-of-book rows)`

### Ranking / Sorting Guidance

Suggested ranking:
- Primary: `annualized_yield` (desc)
- Secondary: `profit_percent` (desc)
- Tertiary: `max_contracts` (desc)

### Mapping to find_opportunities output

- `underlying_asset`: symbol
- `underlying_price`: `pClosing_UA` for now
- `max_profit`, `max_profit_percent`
- `max_loss`, `max_loss_percent`
- `ytm`, `annualized_yield`
- `contract_names`: 4 legs’ contract names
- `orderbook`: 4 legs’ selected bid/ask rows + timestamps
- `strike_prices`: `[K1, K2]`
- `remaining_days_to_expiry`, `expiry_date`
- `margin`: null (until margin formula policy changes)
- `RiskReward`: `max_profit / max_loss` (if max_loss=0, treat as `inf` or null; TBD)

---

## Short Box (SECOND)

### Legs (for strikes \(K_1 < K_2\), same expiry)

This is the reverse position: **sell** the box:

- **Sell CALL @ \(K_1\)** at Bid (`pMeDem`)
- **Buy CALL @ \(K_2\)** at Ask (`pMeOf`)
- **Sell PUT @ \(K_2\)** at Bid (`pMeDem`)
- **Buy PUT @ \(K_1\)** at Ask (`pMeOf`)

### Computations (per 1 contract, in Rials)

Let:
- \(C_1^{bid}\), \(C_2^{ask}\), \(P_2^{bid}\), \(P_1^{ask}\) as expected
- \(W = K_2 - K_1\)
- contractSize = 1000

**Net credit**:
- `net_credit = ((C1_bid + P2_bid) - (C2_ask + P1_ask)) * contractSize`

**Guaranteed profit** (short financing):
- You receive `net_credit` now and pay \(W\) at expiry:
  - `profit = net_credit - (W * contractSize)`

✅ **Confirmed**: Short Box legs and `profit = net_credit - W` are correct.

### Yield / Margin

We likely need margin/capital rules to define yield properly.
Until margin exists, we can:
- still compute `profit` and `profit_percent` vs `W` or vs `abs(net_credit)` (TBD),
- but **skip `ytm/annualized`** (recommended).

✅ **Confirmed**: Skip `ytm/annualized_yield` for Short Box until margin/capital rules exist.

---

## Final questions for you (to finalize BOX completely)

1) Confirm **Long Box** formulas above match exactly what you want (it matches current `strategies/long_box.py`).
2) Confirm we should compute **YTM/annualized for Long Box** (since payoff is fixed) using `profit/net_debit`.
3) For **Short Box**, confirm the legs and `profit = net_credit - W`.
4) For **Short Box**, should we **skip** `ytm/annualized` until margin formula exists? (recommended)

All confirmation questions are answered: ✅


