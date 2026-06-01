# Progress — What Works & What Remains

**Last aligned with codebase**: 2026-05-28 (memory bank updated after HTTP gzip)

## Working / established

| Area | Status |
|------|--------|
| TSETMC client + Redis-backed overview & option chain | Documented in `docs/ARCHITECTURE.md`; `TsetmcService` |
| Underlying snapshots (`underlying_overview`, symbol lookup) | Endpoints documented in ARCHITECTURE |
| Staleness metrics | `docs/METRICS.md`, `/metrics/get_staleness` |
| Config observability | `/metrics/get_info`, `config_intervals_summary` on staleness; `GET/PUT /config/app_config` |
| **Config documentation** | README Configuration + ARCHITECTURE layers; app_config precedence vs legacy `.env` |
| **HTTP gzip** | `GZipMiddleware` in `main.py`; `tests/test_gzip_middleware.py`; README + ARCHITECTURE notes |
| **Strategy framework** (`solon_strategy_framework`) — models, pricing, registry, scanner rules | Implemented; registry in `solon_strategy.default_registry` |
| **HTTP scanner API** (`/scanner/scan`, `/scanner/get_available_strategies`) | Wired in `main.py` → `StrategyScannerService` |
| **`GET /data/*` + `response_mode`** (`generic` / `provider`) | `main.py` + `main_metadata.py` + `reader_response_mappers.py` + `solon_strategy.generic_reader` |
| OpenAPI examples for underlying / option chain by symbol | `sample_responces/openapi/*.json`, `main_metadata.OPENAPI_*` |
| Mapper tests | `tests/test_reader_response_mappers.py` |
| Strategy specs (`docs/strategies/*.md`) | 15/15 spec docs completed |
| Celery Long Box arb + reader webhook / JSONL | `arbitrage_scanner_service` + `arb_opportunity_sink` + `reader_webhook_client` |
| Tests | `tests/` (`pytest`); config precedence in `tests/test_interval_config_snapshot.py` |

## Gaps / follow-ups

- **`response_mode=generic`** for **`get_overview`**, **`get_overview_by_symbol`**, **`get_symbols`** is still **provider pass-through**; add Pydantic contracts + mappers when the multi-reader contract is defined.
- **Config**: edit `configs/app_config.json` or `PUT /config/app_config`; validate allowlisted keys in `core/app_config_store.validate_app_config`. Do not expect interval env vars to override when `scheduling.celery_beat` keys are present.

## Known risks

- External API availability and rate limits (handled via queue/rate limiting in service layer).
- Margin fields may remain null where conventions defer to future formulas (`docs/CONVENTIONS.md`).
- **Gzip CPU** on uvicorn workers for very large `/data/*` payloads; mitigated by `compresslevel=6` and `minimum_size=1000`.
