from __future__ import annotations

from typing import Mapping, Optional

from strategy_framework.constants import CONTRACT_SIZE
from strategy_framework.models import Opportunity
from strategy_framework.strategy_type import StrategyType
from strategy_framework.types import InstrumentType, Side


def _rate_pct_for_leg(*, leg_type: InstrumentType, side: Side, rates: Mapping[str, Optional[float]]) -> Optional[float]:
    if leg_type == InstrumentType.UNDERLYING:
        return rates.get("underlying_buy") if side == Side.BUY else rates.get("underlying_sell")
    return rates.get("option_buy") if side == Side.BUY else rates.get("option_sell")


def populate_commissions_from_rates(
    *,
    opp: Opportunity,
    commission_rates_pct: Mapping[str, Optional[float]],
) -> bool:
    """
    Populate per-leg commission and Opportunity totals using the same rules as the scanner.

    - Rates are in percent units (e.g. 0.00125 means 0.00125%).
    - Commission is computed per 1 contract (Rials):
        commission = CONTRACT_SIZE * execution_price * rate_pct / 100
    Returns True only if all required rates were present and all computations succeeded.
    """

    missing = False
    buy_total = 0.0
    sell_total = 0.0

    for leg in opp.orderbook or []:
        rate_pct = _rate_pct_for_leg(leg_type=leg.leg_type, side=leg.side, rates=commission_rates_pct)
        if rate_pct is None:
            leg.commission = None
            missing = True
            continue

        try:
            base = float(CONTRACT_SIZE) * float(leg.execution_price)
            leg.commission = base * float(rate_pct) / 100.0
        except Exception:
            leg.commission = None
            missing = True
            continue

        if leg.side == Side.BUY:
            buy_total += float(leg.commission)
        else:
            sell_total += float(leg.commission)

    if missing:
        opp.total_buy_commission = None
        opp.total_sell_commission = None
        opp.total_commission = None
        return False

    opp.total_buy_commission = float(buy_total)
    opp.total_sell_commission = float(sell_total)
    opp.total_commission = float(buy_total + sell_total)
    return True


def _commission_per_unit_from_total(*, total_commission: float) -> float:
    # total_commission is per-1-contract cash (Rials), break-evens are per-unit prices.
    return float(total_commission) / float(CONTRACT_SIZE)


def apply_commission_adjusted_break_evens_in_place(*, opp: Opportunity) -> None:
    """
    Adjust break-even fields using the already-populated Opportunity.total_commission.

    Important: break-even values are per 1 underlying unit; total_commission is per contract.
    """

    if opp.total_commission is None:
        return

    c = _commission_per_unit_from_total(total_commission=float(opp.total_commission))

    st = opp.strategy_type

    # Single break-even strategies
    if opp.break_even is not None:
        if st in (
            StrategyType.LONG_CALL,
            StrategyType.BULL_CALL_SPREAD,
            StrategyType.BULL_PUT_SPREAD,
            StrategyType.SHORT_PUT,
            StrategyType.COVERED_CALL,
            StrategyType.PROTECTIVE_PUT,
        ):
            opp.break_even = float(opp.break_even) + c
        elif st in (
            StrategyType.LONG_PUT,
            StrategyType.BEAR_PUT_SPREAD,
        ):
            opp.break_even = float(opp.break_even) - c
        elif st in (
            StrategyType.SHORT_CALL,
            StrategyType.BEAR_CALL_SPREAD,
        ):
            opp.break_even = float(opp.break_even) - c

    # Lower/upper break-even strategies
    if opp.break_even_lower is not None or opp.break_even_upper is not None:
        # LONG (net_debit) shapes: lower moves down, upper moves up
        if st in (
            StrategyType.STRADDLE,
            StrategyType.STRANGLE,
            StrategyType.INVERSE_IRON_CONDOR,
            StrategyType.INVERSE_IRON_BUTTERFLY,
        ):
            if opp.break_even_lower is not None:
                opp.break_even_lower = float(opp.break_even_lower) - c
            if opp.break_even_upper is not None:
                opp.break_even_upper = float(opp.break_even_upper) + c

        # SHORT (net_credit) shapes: lower moves up, upper moves down
        if st in (
            StrategyType.SHORT_STRADDLE,
            StrategyType.SHORT_STRANGLE,
            StrategyType.IRON_CONDOR,
            StrategyType.IRON_BUTTERFLY,
        ):
            if opp.break_even_lower is not None:
                opp.break_even_lower = float(opp.break_even_lower) + c
            if opp.break_even_upper is not None:
                opp.break_even_upper = float(opp.break_even_upper) - c


def maybe_apply_commissions_and_adjust_break_evens(
    *,
    opp: Opportunity,
    commission_rates_pct: Optional[Mapping[str, Optional[float]]],
) -> None:
    """
    Convenience wrapper for strategies:
    - If commission rates are provided, compute per-leg/total commissions and adjust break-evens.
    - If rates are missing, do nothing (scanner may still populate commissions later).
    """

    if not commission_rates_pct:
        return
    ok = populate_commissions_from_rates(opp=opp, commission_rates_pct=commission_rates_pct)
    if not ok:
        return
    apply_commission_adjusted_break_evens_in_place(opp=opp)


