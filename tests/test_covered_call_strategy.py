from adapters.tsetmc.strategy_inputs import map_expiry_slice
from solon_strategy.interface import StrategyConfig, StrategyContext
from solon_strategy.strategies.covered_call import CoveredCallStrategy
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


def test_covered_call_skips_when_leg_not_executable():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=100.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    strikes = {"110": {"calls_contract_name": "C110", "call_orderbook": {"bestLimits": []}}}
    assert CoveredCallStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config) == []


def test_covered_call_computes_break_even_profit_and_loss():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=100.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    # K=110, call bid 7
    # net_debit = 100 - 7 = 93
    # max_profit = (110-100) + 7 = 17
    strikes = {
        "110": {
            "calls_contract_name": "C110",
            "call_orderbook": _bestlimits(bid=7, bid_vol=12, ask=8, ask_vol=10),
        }
    }

    opps = CoveredCallStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) == 1
    opp = opps[0]
    assert opp.net_debit == 93.0 * CONTRACT_SIZE
    assert opp.max_profit == 17.0 * CONTRACT_SIZE
    assert opp.max_loss == 93.0 * CONTRACT_SIZE
    assert opp.break_even == 93.0
    assert opp.max_contracts == 12


def test_covered_call_break_even_includes_total_commissions_when_rates_provided():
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
        "110": {
            "calls_contract_name": "C110",
            "call_orderbook": _bestlimits(bid=7, bid_vol=12, ask=8, ask_vol=10),
        }
    }

    opps = CoveredCallStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) == 1
    opp = opps[0]

    # total_commission per contract: 1000*(underlying 100 + call 7)*1% = 1070
    assert opp.total_commission == pytest.approx(1070.0)
    # break_even per unit increases by (1070/1000) = 1.07
    assert opp.break_even == pytest.approx(94.07)

