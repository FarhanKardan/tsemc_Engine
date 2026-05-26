import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from core.app_config_store import (
    AppConfigValidationError,
    get_effective_app_config,
    normalize_put_app_config_payload,
    redact_app_config_for_response,
    set_app_config,
    validate_app_config,
)


def _minimal_config(**overrides):
    base = {
        "reader_type": "IranStock",
    }
    base.update(overrides)
    return base


def test_validate_accepts_max_concurrent_http():
    cfg = _minimal_config(max_concurrent_http=50)
    validate_app_config(cfg)


def test_validate_accepts_tsetmc_request_timeout_seconds():
    cfg = _minimal_config(tsetmc_request_timeout_seconds=60)
    validate_app_config(cfg)


def test_validate_rejects_tsetmc_request_timeout_seconds_out_of_range():
    cfg = _minimal_config(tsetmc_request_timeout_seconds=0)
    with pytest.raises(AppConfigValidationError):
        validate_app_config(cfg)
    cfg = _minimal_config(tsetmc_request_timeout_seconds=301)
    with pytest.raises(AppConfigValidationError):
        validate_app_config(cfg)


def test_validate_rejects_max_concurrent_http_out_of_range():
    cfg = _minimal_config(max_concurrent_http=0)
    with pytest.raises(AppConfigValidationError):
        validate_app_config(cfg)


def test_validate_rejects_unknown_keys():
    cfg = _minimal_config(unknown_field=1)
    with pytest.raises(AppConfigValidationError, match="unknown"):
        validate_app_config(cfg)


def test_normalize_unwraps_get_response_and_strips_env_keys():
    wrapped = {
        "status": True,
        "data": {
            "reader_type": "IranStock",
            "config_no": "1",
            "incoming_api_key": "***",
            "allowed_ips": ["*"],
        },
        "config_source": "redis",
    }
    out = normalize_put_app_config_payload(wrapped)
    assert out["config_no"] == "1"
    assert "incoming_api_key" not in out
    assert "status" not in out


def test_validate_rejects_env_only_keys():
    cfg = _minimal_config(incoming_api_key="secret-key")
    with pytest.raises(AppConfigValidationError, match="environment only"):
        validate_app_config(cfg)


def test_redact_incoming_api_key():
    cfg = {"incoming_api_key": "secret-key", "reader_type": "IranStock"}
    out = redact_app_config_for_response(cfg)
    assert out["incoming_api_key"] == "***"


def test_set_app_config_writes_redis_and_file(monkeypatch, tmp_path):
    cfg = _minimal_config(sort_by="foo", config_no="2")
    redis_store = {}

    def fake_set(key, value):
        redis_store[key] = value
        return True

    def fake_get_json(key):
        raw = redis_store.get(key)
        return json.loads(raw) if raw else None

    monkeypatch.setattr("core.app_config_store.set_value", fake_set)
    monkeypatch.setattr("core.app_config_store.get_value_json", fake_get_json)

    path = tmp_path / "app_config.json"
    effective, source = set_app_config(cfg, config_path=path)

    assert source == "redis"
    assert effective["sort_by"] == "foo"
    assert "incoming_api_key" not in effective
    assert path.exists()
    on_disk = json.loads(path.read_text(encoding="utf-8"))
    assert on_disk["config_no"] == "2"
    assert "incoming_api_key" not in on_disk
    assert fake_get_json("app_config")["sort_by"] == "foo"


def test_set_app_config_resolves_allowed_stocks_from_config_no(monkeypatch, tmp_path):
    cfg = _minimal_config(
        config_no="6",
        allowed_stocks_by_config_no={"6": ["اهرم", "خودرو"]},
    )
    redis_store = {}

    def fake_set(key, value):
        redis_store[key] = value
        return True

    def fake_get_json(key):
        raw = redis_store.get(key)
        return json.loads(raw) if raw else None

    monkeypatch.setattr("core.app_config_store.set_value", fake_set)
    monkeypatch.setattr("core.app_config_store.get_value_json", fake_get_json)

    path = tmp_path / "app_config.json"
    effective, source = set_app_config(cfg, config_path=path)

    assert source == "redis"
    assert effective["allowed_stocks"] == ["اهرم", "خودرو"]
    on_disk = json.loads(path.read_text(encoding="utf-8"))
    assert on_disk["allowed_stocks"] == ["اهرم", "خودرو"]


def test_validate_fetch_seconds_by_tier():
    cfg = _minimal_config(
        scheduling={
            "fetch_seconds_by_tier": {"A": 1, "B": 5, "C": 10},
        }
    )
    validate_app_config(cfg)


def test_validate_rejects_unknown_tier_in_allowed_list():
    cfg = _minimal_config(
        scheduling={"fetch_seconds_by_tier": {"A": 1, "B": 5}},
        allowed_stocks=[{"symbol": "اهرم", "tier": "C"}],
    )
    with pytest.raises(AppConfigValidationError, match="tier"):
        validate_app_config(cfg)


def test_validate_rejects_conflicting_tiers():
    cfg = _minimal_config(
        scheduling={"fetch_seconds_by_tier": {"A": 1, "B": 5}},
        allowed_stocks=[{"symbol": "اهرم", "tier": "A"}],
        allowed_stocks_by_config_no={"2": [{"symbol": "اهرم", "tier": "B"}]},
    )
    with pytest.raises(AppConfigValidationError, match="conflicting"):
        validate_app_config(cfg)


def test_get_effective_app_config_prefers_redis(monkeypatch):
    monkeypatch.setattr(
        "core.app_config_store.get_value_json",
        lambda key: {"reader_type": "IranStock", "sort_by": "x"}
        if key == "app_config"
        else None,
    )
    monkeypatch.setattr("core.app_config_store.load_app_config", lambda: {"from": "file"})
    monkeypatch.setenv("INCOMING_API_KEY", "env-key")
    cfg = get_effective_app_config()
    assert cfg["incoming_api_key"] == "env-key"
    assert cfg["sort_by"] == "x"


def test_commission_defaults_from_app_config(monkeypatch):
    monkeypatch.delenv("DEFAULT_UNDERLYING_BUY_COMMISSION_PCT", raising=False)
    from core.app_config_utils import get_commission_rates_pct_for_symbol

    cfg = _minimal_config(
        commission_defaults={
            "underlying_buy": 0.5,
            "underlying_sell": 0.6,
            "option_buy": 0.7,
            "option_sell": 0.8,
        }
    )
    rates = get_commission_rates_pct_for_symbol(cfg, symbol="اهرم")
    assert rates["underlying_buy"] == 0.5
    assert rates["option_sell"] == 0.8
