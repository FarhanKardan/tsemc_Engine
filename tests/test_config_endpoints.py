import pytest
from fastapi.testclient import TestClient

import main


def _fake_config_app(monkeypatch, payload: dict) -> TestClient:
    def fake_get_value_json(key: str):
        if key == "app_config":
            return payload
        return None

    monkeypatch.setattr(main, "get_value_json", fake_get_value_json)
    monkeypatch.setattr("core.app_config_store.get_value_json", fake_get_value_json)
    monkeypatch.setattr("core.redis_client.get_value_json", fake_get_value_json)
    return TestClient(main.app)


@pytest.fixture
def client(monkeypatch):
    return _fake_config_app(
        monkeypatch,
        {
            "reader_type": "IranStock",
        },
    )


def test_get_app_config_redacts_key(client):
    r = client.get("/config/app_config", headers={"api-token": "test-token-123"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] is True
    assert body["data"]["incoming_api_key"] == "***"


def test_put_app_config_accepts_get_response_wrapper(client, monkeypatch):
    written = {}

    def fake_set_app_config(body, **kwargs):
        written.update(body)
        return body, "redis"

    monkeypatch.setattr(main, "set_app_config", fake_set_app_config)

    r = client.put(
        "/config/app_config",
        headers={"api-token": "test-token-123"},
        json={
            "status": True,
            "message": "",
            "data": {"reader_type": "IranStock", "config_no": "5"},
            "config_source": "redis",
        },
    )
    assert r.status_code == 200
    assert written["config_no"] == "5"
    assert "incoming_api_key" not in written


def test_put_app_config_strips_env_only_keys_from_get_data(client, monkeypatch):
    written = {}

    def fake_set_app_config(body, **kwargs):
        written.update(body)
        return body, "redis"

    monkeypatch.setattr(main, "set_app_config", fake_set_app_config)

    r = client.put(
        "/config/app_config",
        headers={"api-token": "test-token-123"},
        json={
            "reader_type": "IranStock",
            "config_no": "2",
            "incoming_api_key": "***",
            "allowed_ips": ["*"],
            "allowed_origins": ["*"],
        },
    )
    assert r.status_code == 200
    assert written["config_no"] == "2"
    assert "incoming_api_key" not in written
    assert "allowed_ips" not in written


def test_put_app_config_validates(client, monkeypatch):
    written = {}

    def fake_set_app_config(body, **kwargs):
        written.update(body)
        return body, "redis"

    monkeypatch.setattr(main, "set_app_config", fake_set_app_config)

    full = {
        "reader_type": "IranStock",
        "config_no": "3",
    }
    r = client.put(
        "/config/app_config",
        headers={"api-token": "test-token-123"},
        json=full,
    )
    assert r.status_code == 200
    assert written["config_no"] == "3"
    assert r.json()["data"]["incoming_api_key"] == "***"
