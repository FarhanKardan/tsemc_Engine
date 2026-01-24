from strategy_framework.interface import StrategyConfig, StrategyContext
from strategy_framework.strategies.straddle import StraddleStrategy
from strategy_framework.constants import CONTRACT_SIZE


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
        "last_update_timestamp": 1,
        "last_update_datetime": "x",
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

    opps = StraddleStrategy().find_opportunities(ctx=ctx, strikes=strikes, config=config)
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

    opps = StraddleStrategy().find_opportunities(ctx=ctx, strikes=strikes, config=config)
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
    assert opp.annualized_yield is None


