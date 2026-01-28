import pytest

from strategy_framework.breakeven_commission import maybe_apply_commissions_and_adjust_break_evens
from strategy_framework.models import ExecutionLeg, Opportunity
from strategy_framework.strategy_type import StrategyType
from strategy_framework.types import InstrumentType, Side


def _rates_1pct():
    return {
        "underlying_buy": 1.0,
        "underlying_sell": 1.0,
        "option_buy": 1.0,
        "option_sell": 1.0,
    }


def _leg(*, leg_type: InstrumentType, side: Side, price: float) -> ExecutionLeg:
    return ExecutionLeg(
        leg_type=leg_type,
        side=side,
        strike=100.0 if leg_type != InstrumentType.UNDERLYING else None,
        contract_name="X",
        execution_price_type="ASK" if side == Side.BUY else "BID",
        execution_price=float(price),
        execution_volume=1,
    )


@pytest.mark.parametrize(
    "strategy_type,be,expected_be",
    [
        # net_debit single BE: BE increases by c
        (StrategyType.LONG_CALL, 105.0, 105.03),
        (StrategyType.BULL_CALL_SPREAD, 104.0, 104.03),
        (StrategyType.BULL_PUT_SPREAD, 96.0, 96.03),
        (StrategyType.SHORT_PUT, 105.0, 105.03),
        (StrategyType.COVERED_CALL, 93.0, 93.03),
        (StrategyType.PROTECTIVE_PUT, 103.0, 103.03),
        # net_debit single BE: BE decreases by c
        (StrategyType.LONG_PUT, 105.0, 104.97),
        (StrategyType.BEAR_PUT_SPREAD, 96.0, 95.97),
        # net_credit single BE: BE decreases by c
        (StrategyType.SHORT_CALL, 107.0, 106.97),
        (StrategyType.BEAR_CALL_SPREAD, 104.0, 103.97),
    ],
)
def test_single_break_even_adjustment(strategy_type, be, expected_be):
    # Use two legs priced 1 and 2 to get commission_per_unit c = (1+2)*1% = 0.03
    legs = [
        _leg(leg_type=InstrumentType.CALL, side=Side.BUY, price=1.0),
        _leg(leg_type=InstrumentType.PUT, side=Side.SELL, price=2.0),
    ]
    opp = Opportunity(
        strategy_type=strategy_type,
        underlying_asset="X",
        underlying_price=100.0,
        expiry_date="20250101",
        max_profit=0.0,
        max_loss=0.0,
        orderbook=legs,
        break_even=float(be),
    )

    maybe_apply_commissions_and_adjust_break_evens(opp=opp, commission_rates_pct=_rates_1pct())

    assert opp.total_commission == pytest.approx(30.0)  # 1000*(1+2)*1% = 30
    assert opp.break_even == pytest.approx(float(expected_be))


@pytest.mark.parametrize(
    "strategy_type,be_lower,be_upper,expected_lower,expected_upper",
    [
        # long shapes: lower -= c, upper += c
        (StrategyType.STRADDLE, 92.0, 108.0, 91.97, 108.03),
        (StrategyType.STRANGLE, 82.0, 118.0, 81.97, 118.03),
        (StrategyType.INVERSE_IRON_CONDOR, 84.0, 116.0, 83.97, 116.03),
        (StrategyType.INVERSE_IRON_BUTTERFLY, 100.0, 120.0, 99.97, 120.03),
        # short shapes: lower += c, upper -= c
        (StrategyType.SHORT_STRADDLE, 92.0, 108.0, 92.03, 107.97),
        (StrategyType.SHORT_STRANGLE, 82.0, 118.0, 82.03, 117.97),
        (StrategyType.IRON_CONDOR, 142.0, 258.0, 142.03, 257.97),
        (StrategyType.IRON_BUTTERFLY, 100.0, 120.0, 100.03, 119.97),
    ],
)
def test_range_break_even_adjustment(strategy_type, be_lower, be_upper, expected_lower, expected_upper):
    legs = [
        _leg(leg_type=InstrumentType.CALL, side=Side.BUY, price=1.0),
        _leg(leg_type=InstrumentType.PUT, side=Side.SELL, price=2.0),
    ]
    opp = Opportunity(
        strategy_type=strategy_type,
        underlying_asset="X",
        underlying_price=100.0,
        expiry_date="20250101",
        max_profit=0.0,
        max_loss=0.0,
        orderbook=legs,
        break_even_lower=float(be_lower),
        break_even_upper=float(be_upper),
    )

    maybe_apply_commissions_and_adjust_break_evens(opp=opp, commission_rates_pct=_rates_1pct())

    assert opp.total_commission == pytest.approx(30.0)
    assert opp.break_even_lower == pytest.approx(float(expected_lower))
    assert opp.break_even_upper == pytest.approx(float(expected_upper))


