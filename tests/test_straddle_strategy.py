from adapters.tsetmc.strategy_inputs import map_expiry_slice
from solon_strategy.interface import StrategyConfig, StrategyContext
from solon_strategy.strategies.straddle import StraddleStrategy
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


def test_straddle_skips_when_leg_not_executable():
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
            "put_orderbook": _bestlimits(bid=1, bid_vol=10, ask=3, ask_vol=10),
        }
    }

    opps = StraddleStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert opps == []


def test_straddle_computes_net_debit_break_evens_and_inf_profit():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=100.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    # K=100
    # call ask 5, put ask 3 => net_debit=8
    # be_lower=92, be_upper=108
    strikes = {
        "100": {
            "calls_contract_name": "C100",
            "puts_contract_name": "P100",
            "call_orderbook": _bestlimits(bid=4, bid_vol=10, ask=5, ask_vol=10),
            "put_orderbook": _bestlimits(bid=2, bid_vol=10, ask=3, ask_vol=10),
        }
    }

    opps = StraddleStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) == 1
    opp = opps[0]
    assert opp.net_debit == 8.0 * CONTRACT_SIZE
    assert opp.break_even_lower == 92.0
    assert opp.break_even_upper == 108.0
    assert opp.max_profit == "inf"
    assert opp.max_profit_percent == "inf"
    assert opp.max_loss == 8.0 * CONTRACT_SIZE
    assert opp.max_loss_percent == 100.0
    assert opp.ytm is None


def test_straddle_break_evens_include_total_commissions_when_rates_provided():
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
            "call_orderbook": _bestlimits(bid=4, bid_vol=10, ask=5, ask_vol=10),
            "put_orderbook": _bestlimits(bid=2, bid_vol=10, ask=3, ask_vol=10),
        }
    }

    opps = StraddleStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) == 1
    opp = opps[0]

    # total_commission per contract: 1000*(5+3)*1% = 80
    assert opp.total_commission == pytest.approx(80.0)
    # long straddle: lower -= c, upper += c where c=80/1000=0.08
    assert opp.break_even_lower == pytest.approx(91.92)
    assert opp.break_even_upper == pytest.approx(108.08)

