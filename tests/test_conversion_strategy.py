from adapters.tsetmc.strategy_inputs import map_expiry_slice
from solon_strategy.interface import StrategyConfig, StrategyContext
from solon_strategy.strategies.conversion import ConversionStrategy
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


def test_conversion_skips_when_option_leg_not_executable():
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
            "put_orderbook": _bestlimits(bid=1, bid_vol=10, ask=2, ask_vol=10),
        }
    }

    opps = ConversionStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert opps == []


def test_conversion_computes_profit_and_yield():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=100.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    # K=110
    # S0=100
    # P_ask=5
    # C_bid=1
    # net_debit = 100 + 5 - 1 = 104
    # profit = 110 - 104 = 6
    strikes = {
        "110": {
            "calls_contract_name": "C110",
            "puts_contract_name": "P110",
            "call_orderbook": _bestlimits(bid=1, bid_vol=10, ask=2, ask_vol=10),
            "put_orderbook": _bestlimits(bid=4, bid_vol=10, ask=5, ask_vol=10),
        }
    }

    opps = ConversionStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) == 1
    opp = opps[0]

    assert opp.net_debit == 104.0 * CONTRACT_SIZE
    assert opp.max_profit == 6.0 * CONTRACT_SIZE
    assert opp.max_loss == 0.0 * CONTRACT_SIZE
    assert opp.max_contracts == 10
    assert opp.contract_names[0] == "X"  # underlying first


