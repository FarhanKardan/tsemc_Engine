# Architecture Overview (tsetmc)

This document is the **durable, high-level architecture reference** for this repo.

For deeper schema notes and strategy integration details, also see `planning/CONTEXT.md`.

## Components

- **FastAPI API**: `main.py`
  - Exposes cached data (overview + option chain) and triggers queue processing
- **TSETMC Client**: `clients/tsetmc_client.py`
  - Fetches overview + orderbooks from `cdn.tsetmc.com`
- **Cache + Queue Processing Service**: `services/tsetmc_service.py`
  - Maintains Redis-backed `overview` and `latest_optionchain`
  - Uses a shared Redis token bucket (`tsetmc:rate_limit`) plus `RedisQueueManager` (`tsetmc:queue`) to batch external calls across all Celery workers and the API
- **Arbitrage Scanner Service (current)**: `services/arbitrage_scanner_service.py`
  - Currently runs `LongBoxStrategy` and sends alerts + writes CSV
- **Strategies**: `strategies/`
  - Current implemented: `strategies/long_box.py`
- **Telegram Alerting**: `telegram_handler/telegram_sender.py`
  - Formats + sends messages (MarkdownV2 escaping)

## Data Flow (Overview → Orderbook → Option Chain)

1) **Trigger overview update** (API)
- `GET /overview/update` enqueues an OVERVIEW item

2) **Process queue**
- `GET /utils/process_queue` calls `TsetmcService.process_queue()`
- This fetches overview items and writes them into Redis key: **`overview`**

3) **Trigger orderbook updates**
- `GET /orderbook/update` calls `TsetmcService.check_for_orderbook_updates()`
- It enqueues ORDERBOOK fetches for allowed instruments and respects rate-limits

4) **Process queue again**
- `GET /utils/process_queue` fetches orderbooks and merges into `overview`
- Then `TsetmcService.update_optionchain()` builds **`latest_optionchain`** and stores it in Redis

## Data Flow (Underlying Discovery → Underlying Overview)

Some strategies (e.g., `CONVERSION`, strike constraints like \(K_p < S_0 < K_c\)) need a more direct **underlying snapshot**.

The repo supports an underlying pipeline:

1) **Search underlying insCode**
- `TsetmcClient.search_underlying(symbol)` resolves a raw symbol (e.g., `"اهرم"`) to an `insCode`
- Queued via `QueueTypeENUM.SEARCH_UNDERLYING`

2) **Fetch underlying closingPriceInfo**
- `TsetmcClient.fetch_underlying(insCode)` fetches `ClosingPrice/GetClosingPriceInfo/{insCode}`
- Queued via `QueueTypeENUM.FETCH_UNDERLYING`

3) **Persist**
- Results are cached in Redis key: **`underlying_overview`** (canonical key is `insCode`)
- A symbol→insCode mapping is cached in Redis key: **`underlying_symbol_to_inscode`**

## API Endpoints (Primary)

- **`GET /overview/get_overview`**
  - Returns Redis key: `overview`
- **`GET /overview/get_optionchain`**
  - Returns Redis key: `latest_optionchain`
- **`GET /overview/get_underlying_overview`**
  - Returns Redis key: `underlying_overview`
- **`GET /overview/get_underlying_overview_by_symbol`**
  - Returns a single underlying snapshot by raw symbol name (resolved internally to `insCode`)
- **`GET /overview/update`**
  - Enqueue overview refresh
- **`GET /orderbook/update`**
  - Enqueue orderbook refreshes
- **`GET /utils/process_queue`**
  - Processes queued tasks (overview/orderbook) and updates Redis
- **`GET /utils/get_rate_limit`**
  - Returns shared token-bucket status (`tsetmc:rate_limit`) and Redis queue depth

- **`POST /scanner/scan`**
  - Runs one strategy scan for a symbol and returns opportunities (per-strategy; no merging)
- **`GET /scanner/get_available_strategies`**
  - Lists supported `StrategyType` values registered in the app
- **`GET /metrics/get_staleness`**
  - Returns cache freshness metrics from Redis key `metrics:staleness`, plus `config_intervals_summary` (compact interval/config debug snapshot)
