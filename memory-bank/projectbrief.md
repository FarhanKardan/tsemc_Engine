# Project Brief — tsetmc

## Scope

This repository delivers a **TSETMC-backed engine** for the Tehran equity options market: it aggregates overview and orderbook data, maintains Redis-backed caches (`overview`, `latest_optionchain`, underlying snapshots), exposes a **FastAPI** surface (including **reader-agnostic DTOs** for some `/data` reads via `response_mode`), and runs **option strategy scanning** via the `solon_strategy_framework` submodule.

## Primary goals

1. Fetch and normalize market data from `cdn.tsetmc.com` (option market watch, best limits, closing price info for underlyings).
2. Provide stable API access to cached chains and metrics (staleness, etc.). HTTP responses are **uncompressed JSON** on the internal data plane; gzip for external clients is handled at **`user_backend`** only.
3. Implement many option strategies behind a **registry** and HTTP scanner (`/scanner/scan`, `/scanner/get_available_strategies`).
4. Support operational tooling: Celery workers, reader webhook alerts for Long Box arb, Docker Compose.

## Out of scope (unless explicitly extended)

- Production deployment specifics (credentials, hosting); repo supplies patterns and configs (`configs/app_config.json` for operational tunables, `.env` for infra/secrets — see README **Configuration**).

## Authoritative docs (outside this folder)

| Document | Purpose |
|----------|---------|
| `README.md` | Setup, stack overview, **Configuration** (app_config vs `.env`, precedence table) |
| `docs/ARCHITECTURE.md` | Endpoints, Redis keys, data shapes, **configuration layers & precedence** |
| `docs/CONVENTIONS.md` | Pricing sides, contract size, European/cash assumptions |
| `docs/OPPORTUNITY_SCHEMA.md` | Unified opportunity output |
| `docs/strategies/` | Strategy specification markdown |
