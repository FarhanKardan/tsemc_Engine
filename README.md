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

- `docs/ARCHITECTURE.md`: architecture, Redis keys, data shapes, data-flow overview; **configuration layers & precedence** (see Configuration layers)
- `docs/METRICS.md`: cache freshness/staleness metrics (`/metrics/get_staleness`, `/metrics/get_info` for live config snapshots)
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

### Configuration

Operational tunables (intervals, stocks, rate limits, commissions) live in **`configs/app_config.json`** and optionally Redis after `PUT /config/app_config`. Infrastructure and secrets stay in **`.env`**. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#configuration-layers) for the full layer model.

#### Infrastructure environment variables (`.env`)

Create a `.env` file (see [.env](.env) for a minimal template):

- `REDIS_URL`, `CELERY_RESULT_BACKEND`: Redis broker and Celery result backend
- `DEBUG`, `TEST_Mode`, `LOGGER_NAME`: logging and test behavior
- `CELERY_LOG_BASENAME`: per-worker log file basename (production compose sets this per service)
- `INCOMING_API_KEY`, `ALLOWED_IPS`, `ALLOWED_ORIGINS`: security (injected at load; not persisted in `app_config.json`)
- `READER_WEBHOOK_URL` / `READER_WEBHOOK_BEARER_SECRET`: optional full URL and Bearer token for core_backend ingress `POST /internal/readers/arbitrage/` (must match backend `READER_WEBHOOK_BEARER_SECRET`)
- `ARB_MIRROR_TO_LOGS`: if `true`, write `logs/arb_opportunities/*.jsonl` even when the webhook URL is set; if URL/token are unset, JSONL logging is always used
- `APP_CONFIG_PATH`: optional override path to the JSON config file (default: `configs/app_config.json`)

#### Operational app_config

| Source | Role |
|--------|------|
| [configs/app_config.json](configs/app_config.json) | Bootstrap file on disk |
| Redis key `app_config` | Runtime effective config after `PUT /config/app_config` |
| `GET` / `PUT /config/app_config` | Read or replace operational config (`api-token` header = `incoming_api_key`) |

Large JSON responses are **gzip-compressed** when the client sends `Accept-Encoding: gzip` (built-in middleware in `main.py`; default threshold 1000 bytes). Browsers and `curl --compressed` do this automatically; custom clients should set the header to save bandwidth on `/data/*` and `/scanner/scan`.

**Precedence** for most operational keys: Redis `app_config` (after PUT) → JSON file at bootstrap → legacy `.env` fallbacks (only when the corresponding `app_config` key is missing).

| Setting | Primary | Fallback |
|---------|---------|----------|
| Celery beat intervals | `scheduling.celery_beat.<beat_key>` | `UPDATE_OVERVIEW_TASK_INTERVAL`, `UPDATE_ORDERBOOK_TASK_INTERVAL`, `PROCESS_QUEUE_TASK_INTERVAL`, `SCAN_ARBITRAGE_TASK_INTERVAL` |
| Default fetch throttle | `scheduling.fetch_default_seconds` | `FETCH_INTERVAL_SECONDS` |
| Tier fetch throttle (A/B/C) | `scheduling.fetch_seconds_by_tier` + `{symbol, tier}` in allowed lists | — |
| Per-symbol fetch override | `stocks_configs` / `app_configs` → `fetch_interval_seconds` | — (wins over tier) |
| Profile / allowed stocks | `config_no` + `allowed_stocks_by_config_no` | `CONFIG_NO`, `ALLOWED_STOCKS` (bootstrap in loader) |
| Arb symbols | `arb_underlyings` | `ARB_UNDERLYINGS` |
| Sort | `sort_by` | `SORT_BY` |
| Rate limits | Redis `app_config` keys at request time | `.env` defaults first, then Redis override (see `core/rate_limiter.py` — different precedence than scheduling) |
| HTTP concurrency cap | `max_concurrent_http` | `MAX_CONCURRENT_HTTP` (default 50; shared `aiohttp` session in `TsetmcClient`) |
| TSETMC request timeout | `tsetmc_request_timeout_seconds` | `TSETMC_REQUEST_TIMEOUT_SECONDS` (default 60; total per-request timeout for `cdn.tsetmc.com` in `TsetmcClient`) |
| Egress IP rotation | `egress_ips` | `EGRESS_IPS` (comma-separated); empty = disabled. Scales rate limit × N; requires host network when enabled — see [`docs/EGRESS_IPS.md`](docs/EGRESS_IPS.md) |
| Commissions | `commission_defaults` / `commissions_by_symbol` | `DEFAULT_*_COMMISSION_PCT` env vars |
| HTTP metrics window | `tsetmc_http_metrics_last_n` | `TSETMC_HTTP_METRICS_LAST_N` |
| HTTP metrics recent URLs | `tsetmc_http_metrics_last_m` | `TSETMC_HTTP_METRICS_LAST_M` |
| HTTP metrics recent batches | `tsetmc_http_metrics_last_y` | `TSETMC_HTTP_METRICS_LAST_Y` |
| Staleness buckets | `metrics.staleness_thresholds_seconds` | — |
| Market hours gating | `market_hours.enforce` + schedule fields | — (omit section = no gating) |

Example scheduling block (full file: [configs/app_config.json](configs/app_config.json)):

