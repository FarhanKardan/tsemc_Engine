from __future__ import annotations

from typing import Optional, Set

from strategy_framework.models import Opportunity
from strategy_framework.strategy_type import StrategyType
from strategy_framework.types import NumberOrInf


_DEBIT_FINITE: Set[StrategyType] = {
    StrategyType.BULL_CALL_SPREAD,
    StrategyType.BEAR_PUT_SPREAD,
    StrategyType.CONVERSION,
    StrategyType.LONG_BOX,
    StrategyType.INVERSE_IRON_CONDOR,
    StrategyType.INVERSE_IRON_BUTTERFLY,
}

_CREDIT: Set[StrategyType] = {
    StrategyType.SHORT_CALL,
    StrategyType.SHORT_PUT,
    StrategyType.BULL_PUT_SPREAD,
    StrategyType.BEAR_CALL_SPREAD,
    StrategyType.IRON_CONDOR,
    StrategyType.IRON_BUTTERFLY,
    StrategyType.SHORT_STRADDLE,
    StrategyType.SHORT_STRANGLE,
    StrategyType.SHORT_BOX,
}

_MIXED: Set[StrategyType] = {
    StrategyType.COVERED_CALL,
}

_INF_PROFIT: Set[StrategyType] = {
    StrategyType.LONG_CALL,
    StrategyType.LONG_PUT,
    StrategyType.STRADDLE,
    StrategyType.STRANGLE,
    StrategyType.PROTECTIVE_PUT,
}


def compute_annualized_ytm(opp: Opportunity, *, day_count: float = 365.0) -> Optional[NumberOrInf]:
    """
    Compute annualized yield for an opportunity, per user rules.

    - ytm is annualized (already multiplied by day_count/days_to_expiry).
    - Net-of-commissions:
      - profit_after_commission = max_profit - total_commission
      - capital_after_commission = capital + total_buy_commission
    - Capital base:
      - Debit: net_debit
      - Credit: margin
      - Mixed: net_debit + margin
    """

    st = opp.strategy_type

    # Infinite profit => infinite annualized yield.
    if opp.max_profit == "inf" or st in _INF_PROFIT:
        return "inf"

    # Need days
    try:
        days = int(opp.remaining_days_to_expiry) if opp.remaining_days_to_expiry is not None else None
    except Exception:
        days = None
    if days is None or days <= 0:
        return None

    # Need commissions for net calculations
    if opp.total_commission is None or opp.total_buy_commission is None:
        return None

    # Profit after commission
    try:
        mp = float(opp.max_profit)  # finite (checked above)
        profit = mp - float(opp.total_commission)
    except Exception:
        return None

    # Capital base
    capital: Optional[float] = None
    if st in _DEBIT_FINITE:
        capital = float(opp.net_debit) if opp.net_debit is not None else None
    elif st in _CREDIT:
        capital = float(opp.margin) if opp.margin is not None else None
    elif st in _MIXED:
        if opp.net_debit is None or opp.margin is None:
            capital = None
        else:
            capital = float(opp.net_debit) + float(opp.margin)
    else:
        # Fallback: if the strategy isn't categorized, don't guess.
        return None

    if capital is None:
        return None

    # Capital after commission
    try:
        capital = float(capital) + float(opp.total_buy_commission)
    except Exception:
        return None

    if capital <= 0:
        return None

    try:
        ann = (float(profit) / float(capital)) * (float(day_count) / float(days))
    except Exception:
        return None
    return float(ann)


