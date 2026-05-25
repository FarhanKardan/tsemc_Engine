from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest

from core.app_config_store import AppConfigValidationError, validate_app_config
from core.market_hours import (
    get_market_hours_config,
    is_market_open,
    needs_cache_bootstrap,
    should_run_celery_task,
)


def _cfg(**overrides):
    base = {
        "market_hours": {
            "enforce": True,
            "timezone": "Asia/Tehran",
            "start": "09:00",
            "end": "13:00",
            "excluded_weekdays": [3, 4],
        }
    }
    mh = base["market_hours"]
    mh.update(overrides.pop("market_hours", {}))
    base.update(overrides)
    return base


def _dt(year, month, day, hour, minute=0, second=0):
    return datetime(year, month, day, hour, minute, second, tzinfo=ZoneInfo("Asia/Tehran"))


def test_get_market_hours_config_missing_section():
    assert get_market_hours_config({}) == {"enforce": False}
    assert get_market_hours_config(None) == {"enforce": False}


def test_get_market_hours_config_defaults():
    cfg = get_market_hours_config({"market_hours": {"enforce": True}})
    assert cfg["timezone"] == "Asia/Tehran"
    assert cfg["start"] == "09:00"
    assert cfg["end"] == "13:00"
    assert cfg["excluded_weekdays"] == [3, 4]


def test_is_market_open_on_trading_day():
    cfg = _cfg()
    assert is_market_open(cfg, now=_dt(2026, 5, 26, 10)) is True


def test_is_market_open_before_start():
    cfg = _cfg()
    assert is_market_open(cfg, now=_dt(2026, 5, 26, 8, 59)) is False


def test_is_market_open_after_end():
    cfg = _cfg()
    assert is_market_open(cfg, now=_dt(2026, 5, 26, 13, 1)) is False


def test_is_market_open_inclusive_end_minute():
    cfg = _cfg()
    assert is_market_open(cfg, now=_dt(2026, 5, 26, 13, 0)) is True


def test_is_market_open_excluded_weekday():
    cfg = _cfg()
    # 2026-05-28 is Thursday (weekday 3)
    assert is_market_open(cfg, now=_dt(2026, 5, 28, 10)) is False


def test_enforce_false_always_runs():
    cfg = {"market_hours": {"enforce": False}}
    closed = _dt(2026, 5, 28, 22)
    assert should_run_celery_task("scan_arbitrage", cfg, now=closed) is True
    assert should_run_celery_task("update_overview", cfg, now=closed) is True


def test_closed_market_blocks_tasks_without_bootstrap():
    cfg = _cfg()
    closed = _dt(2026, 5, 28, 22)
    with patch("core.market_hours.get_value_json", return_value={"x": 1}):
        assert should_run_celery_task("update_overview", cfg, now=closed) is False
        assert should_run_celery_task("scan_arbitrage", cfg, now=closed) is False


def test_bootstrap_allows_data_tasks_only():
    cfg = _cfg()
    closed = _dt(2026, 5, 28, 22)
    with patch("core.market_hours.get_value_json", return_value=None):
        assert should_run_celery_task("update_overview", cfg, now=closed) is True
        assert should_run_celery_task("update_orderbook", cfg, now=closed) is True
        assert should_run_celery_task("process_queue", cfg, now=closed) is True
        assert should_run_celery_task("scan_arbitrage", cfg, now=closed) is False


def test_bootstrap_not_needed_when_overview_populated():
    cfg = _cfg()
    closed = _dt(2026, 5, 28, 22)
    with patch("core.market_hours.get_value_json", return_value={"ins1": {"foo": "bar"}}):
        assert needs_cache_bootstrap() is False
        assert should_run_celery_task("process_queue", cfg, now=closed) is False


def test_needs_cache_bootstrap_empty_dict():
    with patch("core.market_hours.get_value_json", return_value={}):
        assert needs_cache_bootstrap() is True


def test_validate_accepts_market_hours():
    validate_app_config(
        {
            "reader_type": "IranStock",
            "market_hours": {
                "enforce": True,
                "timezone": "Asia/Tehran",
                "start": "09:00",
                "end": "13:00",
                "excluded_weekdays": [3, 4],
            },
        }
    )


def test_validate_rejects_bad_market_hours():
    with pytest.raises(AppConfigValidationError, match="market_hours.enforce"):
        validate_app_config(
            {
                "reader_type": "IranStock",
                "market_hours": {"enforce": "yes"},
            }
        )

    with pytest.raises(AppConfigValidationError, match="timezone"):
        validate_app_config(
            {
                "reader_type": "IranStock",
                "market_hours": {"timezone": "Not/A/Zone"},
            }
        )

    with pytest.raises(AppConfigValidationError, match="start"):
        validate_app_config(
            {
                "reader_type": "IranStock",
                "market_hours": {"start": "25:00"},
            }
        )

    with pytest.raises(AppConfigValidationError, match="excluded_weekdays"):
        validate_app_config(
            {
                "reader_type": "IranStock",
                "market_hours": {"excluded_weekdays": [7]},
            }
        )
