from strategy_framework.interface import StrategyConfig, StrategyContext
from strategy_framework.strategies.bull_call_spread import BullCallSpreadStrategy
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

    opps = BullCallSpreadStrategy().find_opportunities(ctx=ctx, strikes=strikes, config=config)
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

    opps = BullCallSpreadStrategy().find_opportunities(ctx=ctx, strikes=strikes, config=config)
    assert len(opps) == 1
    opp = opps[0]
    assert opp.net_debit == 4.0 * CONTRACT_SIZE
    assert opp.max_profit == 6.0 * CONTRACT_SIZE
    assert opp.max_loss == 4.0 * CONTRACT_SIZE
    assert opp.break_even == 104.0
    assert opp.ytm == 6.0 / 4.0
    assert opp.annualized_yield == opp.ytm * (365 / 10)
    assert opp.max_contracts == 10


