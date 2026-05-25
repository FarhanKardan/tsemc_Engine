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
            "incoming_api_key": "test-token-123",
            "allowed_ips": ["*"],
            "allowed_origins": ["*"],
            "reader_type": "IranStock",
        },
    )


def test_get_app_config_redacts_key(client):
    r = client.get("/config/app_config", headers={"api-token": "test-token-123"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] is True
    assert body["data"]["incoming_api_key"] == "***"


def test_put_app_config_validates(client, monkeypatch):
    r = client.put(
        "/config/app_config",
        headers={"api-token": "test-token-123"},
        json={"allowed_ips": ["*"]},
    )
    assert r.status_code == 400

    written = {}

    def fake_set_app_config(body, **kwargs):
        written.update(body)
        return body, "redis"

    monkeypatch.setattr(main, "set_app_config", fake_set_app_config)

    full = {
        "allowed_ips": ["*"],
        "allowed_origins": ["*"],
        "incoming_api_key": "new-key",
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
