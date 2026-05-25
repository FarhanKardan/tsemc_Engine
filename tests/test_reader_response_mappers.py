import json
from pathlib import Path

from services.reader_response_mappers import (
    map_tsetmc_option_chain_by_symbol,
    map_tsetmc_optionchain_all,
    map_tsetmc_underlying_overview_all,
    map_tsetmc_underlying_snapshot,
    serialize_generic,
)


def _vendor_underlying_path() -> Path:
    return Path(__file__).resolve().parent.parent / "sample_responces" / "openapi" / "get_underlying_overview_by_symbol.json"


def test_map_underlying_from_vendored_sample():
    raw = json.loads(_vendor_underlying_path().read_text(encoding="utf-8"))
    g = map_tsetmc_underlying_snapshot("TEST", raw)
    assert g.symbol == "TEST"
    assert g.close_price == 31090
    assert g.last_fetched_datetime == "2026/02/15T15:34:15"
    assert g.state is not None
    assert g.state.supervision_title == "مجاز"


def test_map_underlying_overview_all_fills_ins_code_from_key():
    raw = {
        "12345": {
            "last_fetched_timestamp": 1,
            "last_fetched_datetime": "x",
            "last_changed_timestamp": 1,
            "last_changed_datetime": "x",
            "data": {"insCode": "0", "pClosing": 100},
        }
    }
    out = map_tsetmc_underlying_overview_all(raw)
    assert "12345" in out
    assert out["12345"].ins_code == "12345"
    assert out["12345"].close_price == 100


def test_map_option_chain_minimal():
    raw = {
        "20260218": {
            "12000": {
                "strike_price": 12000,
                "puts_contract_name": "P",
                "calls_contract_name": "C",
                "puts_open_interests": 1,
                "calls_open_interests": 2,
                "puts_volume": 3,
                "calls_volume": 4,
                "puts_insCode": "pi",
                "calls_insCode": "ci",
                "last_fetched_timestamp": 100,
                "last_fetched_datetime": "fetch-t",
                "last_changed_timestamp": 90,
                "last_changed_datetime": "change-t",
                "put_orderbook": {"bestLimits": [], "last_fetched_timestamp": 9, "last_fetched_datetime": "t", "last_changed_timestamp": 9, "last_changed_datetime": "t"},
                "call_orderbook": {"bestLimits": [], "last_fetched_timestamp": 9, "last_fetched_datetime": "t", "last_changed_timestamp": 9, "last_changed_datetime": "t"},
                "puts_sell_price": 2,
                "puts_buy_price": 0,
                "calls_sell_price": 11,
                "calls_buy_price": 10,
            }
        }
    }
    g = map_tsetmc_option_chain_by_symbol("اهرم", raw)
    assert g.symbol == "اهرم"
    assert len(g.expiries) == 1
    assert g.expiries[0].expiry_yyyymmdd == "20260218"
    assert len(g.expiries[0].strikes) == 1
    s = g.expiries[0].strikes[0]
    assert s.strike == 12000.0
    assert s.last_fetched_timestamp == 100
    assert s.last_fetched_datetime == "fetch-t"
    assert s.last_changed_timestamp == 90
    assert s.last_changed_datetime == "change-t"
    assert s.puts_bid == 0
    assert s.calls_ask == 11


def test_map_optionchain_all_two_symbols():
    raw = {"س": {"20260101": {}}, "ت": {}}
    out = map_tsetmc_optionchain_all(raw)
    assert set(out.keys()) == {"س", "ت"}
    assert out["ت"].expiries == []


def test_serialize_generic_nested_models():
    d = map_tsetmc_underlying_overview_all(
        {"1": {"last_fetched_timestamp": 0, "last_fetched_datetime": "", "last_changed_timestamp": 0, "last_changed_datetime": "", "data": {"insCode": "1", "pClosing": 5}}}
    )
    dumped = serialize_generic(d)
    assert dumped["1"]["close_price"] == 5
