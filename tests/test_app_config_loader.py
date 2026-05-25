import os

from core.app_config_loader import load_app_config


def test_load_app_config_allows_env_override_allowed_stocks(monkeypatch, tmp_path):
    p = tmp_path / "app_config.json"
    p.write_text('{"allowed_stocks":["X"]}', encoding="utf-8")

    monkeypatch.setenv("APP_CONFIG_PATH", str(p))
    monkeypatch.setenv("ALLOWED_STOCKS", "اهرم,فولاد")

    cfg = load_app_config()
    assert cfg["allowed_stocks"] == ["اهرم", "فولاد"]


def test_load_app_config_uses_config_no_from_json(monkeypatch, tmp_path):
    p = tmp_path / "app_config.json"
    p.write_text(
        '{"config_no":"2","allowed_stocks_by_config_no":{"2":["فولاد"]}}',
        encoding="utf-8",
    )
    monkeypatch.delenv("CONFIG_NO", raising=False)
    monkeypatch.delenv("ALLOWED_STOCKS", raising=False)
    monkeypatch.setenv("APP_CONFIG_PATH", str(p))
    cfg = load_app_config()
    assert cfg["allowed_stocks"] == ["فولاد"]


def test_load_app_config_allows_profile_selection(monkeypatch, tmp_path):
    p = tmp_path / "app_config.json"
    p.write_text('{"allowed_stocks":["X"],"allowed_stocks_by_config_no":{"2":["فولاد"]}}', encoding="utf-8")

    monkeypatch.delenv("ALLOWED_STOCKS", raising=False)
    monkeypatch.setenv("APP_CONFIG_PATH", str(p))
    monkeypatch.setenv("CONFIG_NO", "2")

    cfg = load_app_config()
    assert cfg["allowed_stocks"] == ["فولاد"]


def test_load_app_config_config_no_from_json(monkeypatch, tmp_path):
    p = tmp_path / "app_config.json"
    p.write_text(
        '{"config_no":"3","allowed_stocks_by_config_no":{"3":["اهرم"]}}',
        encoding="utf-8",
    )

    monkeypatch.delenv("ALLOWED_STOCKS", raising=False)
    monkeypatch.delenv("CONFIG_NO", raising=False)
    monkeypatch.setenv("APP_CONFIG_PATH", str(p))

    cfg = load_app_config()
    assert cfg["allowed_stocks"] == ["اهرم"]


def test_load_app_config_allows_arb_underlyings_env_override(monkeypatch, tmp_path):
    p = tmp_path / "app_config.json"
    p.write_text('{"arb_underlyings":["X"]}', encoding="utf-8")

    monkeypatch.setenv("APP_CONFIG_PATH", str(p))
    monkeypatch.delenv("ALLOWED_STOCKS", raising=False)
    monkeypatch.setenv("ARB_UNDERLYINGS", "اهرم,شستا")

    cfg = load_app_config()
    assert cfg["arb_underlyings"] == ["اهرم", "شستا"]


def test_load_app_config_applies_security_env(monkeypatch, tmp_path):
    p = tmp_path / "app_config.json"
    p.write_text('{"reader_type":"IranStock"}', encoding="utf-8")
    monkeypatch.setenv("APP_CONFIG_PATH", str(p))
    monkeypatch.setenv("INCOMING_API_KEY", "my-secret")
    monkeypatch.setenv("ALLOWED_IPS", "127.0.0.1,10.0.0.1")
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://example.com")

    cfg = load_app_config()
    assert cfg["incoming_api_key"] == "my-secret"
    assert cfg["allowed_ips"] == ["127.0.0.1", "10.0.0.1"]
    assert cfg["allowed_origins"] == ["https://example.com"]


