from unittest.mock import patch

from core.app_config_utils import (
    get_allowed_stocks_from_config,
    get_arb_underlyings_from_config,
    get_arb_underlyings_outside_allowed_from_config,
    get_effective_arb_underlyings,
    get_effective_arb_underlyings_from_config,
)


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


def test_get_effective_arb_underlyings_from_redis(monkeypatch):
    cfg = {
        "arb_underlyings": ["اهرم"],
        "allowed_stocks": ["اهرم", "فولاد"],
    }
    with patch("core.app_config_utils.get_value_json", return_value=cfg):
        assert get_effective_arb_underlyings() == ["اهرم"]
