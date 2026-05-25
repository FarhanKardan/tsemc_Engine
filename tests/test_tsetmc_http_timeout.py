from core.tsetmc_http_timeout import (
    DEFAULT_TSETMC_REQUEST_TIMEOUT_SECONDS,
    MAX_TSETMC_REQUEST_TIMEOUT_SECONDS,
    MIN_TSETMC_REQUEST_TIMEOUT_SECONDS,
    resolve_tsetmc_request_timeout_seconds,
)


def test_resolve_tsetmc_request_timeout_env_default(monkeypatch):
    monkeypatch.delenv("TSETMC_REQUEST_TIMEOUT_SECONDS", raising=False)
    monkeypatch.setattr("core.tsetmc_http_timeout.get_value_json", lambda _k: None)
    timeout, source = resolve_tsetmc_request_timeout_seconds()
    assert timeout == DEFAULT_TSETMC_REQUEST_TIMEOUT_SECONDS
    assert source == "env"


def test_resolve_tsetmc_request_timeout_from_app_config(monkeypatch):
    monkeypatch.setattr(
        "core.tsetmc_http_timeout.get_value_json",
        lambda _k: {"tsetmc_request_timeout_seconds": 25},
    )
    timeout, source = resolve_tsetmc_request_timeout_seconds()
    assert timeout == 25
    assert source == "redis_app_config"


def test_resolve_tsetmc_request_timeout_clamps_high(monkeypatch):
    monkeypatch.delenv("TSETMC_REQUEST_TIMEOUT_SECONDS", raising=False)
    monkeypatch.setattr(
        "core.tsetmc_http_timeout.get_value_json",
        lambda _k: {"tsetmc_request_timeout_seconds": 9999},
    )
    timeout, _ = resolve_tsetmc_request_timeout_seconds()
    assert timeout == MAX_TSETMC_REQUEST_TIMEOUT_SECONDS


def test_resolve_tsetmc_request_timeout_clamps_low(monkeypatch):
    monkeypatch.delenv("TSETMC_REQUEST_TIMEOUT_SECONDS", raising=False)
    monkeypatch.setattr(
        "core.tsetmc_http_timeout.get_value_json",
        lambda _k: {"tsetmc_request_timeout_seconds": 0},
    )
    timeout, _ = resolve_tsetmc_request_timeout_seconds()
    assert timeout == MIN_TSETMC_REQUEST_TIMEOUT_SECONDS
