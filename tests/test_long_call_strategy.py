from adapters.tsetmc.strategy_inputs import map_expiry_slice
from solon_strategy.interface import StrategyConfig, StrategyContext
from solon_strategy.strategies.long_call import LongCallStrategy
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


def test_long_call_skips_when_leg_not_executable():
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
        }
    }

    opps = LongCallStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert opps == []


def test_long_call_computes_net_debit_break_even_and_inf_profit():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=100.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    # K=100, call ask 5 => net_debit=5, break_even=105
    strikes = {
        "100": {
            "calls_contract_name": "C100",
            "call_orderbook": _bestlimits(bid=4, bid_vol=10, ask=5, ask_vol=10),
        }
    }

    opps = LongCallStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) == 1
    opp = opps[0]
    assert opp.net_debit == 5.0 * CONTRACT_SIZE
    assert opp.break_even == 105.0
    assert opp.max_profit == "inf"
    assert opp.max_profit_percent == "inf"
    assert opp.max_loss == 5.0 * CONTRACT_SIZE
    assert opp.max_loss_percent == 100.0
    assert opp.ytm is None
    assert opp.max_contracts == 10


def test_long_call_break_even_includes_total_commissions_when_rates_provided():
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
        }
    }

    opps = LongCallStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) == 1
    opp = opps[0]

    # total_commission per contract: 1000 * 5 * 1% = 50
    assert opp.total_commission == pytest.approx(50.0)
    # break_even per unit: K + net_debit + (total_commission/1000) = 105 + 0.05
    assert opp.break_even == pytest.approx(105.05)

