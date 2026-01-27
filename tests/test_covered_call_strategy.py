from strategy_framework.interface import StrategyConfig, StrategyContext
from strategy_framework.strategies.covered_call import CoveredCallStrategy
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


def test_covered_call_skips_when_leg_not_executable():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=100.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    strikes = {"110": {"calls_contract_name": "C110", "call_orderbook": {"bestLimits": []}}}
    assert CoveredCallStrategy().find_opportunities(ctx=ctx, strikes=strikes, config=config) == []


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

    opps = CoveredCallStrategy().find_opportunities(ctx=ctx, strikes=strikes, config=config)
    assert len(opps) == 1
    opp = opps[0]
    assert opp.net_debit == 93.0 * CONTRACT_SIZE
    assert opp.max_profit == 17.0 * CONTRACT_SIZE
    assert opp.max_loss == 93.0 * CONTRACT_SIZE
    assert opp.break_even == 93.0
    assert opp.max_contracts == 12


