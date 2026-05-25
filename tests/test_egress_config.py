import pytest

from core import egress_config as mod


def test_resolve_empty_by_default(monkeypatch):
    monkeypatch.delenv("EGRESS_IPS", raising=False)
    monkeypatch.setattr(mod, "get_value_json", lambda _k: None)
    ips, source, mult = mod.resolve_egress_ips()
    assert ips == []
    assert source == "none"
    assert mult == 1


def test_resolve_from_env(monkeypatch):
    monkeypatch.setenv("EGRESS_IPS", "203.0.113.1, 203.0.113.2")
    monkeypatch.setattr(mod, "get_value_json", lambda _k: None)
    ips, source, mult = mod.resolve_egress_ips()
    assert ips == ["203.0.113.1", "203.0.113.2"]
    assert source == "env"
    assert mult == 2


def test_app_config_overrides_env(monkeypatch):
    monkeypatch.setenv("EGRESS_IPS", "203.0.113.9")
    monkeypatch.setattr(
        mod,
        "get_value_json",
        lambda _k: {"egress_ips": ["10.0.0.1"]},
    )
    ips, source, mult = mod.resolve_egress_ips()
    assert ips == ["10.0.0.1"]
    assert source == "redis_app_config"
    assert mult == 1


def test_dedupe_and_drop_invalid(monkeypatch):
    monkeypatch.delenv("EGRESS_IPS", raising=False)
    monkeypatch.setattr(
        mod,
        "get_value_json",
        lambda _k: {"egress_ips": ["203.0.113.1", "203.0.113.1", "not-an-ip", "203.0.113.2"]},
    )
    ips, _, mult = mod.resolve_egress_ips()
    assert ips == ["203.0.113.1", "203.0.113.2"]
    assert mult == 2


def test_validate_app_config_egress_ips():
    from core.app_config_store import AppConfigValidationError, validate_app_config

    with pytest.raises(AppConfigValidationError):
        validate_app_config({"egress_ips": "bad"})
    with pytest.raises(AppConfigValidationError):
        validate_app_config({"egress_ips": ["::1"]})
    cfg = validate_app_config({"egress_ips": ["203.0.113.1"]})
    assert cfg["egress_ips"] == ["203.0.113.1"]
