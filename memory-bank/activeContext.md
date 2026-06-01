# Active Context

**Snapshot date**: 2026-05-28

## Current focus

- **HTTP response compression**: App-level **`GZipMiddleware`** in `main.py` (`_configure_middleware`, outermost; `minimum_size=1000`, `compresslevel=6`). Large JSON on `/data/*` and `/scanner/scan` is gzipped when clients send `Accept-Encoding: gzip`. Works with compose-prod nginx and Dokku without proxy config changes. Tests: `tests/test_gzip_middleware.py`.
- **Configuration documentation**: README **Configuration** section documents app_config vs `.env`, precedence table, `scheduling.celery_beat` example, legacy env fallbacks, and verify endpoints. `docs/ARCHITECTURE.md` and `docs/METRICS.md` aligned.
- **Runtime `app_config` API**: `GET/PUT /config/app_config` (Redis + `configs/app_config.json`). Operational tunables in JSON; infra/secrets stay in `.env`. Celery beat changes need worker restart.
- **HTTP `/data` read API**: all **`GET /data/*`** routes support **`response_mode`** (`generic` default, `provider`). Generic DTOs and mappers in **`services/reader_response_mappers.py`** cover underlying snapshots and option chains. **`get_overview`**, **`get_overview_by_symbol`**, **`get_symbols`**: `generic` still returns provider-shaped JSON until dedicated contracts exist.
- **OpenAPI examples**: **`main_metadata.py`** + vendored samples under **`sample_responces/openapi/`**.
- **Strategy implementation**: `solon_strategy_framework` submodule; **`POST /scanner/scan`** via **`StrategyScannerService`**; Celery Long Box via **`ArbitrageScannerService`**.
- **Observability**: `solon_otel.fastapi_setup.configure_fastapi` on the FastAPI app (aiohttp client instrumentation).

## Recent workspace note

- **Gzip middleware** (2026-05-28): no nginx `gzip` in `deploy/nginx/*.conf`; compression is entirely in the Python app. Custom HTTP clients must set `Accept-Encoding: gzip` (httpx `TestClient` defaults to gzip — use `identity` in tests for uncompressed assertions).
- Legacy **`task_app/`**, **`planning/`**, and **`telegram_handler/`** removed; webhook client lives in **`services/reader_webhook_client.py`**.
- Celery intervals are **not** configured via `.env` in normal deploys; use `configs/app_config.json` → `scheduling.celery_beat`.

## Active decisions / assumptions

1. Prefer **`latest_optionchain`** as the canonical input shape for framework strategies; HTTP generic mapping is for **clients**, not the scanner pipeline.
2. Live strategy list: **`solon_strategy.default_registry`** and **`GET /scanner/get_available_strategies`**.
3. **Compression at app layer** (not nginx) so Dokku, local uvicorn, and compose-prod behave consistently; reverse proxies pass through `Content-Encoding: gzip`.

## Suggested next steps (when touching this repo again)

- Optional: generic DTOs for **full overview** and **`get_symbols`**; then remove pass-through behavior for those routes under `response_mode=generic`.
- If gzip CPU becomes noticeable on very large option-chain responses, tune `compresslevel` or raise `minimum_size` in `_configure_middleware()`.

## Related agent transcripts

- Past sessions may be cited as `[short title](<uuid>)` without `.jsonl` per project convention (see Cursor agent-transcripts folder).
