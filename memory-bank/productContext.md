# Product Context

## Problems addressed

- **Fragmented sources**: Raw TSETMC APIs return overview and per-instrument orderbooks; the app merges them into a **nested option chain** keyed by underlying → expiry → strike.
- **Arbitrage and screening**: Users need repeatable **strategy evaluation** across many names and expiries, with comparable fields (P/L bands, yields where defined, liquidity filtering).
- **Operational noise**: Alerts use deduplication keys in Redis (`sent_opp:*`) so repeated signals do not spam channels.

## How it should work (user-facing)

1. Operators or jobs refresh overview and orderbooks (`/utils/update_overview`, `/utils/update_orderbook`, `/utils/process_queue` — see `docs/ARCHITECTURE.md` for paths).
2. Underlying snapshots can be warmed for strike-constrained strategies (`underlying_overview`, symbol→`insCode` mapping).
3. **`GET /data/*`** endpoints accept **`response_mode`**: **`generic`** (default) returns normalized Pydantic-backed JSON where implemented; **`provider`** returns raw Redis/TSETMC-shaped payloads. Full instrument overview and `get_symbols` still pass through provider JSON for `generic` until dedicated DTOs exist. Heavy JSON responses are **gzip-compressed** when clients send **`Accept-Encoding: gzip`** (see README).
4. Clients call **`POST /scanner/scan`** with a `StrategyType`, symbol, optional filters/sort/`top_n`, and receive **`Opportunity`** objects aligned with `docs/OPPORTUNITY_SCHEMA.md`.
5. Staleness and health are observable via **`/metrics/get_staleness`** (`docs/METRICS.md`). Operators tune intervals, stocks, and rate limits via **`configs/app_config.json`** or **`PUT /config/app_config`** (not primary `.env` interval vars); verify effective values with **`GET /metrics/get_info`** (README **Configuration**).

## UX goals

- Prefer **deterministic conventions** over ad-hoc per-strategy math (see `docs/CONVENTIONS.md`).
- Strategy enumeration and payloads should be stable for integrations (registry in `solon_strategy.default_registry`).
