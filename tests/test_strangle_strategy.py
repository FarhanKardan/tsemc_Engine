from adapters.tsetmc.strategy_inputs import map_expiry_slice
from solon_strategy.interface import StrategyConfig, StrategyContext
from solon_strategy.strategies.strangle import StrangleStrategy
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


def test_strangle_requires_kp_lt_s0_lt_kc():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=100.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    # All strikes are either <S0 or >S0 but no valid pair across both? Here only puts below and calls below (invalid).
    strikes = {
        "90": {
            "puts_contract_name": "P90",
            "put_orderbook": _bestlimits(bid=1, bid_vol=10, ask=5, ask_vol=10),
            "calls_contract_name": "C90",
            "call_orderbook": _bestlimits(bid=1, bid_vol=10, ask=5, ask_vol=10),
        },
        "95": {
            "puts_contract_name": "P95",
            "put_orderbook": _bestlimits(bid=1, bid_vol=10, ask=5, ask_vol=10),
            "calls_contract_name": "C95",
            "call_orderbook": _bestlimits(bid=1, bid_vol=10, ask=5, ask_vol=10),
        },
    }

    opps = StrangleStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert opps == []


def test_strangle_skips_when_leg_not_executable():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=100.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    strikes = {
        "90": {
            "puts_contract_name": "P90",
            "put_orderbook": {"bestLimits": []},  # not executable
        },
        "110": {
            "calls_contract_name": "C110",
            "call_orderbook": _bestlimits(bid=1, bid_vol=10, ask=5, ask_vol=10),
        },
    }

    opps = StrangleStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert opps == []


def test_strangle_computes_net_debit_and_break_evens_and_inf_profit():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=100.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    # Kp=90 (put ask 3), Kc=110 (call ask 5)
    # net_debit=8
    # be_lower=90-8=82
    # be_upper=110+8=118
    strikes = {
        "90": {
            "puts_contract_name": "P90",
            "put_orderbook": _bestlimits(bid=1, bid_vol=10, ask=3, ask_vol=10),
        },
        "110": {
            "calls_contract_name": "C110",
            "call_orderbook": _bestlimits(bid=1, bid_vol=10, ask=5, ask_vol=10),
        },
    }

    opps = StrangleStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) == 1
    opp = opps[0]
    assert opp.net_debit == 8.0 * CONTRACT_SIZE
    assert opp.break_even_lower == 82.0
    assert opp.break_even_upper == 118.0
    assert opp.max_profit == "inf"
    assert opp.max_profit_percent == "inf"
    assert opp.max_loss == 8.0 * CONTRACT_SIZE
    assert opp.max_loss_percent == 100.0


def test_strangle_break_evens_include_total_commissions_when_rates_provided():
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
        "90": {
            "puts_contract_name": "P90",
            "put_orderbook": _bestlimits(bid=1, bid_vol=10, ask=3, ask_vol=10),
        },
        "110": {
            "calls_contract_name": "C110",
            "call_orderbook": _bestlimits(bid=1, bid_vol=10, ask=5, ask_vol=10),
        },
    }

    opps = StrangleStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) == 1
    opp = opps[0]

    assert opp.total_commission == pytest.approx(80.0)
    # long strangle: lower -= c, upper += c where c=80/1000=0.08
    assert opp.break_even_lower == pytest.approx(81.92)
    assert opp.break_even_upper == pytest.approx(118.08)

