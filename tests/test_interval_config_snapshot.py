from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

import main
from core.interval_config_snapshot import (
    _parse_reader_type,
    build_interval_config_snapshot,
    build_interval_config_summary,
)


@pytest.fixture
def app_config_sample():
    return {
        "metrics": {"staleness_thresholds_seconds": [5, 15]},
        "stocks_configs": {"اهرم1028": {"fetch_interval_seconds": 10}},
        "stocks_configs_backup": {"foo": {"fetch_interval_seconds": 99}},
        "allowed_stocks_by_config_no": {"2": ["اهرم", "خودرو"]},
        "market_hours": {
            "enforce": False,
            "timezone": "Asia/Tehran",
            "start": "09:00",
            "end": "13:00",
            "excluded_weekdays": [3, 4],
        },
    }


def test_scan_arbitrage_disabled_in_snapshot(monkeypatch, app_config_sample):
    monkeypatch.setenv("SCAN_ARBITRAGE_TASK_INTERVAL", "0")
    snap = build_interval_config_snapshot(app_config_sample)
    arb = next(x for x in snap["celery_beat"] if x["beat_key"] == "scan_arbitrage")
    assert arb["interval_seconds"] == 0
    assert arb["enabled"] is False
    assert arb["beat_registered"] is False


def test_build_fetch_section_includes_tiers(app_config_sample):
    cfg = {
        **app_config_sample,
        "allowed_stocks": [{"symbol": "اهرم", "tier": "A"}],
        "scheduling": {
            "fetch_default_seconds": 3,
            "fetch_seconds_by_tier": {"A": 1, "B": 5, "C": 10},
        },
    }
    snap = build_interval_config_snapshot(cfg)
    assert snap["fetch"]["fetch_seconds_by_tier_effective"] == {"A": 1, "B": 5, "C": 10}
    assert snap["fetch"]["stock_tier_by_symbol"] == {"اهرم": "A"}
    assert snap["fetch"]["effective_interval_by_symbol"]["اهرم"] == 1


def test_build_interval_config_snapshot_celery_env(monkeypatch, app_config_sample):
    monkeypatch.setenv("UPDATE_OVERVIEW_TASK_INTERVAL", "7")
    monkeypatch.setenv("FETCH_INTERVAL_SECONDS", "3")
    monkeypatch.setenv("CONFIG_NO", "2")

    snap = build_interval_config_snapshot(app_config_sample)

    overview = next(x for x in snap["celery_beat"] if x["beat_key"] == "update_overview")
    assert overview["interval_seconds"] == 7

    assert snap["fetch"]["default_interval_seconds"] == 3
    assert snap["fetch"]["per_symbol"] == {"اهرم1028": 10}
    assert snap["fetch"]["stocks_configs_backup_keys_count"] == 1

    assert snap["metrics"]["staleness_thresholds_seconds"] == [5, 15]
    assert snap["profile"]["config_no"] == "2"
    assert snap["profile"]["allowed_stocks_count"] == 2


def test_build_interval_config_summary(monkeypatch, app_config_sample):
    monkeypatch.setenv("PROCESS_QUEUE_TASK_INTERVAL", "11")
    monkeypatch.setenv("CONFIG_NO", "2")

    summary = build_interval_config_summary(app_config_sample)

    assert summary["celery_beat_interval_seconds"]["process_queue"] == 11
    assert summary["config_no"] == "2"
    assert summary["staleness_thresholds_seconds"] == [5, 15]
    assert "max_items" in summary["rate_limit_effective"]


def test_parse_reader_type():
    assert _parse_reader_type({"reader_type": "IranStock"}) == "IranStock"
    assert _parse_reader_type({}) is None
    assert _parse_reader_type({"reader_type": 99}) is None
    assert _parse_reader_type({"reader_type": "  "}) is None


def test_build_interval_config_snapshot_reader_type(app_config_sample):
    snap = build_interval_config_snapshot({**app_config_sample, "reader_type": "IranStock"})
    assert snap["profile"]["reader_type"] == "IranStock"


def test_get_info_endpoint(client, monkeypatch, app_config_sample):
    monkeypatch.setenv("UPDATE_ORDERBOOK_TASK_INTERVAL", "4")

    def fake_get_value_json(key: str):
        if key == "app_config":
            return {**app_config_sample, "reader_type": "IranStock"}
        return None

    monkeypatch.setattr(main, "get_value_json", fake_get_value_json)
    monkeypatch.setattr("core.app_config_store.get_value_json", fake_get_value_json)
    monkeypatch.setattr("core.redis_client.get_value_json", fake_get_value_json)

    r = client.get("/metrics/get_info", headers={"api-token": "test-token-123"})
    assert r.status_code == 200
    body = r.json()
    assert body["process"]["service"] == "aggregator_api"
    assert body["profile"]["reader_type"] == "IranStock"
    orderbook = next(x for x in body["celery_beat"] if x["beat_key"] == "update_orderbook")
    assert orderbook["interval_seconds"] == 4


def test_get_info_reader_type_null_when_missing(client, monkeypatch):
    r = client.get("/metrics/get_info", headers={"api-token": "test-token-123"})
    assert r.status_code == 200
    assert r.json()["profile"]["reader_type"] is None


def test_get_staleness_includes_config_summary(client, monkeypatch):
    def fake_get_value_json(key: str):
        if key == "metrics:staleness":
            return {"overview": {"count_total": 0}}
        if key == "app_config":
            return {
                "metrics": {"staleness_thresholds_seconds": [10, 30]},
            }
        return None

    monkeypatch.setattr(main, "get_value_json", fake_get_value_json)
    monkeypatch.setattr("core.app_config_store.get_value_json", fake_get_value_json)
    monkeypatch.setattr("core.redis_client.get_value_json", fake_get_value_json)
    monkeypatch.setenv("CONFIG_NO", "1")

    r = client.get("/metrics/get_staleness", headers={"api-token": "test-token-123"})
    assert r.status_code == 200
    body = r.json()
    assert "config_intervals_summary" in body
    assert "celery_beat_interval_seconds" in body["config_intervals_summary"]


@pytest.fixture
def client(monkeypatch):
    def fake_get_value_json(key: str):
        if key == "app_config":
            return {
                "metrics": {"staleness_thresholds_seconds": [10, 30]},
            }
        return None

    monkeypatch.setattr(main, "get_value_json", fake_get_value_json)
    monkeypatch.setattr("core.app_config_store.get_value_json", fake_get_value_json)
    monkeypatch.setattr("core.redis_client.get_value_json", fake_get_value_json)
    return TestClient(main.app)
