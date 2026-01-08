from __future__ import annotations

from strategy_framework.margin import calculate_opportunity_margin, calculate_sell_leg_margin
from strategy_framework.models import ExecutionLeg, Opportunity
from strategy_framework.strategy_type import StrategyType
from strategy_framework.types import InstrumentType, Side


def _mk_leg(*, leg_type: InstrumentType, side: Side, strike: float | None, premium: float) -> ExecutionLeg:
    return ExecutionLeg(
        leg_type=leg_type,
        side=side,
        strike=strike,
        contract_name="X",
        execution_price_type="BID" if side == Side.SELL else "ASK",
        execution_price=float(premium),
        execution_volume=1,
    )


def _mk_opp(*, s0: float, legs: list[ExecutionLeg]) -> Opportunity:
    return Opportunity(
        strategy_type=StrategyType.SHORT_CALL,
        underlying_asset="SYM",
        underlying_price=float(s0),
        max_profit=0.0,
        max_loss=0.0,
        contract_names=[],
        orderbook=legs,
        strike_prices=[],
        expiry_date="20260101",
        max_contracts=2,
    )


def test_sell_call_margin_matches_excel_example():
    # Example-like inputs (Rials):
    # S0=40570, K=34000, premium=10451
    leg = _mk_leg(leg_type=InstrumentType.CALL, side=Side.SELL, strike=34000.0, premium=10451.0)
    m = calculate_sell_leg_margin(leg=leg, underlying_price=40570.0)
    assert m == 18_575_000.0


def test_sell_put_margin_basic_case():
    # Choose numbers that keep l_calc = 0 for PUT (K > S0):
    # S0=30000, K=34000, premium=500
    leg = _mk_leg(leg_type=InstrumentType.PUT, side=Side.SELL, strike=34000.0, premium=500.0)
    m = calculate_sell_leg_margin(leg=leg, underlying_price=30000.0)
    assert m == 6_510_000.0


def test_opportunity_margin_sums_sell_legs_and_sets_leg_margins():
    sell_call = _mk_leg(leg_type=InstrumentType.CALL, side=Side.SELL, strike=34000.0, premium=10451.0)
    buy_call = _mk_leg(leg_type=InstrumentType.CALL, side=Side.BUY, strike=35000.0, premium=100.0)
    sell_put = _mk_leg(leg_type=InstrumentType.PUT, side=Side.SELL, strike=34000.0, premium=500.0)

    opp = _mk_opp(s0=40570.0, legs=[sell_call, buy_call, sell_put])
    total = calculate_opportunity_margin(opp=opp)

    assert total == 18_575_000.0 + 3_910_000.0  # PUT uses l_calc=abs(min(K-S0,0))*1000, so max(mulA,mulB)=mulB here
    assert sell_call.margin == 18_575_000.0
    assert buy_call.margin == 0.0
    assert sell_put.margin == 3_910_000.0
    # In the real scan pipeline, margin_total is set from margin*max_contracts.
    opp.margin = total
    opp.margin_total = float(opp.margin) * float(opp.max_contracts)
    assert opp.margin_total == float(total) * 2.0


def test_missing_strike_on_sell_option_leg_returns_none():
    sell_call_missing_strike = _mk_leg(leg_type=InstrumentType.CALL, side=Side.SELL, strike=None, premium=10.0)
    opp = _mk_opp(s0=100.0, legs=[sell_call_missing_strike])
    assert calculate_opportunity_margin(opp=opp) is None
    assert sell_call_missing_strike.margin is None


