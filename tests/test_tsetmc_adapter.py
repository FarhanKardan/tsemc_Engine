from __future__ import annotations

from adapters.tsetmc.strategy_inputs import map_expiry_slice
from solon_strategy.inputs import BookLevel, QuoteBook
from solon_strategy.strategies.long_call import LongCallStrategy
from solon_strategy.interface import StrategyConfig, StrategyContext


def _bestlimits(bid: int, bid_vol: int, ask: int, ask_vol: int) -> dict:
    return {
        "bestLimits": [
            {"pMeDem": bid, "qTitMeDem": bid_vol, "pMeOf": ask, "qTitMeOf": ask_vol},
        ],
        "last_fetched_timestamp": 1,
        "last_fetched_datetime": "x",
        "last_changed_timestamp": 1,
        "last_changed_datetime": "x",
    }


def test_map_expiry_slice_builds_quote_books():
    raw = {
        "100": {
            "calls_contract_name": "C100",
            "calls_insCode": "111",
            "call_orderbook": _bestlimits(9, 1, 10, 5),
        }
    }
    expiry = map_expiry_slice(raw)
    assert len(expiry.strikes) == 1
    sm = expiry.strikes[0]
    assert sm.strike == 100.0
    assert sm.call is not None
    assert sm.call.contract_name == "C100"
    assert sm.call.instrument_ref == "111"
    assert sm.call.book is not None
    assert sm.call.book.levels[0].ask_price == 10.0


def test_long_call_via_adapter_matches_direct_slice():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=100.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)
    raw = {
        "100": {
            "calls_contract_name": "C100",
            "call_orderbook": _bestlimits(0, 0, 10, 3),
        }
    }
    expiry = map_expiry_slice(raw)
    opps = LongCallStrategy().find_opportunities(ctx=ctx, expiry=expiry, config=config)
    assert len(opps) == 1
    assert opps[0].net_debit is not None
    assert opps[0].break_even == 110.0
