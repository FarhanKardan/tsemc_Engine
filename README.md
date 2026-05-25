# TSETMC Engine

A high-performance arbitrage scanner and data aggregator for the Tehran Stock Exchange (TSETMC), built with Python, FastAPI, Celery, and Redis.

## Features

- **Arbitrage Scanning**: Celery-scheduled Long Box scan via `solon_strategy_framework`
- **Multi-strategy HTTP scanner**: `POST /scanner/scan` with registry-backed strategies
- **Reader webhook alerts**: POST profitable arb opportunities to core_backend (or JSONL fallback)
- **Deduplication**: Prevents repeat dispatch via Redis `sent_opp:*` keys (~30 minutes)
- **Data Aggregation**: Fetches and caches market overview and orderbook data
- **Scalable Architecture**: Celery workers and Redis for caching and queues

## Docs

- `docs/ARCHITECTURE.md`: architecture, Redis keys, data shapes, data-flow overview
- `docs/METRICS.md`: cache freshness/staleness metrics (and `/metrics/get_staleness`)
- `docs/CONVENTIONS.md`: confirmed conventions/constants (pricing side, contract size, YTM day-count, etc.)
- `docs/OPPORTUNITY_SCHEMA.md`: unified opportunity output schema (fields/types/legs)
- `docs/strategies/`: implementation-ready strategy specifications (15 confirmed specs)
- `docs/STRATEGY_FRAMEWORK_*.md`: framework design notes (models, pricing, interface, scanner)

## Project Structure

```
.
├── main.py                      # FastAPI application entry point
├── workers/celery_worker.py     # Celery app and beat tasks
├── clients/                     # TSETMC API clients
├── services/                    # TsetmcService, scanners, arb sink, webhook client
├── solon_strategy_framework/    # Strategy package (git submodule)
├── adapters/tsetmc/             # TSETMC → framework input mapping
├── core/                        # Config, logger, Redis
├── configs/app_config.json      # Operational tunables
├── tests/                       # Unit tests
└── ...
```

## Setup & Running

### Prerequisites

- Docker & Docker Compose
- Python 3.12+ (for local development)

### Environment Variables

Create a `.env` file or ensure the following environment variables are set (see `configs/app_config.json` for operational defaults):

- `REDIS_URL`: URL for Redis connection (e.g., `redis://localhost:6379/0`)
- `SCAN_ARBITRAGE_TASK_INTERVAL`: Celery beat interval for Long Box arb scan (seconds); **`0` disables** the task
- `READER_WEBHOOK_URL` / `READER_WEBHOOK_BEARER_SECRET`: Optional full URL and Bearer token for core_backend ingress `POST /internal/readers/arbitrage/` (must match backend `READER_WEBHOOK_BEARER_SECRET`)
- `ARB_MIRROR_TO_LOGS`: If `true`, write `logs/arb_opportunities/*.jsonl` even when the webhook URL is set; if URL/token are unset, JSONL logging is always used

**Arb log APIs** (require `api-token` header matching `incoming_api_key` in `app_config`):

- `DELETE /arbitrage/logs` — remove all local arb JSONL files
- `GET /arbitrage/logs/download` — zip all `logs/arb_opportunities/*.jsonl`

### Using Docker Compose

The strategy framework is included as a git submodule (`solon_strategy_framework`). After cloning this repo, initialize it:

```bash
git submodule update --init --recursive
```

To run the entire stack (Redis, Worker, Web App):

```bash
docker compose up -d --build
```

Docker installs dependencies from `requirements-docker.txt` (editable `./solon_strategy_framework`). Local development from the `solon/` monorepo can keep using `requirements.txt` with `-e ../solon_strategy_framework`.

### Production Docker Compose (bare-metal)

For a Linux VPS with four CPUs, use [`compose-prod.yaml`](compose-prod.yaml). It runs three Celery workers on dedicated queues (`arb`, `pipeline`, `queue`), pins services with `cpuset`, mounts host `logs/` into containers, and does not bind-mount source (no `--reload`).

```bash
mkdir -p logs/arb_opportunities
docker compose -f compose-prod.yaml up -d --build
```

| Service | Celery queue / role | CPU |
|---------|---------------------|-----|
| `aggregator_node` | FastAPI | 0 (shared with arb) |
| `celery_worker_arb` | `scan_arbitrage` | 0 |
| `celery_worker_pipeline` | `update_overview`, `update_orderbook` | 1 |
| `celery_worker_queue` | `process_queue` | 2 |
| `redis`, `celery_beat` | broker + scheduler | 3 |

Per-worker JSONL logs: `logs/celery_arb.log.jsonl`, `logs/celery_pipeline.log.jsonl`, `logs/celery_queue.log.jsonl`. Set `DEBUG=false` in `.env` or via compose `environment` for production logging.

### Local Development

1.  **Install Dependencies** (from the parent `solon/` directory with the sibling framework, or after `git submodule update --init` use `requirements-docker.txt`):
    ```bash
    pip install -r requirements.txt
    ```

2.  **Start Redis:**
    ```bash
    docker compose up -d redis
    ```

3.  **Run Celery Worker:**
    ```bash
    celery -A workers.celery_worker.celery_app worker --loglevel=info -B
    ```

4.  **Run FastAPI App (Optional):**
    ```bash
    uvicorn main:app --reload
    ```

## Testing

Run unit tests with pytest:

```bash
pytest tests/
```
