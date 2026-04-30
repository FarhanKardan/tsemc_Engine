# Project Brief — tsetmc

## Scope

This repository delivers a **TSETMC-backed engine** for the Tehran equity options market: it aggregates overview and orderbook data, maintains Redis-backed caches (`overview`, `latest_optionchain`, underlying snapshots), exposes a **FastAPI** surface (including **reader-agnostic DTOs** for some `/data` reads via `response_mode`), and runs **option strategy scanning** with a unified opportunity model (`strategy_framework`).

## Primary goals

1. Fetch and normalize market data from `cdn.tsetmc.com` (option market watch, best limits, closing price info for underlyings).
2. Provide stable API access to cached chains and metrics (staleness, etc.).
3. Implement many option strategies behind a **registry** and HTTP scanner (`/scanner/scan`, `/scanner/get_available_strategies`).
4. Support operational tooling: Celery workers, Telegram alerts (legacy long-box path), Docker Compose.

## Out of scope (unless explicitly extended)

- Production deployment specifics (credentials, hosting); repo supplies patterns and configs (`configs/app_config.json`, env vars documented in README).

## Authoritative docs (outside this folder)

| Document | Purpose |
|----------|---------|
| `README.md` | Setup, stack overview, commands |
| `docs/ARCHITECTURE.md` | Endpoints, Redis keys, data flow |
| `docs/CONVENTIONS.md` | Pricing sides, contract size, European/cash assumptions |
| `docs/OPPORTUNITY_SCHEMA.md` | Unified opportunity output |
| `planning/CONTEXT.md` | Canonical option chain shapes, integration notes |
| `planning/PLAN.md` | Exported planning tasks (`task_app`) |
