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


def test_utils_health_requires_token(client):
    r = client.get("/utils/health")
    assert r.status_code == 401


def test_utils_health_ok(client):
    r = client.get("/utils/health", headers={"api-token": "test-token-123"})
    assert r.status_code == 200
    assert r.json() == {"status": True, "message": ""}
