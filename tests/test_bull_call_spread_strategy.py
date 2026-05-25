from adapters.tsetmc.strategy_inputs import map_expiry_slice
from solon_strategy.interface import StrategyConfig, StrategyContext
from solon_strategy.strategies.bull_call_spread import BullCallSpreadStrategy
from solon_strategy.constants import CONTRACT_SIZE
import pytest


def _bestlimits(bid: int, bid_vol: int, ask: int, ask_vol: int):
    return {
        "bestLimits": [
            {
                "pMeDem": bid,
                "qTitMeDem": bid_vol,
                "pMeOf": ask,
                "qTitMeOf": ask_vol,
            }
        ],
        "last_fetched_timestamp": 1,
        "last_fetched_datetime": "x",
        "last_changed_timestamp": 1,
        "last_changed_datetime": "x",
    }


def test_bull_call_spread_skips_when_leg_not_executable():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=100.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    strikes = {
        "100": {
            "calls_contract_name": "C100",
            "call_orderbook": {"bestLimits": []},  # not executable
        },
        "110": {
            "calls_contract_name": "C110",
            "call_orderbook": _bestlimits(bid=1, bid_vol=10, ask=2, ask_vol=10),
        },
    }

    opps = BullCallSpreadStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert opps == []


def test_bull_call_spread_computes_profit_and_yield():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=100.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    # K1=100, K2=110, width=10
    # buy call K1 @ ask 5
    # sell call K2 @ bid 1
    # net_debit=4
    # max_profit=6
    strikes = {
        "100": {
            "calls_contract_name": "C100",
            "call_orderbook": _bestlimits(bid=4, bid_vol=10, ask=5, ask_vol=10),
        },
        "110": {
            "calls_contract_name": "C110",
            "call_orderbook": _bestlimits(bid=1, bid_vol=10, ask=2, ask_vol=10),
        },
    }

    opps = BullCallSpreadStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) == 1
    opp = opps[0]
    assert opp.net_debit == 4.0 * CONTRACT_SIZE
    assert opp.max_profit == 6.0 * CONTRACT_SIZE
    assert opp.max_loss == 4.0 * CONTRACT_SIZE
    assert opp.break_even == 104.0
    assert opp.max_contracts == 10


def test_bull_call_spread_break_even_includes_total_commissions_when_rates_provided():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=100.0,
    )
    config = StrategyConfig(
        min_required_volume=1,
        day_count=365,
        commission_rates_pct={
            "underlying_buy": 1.0,
            "underlying_sell": 1.0,
            "option_buy": 1.0,
            "option_sell": 1.0,
        },
    )

    strikes = {
        "100": {
            "calls_contract_name": "C100",
            "call_orderbook": _bestlimits(bid=4, bid_vol=10, ask=5, ask_vol=10),
        },
        "110": {
            "calls_contract_name": "C110",
            "call_orderbook": _bestlimits(bid=1, bid_vol=10, ask=2, ask_vol=10),
        },
    }

    opps = BullCallSpreadStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) == 1
    opp = opps[0]

    # total_commission per contract: 1000*(5+1)*1% = 60
    assert opp.total_commission == pytest.approx(60.0)
    # break_even = K1 + net_debit + (total_commission/1000) = 104 + 0.06
    assert opp.break_even == pytest.approx(104.06)

