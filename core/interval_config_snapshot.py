from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, TypedDict

from core.app_config_utils import (
    get_allowed_stocks_from_config,
    get_arb_underlyings_from_config,
    get_config_no_from_env,
    get_effective_arb_underlyings_from_config,
    get_staleness_thresholds_seconds,
)
from core.configurations import DEBUG, TEST_Mode
from core.rate_limiter import RateLimiter


class CeleryBeatTaskDef(TypedDict):
    beat_key: str
    task: str
    env_var: str
    default_seconds: int


CELERY_BEAT_TASKS: List[CeleryBeatTaskDef] = [
    {
        "beat_key": "update_overview",
        "task": "tasks.update_overview",
        "env_var": "UPDATE_OVERVIEW_TASK_INTERVAL",
        "default_seconds": 60,
    },
    {
        "beat_key": "update_orderbook",
        "task": "tasks.update_orderbook",
        "env_var": "UPDATE_ORDERBOOK_TASK_INTERVAL",
        "default_seconds": 30,
    },
    {
        "beat_key": "process_queue",
        "task": "tasks.process_queue",
        "env_var": "PROCESS_QUEUE_TASK_INTERVAL",
        "default_seconds": 30,
    },
    {
        "beat_key": "scan_arbitrage",
        "task": "tasks.scan_arbitrage",
        "env_var": "SCAN_ARBITRAGE_TASK_INTERVAL",
        "default_seconds": 20,
    },
]

FETCH_DEFAULT_ENV_VAR = "FETCH_INTERVAL_SECONDS"
FETCH_DEFAULT_SECONDS = 60

SCAN_ARBITRAGE_ENV_VAR = "SCAN_ARBITRAGE_TASK_INTERVAL"
SCAN_ARBITRAGE_DEFAULT_SECONDS = 20


def get_scan_arbitrage_interval_seconds() -> int:
    return _env_int(SCAN_ARBITRAGE_ENV_VAR, SCAN_ARBITRAGE_DEFAULT_SECONDS)


def is_scan_arbitrage_enabled() -> bool:
    return get_scan_arbitrage_interval_seconds() > 0


def _env_raw(name: str) -> Optional[str]:
    v = os.getenv(name)
    if v is None:
        return None
    return str(v)


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not str(raw).strip():
        return default
    return int(raw)


def _celery_beat_entry_enabled(beat_key: str, interval_seconds: int) -> bool:
    if beat_key == "scan_arbitrage":
        return interval_seconds > 0
    return True


def _build_celery_beat_section() -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for spec in CELERY_BEAT_TASKS:
        env_var = spec["env_var"]
        default_seconds = spec["default_seconds"]
        env_raw = _env_raw(env_var)
        interval_seconds = _env_int(env_var, default_seconds)
        out.append(
            {
                "beat_key": spec["beat_key"],
                "task": spec["task"],
                "env_var": env_var,
                "env_raw": env_raw,
                "interval_seconds": interval_seconds,
                "default_seconds": default_seconds,
                "enabled": _celery_beat_entry_enabled(spec["beat_key"], interval_seconds),
                "beat_registered": _celery_beat_entry_enabled(spec["beat_key"], interval_seconds),
            }
        )
    return out


def build_celery_beat_schedule() -> Dict[str, Dict[str, Any]]:
    """Beat entries for tasks with interval_seconds > 0 (scan_arbitrage omitted when <= 0)."""
    schedule: Dict[str, Dict[str, Any]] = {}
    for spec in CELERY_BEAT_TASKS:
        env_var = spec["env_var"]
        default_seconds = spec["default_seconds"]
        interval_seconds = _env_int(env_var, default_seconds)
        if not _celery_beat_entry_enabled(spec["beat_key"], interval_seconds):
            continue
        schedule[spec["beat_key"]] = {
            "task": spec["task"],
            "schedule": timedelta(seconds=interval_seconds),
            "args": (),
        }
    return schedule


def _extract_per_symbol_fetch_intervals(stocks_configs: Any) -> Dict[str, int]:
    if not isinstance(stocks_configs, dict):
        return {}
    per_symbol: Dict[str, int] = {}
    for key, cfg in stocks_configs.items():
        if not isinstance(cfg, dict):
            continue
        raw = cfg.get("fetch_interval_seconds")
        try:
            per_symbol[str(key)] = int(raw)
        except (TypeError, ValueError):
            continue
    return per_symbol


