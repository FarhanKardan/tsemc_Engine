from adapters.tsetmc.strategy_inputs import map_expiry_slice
from solon_strategy.interface import StrategyConfig, StrategyContext
from solon_strategy.strategies.short_call import ShortCallStrategy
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

    opps = ShortCallStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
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

    opps = ShortCallStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) == 1
    opp = opps[0]
    assert opp.net_credit == 7.0 * CONTRACT_SIZE
    assert opp.max_profit == 7.0 * CONTRACT_SIZE
    # Max profit equals net credit for SHORT_CALL.
    assert opp.max_profit == opp.net_credit
    assert opp.break_even == 107.0
    assert opp.max_profit_percent is None
    assert opp.max_loss == "inf"
    assert opp.max_loss_percent == "inf"
    assert opp.RiskReward == "inf"
    assert opp.ytm is None
    assert opp.max_contracts == 12


def test_short_call_break_even_includes_total_commissions_when_rates_provided():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=90.0,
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
            "calls_contract_name": "C100",
            "call_orderbook": _bestlimits(bid=7, bid_vol=12, ask=8, ask_vol=10),
        }
    }

    opps = ShortCallStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) == 1
    opp = opps[0]

    # total_commission per contract: 1000 * 7 * 1% = 70
    assert opp.total_commission == pytest.approx(70.0)
    # break_even = K + net_credit - (total_commission/1000) = 107 - 0.07
    assert opp.break_even == pytest.approx(106.93)

@pytest.mark.parametrize(
    "k,bid,bid_vol,ask,ask_vol,underlying_price,min_required_volume,expect_opps",
    [
        # typical ITM/OTM doesn’t matter for formula; just vary numbers
        (100, 7, 12, 8, 10, 90.0, 1, 1),
        (200, 15, 5, 16, 20, 210.0, 1, 1),
        (50, 1, 100, 2, 1, 55.0, 1, 1),
        # liquidity filter: bid_vol below min_required_volume -> no opp
        (100, 7, 1, 8, 10, 90.0, 2, 0),
        # executable price must be >0; bid=0 should be rejected by not-executable rule
        (100, 0, 10, 1, 10, 90.0, 1, 0),
    ],
)
def test_short_call_various_numbers(
    k, bid, bid_vol, ask, ask_vol, underlying_price, min_required_volume, expect_opps
):
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=float(underlying_price),
    )
    config = StrategyConfig(min_required_volume=min_required_volume, day_count=365)

    strikes = {
        str(k): {
            "calls_contract_name": f"C{int(k)}",
            "call_orderbook": _bestlimits(bid=bid, bid_vol=bid_vol, ask=ask, ask_vol=ask_vol),
        }
    }

    opps = ShortCallStrategy().find_opportunities(ctx=ctx, expiry=map_expiry_slice(strikes), config=config)
    assert len(opps) == expect_opps
    if not opps:
        return

    opp = opps[0]
    assert opp.net_credit == float(bid) * CONTRACT_SIZE
    assert opp.max_profit == float(bid) * CONTRACT_SIZE
    assert opp.max_profit == opp.net_credit
    assert opp.break_even == float(k) + float(bid)
    assert opp.max_profit_percent is None
    assert opp.max_loss == "inf"
    assert opp.max_loss_percent == "inf"
    assert opp.RiskReward == "inf"
    assert opp.max_contracts == int(bid_vol)

