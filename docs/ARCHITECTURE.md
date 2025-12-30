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
  - Uses a rate limiter + Redis queue manager to batch external calls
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

## API Endpoints (Primary)

- **`GET /overview/get_overview`**
  - Returns Redis key: `overview`
- **`GET /overview/get_optionchain`**
  - Returns Redis key: `latest_optionchain`
- **`GET /overview/update`**
  - Enqueue overview refresh
- **`GET /orderbook/update`**
  - Enqueue orderbook refreshes
- **`GET /utils/process_queue`**
  - Processes queued tasks (overview/orderbook) and updates Redis

## Redis Keys (Important)

- **`app_config`**: configuration (allowed stocks, per-stock settings, etc.)
- **`overview`**: merged overview + embedded orderbooks + timestamps
- **`latest_optionchain`**: canonical nested option chain used by the app/API
- **`average_orderbook_update_interval_seconds`**: monitoring metric
- **`sent_opp:*`**: dedupe keys for Telegram alerts (used by scanner)

## Scanning & Alerts (Current Long Box Flow)

The current arbitrage scan is implemented in `services/arbitrage_scanner_service.py`:

- Fetches overview (directly via client) and groups by symbol/expiry
- For each expiry:
  - Fetches strike orderbooks via `services/option_chain_service.py:OptionChainFetcher`
  - Normalizes the chain to match `strategies/long_box.py` input expectations
  - If best opportunity is profitable:
    - Sends Telegram message (with Redis dedupe for ~30 minutes)
    - Appends a row into `long_box_opportunities.csv`

## Canonical Option Chain Shape (for Strategy Work)

The canonical option chain is the output of:
- `services/tsetmc_service.py:update_optionchain`
- `utils/instrument_utils.py:get_info_for_optionchain_item`

And is served by:
- `GET /overview/get_optionchain`

This is the **recommended input** for implementing upcoming strategies.


