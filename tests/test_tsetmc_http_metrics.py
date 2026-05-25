import json

import pytest

fakeredis = pytest.importorskip("fakeredis")

from services import tsetmc_http_metrics as metrics


def test_build_payload_global_window_and_by_operation():
    events = [
        {"op": "get_orderbook", "status": 200, "url": "http://cdn.tsetmc.com/a", "ts": 1.0},
        {"op": "get_orderbook", "status": 404, "url": "http://cdn.tsetmc.com/b", "ts": 2.0},
        {"op": "get_overview", "status": 200, "url": "http://cdn.tsetmc.com/c", "ts": 3.0},
        {"op": "fetch_underlying", "status": 0, "url": "http://cdn.tsetmc.com/d", "ts": 4.0},
    ]
    payload = metrics.build_tsetmc_http_metrics_payload(
        events, window_size=100, total_requests=42, last_m=2
    )

    assert payload["window_size"] == 100
    assert payload["last_m"] == 2
    assert len(payload["last_requests"]) == 2
    assert payload["last_requests"][0] == {
        "url": "http://cdn.tsetmc.com/a",
        "status": 200,
        "op": "get_orderbook",
        "ts": 1.0,
        "egress_ip": None,
        "bind_fallback": False,
    }
    assert payload["last_requests"][1]["url"] == "http://cdn.tsetmc.com/b"
    assert payload["event_count"] == 4
    assert payload["total_requests"] == 42
    assert payload["total_by_status"] == {"200": 2, "404": 1, "0": 1}
    assert payload["by_operation"]["get_orderbook"] == {"200": 1, "404": 1}
    assert payload["by_operation"]["get_overview"] == {"200": 1}
    assert payload["by_operation"]["fetch_underlying"] == {"0": 1}
    assert payload["by_operation"]["search_underlying"] == {}
    assert "updated_at" in payload
    assert payload["batch"]["batch_count"] == 0
    assert payload["batch"]["avg_http_batch_seconds"] is None
    assert payload["batch"]["last_batches"] == []


def test_legacy_event_without_url():
    events = [{"op": "get_overview", "status": 200, "ts": 1.5}]
    payload = metrics.build_tsetmc_http_metrics_payload(events, window_size=10, last_m=1)
    assert payload["last_requests"] == [
        {
            "url": None,
            "status": 200,
            "op": "get_overview",
            "ts": 1.5,
            "egress_ip": None,
            "bind_fallback": False,
        },
    ]


def test_by_egress_ip_in_payload():
    events = [
        {"op": "get_orderbook", "status": 200, "egress_ip": "203.0.113.1", "ts": 1.0},
        {"op": "get_orderbook", "status": 200, "egress_ip": "203.0.113.2", "ts": 2.0},
        {"op": "get_overview", "status": 503, "ts": 3.0},
        {"op": "get_orderbook", "status": 200, "bind_fallback": True, "ts": 4.0},
    ]
    payload = metrics.build_tsetmc_http_metrics_payload(events, window_size=100)
    assert payload["by_egress_ip"] == {
        "203.0.113.1": {"200": 1},
        "203.0.113.2": {"200": 1},
        "default": {"503": 1},
        "fallback": {"200": 1},
    }


def test_record_event_stores_egress_ip(monkeypatch):
    client = fakeredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr("services.tsetmc_http_metrics.get_redis_client", lambda: client)
    monkeypatch.setattr("core.runtime_config.get_effective_app_config_dict", lambda: {})
    metrics.record_tsetmc_http_event(
        "get_orderbook",
        200,
        "http://cdn.tsetmc.com/x",
        egress_ip="203.0.113.5",
    )
    raw = json.loads(client.lrange(metrics.REDIS_EVENTS_KEY, 0, 1)[0])
    assert raw["egress_ip"] == "203.0.113.5"


def test_build_last_requests_empty_when_m_zero():
    events = [{"op": "get_overview", "status": 200, "url": "http://x", "ts": 1.0}]
    assert metrics.build_last_requests(events, 0) == []
    payload = metrics.build_tsetmc_http_metrics_payload(events, window_size=10, last_m=0)
    assert payload["last_m"] == 0
    assert payload["last_requests"] == []