def _build_fetch_section(app_config: Dict[str, Any]) -> Dict[str, Any]:
    stocks_configs = app_config.get("stocks_configs")
    app_configs_typo = app_config.get("app_configs")
    backup = app_config.get("stocks_configs_backup")

    backup_count = 0
    if isinstance(backup, dict):
        backup_count = len(backup)

    return {
        "default_env_var": FETCH_DEFAULT_ENV_VAR,
        "default_env_raw": _env_raw(FETCH_DEFAULT_ENV_VAR),
        "default_interval_seconds": _env_int(FETCH_DEFAULT_ENV_VAR, FETCH_DEFAULT_SECONDS),
        "default_default_seconds": FETCH_DEFAULT_SECONDS,
        "per_symbol": _extract_per_symbol_fetch_intervals(stocks_configs),
        "per_symbol_source": "app_config.stocks_configs",
        "stocks_configs_keys_count": len(stocks_configs) if isinstance(stocks_configs, dict) else 0,
        "stocks_configs_backup_keys_count": backup_count,
        "fetch_keys_used_by_service": {
            "orderbook": "app_config.stocks_configs",
            "underlying": "app_config.app_configs",
        },
        "app_configs_keys_count": len(app_configs_typo) if isinstance(app_configs_typo, dict) else 0,
        "app_configs_per_symbol": _extract_per_symbol_fetch_intervals(app_configs_typo),
    }


def _build_rate_limit_section() -> Dict[str, Any]:
    env_keys = ("RATE_LIMIT_MAX_ITEMS", "RATE_LIMIT_WINDOW", "MAX_BATCH_SIZE")
    env_snapshot = {k: _env_raw(k) for k in env_keys}
    limiter = RateLimiter()
    max_items, window, max_batch_size, config_source = limiter._resolve_limits()
    return {
        "env": env_snapshot,
        "effective": {
            "max_items": max_items,
            "window_seconds": window,
            "max_batch_size": max_batch_size,
        },
        "config_source": config_source,
    }


def _build_profile_section(app_config: Dict[str, Any]) -> Dict[str, Any]:
    config_no = get_config_no_from_env()
    allowed = get_allowed_stocks_from_config(app_config, config_no=config_no)
    arb = get_arb_underlyings_from_config(app_config)
    effective_arb = get_effective_arb_underlyings_from_config(app_config, config_no=config_no)
    return {
        "config_no": config_no,
        "config_no_env_vars": ["CONFIG_NO", "APP_CONFIG_NO"],
        "allowed_stocks_count": len(allowed),
        "arb_underlyings_count": len(arb),
        "arb_underlyings_effective_count": len(effective_arb),
    }


def build_interval_config_snapshot(app_config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Full read-only snapshot of interval-related configuration for production debugging.
    Reflects the API (aggregator) process environment at request time.
    """
    now = datetime.now(tz=timezone.utc)
    return {
        "generated_at": now.isoformat(),
        "process": {"service": "aggregator_api"},
        "celery_beat": _build_celery_beat_section(),
        "fetch": _build_fetch_section(app_config),
        "metrics": {
            "staleness_thresholds_seconds": get_staleness_thresholds_seconds(app_config),
            "staleness_thresholds_source": "app_config.metrics",
        },
        "rate_limit": _build_rate_limit_section(),
        "profile": _build_profile_section(app_config),
        "runtime_flags": {
            "SORT_BY": os.getenv("SORT_BY", "qTotTran5J_P"),
            "DEBUG": DEBUG,
            "TEST_Mode": TEST_Mode,
        },
    }


def build_interval_config_summary(app_config: Dict[str, Any]) -> Dict[str, Any]:
    """Compact summary for embedding in GET /metrics/get_staleness."""
    celery = _build_celery_beat_section()
    fetch = _build_fetch_section(app_config)
    rate_limit = _build_rate_limit_section()
    profile = _build_profile_section(app_config)
    return {
        "celery_beat_interval_seconds": {
            entry["beat_key"]: entry["interval_seconds"] for entry in celery
        },
        "fetch_default_interval_seconds": fetch["default_interval_seconds"],
        "config_no": profile["config_no"],
        "allowed_stocks_count": profile["allowed_stocks_count"],
        "staleness_thresholds_seconds": get_staleness_thresholds_seconds(app_config),
        "rate_limit_effective": rate_limit["effective"],
        "rate_limit_config_source": rate_limit["config_source"],
    }
