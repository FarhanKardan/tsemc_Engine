# Active Context

**Snapshot date**: 2026-04-29

## Current focus

- **Strategy implementation** lives in **`strategy_framework/`** (models, pricing, scanner helpers, **`default_registry`** with spreads, singles, boxes, conversion, iron/inverse variants, covered/protective, etc.).
- **HTTP integration** uses **`services/strategy_scanner_service.py`** and **`POST /scanner/scan`** in `main.py` (imports `StrategyConfig`, filters, `Opportunity`, `StrategyType` from `strategy_framework`).
- Canonical **schemas and conventions** remain in-repo: `planning/CONTEXT.md`, `docs/ARCHITECTURE.md`, `docs/CONVENTIONS.md`, `docs/OPPORTUNITY_SCHEMA.md`.

## Recent workspace note

- Git shows local modification on **`configs/app_config.json`** (allowed stocks list, commissions/metrics backups, etc.) relative to branch `development`. Treat repo config discipline as operational (do not commit secrets).

## Active decisions / assumptions

1. Prefer **`latest_optionchain`** (and `/overview/get_optionchain`) as the canonical input shape for framework strategies; planner docs still describe legacy normalizers for historical long-box flow.
2. **`planning/STATUS.md`** last updated 2025-12-31: all 15 strategy *specs* in `docs/strategies/` were complete; codebase has since substantially implemented the **`strategy_framework`** (broader than that list — includes e.g. iron butterfly/condor, covered/protective). Use **`strategy_framework/default_registry.py`** and **`/scanner/get_available_strategies`** as source of truth for what is wired.

## Suggested next steps (when touching this repo again)

- Reconcile **`README.md`** “Project Structure” bullets with **`strategy_framework/`** and **`services/strategy_scanner_service.py`** if user-facing onboarding needs to stay accurate.
- Optional: refresh **`planning/STATUS.md`** “Next steps” to reflect framework + scanner parity with PLAN tasks (PLAN markdown shows PLAN-001 … completed).

## Related agent transcripts

- Past sessions may be cited as `[short title](<uuid>)` without `.jsonl` per project convention (see Cursor agent-transcripts folder).
