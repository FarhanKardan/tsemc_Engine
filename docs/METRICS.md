# Metrics (Cache Freshness / Staleness)

This repo maintains a **low-overhead** monitoring signal for “how far from real-time” the cache is.

Important: this is **staleness** (age of cached snapshots), not “price correctness”.

## Endpoints

- `GET /metrics/get_staleness`
  - Returns the latest metrics payload from Redis key `metrics:staleness`.
  - Also includes `config_intervals_summary`: a compact snapshot of interval/scheduling config (Celery Beat seconds, fetch default, `CONFIG_NO`, staleness thresholds, effective rate limits). Useful for one-stop debugging alongside staleness.
- `GET /metrics/get_info`
  - Returns a full read-only config snapshot (Celery Beat task intervals, fetch throttling, staleness thresholds, rate-limit env/effective values, `CONFIG_NO`, runtime flags).
  - `profile.reader_type`: reader node type from `app_config.reader_type` (non-empty trimmed string, or `null` if missing/invalid). Replaces the removed `GET /reader/metadata` endpoint.
  - Reflects the **API (aggregator) process** at request time. Effective intervals come from Redis/file `app_config`; legacy `.env` fallbacks apply only when the corresponding `app_config` keys are missing.

- `GET /utils/health`
  - Liveness probe (`{"status": true, "message": ""}`). Requires `api-token` (same as other utils routes). Replaces `GET /reader/health`.

- `GET /metrics/get_tsetmc_http`
  - Returns HTTP status-code histograms for the **last N** outbound TSETMC CDN requests (global window).
  - `total_requests`: lifetime count of every outbound TSETMC HTTP call since startup (all Celery workers + API), stored in Redis (not limited to the last N window).
  - `event_count` / `total_by_status` / `by_operation`: derived from the **last N** window only.
  - `total_by_status`: counts across all operations in that window.
  - `by_operation`: same counts split by client operation (`get_overview`, `get_orderbook`, `search_underlying`, `fetch_underlying`). Per-operation stats are derived from the global window, not separate per-op buffers.
  - `N` is set by `app_config.tsetmc_http_metrics_last_n` when present, else env `TSETMC_HTTP_METRICS_LAST_N` (default 100, clamped 10–10000).
  - `last_m` / `last_requests`: newest **M** request records from the same Redis window (independent of N). Each item is `{ url, status, op, ts, egress_ip, bind_fallback }` (newest first). `url` is the full request URL including query string when present; legacy events without `url` return `null`. `egress_ip` is set when egress rotation is enabled; `bind_fallback` is true when bind failed and the default session was used.
  - `by_egress_ip`: status histograms grouped by source label (`<ipv4>`, `default`, or `fallback`). See [`docs/EGRESS_IPS.md`](EGRESS_IPS.md).
  - `M` is set by `app_config.tsetmc_http_metrics_last_m` when present, else env `TSETMC_HTTP_METRICS_LAST_M` (default 50, clamped 0–1000). `M=0` yields an empty `last_requests` list.
  - `batch`: rolling stats for `process_queue` batches (dequeue through Redis merge/write):
    - `http_batch_seconds` per batch: wall time of `asyncio.gather` over unique HTTP fetches.
    - `process_queue_batch_seconds` per batch: full cycle from successful `pop_batch` through optional overview Redis write.
    - `last_y` / `last_batches`: newest **Y** batch records (newest first). Each item is `{ ts, http_batch_seconds, process_queue_batch_seconds, queue_items, unique_fetches, http_success_count }`.
    - `avg_http_batch_seconds` / `avg_process_queue_batch_seconds`: arithmetic mean over stored batches (`null` when none).
    - `batch_count`: number of batches included in the averages (≤ Y).
  - `Y` is set by `app_config.tsetmc_http_metrics_last_y` when present, else env `TSETMC_HTTP_METRICS_LAST_Y` (default 50, clamped 1–1000).

All metrics endpoints require the `api-token` header (same as other protected routes).

## Redis keys

- `metrics:tsetmc_http:events`
  - Redis LIST (newest first) of JSON events `{ "op", "status", "ts", "url", "egress_ip"?, "bind_fallback"? }`, trimmed to the configured last-N window.
  - Appended by `clients/tsetmc_client.py` on each `fetch_data` call (all Celery workers and the API process share this list).
- `metrics:tsetmc_http:total_requests`
  - Redis integer (INCR on each `fetch_data`). Monotonic cluster-wide total; resets when Redis data is cleared or Redis is recreated.
- `metrics:tsetmc_http:batches`
  - Redis LIST (newest first) of JSON batch events from `TsetmcService.process_queue()`, trimmed to the configured last-Y window.
- `metrics:staleness`
  - JSON payload updated by `services/tsetmc_service.py` during:
    - `process_queue()`
    - `check_for_orderbook_updates()`
    - `check_for_underlying_updates()`

## TSETMC HTTP responses (last N)

Configuration:

- `app_config.tsetmc_http_metrics_last_n`: primary source for the rolling window size (histograms).
- `.env` `TSETMC_HTTP_METRICS_LAST_N`: fallback when the app_config key is missing (default `100`).
- `app_config.tsetmc_http_metrics_last_m`: how many recent requests to include in `last_requests` (default `50`).
- `.env` `TSETMC_HTTP_METRICS_LAST_M`: fallback when the app_config key is missing (default `50`).
- `app_config.tsetmc_http_metrics_last_y`: how many recent `process_queue` batches to retain and average (default `50`).
- `.env` `TSETMC_HTTP_METRICS_LAST_Y`: fallback when the app_config key is missing (default `50`).

Status `0` means a non-HTTP failure (timeout, connection error, etc.) before a response status was available. Lowering `tsetmc_request_timeout_seconds` (or `TSETMC_REQUEST_TIMEOUT_SECONDS`) causes slow TSETMC responses to appear here as timeouts.

## Configuration (staleness)

Configured in `configs/app_config.json`:

- `metrics.staleness_thresholds_seconds`: list of thresholds (seconds)
  - Example: `[10, 30, 60, 300]`

Meaning:
- For each threshold \(T\), we compute: “how many cached items have age > \(T\) seconds”.

## Domains covered

The payload includes staleness stats for:

- `overview`, `orderbook_call`, `orderbook_put`, `underlying`
  - Based on `last_fetched_timestamp` (last successful TSETMC apply — polling / cache refresh age)
- `overview_changed`, `orderbook_call_changed`, `orderbook_put_changed`, `underlying_changed`
  - Based on `last_changed_timestamp` (last time market payload actually changed)
- `global`
  - `max_age_seconds` = max of all domain max ages (fetched and changed)

## Payload schema (high-level)

Each domain contains:
- `count_total`
- `count_valid_ts`
- `count_missing_ts`
- `avg_age_seconds`
- `max_age_seconds`
- `stale_over` (map: threshold_seconds → count)


