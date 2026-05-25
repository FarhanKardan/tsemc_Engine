from adapters.tsetmc.strategy_inputs import map_expiry_slice
from solon_strategy.interface import StrategyConfig, StrategyContext
from solon_strategy.strategies.protective_put import ProtectivePutStrategy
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


def test_protective_put_skips_when_leg_not_executable():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=100.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)
    strikes = {"90": {"puts_contract_name": "P90", "put_orderbook": {"bestLimits": []}}}
    assert ProtectivePutStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config) == []


def test_protective_put_computes_break_even_and_inf_profit():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=100.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    # K=95, put ask 3
    # net_debit = 103
    # break_even = 103
    # max_loss = net_debit - K = 8
    strikes = {
        "95": {
            "puts_contract_name": "P95",
            "put_orderbook": _bestlimits(bid=2, bid_vol=10, ask=3, ask_vol=9),
        }
    }

    opps = ProtectivePutStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) == 1
    opp = opps[0]
    assert opp.net_debit == 103.0 * CONTRACT_SIZE
    assert opp.max_profit == "inf"
    assert opp.max_loss == 8.0 * CONTRACT_SIZE
    assert opp.break_even == 103.0
    assert opp.max_contracts == 9


def test_protective_put_break_even_includes_total_commissions_when_rates_provided():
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
        "95": {
            "puts_contract_name": "P95",
            "put_orderbook": _bestlimits(bid=2, bid_vol=10, ask=3, ask_vol=9),
        }
    }

    opps = ProtectivePutStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) == 1
    opp = opps[0]

    assert opp.total_commission == pytest.approx(1030.0)
    # break_even per unit: 103 + (1030/1000) = 104.03
    assert opp.break_even == pytest.approx(104.03)

