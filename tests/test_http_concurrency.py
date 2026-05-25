from core.http_concurrency import DEFAULT_MAX_CONCURRENT_HTTP, resolve_max_concurrent_http


def test_resolve_max_concurrent_http_env_default(monkeypatch):
    monkeypatch.delenv("MAX_CONCURRENT_HTTP", raising=False)
    monkeypatch.setattr("core.http_concurrency.get_value_json", lambda _k: None)
    limit, source = resolve_max_concurrent_http()
    assert limit == DEFAULT_MAX_CONCURRENT_HTTP
    assert source == "env"


def test_resolve_max_concurrent_http_from_app_config(monkeypatch):
    monkeypatch.setattr(
        "core.http_concurrency.get_value_json",
        lambda _k: {"max_concurrent_http": 25},
    )
    limit, source = resolve_max_concurrent_http()
    assert limit == 25
    assert source == "redis_app_config"
