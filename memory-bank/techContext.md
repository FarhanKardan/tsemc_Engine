# Tech Context

## Stack

| Layer | Choice |
|-------|--------|
| Runtime | Python 3.12+ (`README`) |
| API | FastAPI (`main.py`), Uvicorn |
| Async HTTP | aiohttp (`clients/tsetmc_client.py`) |
| Cache / broker | Redis (queues, caches, dedupe); Celery (`celery_worker.py`) |
| Validation / models | Pydantic v2 (`models/api/scanner.py`, `solon_strategy.generic_reader` in framework package) |
| Tests | pytest, pytest-asyncio (`tests/test_reader_response_mappers.py` for data DTO mappers) |

## Dependencies

Pinned in `requirements.txt` (FastAPI 0.110.x, Celery 5.3.x, Redis 5.0.x, etc.).

## Configuration

- **`configs/app_config.json`**: allowed IPs/origins, API key, reader type, **`allowed_stocks_by_config_no`**, commissions, **`metrics.staleness_thresholds_seconds`**, per-stock fetch intervals (`stocks_configs` / backups).
- **`core/`**: config loaders and shared utilities (paths may vary; README references `core/configurations.py`).

## OpenAPI / examples

- **`main_metadata.py`** (next to `main.py`): wires `responses=` examples for `get_underlying_overview_by_symbol` and `get_optionchain_by_symbol`; imports mappers after loading JSON (no circular import with `main`).

## Running locally

- Docker Compose stack: `compose.yaml` (Redis, worker, app as documented in README).
- Local: `pip install -r requirements.txt`, Redis up, Celery worker, optionally `uvicorn main:app --reload`.

## Planning CLI

`python -m task_app` manages JSON-backed tasks; exports to `planning/PLAN.md`.
