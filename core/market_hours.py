from __future__ import annotations

import re
from datetime import datetime, time
from typing import Any, Dict, Optional, Set
from zoneinfo import ZoneInfo

from core.redis_client import get_value_json

_DEFAULT_TIMEZONE = "Asia/Tehran"
_DEFAULT_START = "09:00"
_DEFAULT_END = "13:00"
_DEFAULT_EXCLUDED_WEEKDAYS = [3, 4]

_TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")

_BOOTSTRAP_TASKS: Set[str] = {
    "update_overview",
    "update_orderbook",
    "process_queue",
}


def get_market_hours_config(app_config: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Resolve effective market_hours settings.

    When the section is missing entirely, enforce defaults to False (backward compatible).
    """
    if not isinstance(app_config, dict):
        return {"enforce": False}

    raw = app_config.get("market_hours")
    if not isinstance(raw, dict):
        return {"enforce": False}

    excluded = raw.get("excluded_weekdays")
    if excluded is None:
        excluded = list(_DEFAULT_EXCLUDED_WEEKDAYS)
    elif isinstance(excluded, list):
        excluded = [int(x) for x in excluded]
    else:
        excluded = list(_DEFAULT_EXCLUDED_WEEKDAYS)

    return {
        "enforce": bool(raw.get("enforce", False)),
        "timezone": str(raw.get("timezone") or _DEFAULT_TIMEZONE).strip() or _DEFAULT_TIMEZONE,
        "start": str(raw.get("start") or _DEFAULT_START).strip() or _DEFAULT_START,
        "end": str(raw.get("end") or _DEFAULT_END).strip() or _DEFAULT_END,
        "excluded_weekdays": excluded,
    }


def parse_hh_mm(value: str) -> time:
    match = _TIME_RE.match((value or "").strip())
    if not match:
        raise ValueError(f"invalid time {value!r}, expected HH:MM")
    hour = int(match.group(1))
    minute = int(match.group(2))
    return time(hour=hour, minute=minute)


def is_market_open(
    app_config: Optional[Dict[str, Any]],
    now: Optional[datetime] = None,
) -> bool:
    cfg = get_market_hours_config(app_config)
    tz = ZoneInfo(cfg["timezone"])
    local_now = now.astimezone(tz) if now is not None else datetime.now(tz=tz)

    if local_now.weekday() in set(cfg["excluded_weekdays"]):
        return False

    start_t = parse_hh_mm(cfg["start"])
    end_t = parse_hh_mm(cfg["end"])
    current = local_now.time().replace(second=0, microsecond=0)
    return start_t <= current <= end_t


def needs_cache_bootstrap() -> bool:
    overview = get_value_json("overview")
    if overview is None:
        return True
    if not isinstance(overview, dict):
        return True
    return len(overview) == 0


def should_run_celery_task(
    task_name: str,
    app_config: Optional[Dict[str, Any]],
    now: Optional[datetime] = None,
) -> bool:
    cfg = get_market_hours_config(app_config)
    if not cfg.get("enforce"):
        return True

    if is_market_open(app_config, now=now):
        return True

    if needs_cache_bootstrap() and task_name in _BOOTSTRAP_TASKS:
        return True

    return False


def build_market_hours_snapshot(app_config: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    cfg = get_market_hours_config(app_config)
    return {
        "config": cfg,
        "market_open_now": is_market_open(app_config),
        "cache_bootstrap_needed": needs_cache_bootstrap(),
    }
