import pytest
from solon_strategy.constants import CONTRACT_SIZE
from solon_strategy.interface import StrategyConfig, StrategyContext
from solon_strategy.strategies.box import LongBoxStrategy
from solon_strategy.types import InstrumentType, Side

from adapters.tsetmc.strategy_inputs import map_expiry_slice
from services.arb_opportunity_mapper import (
    map_fetcher_chain_to_tsetmc_expiry,
    opportunity_to_legacy_arb_payload,
    pick_best_long_box_opportunity,
)


def _bestlimits(bid: int, bid_vol: int, ask: int, ask_vol: int):
    return {
        "bestLimits": [
            {
                "pMeDem": bid,
                "qTitMeDem": bid_vol,
                "pMeOf": ask,
                "qTitMeOf": ask_vol,
            }
        ]
    }


def _profitable_long_box_strikes():
    return {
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


def test_map_fetcher_chain_to_tsetmc_expiry():
    chain = {
        "strikes": {
            "1000": {
                "call": {"best_bid": 90, "bid_vol": 10, "best_ask": 100, "ask_vol": 50},
                "put": {"best_bid": 80, "bid_vol": 10, "best_ask": 90, "ask_vol": 50},
            }
        }
    }
    raw = map_fetcher_chain_to_tsetmc_expiry(chain)
    assert "1000" in raw
    assert raw["1000"]["call_orderbook"]["bestLimits"][0]["pMeOf"] == 100


def test_opportunity_to_legacy_arb_payload_matches_framework_units():
    ctx = StrategyContext(
        underlying_asset="اهرم",
        expiry_date="1404/08/15",
        remaining_days_to_expiry=30,
        underlying_price=20000.0,
    )
    config = StrategyConfig(min_required_volume=1)
    expiry = map_expiry_slice(_profitable_long_box_strikes())
    opps = LongBoxStrategy().find_opportunities(ctx=ctx, expiry=expiry, config=config)
    best = pick_best_long_box_opportunity(opps)
    assert best is not None

    payload = opportunity_to_legacy_arb_payload(
        best, symbol="اهرم", timestamp="2026-05-25 12:00:00"
    )

    assert payload["Symbol"] == "اهرم"
    assert payload["Strike_Low"] == 100.0
    assert payload["Strike_High"] == 110.0
    assert payload["Profit"] == pytest.approx(2.0)
    assert payload["Cost"] == pytest.approx(8.0)
    assert payload["Buy_Call_Price"] == 5.0
    assert payload["Sell_Put_Price"] == 1.0

