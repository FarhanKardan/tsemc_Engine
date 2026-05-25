from adapters.tsetmc.strategy_inputs import map_expiry_slice
from solon_strategy.interface import StrategyConfig, StrategyContext
from solon_strategy.strategies.iron_butterfly import IronButterflyStrategy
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


def test_iron_butterfly_skips_when_center_missing_contract_names():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=105.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    strikes = {
        "100": {"puts_contract_name": "P100", "put_orderbook": _bestlimits(1, 10, 2, 10)},
        "110": {"puts_contract_name": "P110", "put_orderbook": _bestlimits(1, 10, 2, 10)},  # missing call name
        "120": {"calls_contract_name": "C120", "call_orderbook": _bestlimits(1, 10, 2, 10)},
    }
    assert IronButterflyStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config) == []


def test_iron_butterfly_computes_break_evens():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=105.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    # strikes: 100, 110, 120, center closest to S0=105 is 110
    # net_credit = (P110_bid + C110_bid) - (P100_ask + C120_ask)
    # choose: P110_bid=6, C110_bid=7, P100_ask=2, C120_ask=1 => net_credit=10
    strikes = {
        "100": {
            "puts_contract_name": "P100",
            "calls_contract_name": "C100",
            "put_orderbook": _bestlimits(bid=1, bid_vol=10, ask=2, ask_vol=10),
            "call_orderbook": _bestlimits(bid=1, bid_vol=10, ask=2, ask_vol=10),
        },
        "110": {
            "puts_contract_name": "P110",
            "calls_contract_name": "C110",
            "put_orderbook": _bestlimits(bid=6, bid_vol=9, ask=7, ask_vol=9),
            "call_orderbook": _bestlimits(bid=7, bid_vol=8, ask=8, ask_vol=8),
        },
        "120": {
            "puts_contract_name": "P120",
            "calls_contract_name": "C120",
            "put_orderbook": _bestlimits(bid=1, bid_vol=7, ask=2, ask_vol=7),
            "call_orderbook": _bestlimits(bid=1, bid_vol=7, ask=1, ask_vol=7),
        },
    }

    opps = IronButterflyStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) >= 1
    opp = opps[0]
    assert opp.net_credit == 10.0 * CONTRACT_SIZE
    assert opp.max_profit == 10.0 * CONTRACT_SIZE
    assert opp.break_even_lower == 110.0 - 10.0
    assert opp.break_even_upper == 110.0 + 10.0
    # max_contracts is min(volume across 4 legs): min(10, 9, 8, 7) = 7
    assert opp.max_contracts == 7


def test_iron_butterfly_break_evens_include_total_commissions_when_rates_provided():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=105.0,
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
            "puts_contract_name": "P100",
            "calls_contract_name": "C100",
            "put_orderbook": _bestlimits(bid=1, bid_vol=10, ask=2, ask_vol=10),
            "call_orderbook": _bestlimits(bid=1, bid_vol=10, ask=2, ask_vol=10),
        },
        "110": {
            "puts_contract_name": "P110",
            "calls_contract_name": "C110",
            "put_orderbook": _bestlimits(bid=6, bid_vol=9, ask=7, ask_vol=9),
            "call_orderbook": _bestlimits(bid=7, bid_vol=8, ask=8, ask_vol=8),
        },
        "120": {
            "puts_contract_name": "P120",
            "calls_contract_name": "C120",
            "put_orderbook": _bestlimits(bid=1, bid_vol=7, ask=2, ask_vol=7),
            "call_orderbook": _bestlimits(bid=1, bid_vol=7, ask=1, ask_vol=7),
        },
    }

    opps = IronButterflyStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) >= 1
    opp = opps[0]

    # total_commission per contract: 1000*(2+6+7+1)*1% = 160
    assert opp.total_commission == pytest.approx(160.0)
    # short iron butterfly: lower += c, upper -= c where c=160/1000=0.16
    assert opp.break_even_lower == pytest.approx(100.16)
    assert opp.break_even_upper == pytest.approx(119.84)

