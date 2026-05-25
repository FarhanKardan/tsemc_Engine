import json

import pytest

fakeredis = pytest.importorskip("fakeredis")

from services import tsetmc_http_metrics as metrics


def test_build_payload_global_window_and_by_operation():
    events = [
        {"op": "get_orderbook", "status": 200},
        {"op": "get_orderbook", "status": 404},
        {"op": "get_overview", "status": 200},
        {"op": "fetch_underlying", "status": 0},
    ]
    payload = metrics.build_tsetmc_http_metrics_payload(events, window_size=100, total_requests=42)

    assert payload["window_size"] == 100
    assert payload["event_count"] == 4
    assert payload["total_requests"] == 42
    assert payload["total_by_status"] == {"200": 2, "404": 1, "0": 1}
    assert payload["by_operation"]["get_orderbook"] == {"200": 1, "404": 1}
    assert payload["by_operation"]["get_overview"] == {"200": 1}
    assert payload["by_operation"]["fetch_underlying"] == {"0": 1}
    assert payload["by_operation"]["search_underlying"] == {}
    assert "updated_at" in payload


def test_get_http_metrics_window_size_clamps(monkeypatch):
    monkeypatch.setattr("core.runtime_config.get_effective_app_config_dict", lambda: {})
    monkeypatch.setenv("TSETMC_HTTP_METRICS_LAST_N", "3")
    assert metrics.get_http_metrics_window_size() == 10

    monkeypatch.setenv("TSETMC_HTTP_METRICS_LAST_N", "99999")
    assert metrics.get_http_metrics_window_size() == 10000

    monkeypatch.setenv("TSETMC_HTTP_METRICS_LAST_N", "50")
    assert metrics.get_http_metrics_window_size() == 50


def test_record_and_get_round_trip(monkeypatch):
    client = fakeredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr("core.runtime_config.get_effective_app_config_dict", lambda: {})
    monkeypatch.setattr("services.tsetmc_http_metrics.get_redis_client", lambda: client)
    monkeypatch.setenv("TSETMC_HTTP_METRICS_LAST_N", "5")

    metrics.record_tsetmc_http_event("get_orderbook", 200)
    metrics.record_tsetmc_http_event("get_orderbook", 404)
    metrics.record_tsetmc_http_event("search_underlying", 200)

    payload = metrics.get_tsetmc_http_metrics()

    assert payload["event_count"] == 3
    assert payload["total_requests"] == 3
    assert payload["total_by_status"] == {"200": 2, "404": 1}
    assert payload["by_operation"]["get_orderbook"] == {"200": 1, "404": 1}

    raw = client.lrange(metrics.REDIS_EVENTS_KEY, 0, -1)
    assert len(raw) == 3
    newest = json.loads(raw[0])
    assert newest["op"] == "search_underlying"
    assert newest["status"] == 200


def test_ltrim_keeps_only_last_n(monkeypatch):
    client = fakeredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr("core.runtime_config.get_effective_app_config_dict", lambda: {})
    monkeypatch.setattr("services.tsetmc_http_metrics.get_redis_client", lambda: client)
    monkeypatch.setenv("TSETMC_HTTP_METRICS_LAST_N", "10")

    for _ in range(15):
        metrics.record_tsetmc_http_event("get_overview", 200)

    assert client.llen(metrics.REDIS_EVENTS_KEY) == 10
    payload = metrics.get_tsetmc_http_metrics()
    assert payload["event_count"] == 10
    assert payload["total_requests"] == 15
    assert payload["total_by_status"] == {"200": 10}
