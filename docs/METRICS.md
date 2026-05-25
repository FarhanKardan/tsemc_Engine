# Metrics (Cache Freshness / Staleness)

This repo maintains a **low-overhead** monitoring signal for “how far from real-time” the cache is.

Important: this is **staleness** (age of cached snapshots), not “price correctness”.

## Endpoints

- `GET /metrics/get_staleness`
  - Returns the latest metrics payload from Redis key `metrics:staleness`.
  - Also includes `config_intervals_summary`: a compact snapshot of interval/scheduling config (Celery Beat seconds, fetch default, `CONFIG_NO`, staleness thresholds, effective rate limits). Useful for one-stop debugging alongside staleness.
- `GET /metrics/get_info`
  - Returns a full read-only config snapshot (Celery Beat task intervals, fetch throttling, staleness thresholds, rate-limit env/effective values, `CONFIG_NO`, runtime flags).
  - Reflects the **API (aggregator) process** environment at request time. In Docker Compose, `celery_beat` uses the same `env_file`; ensure production deploys keep those env vars aligned across containers.

Both metrics endpoints require the `api-token` header (same as other protected routes).

## Redis key

- `metrics:staleness`
  - JSON payload updated by `services/tsetmc_service.py` during:
    - `process_queue()`
    - `check_for_orderbook_updates()`
    - `check_for_underlying_updates()`

## Configuration

Configured in `configs/app_config.json`:

- `metrics.staleness_thresholds_seconds`: list of thresholds (seconds)
  - Example: `[10, 30, 60, 300]`

Meaning:
- For each threshold \(T\), we compute: “how many cached items have age > \(T\) seconds”.

## Domains covered

The payload includes staleness stats for:

- `overview`
  - Based on `overview[...].last_update_timestamp`
- `orderbook_call`
  - Based on `overview[...].call_orderbook.last_update_timestamp`
- `orderbook_put`
  - Based on `overview[...].put_orderbook.last_update_timestamp`
- `underlying`
  - Based on `underlying_overview[insCode].last_update_timestamp`
- `global`
  - `max_age_seconds` = max of domain max ages

## Payload schema (high-level)

Each domain contains:
- `count_total`
- `count_valid_ts`
- `count_missing_ts`
- `avg_age_seconds`
- `max_age_seconds`
- `stale_over` (map: threshold_seconds → count)


