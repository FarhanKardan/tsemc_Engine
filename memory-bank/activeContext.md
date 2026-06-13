# Active Context

**Snapshot date**: 2026-06-06

## Current focus

- **HTTP response compression removed** (2026-06-06): Reader is **proxy-only**; responses are **uncompressed JSON**. Gzip for external clients is handled at **`user_backend`** only (single-hop stack policy). Tests: `tests/test_gzip_middleware.py` assert no `Content-Encoding: gzip`.
- **Configuration documentation**: README **Configuration** section documents app_config vs `.env`, precedence table, `scheduling.celery_beat` example, legacy env fallbacks, and verify endpoints. `docs/ARCHITECTURE.md` and `docs/METRICS.md` aligned.
- **Runtime `app_config` API**: `GET/PUT /config/app_config` (Redis + `configs/app_config.json`). Operational tunables in JSON; infra/secrets stay in `.env`. Celery beat changes need worker restart.
- **HTTP `/data` read API**: all **`GET /data/*`** routes support **`response_mode`** (`generic` default, `provider`). Generic DTOs and mappers in **`services/reader_response_mappers.py`** cover underlying snapshots and option chains. **`get_overview`**, **`get_overview_by_symbol`**, **`get_symbols`**: `generic` still returns provider-shaped JSON until dedicated contracts exist.
- **OpenAPI examples**: **`main_metadata.py`** + vendored samples under **`sample_responces/openapi/`**.
- **Strategy implementation**: `solon_strategy_framework` submodule; **`POST /scanner/scan`** via **`StrategyScannerService`**; Celery Long Box via **`ArbitrageScannerService`**.
- **Observability**: `solon_otel.fastapi_setup.configure_fastapi` on the FastAPI app (aiohttp client instrumentation).

## Recent workspace note

- **Gzip removed** (2026-06-06): prior app-level `GZipMiddleware` removed to avoid compress→decompress CPU on the proxy path. `iran_reader_proxy` sends `Accept-Encoding: identity` upstream.
- Legacy **`task_app/`**, **`planning/`**, and **`telegram_handler/`** removed; webhook client lives in **`services/reader_webhook_client.py`**.
- Celery intervals are **not** configured via `.env` in normal deploys; use `configs/app_config.json` → `scheduling.celery_beat`.

## Active decisions / assumptions

1. Prefer **`latest_optionchain`** as the canonical input shape for framework strategies; HTTP generic mapping is for **clients**, not the scanner pipeline.
2. Live strategy list: **`solon_strategy.default_registry`** and **`GET /scanner/get_available_strategies`**.
3. **No HTTP gzip on reader** — internal data plane uses plain JSON; one compression hop at `user_backend`.

## Suggested next steps (when touching this repo again)

- Optional: generic DTOs for **full overview** and **`get_symbols`**; then remove pass-through behavior for those routes under `response_mode=generic`.

## Related agent transcripts

- Past sessions may be cited as `[short title](<uuid>)` without `.jsonl` per project convention (see Cursor agent-transcripts folder).
