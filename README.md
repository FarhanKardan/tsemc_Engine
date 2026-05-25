# TSETMC Engine

A high-performance arbitrage scanner and data aggregator for the Tehran Stock Exchange (TSETMC), built with Python, FastAPI, Celery, and Redis.

## Features

- **Arbitrage Scanning**: Automatically detects "Long Box" arbitrage opportunities in option contracts.
- **Real-time Alerts**: Sends profitable opportunities to a Telegram channel via a bot.
- **Deduplication**: Prevents spamming by caching sent opportunities for 30 minutes.
- **Data Aggregation**: Fetches and caches Market Overview and Orderbook data.
- **Scalable Architecture**: Uses Celery for background tasks and Redis for caching and message brokerage.

## Docs

- `docs/ARCHITECTURE.md`: durable architecture + data-flow overview
- `docs/METRICS.md`: cache freshness/staleness metrics (and `/metrics/get_staleness`)
- `docs/CONVENTIONS.md`: confirmed conventions/constants (pricing side, contract size, YTM day-count, etc.)
- `docs/OPPORTUNITY_SCHEMA.md`: unified opportunity output schema (fields/types/legs)
- `docs/STRATEGY_FRAMEWORK_MODELS.md`: planning doc for internal models (Leg/Position → Opportunity)
- `docs/STRATEGY_FRAMEWORK_PRICING.md`: planning doc for pricing/liquidity helpers (BestLimits extraction)
- `docs/STRATEGY_FRAMEWORK_INTERFACE.md`: planning doc for strategy interface contract (strategies return all opps)
- `docs/STRATEGY_FRAMEWORK_SCANNER.md`: planning doc for scanner orchestration (filter/sort/top‑N)
- `planning/CONTEXT.md`: deeper context snapshot (schemas, integration details)
- `planning/PLAN.md`: exported planning/tasks for upcoming option strategies (generated from `task_app`)
- `planning/STATUS.md`: **planning progress summary** (completed vs remaining strategy specs)

## Project Structure

```
.
├── celery_worker.py        # Celery application and task definitions
├── main.py                 # FastAPI application entry point
├── clients/                # TSETMC API clients
├── services/               # Business logic services (TsetmcService, OptionChainService)
├── strategies/             # Arbitrage strategies (LongBox)
├── models/                 # Data models and enums
├── core/                   # Core utilities (Config, Logger, Redis)
├── telegram_handler/       # Telegram bot integration
├── tests/                  # Unit tests
└── ...
```

## Setup & Running

### Prerequisites

- Docker & Docker Compose
- Python 3.12+ (for local development)

### Environment Variables

Create a `.env` file or ensure the following environment variables are set (see `configs/app_config.json` or `core/configurations.py` for defaults):

- `REDIS_URL`: URL for Redis connection (e.g., `redis://localhost:6379/0`)
- `TELEGRAM_BOT_TOKEN`: Token for the Telegram bot
- `TELEGRAM_CHAT_ID`: Chat ID to send alerts to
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

### Local Development

1.  **Install Dependencies** (from the parent `solon/` directory with the sibling framework, or after `git submodule update --init` use `requirements-docker.txt`):
    ```bash
    pip install -r requirements.txt
    ```

2.  **Start Redis:**
    ```bash
    docker-compose up -d redis
    ```

3.  **Run Celery Worker:**
    ```bash
    celery -A celery_worker worker --loglevel=info -B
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

