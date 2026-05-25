from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

import main


def _fake_config_app(monkeypatch, payload: dict) -> TestClient:
    def fake_get_value_json(key: str):
        if key == "app_config":
            return payload
        return None

    monkeypatch.setattr(main, "get_value_json", fake_get_value_json)
    return TestClient(main.app)


@pytest.fixture
def client(monkeypatch):
    return _fake_config_app(
        monkeypatch,
        {
            "incoming_api_key": "test-token-123",
            "reader_type": "IranStock",
        },
    )


def test_get_rate_limit_requires_token(client):
    r = client.get("/utils/get_rate_limit")
    assert r.status_code == 401


def test_get_rate_limit_returns_envelope(client, monkeypatch):
    mock_status = {
        "available_tokens": 847,
        "tokens_raw": 847.3,
        "max_items": 1200,
        "window_seconds": 60,
        "max_batch_size": 30,
        "refill_rate_per_second": 20.0,
        "next_batch_size": 30,
        "last_refill_unix": 1716635123.45,
        "config_source": "env",
        "redis_available": True,
        "queue_length": 12,
    }
    monkeypatch.setattr(
        main.tsetmc_service,
        "get_rate_limit_status",
        MagicMock(return_value=mock_status),
    )

    r = client.get("/utils/get_rate_limit", headers={"api-token": "test-token-123"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] is True
    assert body["message"] == ""
    assert body["data"] == mock_status