```json
"scheduling": {
  "fetch_default_seconds": 1,
  "celery_beat": {
    "update_overview": 1,
    "update_orderbook": 1,
    "process_queue": 1,
    "scan_arbitrage": 20
  }
}
```

- `scheduling.celery_beat.scan_arbitrage` set to **`0` disables** the arb beat task (omitted from the schedule).
- Beat schedule is built at **worker import** (`workers/celery_worker.py` → `build_celery_beat_schedule()`). After `PUT /config/app_config`, **restart Celery workers and beat** for interval changes to apply.
- **`market_hours`**: when `enforce` is `true`, Celery tasks skip TSETMC polling outside configured hours (`timezone`, `start`, `end`, `excluded_weekdays`). If Redis `overview` is missing or empty (e.g. after restart), `update_overview`, `update_orderbook`, and `process_queue` still run once to bootstrap stale data for consumers. `scan_arbitrage` stays gated. Manual `/utils/*` endpoints always bypass market-hours gating. Hours are read from Redis at **each task tick** (no worker restart needed for schedule changes). Omit `market_hours` or set `enforce: false` for always-on polling.
- `allowed_ips`, `allowed_origins`, and `incoming_api_key` cannot be persisted via PUT; they come from `.env` at load. CORS/IP middleware may require an API restart after env changes.
- **Verify** effective config: `GET /metrics/get_info` (full snapshot) or `config_intervals_summary` on `GET /metrics/get_staleness` — see [docs/METRICS.md](docs/METRICS.md).

#### Legacy environment fallbacks

Use `.env` only when the matching `app_config` field is absent (e.g. before first deploy or during migration). Canonical Celery beat env names are defined in `core/runtime_config.py` (`CELERY_BEAT_ENV_VARS`). Fields named `env_var` in debug snapshots (`core/interval_config_snapshot.py`) are labels for operators, not the runtime read path.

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

For a Linux VPS with four CPUs, use [`compose-prod.yaml`](compose-prod.yaml). It runs three Celery workers on dedicated queues (`arb`, `pipeline`, `queue`), pins services with `cpuset`, mounts host `logs/` into containers, and does not bind-mount source (no `--reload`). HTTPS is terminated by **nginx** on ports 80/443; FastAPI is only reachable inside the compose network.

```bash
mkdir -p logs/arb_opportunities certs/node1.rclabs.ir
# Place fullchain.pem + privkey.pem in certs/node1.rclabs.ir/ before first start (see TLS below)
docker compose -f compose-prod.yaml up -d --build
```

| Service | Celery queue / role | CPU |
|---------|---------------------|-----|
| `aggregator_node` | FastAPI (internal :8000) | 0 (shared with arb) |
| `nginx` | TLS reverse proxy → API | — |
| `celery_worker_arb` | `scan_arbitrage` | 0 |
| `celery_worker_pipeline` | `update_overview`, `update_orderbook` | 1 |
| `celery_worker_queue` | `process_queue` | 2 |
| `redis`, `celery_beat` | broker + scheduler | 3 |

Per-worker JSONL logs: `logs/celery_arb.log.jsonl`, `logs/celery_pipeline.log.jsonl`, `logs/celery_queue.log.jsonl`. Set `DEBUG=false` in `.env` or via compose `environment` for production logging.

Public URL: `https://node1.rclabs.ir` (configure DNS to point at the VPS).

#### TLS on an air-gapped VPS (offline Let's Encrypt)

The VPS does not need outbound internet. Issue and renew certificates on a machine with Docker and internet, then copy PEMs into `certs/`.

1. **One-time setup (local machine)** — see **[`scripts/certs/README.md`](scripts/certs/README.md)** for the full walkthrough.  
   - Copy [`.env.certs.example`](.env.certs.example) → `.env.certs` (do not commit).  
   - Create `secrets/dns-credentials.ini` for your DNS provider (see comments in `.env.certs.example` and [certbot DNS plugin docs](https://eff-certbot.readthedocs.io/en/stable/using.html#dns-plugins)).

2. **Issue certificate** (repo root):

   ```bash
   ./scripts/certs/issue.sh
   ```

   Windows: `.\scripts\certs\issue.ps1`

   Outputs: `certs/node1.rclabs.ir/fullchain.pem` and `privkey.pem`. Certbot state is kept in `certbot-config/` (gitignored).

3. **Deploy to VPS**

   ```bash
   rsync -av certs/ USER@VPS:/path/to/iran_tsetmc_reader/certs/
   ```

   Then start or restart production compose on the VPS.

4. **Renew** (~every 60–90 days, local machine only)

   ```bash
   ./scripts/certs/renew.sh
   rsync -av certs/ USER@VPS:/path/to/iran_tsetmc_reader/certs/
   docker compose -f compose-prod.yaml restart nginx   # on VPS
   ```

See [`certs/README.md`](certs/README.md) for the operator checklist.

**CORS after HTTPS:** set `ALLOWED_ORIGINS=https://node1.rclabs.ir` (and any other frontend origins) in the VPS `.env`, then restart the stack so FastAPI picks up the change.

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

Config precedence (including env fallback when `scheduling` is absent) is covered in [tests/test_interval_config_snapshot.py](tests/test_interval_config_snapshot.py).
