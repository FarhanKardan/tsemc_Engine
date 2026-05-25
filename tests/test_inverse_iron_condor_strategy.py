from adapters.tsetmc.strategy_inputs import map_expiry_slice
from solon_strategy.interface import StrategyConfig, StrategyContext
from solon_strategy.strategies.inverse_iron_condor import InverseIronCondorStrategy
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


def test_inverse_iron_condor_respects_inner_strikes_constraint_k2_lt_s0_lt_k3():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=100.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    # Only possible inner choices would have k2=110 (not < s0) or k3=90 (not > s0) => no opps.
    strikes = {
        "80": {
            "puts_contract_name": "P80",
            "put_orderbook": _bestlimits(bid=1, bid_vol=10, ask=2, ask_vol=10),
        },
        "110": {
            "puts_contract_name": "P110",
            "put_orderbook": _bestlimits(bid=6, bid_vol=10, ask=7, ask_vol=10),
        },
        "90": {
            "calls_contract_name": "C90",
            "call_orderbook": _bestlimits(bid=12, bid_vol=10, ask=13, ask_vol=10),
        },
        "120": {
            "calls_contract_name": "C120",
            "call_orderbook": _bestlimits(bid=2, bid_vol=10, ask=3, ask_vol=10),
        },
    }

    opps = InverseIronCondorStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert opps == []


def test_inverse_iron_condor_computes_net_debit_profit_and_break_evens_and_yield():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=100.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    # Choose:
    # K1=80 (sell put bid 1)
    # K2=90 (buy put ask 4)
    # K3=110 (buy call ask 5)
    # K4=120 (sell call bid 2)
    # net_debit = (4-1)+(5-2)=6
    # Wp=10, Wc=10 => max_profit=10-6=4
    # be_lower=90-6=84, be_upper=110+6=116
    strikes = {
        "80": {
            "puts_contract_name": "P80",
            "put_orderbook": _bestlimits(bid=1, bid_vol=9, ask=2, ask_vol=10),
        },
        "90": {
            "puts_contract_name": "P90",
            "put_orderbook": _bestlimits(bid=3, bid_vol=11, ask=4, ask_vol=8),
        },
        "110": {
            "calls_contract_name": "C110",
            "call_orderbook": _bestlimits(bid=4, bid_vol=12, ask=5, ask_vol=7),
        },
        "120": {
            "calls_contract_name": "C120",
            "call_orderbook": _bestlimits(bid=2, bid_vol=6, ask=3, ask_vol=10),
        },
    }

    opps = InverseIronCondorStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) == 1
    opp = opps[0]
    assert opp.net_debit == 6.0 * CONTRACT_SIZE
    assert opp.max_loss == 6.0 * CONTRACT_SIZE
    assert opp.max_profit == 4.0 * CONTRACT_SIZE
    assert opp.break_even_lower == 84.0
    assert opp.break_even_upper == 116.0
    assert opp.max_contracts == 6  # min(9,8,7,6)


def test_inverse_iron_condor_break_evens_include_total_commissions_when_rates_provided():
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
        "80": {
            "puts_contract_name": "P80",
            "put_orderbook": _bestlimits(bid=1, bid_vol=9, ask=2, ask_vol=10),
        },
        "90": {
            "puts_contract_name": "P90",
            "put_orderbook": _bestlimits(bid=3, bid_vol=11, ask=4, ask_vol=8),
        },
        "110": {
            "calls_contract_name": "C110",
            "call_orderbook": _bestlimits(bid=4, bid_vol=12, ask=5, ask_vol=7),
        },
        "120": {
            "calls_contract_name": "C120",
            "call_orderbook": _bestlimits(bid=2, bid_vol=6, ask=3, ask_vol=10),
        },
    }

    opps = InverseIronCondorStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) == 1
    opp = opps[0]

    # total_commission per contract: 1000*(1+4+5+2)*1% = 120
    assert opp.total_commission == pytest.approx(120.0)
    # long inverse iron condor: lower -= c, upper += c where c=120/1000=0.12
    assert opp.break_even_lower == pytest.approx(83.88)
    assert opp.break_even_upper == pytest.approx(116.12)

def test_inverse_iron_condor_skips_when_any_leg_not_executable():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=100.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    strikes = {
        "80": {
            "puts_contract_name": "P80",
            "put_orderbook": _bestlimits(bid=1, bid_vol=10, ask=2, ask_vol=10),
        },
        "90": {
            "puts_contract_name": "P90",
            "put_orderbook": {"bestLimits": []},  # not executable BUY put ask
        },
        "110": {
            "calls_contract_name": "C110",
            "call_orderbook": _bestlimits(bid=4, bid_vol=10, ask=5, ask_vol=10),
        },
        "120": {
            "calls_contract_name": "C120",
            "call_orderbook": _bestlimits(bid=2, bid_vol=10, ask=3, ask_vol=10),
        },
    }

    opps = InverseIronCondorStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert opps == []


