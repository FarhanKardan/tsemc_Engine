from adapters.tsetmc.strategy_inputs import map_expiry_slice
from solon_strategy.interface import StrategyConfig, StrategyContext
from solon_strategy.strategies.box import LongBoxStrategy, ShortBoxStrategy
from solon_strategy.constants import CONTRACT_SIZE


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

    opps = LongBoxStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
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

    opps = LongBoxStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) == 1
    opp = opps[0]
    assert opp.net_debit == 8.0 * CONTRACT_SIZE
    assert opp.max_profit == 2.0 * CONTRACT_SIZE
    assert opp.max_loss == 0.0 * CONTRACT_SIZE
    assert opp.max_contracts == 10
    assert opp.max_profit_percent == 25.0


def test_box_strategy_computes_short_box_profit_and_skips_yield():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=100.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    # K1=100, K2=110, width=10
    # Short box:
    # sell call K1 @ bid 5
    # buy  call K2 @ ask 1
    # sell put  K2 @ bid 5
    # buy  put  K1 @ ask 1
    # net_credit = (5+5)-(1+1)=8
    # profit = 8-10=-2
    strikes = {
        "100": {
            "calls_contract_name": "C100",
            "puts_contract_name": "P100",
            "call_orderbook": _bestlimits(bid=5, bid_vol=10, ask=6, ask_vol=10),
            "put_orderbook": _bestlimits(bid=5, bid_vol=10, ask=1, ask_vol=10),
        },
        "110": {
            "calls_contract_name": "C110",
            "puts_contract_name": "P110",
            "call_orderbook": _bestlimits(bid=1, bid_vol=10, ask=1, ask_vol=10),
            "put_orderbook": _bestlimits(bid=5, bid_vol=10, ask=6, ask_vol=10),
        },
    }

    opps = ShortBoxStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) == 1
    opp = opps[0]
    assert opp.net_credit == 8.0 * CONTRACT_SIZE
    assert opp.max_profit == 0.0 * CONTRACT_SIZE
    assert opp.max_loss == 2.0 * CONTRACT_SIZE
    assert opp.ytm is None

