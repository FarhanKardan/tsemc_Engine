from __future__ import annotations

from typing import Optional, Set

from strategy_framework.constants import CONTRACT_SIZE
from strategy_framework.models import Opportunity
from strategy_framework.strategy_type import StrategyType
from strategy_framework.types import NumberOrInf, Side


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


def compute_opportunity_pnl(opp: Opportunity) -> Optional[NumberOrInf]:
    """
    Compute mark-to-market PnL per 1 contract: position value at current bid/ask
    (and current underlying for UNDERLYING legs) minus cost and commissions.

    - position_value = sum over legs: +mark_price*CONTRACT_SIZE for BUY, -mark_price*CONTRACT_SIZE for SELL.
    - Debit (and mixed): cost = net_debit + total_commission, pnl = position_value - cost.
    - Credit: pnl = position_value + net_credit - total_commission.
    - If any leg has mark_price None, or required net_debit/net_credit/total_commission is None, returns None.
    """
    position_value: Optional[float] = None
    try:
        pv = 0.0
        for leg in opp.orderbook or []:
            if leg.mark_price is None:
                return None
            mp = float(leg.mark_price)
            if leg.side == Side.BUY:
                pv += mp * CONTRACT_SIZE
            else:
                pv -= mp * CONTRACT_SIZE
        position_value = pv
    except Exception:
        return None

    if position_value is None:
        return None

    st = opp.strategy_type
    total_commission = float(opp.total_commission) if opp.total_commission is not None else None
    if total_commission is None:
        return None

    if st in _DEBIT_FINITE or st in _MIXED:
        net_debit = opp.net_debit
        if net_debit is None:
            return None
        cost = float(net_debit) + total_commission
        return position_value - cost
    elif st in _CREDIT:
        net_credit = opp.net_credit
        if net_credit is None:
            return None
        return position_value + float(net_credit) - total_commission
    else:
        # LONG_CALL, LONG_PUT, STRADDLE, STRANGLE, PROTECTIVE_PUT: treat as debit (net_debit) for MTM
        net_debit = opp.net_debit
        if net_debit is None:
            return None
        cost = float(net_debit) + total_commission
        return position_value - cost