def test_get_http_metrics_window_size_clamps(monkeypatch):
    monkeypatch.setattr("core.runtime_config.get_effective_app_config_dict", lambda: {})
    monkeypatch.setenv("TSETMC_HTTP_METRICS_LAST_N", "3")
    assert metrics.get_http_metrics_window_size() == 10

    monkeypatch.setenv("TSETMC_HTTP_METRICS_LAST_N", "99999")
    assert metrics.get_http_metrics_window_size() == 10000

    monkeypatch.setenv("TSETMC_HTTP_METRICS_LAST_N", "50")
    assert metrics.get_http_metrics_window_size() == 50


def test_get_http_metrics_last_m_clamps(monkeypatch):
    monkeypatch.setattr("core.runtime_config.get_effective_app_config_dict", lambda: {})
    monkeypatch.setenv("TSETMC_HTTP_METRICS_LAST_M", "5000")
    assert metrics.get_http_metrics_last_m() == 1000

    monkeypatch.setenv("TSETMC_HTTP_METRICS_LAST_M", "0")
    assert metrics.get_http_metrics_last_m() == 0

    monkeypatch.setenv("TSETMC_HTTP_METRICS_LAST_M", "25")
    assert metrics.get_http_metrics_last_m() == 25


def test_record_and_get_round_trip(monkeypatch):
    client = fakeredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr("core.runtime_config.get_effective_app_config_dict", lambda: {})
    monkeypatch.setattr("services.tsetmc_http_metrics.get_redis_client", lambda: client)
    monkeypatch.setenv("TSETMC_HTTP_METRICS_LAST_N", "5")
    monkeypatch.setenv("TSETMC_HTTP_METRICS_LAST_M", "5")

    metrics.record_tsetmc_http_event(
        "get_orderbook", 200, "http://cdn.tsetmc.com/api/BestLimits/1"
    )
    metrics.record_tsetmc_http_event(
        "get_orderbook", 404, "http://cdn.tsetmc.com/api/BestLimits/2"
    )
    metrics.record_tsetmc_http_event(
        "search_underlying",
        200,
        "http://cdn.tsetmc.com/api/Instrument/GetInstrumentSearch/foo",
    )

    payload = metrics.get_tsetmc_http_metrics()

    assert payload["event_count"] == 3
    assert payload["total_requests"] == 3
    assert payload["total_by_status"] == {"200": 2, "404": 1}
    assert payload["by_operation"]["get_orderbook"] == {"200": 1, "404": 1}
    assert len(payload["last_requests"]) == 3
    assert payload["last_requests"][0]["url"].endswith("GetInstrumentSearch/foo")
    assert payload["last_requests"][0]["op"] == "search_underlying"
    assert payload["last_requests"][0]["status"] == 200

    raw = client.lrange(metrics.REDIS_EVENTS_KEY, 0, -1)
    assert len(raw) == 3
    newest = json.loads(raw[0])
    assert newest["op"] == "search_underlying"
    assert newest["status"] == 200
    assert "url" in newest


def test_last_m_less_than_n(monkeypatch):
    client = fakeredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr("core.runtime_config.get_effective_app_config_dict", lambda: {})
    monkeypatch.setattr("services.tsetmc_http_metrics.get_redis_client", lambda: client)
    monkeypatch.setenv("TSETMC_HTTP_METRICS_LAST_N", "10")
    monkeypatch.setenv("TSETMC_HTTP_METRICS_LAST_M", "3")

    for i in range(10):
        metrics.record_tsetmc_http_event(
            "get_overview", 200, f"http://cdn.tsetmc.com/api/watch/{i}"
        )

    payload = metrics.get_tsetmc_http_metrics()
    assert payload["event_count"] == 10
    assert payload["total_requests"] == 10
    assert len(payload["last_requests"]) == 3
    assert payload["last_requests"][0]["url"] == "http://cdn.tsetmc.com/api/watch/9"
    assert payload["last_requests"][1]["url"] == "http://cdn.tsetmc.com/api/watch/8"
    assert payload["last_requests"][2]["url"] == "http://cdn.tsetmc.com/api/watch/7"


