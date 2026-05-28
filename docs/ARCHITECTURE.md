# Architecture Overview (tsetmc)

This document is the **durable, high-level architecture reference** for this repo.

For strategy conventions and opportunity fields, see `docs/CONVENTIONS.md` and `docs/OPPORTUNITY_SCHEMA.md`. Strategy specs live in `docs/strategies/`.

## Components

- **FastAPI API**: `main.py`
  - Exposes cached data (overview + option chain), `/data/*` with `response_mode`, config API, scanner endpoints
- **TSETMC Client**: `clients/tsetmc_client.py`
  - Fetches overview + orderbooks from `cdn.tsetmc.com`
- **Cache + Queue Processing Service**: `services/tsetmc_service.py`
  - Maintains Redis-backed `overview` and `latest_optionchain`
  - Uses a shared Redis token bucket (`tsetmc:rate_limit`) plus `RedisQueueManager` (`tsetmc:queue`) to batch external calls across all Celery workers and the API
  - Enqueue dedupe: Redis SET `tsetmc:queue:pending` blocks duplicate logical jobs while queued or in `tsetmc:processing` (see `core/queue_dedupe.py`)
  - `process_queue` dedupes fetches within a batch, charges rate-limit tokens only after successful HTTP, and always acks items (including empty/failed responses)
- **Arbitrage Scanner (Celery)**: `services/arbitrage_scanner_service.py`
  - Scheduled Long Box scan via `solon_strategy.strategies.box.LongBoxStrategy`
  - Dispatches via `services/arb_opportunity_sink.py` → `services/reader_webhook_client.py` or JSONL logs
- **Strategy scanner (HTTP)**: `services/strategy_scanner_service.py`
  - `POST /scanner/scan` runs one registered strategy per request (`solon_strategy.default_registry`)
- **Strategy implementations**: `solon_strategy_framework` submodule (`solon_strategy.strategies.*`)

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
  - Pops up to `min(max_batch_size, available_tokens)` items; runs one HTTP fetch per dedupe key; `rate_limiter.consume(success_count)` after fetches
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

**Response compression**: `GZipMiddleware` in `main.py` compresses JSON (and other compressible types) when the client sends `Accept-Encoding: gzip` and the response body is at least 1000 bytes (`compresslevel=6`). Works behind compose-prod nginx and Dokku (upstream `Content-Encoding: gzip` is passed through; no double compression). Custom HTTP clients must send `Accept-Encoding: gzip` to receive compressed bodies.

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
- **`tsetmc:queue`**: main work queue (LIST)
- **`tsetmc:processing`**: in-flight items moved via `RPOPLPUSH` (LIST)
- **`tsetmc:queue:pending`**: dedupe keys for enqueue (SET); cleared on ack via `remove_from_processing`
- **`tsetmc:rate_limit`**: shared token-bucket state (HASH)

If a worker crashes after pop but before ack, the pending dedupe key remains until manual `SREM` on `tsetmc:queue:pending` (or a future reaper).

## Redis data shapes

### `latest_optionchain` (nested option chain)

Served by `GET /overview/get_optionchain` (and `/data/*` with `response_mode`). Built by `services/tsetmc_service.py:update_optionchain` using `utils/instrument_utils.py:get_info_for_optionchain_item`.

Redis stores all expiries. `GET /data/get_optionchain` and `GET /data/get_optionchain_by_symbol` accept `include_expireds` (default `false`) to omit expired expiry buckets at read time (`utils/instrument_utils.py`). The Celery Long Box arb scanner always skips expired expiries when scanning.

- Top-level: **underlying symbol** (e.g. `"اهرم"`)
- Second-level: **expiry date** (e.g. `"20251217"`, from overview `endDate`)
- Third-level: **strike price** as **string key** (e.g. `"13000"`)
- Value per strike:
  - `strike_price` (int)
  - `puts_contract_name`, `calls_contract_name` (str)
  - `put_orderbook`, `call_orderbook` (raw TSETMC BestLimits + timestamps)
  - `puts_sell_price` / `puts_buy_price`, `calls_sell_price` / `calls_buy_price` (overview top-of-book)

### Orderbook (TSETMC BestLimits)

Raw response from `GET http://cdn.tsetmc.com/api/BestLimits/{insCode}`:

- `bestLimits`: list of levels (top-of-book is index 0)
  - Bid (buyer): `pMeDem` price, `qTitMeDem` volume
  - Ask (seller): `pMeOf` price, `qTitMeOf` volume

### `overview` (option market watch)

From `GET http://cdn.tsetmc.com/api/Instrument/GetInstrumentOptionMarketWatch/{0|1|2}`, stored by `TsetmcService.process_queue`. Notable fields per row:

- `lval30_UA` (underlying name), `endDate`, `remainedDay`, `strikePrice`
- `lVal18AFC_P` / `lVal18AFC_C` (contract names)
- `pMeDem_P`, `pMeOf_P`, `pMeDem_C`, `pMeOf_C` (option best bid/ask)
- `insCode_P`, `insCode_C`

## Strategy integration

Two scan paths share `solon_strategy` but differ in orchestration:

1. **HTTP scanner** (`StrategyScannerService`): loads `latest_optionchain`, overview, and underlying from Redis via `TsetmcService`; maps with `adapters/tsetmc/strategy_inputs.py`; runs registry strategies; returns `Opportunity` list.
2. **Celery Long Box arb** (`ArbitrageScannerService`): fetches per-expiry chains via `OptionChainFetcher`, maps to `ExpirySlice`, runs `LongBoxStrategy`, dispatches best opportunity via webhook/JSONL.

Prefer operating on **`latest_optionchain`** (and adapters) for new work rather than per-strategy normalizers.

## Scanning & Alerts (Long Box Celery flow)

Implemented in `services/arbitrage_scanner_service.py` with dispatch in `services/arb_opportunity_sink.py`:

- Celery task `tasks.scan_arbitrage` runs on beat interval `app_config.scheduling.celery_beat.scan_arbitrage` (legacy env `SCAN_ARBITRAGE_TASK_INTERVAL` if that key is missing; omitted from beat when interval `<= 0`)
- Fetches overview and groups by symbol/expiry
- For each expiry: fetches strike orderbooks, runs `LongBoxStrategy` via framework adapters
- If best opportunity is profitable:
  - **POST** to `READER_WEBHOOK_URL` when URL and `READER_WEBHOOK_BEARER_SECRET` are set (`services/reader_webhook_client.py`; payload includes `source_reader: tsetmc`)
  - Otherwise (or when `ARB_MIRROR_TO_LOGS=true`) writes one JSON line per detection under `logs/arb_opportunities/*.jsonl`
  - Redis dedupe prevents repeat dispatch for the same symbol/expiry/strikes
- FastAPI: `DELETE /arbitrage/logs`, `GET /arbitrage/logs/download` (zip of JSONL files)

## Canonical Option Chain (for strategy work)

The canonical option chain is the output of:

- `services/tsetmc_service.py:update_optionchain`
- `utils/instrument_utils.py:get_info_for_optionchain_item`

And is served by:

- `GET /overview/get_optionchain` (and related `/data/*` routes)

This is the **recommended input** for framework strategies and the HTTP scanner.
