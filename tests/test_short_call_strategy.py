from strategy_framework.interface import StrategyConfig, StrategyContext
from strategy_framework.strategies.short_call import ShortCallStrategy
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


def test_short_call_skips_when_leg_not_executable():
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

    opps = ShortCallStrategy().find_opportunities(ctx=ctx, strikes=strikes, config=config)
    assert opps == []


def test_short_call_computes_break_even_and_infinite_loss():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=90.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    # K=100, call bid 7 -> net_credit=7
    # break_even = 107
    strikes = {
        "100": {
            "calls_contract_name": "C100",
            "call_orderbook": _bestlimits(bid=7, bid_vol=12, ask=8, ask_vol=10),
        }
    }

    opps = ShortCallStrategy().find_opportunities(ctx=ctx, strikes=strikes, config=config)
    assert len(opps) == 1
    opp = opps[0]
    assert opp.net_credit == 7.0 * CONTRACT_SIZE
    assert opp.max_profit == 7.0 * CONTRACT_SIZE
    assert opp.break_even == 107.0
    assert opp.max_profit_percent is None
    assert opp.max_loss == "inf"
    assert opp.max_loss_percent == "inf"
    assert opp.RiskReward == "inf"
    assert opp.ytm is None
    assert opp.annualized_yield is None
    assert opp.max_contracts == 12


