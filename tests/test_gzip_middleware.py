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


def _large_underlying_overview() -> dict:
    return {f"ins_{i}": {"payload": "x" * 400} for i in range(80)}


@pytest.fixture
def client(monkeypatch):
    overview = _large_underlying_overview()

    async def fake_get_underlying_overview():
        return overview

    monkeypatch.setattr(
        main.tsetmc_service,
        "get_underlying_overview",
        fake_get_underlying_overview,
    )
    return _fake_config_app(monkeypatch, {"reader_type": "IranStock"})


_AUTH = {"api-token": "test-token-123"}
_GZIP = {"Accept-Encoding": "gzip"}
_IDENTITY = {"Accept-Encoding": "identity"}


def test_large_json_gzip_when_accept_encoding(client):
    r_gzip = client.get(
        "/data/get_underlying_overview",
        headers={**_AUTH, **_GZIP},
    )
    r_plain = client.get(
        "/data/get_underlying_overview",
        headers={**_AUTH, **_IDENTITY},
    )
    assert r_gzip.status_code == 200
    assert r_plain.status_code == 200
    assert r_gzip.headers.get("content-encoding") == "gzip"
    assert r_plain.headers.get("content-encoding") is None
    assert len(r_plain.content) >= 1000


def test_large_json_no_gzip_without_accept_encoding(client):
    r = client.get(
        "/data/get_underlying_overview",
        headers={**_AUTH, **_IDENTITY},
    )
    assert r.status_code == 200
    assert r.headers.get("content-encoding") is None
    assert len(r.content) >= 1000


def test_small_json_not_gzipped(client):
    r = client.get(
        "/scanner/get_available_strategies",
        headers={**_AUTH, **_IDENTITY},
    )
    assert r.status_code == 200
    assert r.headers.get("content-encoding") is None
    assert len(r.content) < 1000
