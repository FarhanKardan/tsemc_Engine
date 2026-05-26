import pytest
from unittest.mock import patch

from core.app_config_utils import (
    StockTierConflictError,
    build_stock_tier_by_symbol,
    get_allowed_stocks_from_config,
    get_arb_underlyings_from_config,
    get_arb_underlyings_outside_allowed_from_config,
    get_effective_arb_underlyings,
    get_effective_arb_underlyings_from_config,
    parse_allowed_stock_list,
    resolve_underlying_symbol_for_fetch,
)
from core.runtime_config import resolve_fetch_interval_seconds


def test_get_allowed_stocks_from_config_prefers_by_config_no():
    cfg = {
        "allowed_stocks": ["X"],
        "allowed_stocks_by_config_no": {"2": ["فولاد", "اهرم"]},
    }
    assert get_allowed_stocks_from_config(cfg, config_no="2") == ["فولاد", "اهرم"]


def test_get_allowed_stocks_from_config_falls_back_to_allowed_stocks():
    cfg = {"allowed_stocks": ["اهرم"]}
    assert get_allowed_stocks_from_config(cfg, config_no="99") == ["اهرم"]


def test_get_arb_underlyings_from_config_missing_or_empty():
    assert get_arb_underlyings_from_config({}) == []
    assert get_arb_underlyings_from_config({"arb_underlyings": []}) == []


def test_get_arb_underlyings_from_config_list_and_string():
    assert get_arb_underlyings_from_config({"arb_underlyings": ["اهرم", "شستا"]}) == [
        "اهرم",
        "شستا",
    ]
    assert get_arb_underlyings_from_config({"arb_underlyings": "اهرم,فولاد"}) == [
        "اهرم",
        "فولاد",
    ]


def test_get_effective_arb_underlyings_intersection():
    cfg = {
        "arb_underlyings": ["اهرم", "شستا", "فولاد"],
        "allowed_stocks_by_config_no": {"2": ["اهرم", "فولاد"]},
    }
    assert get_effective_arb_underlyings_from_config(cfg, config_no="2") == [
        "اهرم",
        "فولاد",
    ]


def test_get_arb_underlyings_outside_allowed():
    cfg = {
        "arb_underlyings": ["اهرم", "شستا"],
        "allowed_stocks": ["اهرم"],
    }
    assert get_arb_underlyings_outside_allowed_from_config(cfg) == ["شستا"]


def test_parse_allowed_stock_list_mixed_entries():
    raw = [
        "شستا",
        {"symbol": "اهرم", "tier": "A"},
        {"symbol": "خودرو", "tier": "b"},
    ]
    assert parse_allowed_stock_list(raw) == ["شستا", "اهرم", "خودرو"]


def test_build_stock_tier_by_symbol_global_map():
    cfg = {
        "allowed_stocks": [{"symbol": "اهرم", "tier": "A"}],
        "allowed_stocks_by_config_no": {
            "6": [{"symbol": "خودرو", "tier": "B"}],
        },
    }
    assert build_stock_tier_by_symbol(cfg) == {"اهرم": "A", "خودرو": "B"}


def test_build_stock_tier_by_symbol_conflict():
    cfg = {
        "allowed_stocks": [{"symbol": "اهرم", "tier": "A"}],
        "allowed_stocks_by_config_no": {"2": [{"symbol": "اهرم", "tier": "B"}]},
    }
    with pytest.raises(StockTierConflictError):
        build_stock_tier_by_symbol(cfg, raise_on_conflict=True)


def test_resolve_fetch_interval_seconds_tier_and_override():
    cfg = {
        "allowed_stocks": [{"symbol": "اهرم", "tier": "B"}],
        "scheduling": {
            "fetch_default_seconds": 60,
            "fetch_seconds_by_tier": {"A": 1, "B": 5, "C": 10},
        },
        "stocks_configs": {"contract1": {"fetch_interval_seconds": 99}},
    }
    assert resolve_fetch_interval_seconds(
        cfg, symbol="اهرم", config_key="contract1", config_bucket="stocks_configs"
    ) == 99
    assert resolve_fetch_interval_seconds(
        cfg, symbol="اهرم", config_key="other", config_bucket="stocks_configs"
    ) == 5
    assert resolve_fetch_interval_seconds(
        cfg, symbol="شستا", config_bucket="stocks_configs"
    ) == 60


def test_resolve_underlying_symbol_for_fetch():
    tiers = {"اهرم": "A"}
    mapping = {"اهرم": "12345"}
    assert resolve_underlying_symbol_for_fetch("اهرم", symbol_to_inscode=mapping, tier_by_symbol=tiers) == "اهرم"
    assert resolve_underlying_symbol_for_fetch("12345", symbol_to_inscode=mapping, tier_by_symbol=tiers) == "اهرم"


def test_get_effective_arb_underlyings_from_redis(monkeypatch):
    cfg = {
        "arb_underlyings": ["اهرم"],
        "allowed_stocks": ["اهرم", "فولاد"],
    }
    with patch("core.app_config_utils.get_value_json", return_value=cfg):
        assert get_effective_arb_underlyings() == ["اهرم"]
