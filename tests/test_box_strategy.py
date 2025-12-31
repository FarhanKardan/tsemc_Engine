from strategy_framework.interface import StrategyConfig, StrategyContext
from strategy_framework.strategies.box import BoxStrategy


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


def test_box_strategy_skips_when_leg_not_executable():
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
            "call_orderbook": _bestlimits(bid=10, bid_vol=1, ask=11, ask_vol=1),
            "put_orderbook": _bestlimits(bid=10, bid_vol=1, ask=11, ask_vol=1),
        },
        "110": {
            "calls_contract_name": "C110",
            "puts_contract_name": "P110",
            # Missing bestLimits -> not executable
            "call_orderbook": {"bestLimits": []},
            "put_orderbook": _bestlimits(bid=10, bid_vol=1, ask=11, ask_vol=1),
        },
    }

    opps = BoxStrategy().find_opportunities(ctx=ctx, strikes=strikes, config=config)
    assert opps == []


def test_box_strategy_computes_long_box_profit():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=100.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    # K1=100, K2=110, width=10
    # Long box:
    # buy call K1 @ ask 5
    # sell call K2 @ bid 1
    # buy put  K2 @ ask 5
    # sell put  K1 @ bid 1
    # net_debit = (5+5)-(1+1)=8
    # profit = 10-8=2
    strikes = {
        "100": {
            "calls_contract_name": "C100",
            "puts_contract_name": "P100",
            "call_orderbook": _bestlimits(bid=1, bid_vol=10, ask=5, ask_vol=10),
            "put_orderbook": _bestlimits(bid=1, bid_vol=10, ask=5, ask_vol=10),
        },
        "110": {
            "calls_contract_name": "C110",
            "puts_contract_name": "P110",
            "call_orderbook": _bestlimits(bid=1, bid_vol=10, ask=5, ask_vol=10),
            "put_orderbook": _bestlimits(bid=1, bid_vol=10, ask=5, ask_vol=10),
        },
    }

    opps = BoxStrategy().find_opportunities(ctx=ctx, strikes=strikes, config=config)
    assert len(opps) == 1
    opp = opps[0]
    assert opp.net_debit == 8.0
    assert opp.max_profit == 2.0
    assert opp.max_loss == 0.0
    assert opp.max_contracts == 10
    assert opp.max_profit_percent == 25.0

