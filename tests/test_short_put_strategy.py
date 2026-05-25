from adapters.tsetmc.strategy_inputs import map_expiry_slice
from solon_strategy.interface import StrategyConfig, StrategyContext
from solon_strategy.strategies.short_put import ShortPutStrategy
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


def test_short_put_skips_when_leg_not_executable():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=100.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    strikes = {
        "100": {
            "puts_contract_name": "P100",
            "put_orderbook": {"bestLimits": []},  # not executable
        }
    }

    opps = ShortPutStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert opps == []


def test_short_put_computes_profit_loss_and_break_even():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=120.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    # K=110, put bid 5 -> net_credit=5
    # max_profit = 5
    # max_loss = 110-5=105
    # break_even = 105
    strikes = {
        "110": {
            "puts_contract_name": "P110",
            "put_orderbook": _bestlimits(bid=5, bid_vol=10, ask=6, ask_vol=10),
        }
    }

    opps = ShortPutStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) == 1
    opp = opps[0]
    assert opp.net_credit == 5.0 * CONTRACT_SIZE
    assert opp.max_profit == 5.0 * CONTRACT_SIZE
    assert opp.max_loss == 105.0 * CONTRACT_SIZE
    assert opp.break_even == 105.0
    assert opp.max_profit_percent == (5.0 / 105.0) * 100.0
    assert opp.max_loss_percent == 100.0
    assert opp.ytm is None
    assert opp.max_contracts == 10


def test_short_put_break_even_includes_total_commissions_when_rates_provided():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=120.0,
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
            "puts_contract_name": "P110",
            "put_orderbook": _bestlimits(bid=5, bid_vol=10, ask=6, ask_vol=10),
        }
    }

    opps = ShortPutStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) == 1
    opp = opps[0]

    assert opp.total_commission == pytest.approx(50.0)
    # break_even = K - net_credit + (total_commission/1000) = 105 + 0.05
    assert opp.break_even == pytest.approx(105.05)

