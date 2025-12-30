# Planning Status Summary

**Last Updated**: 2025-12-30  
**Purpose**: Track progress on option strategy planning/specification work

## ✅ Completed Strategy Specs (14/15)

All confirmed strategy specs are in `docs/strategies/`:

1. ✅ `BULL_CALL_SPREAD.md` — Debit spread, profit/net_debit, YTM/annualized
2. ✅ `BULL_PUT_SPREAD.md` — Credit spread, profit/max_loss, skip yield until margin
3. ✅ `BEAR_CALL_SPREAD.md` — Credit spread, profit/max_loss, skip yield until margin
4. ✅ `BEAR_PUT_SPREAD.md` — Debit spread, profit/net_debit, YTM/annualized
5. ✅ `LONG_CALL.md` — Single-leg debit, max_profit=inf, ranking: premium → break-even
6. ✅ `LONG_PUT.md` — Single-leg debit, max_profit capped by 0, ranking: premium → break-even
7. ✅ `SHORT_PUT.md` — Single-leg credit, max_loss=inf, skip yield until margin
8. ✅ `SHORT_CALL.md` — Single-leg credit, max_loss=inf, skip yield until margin
9. ✅ `STRADDLE.md` — Long straddle (same strike), skip yield, ranking: premium → break-evens
10. ✅ `SHORT_STRADDLE.md` — Short straddle, max_loss=inf, skip yield until margin
11. ✅ `STRANGLE.md` — Long strangle (K_p < S_0 < K_c), skip yield
12. ✅ `SHORT_STRANGLE.md` — Short strangle (K_p < S_0 < K_c), max_loss=inf, skip yield until margin
13. ✅ `BOX.md` — Long box (YTM/annualized) + Short box (skip yield until margin)
14. ✅ `CONVERSION.md` — Conversion (YTM/annualized) + Reverse conversion (skip yield until margin)

## ⏳ Remaining Strategy Specs (1/15)

- ⏳ `INVERSE_IRON_CONDOR.md` — Not yet drafted

## 📚 Durable Documentation

All planning artifacts are saved and linked:

- **Architecture**: `docs/ARCHITECTURE.md` (data flow, endpoints, Redis keys)
- **Conventions**: `docs/CONVENTIONS.md` (European/cash, pricing rules, constants)
- **Context**: `planning/CONTEXT.md` (schemas, integration patterns)
- **Common Rules**: `docs/strategies/COMMON_RULES.md` (global strategy rules)
- **Planning Store**: `task_app/data/plan.json` (task tracking)
- **Exported Plan**: `planning/PLAN.md` (human-readable export)

## 🔄 Next Steps (When Resuming)

1. Draft `docs/strategies/INVERSE_IRON_CONDOR.md`
   - Confirm exact 4-leg structure (strikes, call/put mix)
   - Define profit/loss formulas
   - Confirm yield handling (likely skip until margin formula)
   - Link into `task_app/data/plan.json` and re-export `planning/PLAN.md`

2. After all specs are done:
   - Review all specs for consistency
   - Define unified opportunity output model (per `PLAN-002`)
   - Create strategy framework/interface (per `PLAN-003`)
   - Begin implementation phase

## 📝 Notes

- All confirmed conventions are in `docs/CONVENTIONS.md` (pricing side, contract size, YTM day-count, etc.)
- Global rules (all strike pairs, keep-all candidates) are in `docs/strategies/COMMON_RULES.md`
- Strategy enum spelling is preserved exactly as provided (STRANGLE not STRANGGLE)

