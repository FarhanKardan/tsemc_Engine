# Tech Context

## Stack

| Layer | Choice |
|-------|--------|
| Runtime | Python 3.12+ (`README`) |
| API | FastAPI (`main.py`), Uvicorn |
| Middleware | CORS, IP allowlist (`BaseHTTPMiddleware`), **`GZipMiddleware`** (`minimum_size=1000`, `compresslevel=6`) |
| Observability | `solon_otel.fastapi_setup.configure_fastapi` (FastAPI + aiohttp client) |
| Async HTTP | aiohttp (`clients/tsetmc_client.py`, `services/reader_webhook_client.py`) |
| Cache / broker | Redis (queues, caches, dedupe); Celery (`workers/celery_worker.py`) |
| Validation / models | Pydantic v2 (`models/api/scanner.py`, `solon_strategy.generic_reader` in framework package) |
| Tests | pytest, pytest-asyncio (`tests/test_reader_response_mappers.py`, `tests/test_gzip_middleware.py`, `tests/test_interval_config_snapshot.py`) |

## Dependencies

Pinned in `requirements.txt` (FastAPI 0.110.x, Celery 5.3.x, Redis 5.0.x, etc.). Strategy package: editable `solon_strategy_framework` submodule.

## Configuration

Two layers (documented in README **Configuration** and `docs/ARCHITECTURE.md` **Configuration layers**):

| Layer | Examples | Runtime API |
|-------|----------|-------------|
| `.env` | `REDIS_URL`, `INCOMING_API_KEY`, `ALLOWED_IPS`, `READER_WEBHOOK_*`, `DEBUG` | No |
| `configs/app_config.json` + Redis `app_config` | `scheduling`, stocks, commissions, rate limits, `sort_by`, metrics thresholds | `GET`/`PUT /config/app_config` |

**Precedence** (most operational keys): Redis `app_config` (after PUT) → JSON file at bootstrap → legacy `.env` fallbacks only when the matching `app_config` key is missing (`core/runtime_config.py`, `core/app_config_loader.py`).

**Scheduling** (primary path): `app_config.scheduling.celery_beat.<beat_key>` and `fetch_default_seconds`. Beat schedule built at worker import (`workers/celery_worker.py` → `build_celery_beat_schedule()`); **restart Celery workers + beat** after `PUT /config/app_config`. `scan_arbitrage` interval `0` disables the beat entry.

**Rate limits** (different precedence): `.env` defaults, then Redis `app_config` override per request (`core/rate_limiter.py`).

**Security keys** (`incoming_api_key`, `allowed_ips`, `allowed_origins`): always from `.env` at load; not persisted via PUT (`ENV_ONLY_TOP_LEVEL_KEYS` in `core/app_config_store.py`).

**Verify live config**: `GET /metrics/get_info`, `config_intervals_summary` on `GET /metrics/get_staleness` (`docs/METRICS.md`).

- **`core/`**: `app_config_loader`, `app_config_store`, `runtime_config`, `interval_config_snapshot`.

## API middleware (`main.py`)

Registration order (last added = outermost on request):

1. `CORSMiddleware` — `allowed_origins` from app config
2. `IPCheckMiddleware` — `allowed_ips` from app config
3. `GZipMiddleware` — compresses responses when `Accept-Encoding` includes `gzip` and body ≥ 1000 bytes

Setup function: `_configure_middleware()` (runs at import). No nginx gzip required for compose-prod or Dokku.

## OpenAPI / examples

- **`main_metadata.py`** (next to `main.py`): wires `responses=` examples for `get_underlying_overview_by_symbol` and `get_optionchain_by_symbol`; imports mappers after loading JSON (no circular import with `main`).

## Running locally

- Docker Compose stack: `compose.yaml` (Redis, single Celery worker with `--concurrency=4`, app with bind mount and `--reload`).
- Production bare-metal: `compose-prod.yaml` — three workers (`-Q arb|pipeline|queue`), `cpuset` across four CPUs, `./logs:/app/logs`, no source bind mount. Task routes in `core/celery/app.py`; per-worker logs via `CELERY_LOG_BASENAME`. HTTPS via nginx; gzip from app, not nginx.
- Dokku: `Procfile` web process = uvicorn; app gzip works without extra proxy config.
- Local: `pip install -r requirements.txt`, Redis up, Celery worker, optionally `uvicorn main:app --reload`.
