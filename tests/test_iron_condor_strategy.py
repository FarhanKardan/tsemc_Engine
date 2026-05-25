from adapters.tsetmc.strategy_inputs import map_expiry_slice
from solon_strategy.interface import StrategyConfig, StrategyContext
from solon_strategy.strategies.iron_condor import IronCondorStrategy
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


def test_iron_condor_requires_k2_lt_s0_lt_k3():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=200.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    # Strikes all <= S0 -> should produce none due to constraint.
    strikes = {
        "100": {
            "puts_contract_name": "P100",
            "calls_contract_name": "C100",
            "put_orderbook": _bestlimits(bid=1, bid_vol=10, ask=2, ask_vol=10),
            "call_orderbook": _bestlimits(bid=1, bid_vol=10, ask=2, ask_vol=10),
        },
        "150": {
            "puts_contract_name": "P150",
            "calls_contract_name": "C150",
            "put_orderbook": _bestlimits(bid=1, bid_vol=10, ask=2, ask_vol=10),
            "call_orderbook": _bestlimits(bid=1, bid_vol=10, ask=2, ask_vol=10),
        },
        "190": {
            "puts_contract_name": "P190",
            "calls_contract_name": "C190",
            "put_orderbook": _bestlimits(bid=1, bid_vol=10, ask=2, ask_vol=10),
            "call_orderbook": _bestlimits(bid=1, bid_vol=10, ask=2, ask_vol=10),
        },
        "195": {
            "puts_contract_name": "P195",
            "calls_contract_name": "C195",
            "put_orderbook": _bestlimits(bid=1, bid_vol=10, ask=2, ask_vol=10),
            "call_orderbook": _bestlimits(bid=1, bid_vol=10, ask=2, ask_vol=10),
        },
    }

    assert IronCondorStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config) == []


def test_iron_condor_computes_break_evens_and_profit_loss():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=200.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    # Choose K1=100, K2=150, K3=250, K4=300, with K2<S0<K3.
    # Prices:
    # P1_ask=2, P2_bid=5, C3_bid=6, C4_ask=1 => net_credit = (5+6)-(2+1)=8
    # wings: max(50,50)=50 => max_loss=50-8=42
    strikes = {
        "100": {
            "puts_contract_name": "P100",
            "calls_contract_name": "C100",
            "put_orderbook": _bestlimits(bid=1, bid_vol=10, ask=2, ask_vol=9),
            "call_orderbook": _bestlimits(bid=1, bid_vol=10, ask=2, ask_vol=9),
        },
        "150": {
            "puts_contract_name": "P150",
            "calls_contract_name": "C150",
            "put_orderbook": _bestlimits(bid=5, bid_vol=8, ask=6, ask_vol=8),
            "call_orderbook": _bestlimits(bid=1, bid_vol=8, ask=2, ask_vol=8),
        },
        "250": {
            "puts_contract_name": "P250",
            "calls_contract_name": "C250",
            "put_orderbook": _bestlimits(bid=1, bid_vol=7, ask=2, ask_vol=7),
            "call_orderbook": _bestlimits(bid=6, bid_vol=7, ask=7, ask_vol=7),
        },
        "300": {
            "puts_contract_name": "P300",
            "calls_contract_name": "C300",
            "put_orderbook": _bestlimits(bid=1, bid_vol=6, ask=2, ask_vol=6),
            "call_orderbook": _bestlimits(bid=1, bid_vol=6, ask=1, ask_vol=6),
        },
    }

    opps = IronCondorStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) >= 1
    opp = opps[0]
    assert opp.net_credit == 8.0 * CONTRACT_SIZE
    assert opp.max_profit == 8.0 * CONTRACT_SIZE
    assert opp.max_loss == 42.0 * CONTRACT_SIZE
    assert opp.break_even_lower == 150.0 - 8.0
    assert opp.break_even_upper == 250.0 + 8.0
    assert opp.max_contracts == 6


def test_iron_condor_break_evens_include_total_commissions_when_rates_provided():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=200.0,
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
            "put_orderbook": _bestlimits(bid=1, bid_vol=10, ask=2, ask_vol=9),
            "call_orderbook": _bestlimits(bid=1, bid_vol=10, ask=2, ask_vol=9),
        },
        "150": {
            "puts_contract_name": "P150",
            "calls_contract_name": "C150",
            "put_orderbook": _bestlimits(bid=5, bid_vol=8, ask=6, ask_vol=8),
            "call_orderbook": _bestlimits(bid=1, bid_vol=8, ask=2, ask_vol=8),
        },
        "250": {
            "puts_contract_name": "P250",
            "calls_contract_name": "C250",
            "put_orderbook": _bestlimits(bid=1, bid_vol=7, ask=2, ask_vol=7),
            "call_orderbook": _bestlimits(bid=6, bid_vol=7, ask=7, ask_vol=7),
        },
        "300": {
            "puts_contract_name": "P300",
            "calls_contract_name": "C300",
            "put_orderbook": _bestlimits(bid=1, bid_vol=6, ask=2, ask_vol=6),
            "call_orderbook": _bestlimits(bid=1, bid_vol=6, ask=1, ask_vol=6),
        },
    }

    opps = IronCondorStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) >= 1
    opp = opps[0]

    # total_commission per contract: 1000*(2+5+6+1)*1% = 140
    assert opp.total_commission == pytest.approx(140.0)
    # short iron condor: lower += c, upper -= c where c=140/1000=0.14
    assert opp.break_even_lower == pytest.approx(142.14)
    assert opp.break_even_upper == pytest.approx(257.86)

