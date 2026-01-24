# Common Strategy Rules (Global)

These are **global settings** that apply to *all* strategies unless a specific strategy spec overrides them.

See also:
- `docs/CONVENTIONS.md` (pricing side, contract size, settlement, etc.)

## Strike Pairing / Enumeration

- **Default**: scan **all valid strike combinations** required by the strategy.
  - Example: if a strategy needs \(K1 < K2\), we scan all pairs \(K1, K2\) satisfying that relation.
  - We do **not** restrict to adjacent strikes unless explicitly specified.

## Keep-All Candidates (No Hard Exclusions)

- **Default**: do **not** hard-exclude candidates just because they look “invalid” economically
  (e.g., negative credit/debit, odd parity, etc.).
- Instead:
  - compute metrics,
  - then **sorting and filtering** will naturally push poor candidates to the end.

## Filtering

- Filtering must be supported across multiple fields (profit%, max loss, days to expiry, liquidity, etc.).
- Filters are user-configurable; sensible defaults can be applied later.

## Units (Contract Size)

- **Contract size**: 1000
- **Monetary fields** (`net_debit`, `net_credit`, `max_profit`/max payout, `max_loss`, `margin`) are reported as **per 1 contract totals**:
  - compute per-unit cash value using the formulas
  - then multiply by `contract_size` (=1000)

## Unbounded Values

- When a strategy has unbounded max profit / risk-reward (e.g., `LONG_CALL`):
  - Represent as **`inf`** in outputs (per confirmed decision).
  - If strict JSON compatibility becomes necessary, we can serialize `inf` as the string `"inf"` while keeping numeric infinity internally.


