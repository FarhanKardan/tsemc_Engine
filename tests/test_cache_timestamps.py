from utils.cache_timestamps import (
    apply_fetch_and_change_stamps,
    orderbook_changed,
    overview_row_changed,
    underlying_data_changed,
)


def test_orderbook_changed_detects_bestlimits_diff():
    old = {"bestLimits": [{"pMeDem": 1}], "last_fetched_timestamp": 1}
    new = {"bestLimits": [{"pMeDem": 2}]}
    assert orderbook_changed(old, new) is True


def test_orderbook_changed_false_when_limits_same():
    limits = [{"pMeDem": 1}]
    old = {"bestLimits": limits}
    new = {"bestLimits": limits}
    assert orderbook_changed(old, new) is False


def test_apply_fetch_and_change_stamps_only_fetched_when_unchanged():
    target = {"last_changed_timestamp": 10, "last_changed_datetime": "old"}
    apply_fetch_and_change_stamps(
        target, now_ts=20, now_dt="2026/01/01T00:00:00", content_changed=False
    )
    assert target["last_fetched_timestamp"] == 20
    assert target["last_fetched_datetime"] == "2026/01/01T00:00:00"
    assert target["last_changed_timestamp"] == 10
    assert target["last_changed_datetime"] == "old"


def test_apply_fetch_and_change_stamps_both_when_changed():
    target = {}
    apply_fetch_and_change_stamps(
        target, now_ts=20, now_dt="2026/01/01T00:00:00", content_changed=True
    )
    assert target["last_fetched_timestamp"] == 20
    assert target["last_changed_timestamp"] == 20


def test_overview_row_changed_ignores_metadata():
    old = {"strikePrice": 100, "put_orderbook": {}}
    new = {"strikePrice": 100, "put_orderbook": {"bestLimits": [1]}}
    assert overview_row_changed(old, new) is False


def test_underlying_data_changed():
    assert underlying_data_changed(None, {"data": {"pClosing": 1}}) is True
    assert underlying_data_changed({"data": {"pClosing": 1}}, {"data": {"pClosing": 1}}) is False
