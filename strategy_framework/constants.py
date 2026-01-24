from __future__ import annotations

# Tehran options contract size (confirmed in docs/CONVENTIONS.md).
# TSETMC option prices are quoted per 1 underlying unit; multiply cash P/L by CONTRACT_SIZE
# when reporting per-1-contract totals.
CONTRACT_SIZE: float = 1000.0


