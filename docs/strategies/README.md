# Strategy Specs (Docs)

This folder contains **implementation-ready strategy specifications** that we confirm together.

Global assumptions (pricing side, contract size, etc.) are defined in:
- `docs/CONVENTIONS.md`

Architecture/data inputs are defined in:
- `docs/ARCHITECTURE.md`
- `planning/CONTEXT.md`

## Workflow

1) Pick one `StrategyType`
2) Confirm the strategy definition + constraints for Tehran market
3) Write/update its spec doc in this folder
4) Later, implement the strategy using the spec as the source of truth

## Global Rules

- `COMMON_RULES.md` (applies to all strategies unless overridden)

## Specs

- `BULL_CALL_SPREAD.md` (confirmed)
- `BULL_PUT_SPREAD.md` (confirmed)
- `BEAR_CALL_SPREAD.md` (confirmed)
- `BEAR_PUT_SPREAD.md` (confirmed)
- `LONG_CALL.md` (confirmed)
- `LONG_PUT.md` (confirmed)
- `SHORT_PUT.md` (confirmed)
- `SHORT_CALL.md` (confirmed)
- `COVERED_CALL.md`
- `PROTECTIVE_PUT.md`
- `STRADDLE.md` (confirmed)
- `SHORT_STRADDLE.md` (confirmed)
- `STRANGLE.md` (confirmed)
- `SHORT_STRANGLE.md` (confirmed)
- `IRON_CONDOR.md`
- `IRON_BUTTERFLY.md`
- `INVERSE_IRON_BUTTERFLY.md`
- `BOX.md` (confirmed)
- `CONVERSION.md` (confirmed)
- `INVERSE_IRON_CONDOR.md` (confirmed)


