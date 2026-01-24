# LONG_CALL — Strategy Spec

## StrategyType

- `LONG_CALL`

## Summary (baseline definition)

- **Position**: Buy a call option (single leg).
- **View**: Bullish (expects underlying to rise).
- **Risk**: Limited to premium paid (debit).
- **Reward**: Unlimited (unbounded).

## Legs

- **Leg 1**: BUY CALL @ strike \(K\)
  - **Execution**: pay Ask (`pMeOf`) from call orderbook top row (no mid)

## Inputs (from our app)

- **Option chain**: `GET /overview/get_optionchain` → `latest_optionchain`
- **Underlying price** (for now): `pClosing_UA` (constant)
- **Expiry**: `expiry_date` key (e.g. `"20251217"`)
- **Remaining days**: from overview (joined later) — store when available
- **Contract size**: 1000
- **Pricing**: per `docs/CONVENTIONS.md`

Global rules:
- `docs/strategies/COMMON_RULES.md` (scan all valid strikes; keep-all)

## Computations (per 1 contract, in Rials)

Let:
- \(C_{ask}\) = Ask price for CALL(K) (buy)
- contractSize = 1000

### Net

- **net_debit** = \(C_{ask} \times contractSize\)

### Payoff / Risk

- **max_loss** = net_debit
- **max_profit** = \(+\infty\)
- **break_even** = \(K + C_{ask}\)  (break-even is per-unit; cash fields are per-contract)

### Percent Metrics (debit convention)

- `max_loss_percent = (max_loss / net_debit) * 100` → **always 100**
- `max_profit_percent` → **infinite / unbounded**

Implementation note:
- **Confirmed representation**: use `inf` for unbounded values.
  - If we later need strict-JSON compatibility, we can serialize as a string `"inf"` while keeping numeric infinity internally.

### Yield Metrics (TBD)

Because `max_profit` is unbounded, `ytm` based on max_profit is not meaningful.
We need a **workflow-defined ranking metric** for `LONG_CALL` opportunities.

## Liquidity / Feasibility

- Must have valid top-of-book ask price (non-zero)
- Must have volume >= `min_required_volume` (default 1)
- `max_contracts = ask_volume`

## Output Mapping (find_opportunities)

- `underlying_asset`
- `underlying_price`: `pClosing_UA` (for now)
- `max_profit`: unbounded
- `max_profit_percent`: unbounded
- `max_loss`: `net_debit`
- `max_loss_percent`: 100
- `ytm`: **TBD** (likely skipped until we define ranking metric)
- `contract_names`: `[calls_contract_name]`
- `orderbook`: include call orderbook snapshot + chosen ask row + timestamps
- `strike_prices`: `[K]`
- `remaining_days_to_expiry`
- `expiry_date`
- `margin`: null
- `RiskReward`: unbounded / not well-defined; treat as `inf` or leave null with a flag

## Ranking / Sorting Guidance (TBD)

**Confirmed ranking**:
- Primary: **Cheapest premium** (lowest `net_debit`)
- Secondary: **Closest break-even** (lowest `(break_even - underlying_price)`), ties broken by higher liquidity (`max_contracts`)

## Final questions for you (to finalize this spec)

All confirmation questions are answered:

1) Unbounded values: use `inf`
2) Ranking: use A + B (cheapest premium, then break-even proximity)
3) Target scenario: not used for now


