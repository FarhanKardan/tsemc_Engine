import pytest

from strategy_framework.models import ExecutionLeg, Opportunity, OrderbookSource
from strategy_framework.strategy_type import StrategyType
from strategy_framework.types import InstrumentType, Side
from strategy_framework.pnl import compute_opportunity_pnl


def _leg(leg_type: InstrumentType, side: Side, mark_price: float, *, strike: float | None = None) -> ExecutionLeg:
    return ExecutionLeg(
        leg_type=leg_type,
        side=side,
        strike=strike,
        contract_name="X",
        execution_price_type="ASK" if side == Side.BUY else "BID",
        execution_price=mark_price,
        execution_volume=10,
        source=OrderbookSource(),
        mark_price=mark_price,
    )


def test_pnl_debit_mark_to_market():
    # BULL_CALL_SPREAD: BUY call mark 6, SELL call mark 4 => position_value = 6000 - 4000 = 2000
    # net_debit = 1000, total_commission = 200 => cost = 1200 => pnl = 2000 - 1200 = 800
    opp = Opportunity(
        strategy_type=StrategyType.BULL_CALL_SPREAD,
        underlying_asset="X",
        underlying_price=100.0,
        expiry_date="20250101",
        max_profit=6000.0,
        max_loss=4000.0,
        net_debit=1000.0,
        total_commission=200.0,
        orderbook=[
            _leg(InstrumentType.CALL, Side.BUY, 6.0, strike=100.0),
            _leg(InstrumentType.CALL, Side.SELL, 4.0, strike=110.0),
        ],
    )
    assert compute_opportunity_pnl(opp) == pytest.approx(800.0)


def test_pnl_credit_mark_to_market():
    # Credit: position_value + net_credit - total_commission
    # SELL put mark 5 => position_value = -5000 (short). net_credit = 5000, total_commission = 100
    # pnl = -5000 + 5000 - 100 = -100
    opp = Opportunity(
        strategy_type=StrategyType.SHORT_PUT,
        underlying_asset="X",
        underlying_price=100.0,
        expiry_date="20250101",
        max_profit=5000.0,
        max_loss=95000.0,
        net_credit=5000.0,
        total_commission=100.0,
        orderbook=[_leg(InstrumentType.PUT, Side.SELL, 5.0, strike=95.0)],
    )
    assert compute_opportunity_pnl(opp) == pytest.approx(-100.0)


def test_pnl_none_when_total_commission_is_none():
    opp = Opportunity(
        strategy_type=StrategyType.BULL_CALL_SPREAD,
        underlying_asset="X",
        underlying_price=100.0,
        expiry_date="20250101",
        max_profit=6000.0,
        max_loss=4000.0,
        net_debit=1000.0,
        total_commission=None,
        orderbook=[
            _leg(InstrumentType.CALL, Side.BUY, 6.0, strike=100.0),
            _leg(InstrumentType.CALL, Side.SELL, 4.0, strike=110.0),
        ],
    )
    assert compute_opportunity_pnl(opp) is None


def test_pnl_none_when_mark_price_missing():
    leg_buy = _leg(InstrumentType.CALL, Side.BUY, 6.0, strike=100.0)
    leg_sell = _leg(InstrumentType.CALL, Side.SELL, 4.0, strike=110.0)
    leg_sell.mark_price = None
    opp = Opportunity(
        strategy_type=StrategyType.BULL_CALL_SPREAD,
        underlying_asset="X",
        underlying_price=100.0,
        expiry_date="20250101",
        max_profit=6000.0,
        max_loss=4000.0,
        net_debit=1000.0,
        total_commission=200.0,
        orderbook=[leg_buy, leg_sell],
    )
    assert compute_opportunity_pnl(opp) is None
