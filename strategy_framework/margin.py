from __future__ import annotations

from typing import Optional

from strategy_framework.constants import CONTRACT_SIZE
from strategy_framework.models import ExecutionLeg, Opportunity
from strategy_framework.types import InstrumentType, Side


MUL_C: float = 10000.0


def calculate_sell_leg_margin(*, leg: ExecutionLeg, underlying_price: float) -> float:
    """
    Calculate required margin for a single *SELL* option leg using the user-provided Excel formulas.

    Mapping:
    - B2: contractType -> leg.leg_type (CALL/PUT)
    - B3: underlying price (S0) -> underlying_price
    - B4: option premium -> leg.execution_price
    - B5: strike price (K) -> leg.strike
    """

    if leg.side != Side.SELL:
        raise ValueError("calculate_sell_leg_margin called for non-SELL leg")
    if leg.leg_type not in (InstrumentType.CALL, InstrumentType.PUT):
        raise ValueError("calculate_sell_leg_margin only supports CALL/PUT legs")
    if leg.strike is None:
        raise ValueError("Missing strike for option leg")

    s0 = float(underlying_price)
    k = float(leg.strike)
    premium = float(leg.execution_price)

    # Row 9: l_calculation
    if leg.leg_type == InstrumentType.CALL:
        l_calc = abs(min(s0 - k, 0.0)) * CONTRACT_SIZE
    else:
        l_calc = abs(min(k - s0, 0.0)) * CONTRACT_SIZE

    # Row 6 / 7 / 8
    mul_a = (0.2 * CONTRACT_SIZE * s0) - l_calc
    mul_b = (0.1 * CONTRACT_SIZE * k)
    mul_c = MUL_C

    # Row 10: margin required for this leg
    margin_leg = (((max(mul_a, mul_b) / mul_c) + 1.0) * mul_c) + (premium * CONTRACT_SIZE)
    return float(margin_leg)


def calculate_opportunity_margin(*, opp: Opportunity) -> Optional[float]:
    """
    Opportunity margin is sum of per-leg margins, where:
    - BUY legs contribute 0
    - UNDERLYING legs contribute 0
    - SELL CALL/PUT legs contribute margin via calculate_sell_leg_margin()
    If required leg data is missing, returns None (so Opportunity.margin can remain null).
    """

    total = 0.0
    try:
        s0 = float(opp.underlying_price)
    except Exception:
        return None

    for leg in opp.orderbook or []:
        # Default: BUY + UNDERLYING contribute 0 (and any non-option SELL leg too).
        leg.margin = 0.0

        if leg.side != Side.SELL:
            continue
        if leg.leg_type not in (InstrumentType.CALL, InstrumentType.PUT):
            continue

        try:
            m = calculate_sell_leg_margin(leg=leg, underlying_price=s0)
        except Exception:
            # If we cannot compute leg margin, mark entire opportunity margin unknown.
            leg.margin = None
            return None

        leg.margin = float(m)
        total += float(m)

    return float(total)


