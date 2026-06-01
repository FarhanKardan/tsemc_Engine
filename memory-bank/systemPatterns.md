# System Patterns & Architecture

## High-level layout

```mermaid
flowchart LR
  TSETMC[cdn.tsetmc.com APIs]
  CLI[TsetmcClient]
  TSVC[TsetmcService]
  R[(Redis)]
  API[FastAPI main.py]
  SSCAN[StrategyScannerService]
  SF[solon_strategy package]

  TSETMC --> CLI --> TSVC --> R
  API --> TSVC
  API --> SSCAN --> SF --> R
```

## FastAPI middleware stack (`main.py`)

Registered in `_configure_middleware()` (last listed = outermost):

| Order | Middleware | Role |
|-------|------------|------|
| Inner | `CORSMiddleware` | `allowed_origins` |
| Middle | `IPCheckMiddleware` | `allowed_ips` (403 if not allowed) |
| Outer | `GZipMiddleware` | gzip JSON when `Accept-Encoding: gzip` and body ≥ 1000 bytes (`compresslevel=6`) |

Large **`GET /data/*`** and **`POST /scanner/scan`** benefit most. **`GET /arbitrage/logs/download`** (`application/zip`) is not gzip-compressed by default types. Safe behind compose-prod nginx and Dokku (proxies pass through `Content-Encoding: gzip`).

Optional **egress IP rotation** ([`core/egress_config.py`](../core/egress_config.py), [`clients/tsetmc_client.py`](../clients/tsetmc_client.py)): when `egress_ips` is non-empty, `TsetmcClient` round-robins `local_addr` per IPv4 and the shared Redis rate limit uses `max_items × len(egress_ips)`. Disabled by default (`egress_ips: []`). Deploy notes: [`docs/EGRESS_IPS.md`](../docs/EGRESS_IPS.md).

## Data pipelines

1. **Overview → orderbooks → option chain**: As in `docs/ARCHITECTURE.md` — enqueue overview refresh, process queue for orderbooks, `update_optionchain()` writes **`latest_optionchain`**.
2. **Underlying pipeline**: Search `insCode`, fetch closing price info, Redis keys **`underlying_overview`** and **`underlying_symbol_to_inscode`**.
3. **Scanner HTTP path**: `StrategyScannerService` (see `services/strategy_scanner_service.py`) resolves option chain data via TSETMC adapters, invokes **`solon_strategy`** registry, returns **`Opportunity`** models.
4. **Celery Long Box arb**: `services/arbitrage_scanner_service.py` → `arb_opportunity_sink` → `reader_webhook_client` (or JSONL); separate from the HTTP multi-strategy scanner.

## Strategy implementation pattern

- **Sibling package** `../solon_strategy_framework` (`pip install -e ../solon_strategy_framework`): provider-agnostic strategies, `Opportunity` models, scanner math.
- **`adapters/tsetmc/strategy_inputs.py`**: Maps TSETMC Redis/API option chain + overview → canonical `ExpirySlice`.
- **`services/strategy_scanner_service.py`**: Loads Redis data, runs `solon_strategy.scanner.scan_symbol_with_registry`.
- Core package: `solon_strategy/interface.py`, `registry.py`, `strategies/*.py`, `pricing.py`, `scanner.py` (no Redis/FastAPI imports).

## API surface (data + scanner)

### Reader metadata and `/data/*`

- **`main_metadata.py`**: OpenAPI example payloads (loads vendored JSON from `sample_responces/openapi/`); shared `DATA_RESPONSE_MODE_DESCRIPTION`.
- **`solon_strategy.generic_reader`** (sibling framework package): Reader-agnostic DTOs (`UnderlyingSnapshotGeneric`, `OptionChainGeneric`, orderbook levels, etc.).
- **`services/reader_response_mappers.py`**: TSETMC/Redis → generic mappers (`map_tsetmc_underlying_snapshot`, `map_tsetmc_option_chain_by_symbol`, bulk helpers for full `underlying_overview` / `latest_optionchain`). **`StrategyScannerService` still calls `TsetmcService` only** — no mapper on the internal scan path.
- **Every `GET /data/*` route** accepts **`response_mode`** (`generic` default, `provider`). Mapped in generic mode: underlying overview (whole + by symbol), option chain (whole + by symbol). **Pass-through** for `generic` on `get_overview`, `get_overview_by_symbol`, `get_symbols` until phase-2 DTOs.

### Scanner

- `POST /scanner/scan` — body matches `models/api/scanner` / `StrategyScanRequest`; supports `FilterRule`, `SortRule`, optional `top_n`.
- `GET /scanner/get_available_strategies` — keys from the live registry.

## Configuration resolution

```mermaid
flowchart LR
  RedisCfg["Redis app_config"]
  FileCfg["configs/app_config.json"]
  EnvFallback[".env legacy fallbacks"]
  Effective["get_effective_app_config_dict"]
  Resolve["runtime_config getters"]

  RedisCfg --> Effective
  FileCfg --> Effective
  Effective --> Resolve
  EnvFallback --> Resolve
```

- Interval snapshots for ops: `core/interval_config_snapshot.py` (`build_interval_config_snapshot`, `build_celery_beat_schedule`). Snapshot `env_var` fields are debug labels only.
- Celery beat keys: `update_overview`, `update_orderbook`, `process_queue`, `scan_arbitrage`.

## Redis keys (see `docs/ARCHITECTURE.md`)

Notable: `app_config`, `app_config:version`, `overview`, `latest_optionchain`, `underlying_overview`, `underlying_symbol_to_inscode`, `metrics:staleness`, `sent_opp:*`.