- **`GET /metrics/get_tsetmc_http`**
  - Returns HTTP status histograms for the last N TSETMC CDN requests plus cluster-wide `total_requests` (Redis keys `metrics:tsetmc_http:events`, `metrics:tsetmc_http:total_requests`); see `docs/METRICS.md`
- **`GET /metrics/get_info`**
  - Full interval and scheduling config snapshot for production verification (see `docs/METRICS.md`)
- **`GET /config/app_config`**
  - Effective operational config from Redis (or file bootstrap). `incoming_api_key` is redacted.
- **`PUT /config/app_config`**
  - Full replace of operational config: validates allowlisted keys, writes Redis `app_config` and `configs/app_config.json`.

## Configuration layers

| Layer | Examples | Runtime API |
|-------|----------|-------------|
| `.env` | `REDIS_URL`, `CELERY_RESULT_BACKEND`, `READER_WEBHOOK_*`, `DEBUG` | No |
| `configs/app_config.json` + Redis `app_config` | stocks, arb, commissions, rate limits, `scheduling`, `sort_by` | Yes (`GET`/`PUT /config/app_config`) |

**Precedence** for operational keys: Redis `app_config` (after PUT) → JSON file at bootstrap → legacy `.env` fallbacks (`CONFIG_NO`, `FETCH_INTERVAL_SECONDS`, etc.).

**Celery beat**: intervals are read from `app_config.scheduling.celery_beat` (or env fallback) when the worker process starts. After `PUT /config/app_config`, **restart Celery workers** for beat schedule changes to apply.

**CORS / IP middleware**: `allowed_ips` and `allowed_origins` are loaded from file at API startup; changes via PUT require an API restart to affect middleware.

## Redis Keys (Important)

- **`app_config`**: operational configuration (allowed stocks, scheduling, rate limits, etc.)
- **`app_config:version`**: timestamp written on each successful PUT
- **`overview`**: merged overview + embedded orderbooks + timestamps
- **`latest_optionchain`**: canonical nested option chain used by the app/API
- **`underlying_overview`**: underlying snapshots keyed by `insCode` (contains `closingPriceInfo` payload)
- **`underlying_symbol_to_inscode`**: raw symbol → `insCode` mapping used to query `underlying_overview`
- **`average_orderbook_update_interval_seconds`**: monitoring metric
- **`average_underlying_update_interval_seconds`**: monitoring metric
- **`metrics:staleness`**: cache freshness metrics (overview/orderbooks/underlying); see `docs/METRICS.md`
- **`metrics:tsetmc_http:events`**: rolling list of recent TSETMC HTTP outcomes (status per operation); see `docs/METRICS.md`
- **`sent_opp:*`**: dedupe keys for arb dispatch (Redis, ~30 minutes)

## Scanning & Alerts (Current Long Box Flow)

The current arbitrage scan is implemented in `services/arbitrage_scanner_service.py` with dispatch in `services/arb_opportunity_sink.py`:

- Celery task `tasks.scan_arbitrage` runs on beat interval `SCAN_ARBITRAGE_TASK_INTERVAL` (omitted from beat when `<= 0`)
- Fetches overview (directly via client) and groups by symbol/expiry
- For each expiry:
  - Fetches strike orderbooks via `services/option_chain_service.py:OptionChainFetcher`
  - Normalizes the chain to match `strategies/long_box.py` input expectations
  - If best opportunity is profitable:
    - **POST** to `READER_WEBHOOK_URL` when URL and `READER_WEBHOOK_BEARER_SECRET` are set (reader-shaped JSON + `source_reader: tsetmc`)
    - Otherwise (or when `ARB_MIRROR_TO_LOGS=true`) writes one JSON line per detection under `logs/arb_opportunities/*.jsonl`
    - Redis dedupe prevents repeat dispatch for the same symbol/expiry/strikes
- FastAPI: `DELETE /arbitrage/logs`, `GET /arbitrage/logs/download` (zip of JSONL files)

## Canonical Option Chain Shape (for Strategy Work)

The canonical option chain is the output of:
- `services/tsetmc_service.py:update_optionchain`
- `utils/instrument_utils.py:get_info_for_optionchain_item`

And is served by:
- `GET /overview/get_optionchain`

This is the **recommended input** for implementing upcoming strategies.


