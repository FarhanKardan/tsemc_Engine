# Progress — What Works & What Remains

**Last aligned with codebase**: 2026-04-30

## Working / established

| Area | Status |
|------|--------|
| TSETMC client + Redis-backed overview & option chain | Documented in `docs/ARCHITECTURE.md`; `TsetmcService` |
| Underlying snapshots (`underlying_overview`, symbol lookup) | Endpoints documented in ARCHITECTURE |
| Staleness metrics | `docs/METRICS.md`, `/metrics/get_staleness` |
| **Strategy framework** (`strategy_framework/*`) — models, pricing, YTM helpers, scanner rules | Implemented; registry in `default_registry.py` |
| **HTTP scanner API** (`/scanner/scan`, `/scanner/get_available_strategies`) | Wired in `main.py` → `StrategyScannerService` |
| **`GET /data/*` + `response_mode`** (`generic` / `provider`) | `main.py` + `main_metadata.py` + `reader_response_mappers.py` + `solon_strategy.generic_reader` |
| OpenAPI examples for underlying / option chain by symbol | `sample_responces/openapi/*.json`, `main_metadata.OPENAPI_*` |
| Mapper tests | `tests/test_reader_response_mappers.py` |
| Strategy specs (`docs/strategies/*.md`) | Planning STATUS: 15/15 spec docs completed (2025-12-31) |
| Exported planning | `planning/PLAN.md` from `task_app`; PLAN-001 onward marked completed in `PLAN.md` |
| Telegram + Celery Long Box operational path | Per README / `arbitrage_scanner_service` (parallel to generalized scanner) |
| Tests | `tests/` (`pytest`) |

## Gaps / follow-ups

- **`response_mode=generic`** for **`get_overview`**, **`get_overview_by_symbol`**, **`get_symbols`** is still **provider pass-through**; add Pydantic contracts + mappers when the multi-reader contract is defined.
- **Documentation drift**: root `README.md` still emphasizes `strategies/long_box.py` only; **`strategy_framework`** and **`strategy_scanner_service`** should be referenced for current capabilities; **`/data/*`** and **`response_mode`** are not yet called out in README/ARCHITECTURE in depth.
- **`planning/STATUS.md`** “Next Steps” section still phrases “Define unified opportunity…” / “Create strategy framework” as future work — partially superseded by implementation; worth a deliberate doc refresh when scheduling it.
- **Config**: `configs/app_config.json` is the live shape for stocks and metrics thresholds; validate against `core/` loaders when editing.

## Known risks

- External API availability and rate limits (handled via queue/rate limiting in service layer).
- Margin fields may remain null where conventions defer to future formulas (`planning/CONTEXT.md`).
