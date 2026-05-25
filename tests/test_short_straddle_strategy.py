from adapters.tsetmc.strategy_inputs import map_expiry_slice
from solon_strategy.interface import StrategyConfig, StrategyContext
from solon_strategy.strategies.short_straddle import ShortStraddleStrategy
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


def test_short_straddle_skips_when_leg_not_executable():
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
            "puts_contract_name": "P100",
            "call_orderbook": {"bestLimits": []},  # not executable
            "put_orderbook": _bestlimits(bid=3, bid_vol=10, ask=4, ask_vol=10),
        }
    }

    opps = ShortStraddleStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert opps == []


def test_short_straddle_computes_net_credit_break_evens_and_inf_loss():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=100.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    # K=100
    # sell call bid 5, sell put bid 3 => net_credit=8
    # be_lower=92, be_upper=108
    strikes = {
        "100": {
            "calls_contract_name": "C100",
            "puts_contract_name": "P100",
            "call_orderbook": _bestlimits(bid=5, bid_vol=10, ask=6, ask_vol=10),
            "put_orderbook": _bestlimits(bid=3, bid_vol=10, ask=4, ask_vol=10),
        }
    }

    opps = ShortStraddleStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) == 1
    opp = opps[0]
    assert opp.net_credit == 8.0 * CONTRACT_SIZE
    assert opp.max_profit == 8.0 * CONTRACT_SIZE
    assert opp.max_loss == "inf"
    assert opp.max_loss_percent == "inf"
    assert opp.max_profit_percent is None
    assert opp.RiskReward == 0.0
    assert opp.break_even_lower == 92.0
    assert opp.break_even_upper == 108.0
    assert opp.ytm is None


def test_short_straddle_break_evens_include_total_commissions_when_rates_provided():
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
            "puts_contract_name": "P100",
            "call_orderbook": _bestlimits(bid=5, bid_vol=10, ask=6, ask_vol=10),
            "put_orderbook": _bestlimits(bid=3, bid_vol=10, ask=4, ask_vol=10),
        }
    }

    opps = ShortStraddleStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) == 1
    opp = opps[0]

    assert opp.total_commission == pytest.approx(80.0)
    # short straddle: lower += c, upper -= c where c=80/1000=0.08
    assert opp.break_even_lower == pytest.approx(92.08)
    assert opp.break_even_upper == pytest.approx(107.92)

