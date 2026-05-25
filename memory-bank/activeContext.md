# Active Context

**Snapshot date**: 2026-04-30

## Current focus

- **Runtime `app_config` API**: `GET/PUT /config/app_config` (Redis + `configs/app_config.json`). Operational tunables in JSON; infra/secrets stay in `.env`. Celery beat changes need worker restart.
- **HTTP `/data` read API**: all **`GET /data/*`** routes support **`response_mode`** query (`generic` default, `provider`). Generic DTOs and mappers cover **underlying snapshots** and **option chains** (per-symbol and full-blob). **`get_overview`**, **`get_overview_by_symbol`**, **`get_symbols`**: `generic` still returns provider-shaped JSON until dedicated contracts exist.
- **OpenAPI examples**: **`main_metadata.py`** + vendored samples under **`sample_responces/openapi/`** (`get_underlying_overview_by_symbol.json`, `get_optionchain_by_symbol.json`).
- **Strategy implementation** unchanged: **`strategy_framework/`**, **`POST /scanner/scan`** via **`StrategyScannerService`** (raw Redis/service shapes only on the scan path).
- Canonical **schemas and conventions**: `planning/CONTEXT.md`, `docs/ARCHITECTURE.md`, `docs/CONVENTIONS.md`, `docs/OPPORTUNITY_SCHEMA.md`.

## Recent workspace note

- Git may show local changes on **`configs/app_config.json`** relative to `development`. Treat as operational (do not commit secrets).

## Active decisions / assumptions

1. Prefer **`latest_optionchain`** as the canonical input shape for framework strategies; HTTP generic mapping is for **clients**, not the scanner pipeline.
2. **`planning/STATUS.md`** last updated 2025-12-31; live strategy list: **`strategy_framework/default_registry.py`** and **`/scanner/get_available_strategies`**.

## Suggested next steps (when touching this repo again)

- Reconcile **`README.md`** / **`docs/ARCHITECTURE.md`** with actual **`/data/*`** paths and **`response_mode`** if user-facing docs should mention generic DTOs.
- Optional: generic DTOs for **full overview** and **`get_symbols`**; then remove pass-through behavior for those routes under `response_mode=generic`.

## Related agent transcripts

- Past sessions may be cited as `[short title](<uuid>)` without `.jsonl` per project convention (see Cursor agent-transcripts folder).
