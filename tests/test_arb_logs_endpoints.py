import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

import main
import services.arb_logs as arb_logs_mod
import services.arb_opportunity_sink as sink_mod


@pytest.fixture
def client(monkeypatch, tmp_path):
    logs_dir = tmp_path / "arb_opportunities"
    logs_dir.mkdir()
    monkeypatch.setattr(sink_mod, "ARB_LOGS_DIR", logs_dir)
    monkeypatch.setattr(arb_logs_mod, "ARB_LOGS_DIR", logs_dir)

    def fake_get_value_json(key: str):
        if key == "app_config":
            return {
                "incoming_api_key": "test-token-123",
                "metrics": {"staleness_thresholds_seconds": [10, 30]},
            }
        return None

    monkeypatch.setattr(main, "get_value_json", fake_get_value_json)
    return TestClient(main.app), logs_dir


def test_delete_arbitrage_logs(client):
    test_client, logs_dir = client
    (logs_dir / "a.jsonl").write_text('{"Symbol":"X"}\n', encoding="utf-8")
    (logs_dir / "b.jsonl").write_text('{"Symbol":"Y"}\n', encoding="utf-8")

    r = test_client.delete("/arbitrage/logs", headers={"api-token": "test-token-123"})
    assert r.status_code == 200
    body = r.json()
    assert body["deleted_count"] == 2
    assert body["bytes_freed"] > 0
    assert list(logs_dir.glob("*.jsonl")) == []


def test_download_arbitrage_logs_zip(client):
    test_client, logs_dir = client
    (logs_dir / "one.jsonl").write_text(
        json.dumps({"Symbol": "اهرم", "Timestamp": "2026-01-01"}) + "\n",
        encoding="utf-8",
    )

    r = test_client.get(
        "/arbitrage/logs/download",
        headers={"api-token": "test-token-123"},
    )
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/zip"
    assert "attachment" in r.headers.get("content-disposition", "")

    zf = zipfile.ZipFile(io.BytesIO(r.content))
    names = zf.namelist()
    assert "one.jsonl" in names
    assert json.loads(zf.read("one.jsonl").decode("utf-8").strip())["Symbol"] == "اهرم"


def test_download_empty_zip(client):
    test_client, _logs_dir = client
    r = test_client.get(
        "/arbitrage/logs/download",
        headers={"api-token": "test-token-123"},
    )
    assert r.status_code == 200
    zf = zipfile.ZipFile(io.BytesIO(r.content))
    assert zf.namelist() == []
