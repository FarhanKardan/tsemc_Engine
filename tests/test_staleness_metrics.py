from services.staleness_metrics import build_staleness_metrics


def test_build_staleness_metrics_counts_and_thresholds():
    now = 1_000_000.0
    overview = {
        "a": {
            "last_fetched_timestamp": now - 5,
            "last_changed_timestamp": now - 50,
            "call_orderbook": {"last_fetched_timestamp": now - 70, "last_changed_timestamp": now - 80},
            "put_orderbook": {"last_fetched_timestamp": now - 20, "last_changed_timestamp": now - 25},
        },
        "b": {
            "last_fetched_timestamp": now - 15,
            "last_changed_timestamp": now - 15,
            "call_orderbook": {"last_fetched_timestamp": now - 10, "last_changed_timestamp": now - 10},
            "put_orderbook": {"last_fetched_timestamp": 0, "last_changed_timestamp": 0},
        },
        "c": {"last_fetched_timestamp": 0, "last_changed_timestamp": 0, "call_orderbook": {}, "put_orderbook": {}},
    }
    underlying = {
        "x": {"last_fetched_timestamp": now - 200, "last_changed_timestamp": now - 300},
        "y": {"last_fetched_timestamp": now - 2, "last_changed_timestamp": now - 2},
    }

    thresholds = [10, 60, 300]
    payload = build_staleness_metrics(
        overview=overview,
        underlying_overview=underlying,
        thresholds_seconds=thresholds,
        now_ts_seconds=now,
    )

    assert payload["thresholds_seconds"] == thresholds
    assert payload["overview"]["count_total"] == 3
    assert payload["overview"]["count_valid_ts"] == 2  # c missing ts
    assert payload["overview"]["stale_over"]["10"] == 1  # 15s > 10

    assert payload["orderbook_call"]["count_total"] == 3
    assert payload["orderbook_call"]["stale_over"]["60"] == 1  # 70s call fetched

    assert payload["orderbook_put"]["count_total"] == 3
    assert payload["orderbook_put"]["count_valid_ts"] == 1

    assert payload["underlying"]["count_total"] == 2
    assert payload["underlying"]["stale_over"]["60"] == 1  # 200s fetched

    assert "overview_changed" in payload
    assert payload["overview_changed"]["stale_over"]["10"] >= 1  # a changed age 50s
    assert "orderbook_call_changed" in payload
    assert "underlying_changed" in payload
