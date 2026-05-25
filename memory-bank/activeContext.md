# Active Context

**Snapshot date**: 2026-05-25

## Current focus

- **Configuration documentation**: README **Configuration** section documents app_config vs `.env`, precedence table, `scheduling.celery_beat` example, legacy env fallbacks, and verify endpoints. `docs/ARCHITECTURE.md` and `docs/METRICS.md` aligned (no primary reliance on `SCAN_ARBITRAGE_TASK_INTERVAL` in setup docs).
- **Runtime `app_config` API**: `GET/PUT /config/app_config` (Redis + `configs/app_config.json`). Operational tunables in JSON; infra/secrets stay in `.env`. Intervals: `scheduling.celery_beat.<beat_key>` via `core/runtime_config.py`. Celery beat changes need worker restart.
- **HTTP `/data` read API**: all **`GET /data/*`** routes support **`response_mode`** query (`generic` default, `provider`). Generic DTOs and mappers cover **underlying snapshots** and **option chains** (per-symbol and full-blob). **`get_overview`**, **`get_overview_by_symbol`**, **`get_symbols`**: `generic` still returns provider-shaped JSON until dedicated contracts exist.
- **OpenAPI examples**: **`main_metadata.py`** + vendored samples under **`sample_responces/openapi/`** (`get_underlying_overview_by_symbol.json`, `get_optionchain_by_symbol.json`).
- **Strategy implementation**: `solon_strategy_framework` submodule; **`POST /scanner/scan`** via **`StrategyScannerService`**; Celery Long Box via **`ArbitrageScannerService`**.
- Canonical **schemas and conventions**: `docs/ARCHITECTURE.md`, `docs/CONVENTIONS.md`, `docs/OPPORTUNITY_SCHEMA.md`.

## Recent workspace note

- Legacy **`task_app/`**, **`planning/`**, and **`telegram_handler/`** removed; webhook client lives in **`services/reader_webhook_client.py`**.
- Do **not** document interval env vars (`SCAN_ARBITRAGE_TASK_INTERVAL`, etc.) as primary setup in README; they are legacy fallbacks when `scheduling.celery_beat` keys are absent.
- Celery intervals are **not** configured via `.env` in normal deploys; use `configs/app_config.json` → `scheduling.celery_beat` (env names in `CELERY_BEAT_ENV_VARS` are bootstrap fallbacks only).

## Active decisions / assumptions

1. Prefer **`latest_optionchain`** as the canonical input shape for framework strategies; HTTP generic mapping is for **clients**, not the scanner pipeline.
2. Live strategy list: **`solon_strategy.default_registry`** and **`GET /scanner/get_available_strategies`**.

## Suggested next steps (when touching this repo again)

- Optional: generic DTOs for **full overview** and **`get_symbols`**; then remove pass-through behavior for those routes under `response_mode=generic`.

## Related agent transcripts

- Past sessions may be cited as `[short title](<uuid>)` without `.jsonl` per project convention (see Cursor agent-transcripts folder).