def test_build_batch_metrics_section_averages():
    batches = [
        {
            "ts": 1.0,
            "http_batch_seconds": 1.0,
            "process_queue_batch_seconds": 2.0,
            "queue_items": 10,
            "unique_fetches": 8,
            "http_success_count": 7,
        },
        {
            "ts": 2.0,
            "http_batch_seconds": 3.0,
            "process_queue_batch_seconds": 4.0,
            "queue_items": 20,
            "unique_fetches": 15,
            "http_success_count": 14,
        },
    ]
    section = metrics.build_batch_metrics_section(batches, last_y=10)
    assert section["last_y"] == 10
    assert section["batch_count"] == 2
    assert section["avg_http_batch_seconds"] == 2.0
    assert section["avg_process_queue_batch_seconds"] == 3.0
    assert len(section["last_batches"]) == 2
    assert section["last_batches"][0]["http_batch_seconds"] == 1.0
    assert section["last_batches"][1]["queue_items"] == 20


def test_build_batch_metrics_empty():
    section = metrics.build_batch_metrics_section([], last_y=5)
    assert section["batch_count"] == 0
    assert section["avg_http_batch_seconds"] is None
    assert section["avg_process_queue_batch_seconds"] is None
    assert section["last_batches"] == []


def test_get_http_metrics_last_y_clamps(monkeypatch):
    monkeypatch.setattr("core.runtime_config.get_effective_app_config_dict", lambda: {})
    monkeypatch.setenv("TSETMC_HTTP_METRICS_LAST_Y", "5000")
    assert metrics.get_http_metrics_last_y() == 1000

    monkeypatch.setenv("TSETMC_HTTP_METRICS_LAST_Y", "25")
    assert metrics.get_http_metrics_last_y() == 25


def test_record_and_get_batch_round_trip(monkeypatch):
    client = fakeredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr("core.runtime_config.get_effective_app_config_dict", lambda: {})
    monkeypatch.setattr("services.tsetmc_http_metrics.get_redis_client", lambda: client)
    monkeypatch.setenv("TSETMC_HTTP_METRICS_LAST_Y", "3")

    metrics.record_process_queue_batch(
        http_batch_seconds=0.5,
        process_queue_batch_seconds=1.2,
        queue_items=10,
        unique_fetches=8,
        http_success_count=7,
    )
    metrics.record_process_queue_batch(
        http_batch_seconds=1.5,
        process_queue_batch_seconds=2.2,
        queue_items=20,
        unique_fetches=15,
        http_success_count=14,
    )

    payload = metrics.get_tsetmc_http_metrics()
    batch = payload["batch"]
    assert batch["last_y"] == 3
    assert batch["batch_count"] == 2
    assert batch["avg_http_batch_seconds"] == pytest.approx(1.0)
    assert batch["avg_process_queue_batch_seconds"] == pytest.approx(1.7)
    assert len(batch["last_batches"]) == 2
    assert batch["last_batches"][0]["queue_items"] == 20
    assert batch["last_batches"][1]["queue_items"] == 10

    assert client.llen(metrics.REDIS_BATCHES_KEY) == 2


def test_batch_ltrim_keeps_only_last_y(monkeypatch):
    client = fakeredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr("core.runtime_config.get_effective_app_config_dict", lambda: {})
    monkeypatch.setattr("services.tsetmc_http_metrics.get_redis_client", lambda: client)
    monkeypatch.setenv("TSETMC_HTTP_METRICS_LAST_Y", "2")

    for i in range(5):
        metrics.record_process_queue_batch(
            http_batch_seconds=float(i),
            process_queue_batch_seconds=float(i) + 0.5,
            queue_items=i,
            unique_fetches=i,
            http_success_count=i,
        )

    assert client.llen(metrics.REDIS_BATCHES_KEY) == 2
    payload = metrics.get_tsetmc_http_metrics()
    assert payload["batch"]["batch_count"] == 2
    assert payload["batch"]["last_batches"][0]["queue_items"] == 4
    assert payload["batch"]["last_batches"][1]["queue_items"] == 3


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
