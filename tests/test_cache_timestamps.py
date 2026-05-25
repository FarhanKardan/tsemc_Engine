from utils.cache_timestamps import (
    apply_fetch_and_change_stamps,
    ensure_changed_defaults,
    orderbook_changed,
    overview_row_changed,
    recompute_strike_aggregate_stamps,
    underlying_data_changed,
)
from utils.instrument_utils import get_info_for_optionchain_item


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


def test_apply_fetch_sets_changed_defaults_when_unchanged_and_missing():
    target = {}
    apply_fetch_and_change_stamps(
        target, now_ts=20, now_dt="2026/01/01T00:00:00", content_changed=False
    )
    assert target["last_changed_timestamp"] == 0
    assert target["last_changed_datetime"] == ""


def test_ensure_changed_defaults():
    target = {}
    ensure_changed_defaults(target)
    assert target["last_changed_timestamp"] == 0
    assert target["last_changed_datetime"] == ""


def test_recompute_strike_aggregate_stamps_max_across_components():
    row = {
        "last_fetched_timestamp": 10,
        "last_fetched_datetime": "row-fetch",
        "last_changed_timestamp": 5,
        "last_changed_datetime": "row-change",
        "put_orderbook": {
            "last_fetched_timestamp": 30,
            "last_fetched_datetime": "put-fetch",
            "last_changed_timestamp": 0,
            "last_changed_datetime": "",
        },
        "call_orderbook": {
            "last_fetched_timestamp": 25,
            "last_fetched_datetime": "call-fetch",
            "last_changed_timestamp": 20,
            "last_changed_datetime": "call-change",
        },
    }
    recompute_strike_aggregate_stamps(row)
    assert row["last_fetched_timestamp"] == 30
    assert row["last_fetched_datetime"] == "put-fetch"
    assert row["last_changed_timestamp"] == 20
    assert row["last_changed_datetime"] == "call-change"


def test_get_info_for_optionchain_item_exports_strike_timestamps():
    item = {
        "strikePrice": 24000,
        "lVal18AFC_P": "طهرم3022",
        "lVal18AFC_C": "ضهرم3022",
        "last_fetched_timestamp": 100,
        "last_fetched_datetime": "2026/05/25T16:21:45",
        "last_changed_timestamp": 90,
        "last_changed_datetime": "2026/05/25T16:20:00",
    }
    info = get_info_for_optionchain_item(item)
    assert info["last_fetched_timestamp"] == 100
    assert info["last_fetched_datetime"] == "2026/05/25T16:21:45"
    assert info["last_changed_timestamp"] == 90
    assert info["last_changed_datetime"] == "2026/05/25T16:20:00"
