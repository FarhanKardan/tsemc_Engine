from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, TypedDict

from core.app_config_utils import (
    build_stock_tier_by_symbol,
    get_allowed_stocks_from_config,
    get_arb_underlyings_from_config,
    get_config_no_from_env,
    get_effective_arb_underlyings_from_config,
    get_staleness_thresholds_seconds,
)
from core.app_config_store import get_config_source
from core.configurations import DEBUG, TEST_Mode
from core.market_hours import build_market_hours_snapshot
from core.rate_limiter import RateLimiter
from core.http_concurrency import resolve_max_concurrent_http
from core.tsetmc_http_timeout import resolve_tsetmc_request_timeout_seconds
from core.runtime_config import (
    FETCH_DEFAULT_SECONDS,
    get_celery_beat_interval_seconds,
    get_fetch_default_seconds,
    get_fetch_seconds_by_tier,
    get_scan_arbitrage_interval_seconds,
    get_sort_by,
    is_scan_arbitrage_enabled,
    resolve_fetch_interval_seconds,
)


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


def _celery_beat_entry_enabled(beat_key: str, interval_seconds: int) -> bool:
    if beat_key == "scan_arbitrage":
        return interval_seconds > 0
    return True


def _build_celery_beat_section(app_config: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    scheduling = app_config.get("scheduling") if isinstance(app_config, dict) else None
    celery_cfg = scheduling.get("celery_beat") if isinstance(scheduling, dict) else None

    for spec in CELERY_BEAT_TASKS:
        beat_key = spec["beat_key"]
        default_seconds = spec["default_seconds"]
        interval_seconds = get_celery_beat_interval_seconds(beat_key, app_config)
        config_value = None
        if isinstance(celery_cfg, dict) and beat_key in celery_cfg:
            config_value = celery_cfg.get(beat_key)
        out.append(
            {
                "beat_key": beat_key,
                "task": spec["task"],
                "env_var": spec["env_var"],
                "config_value": config_value,
                "interval_seconds": interval_seconds,
                "default_seconds": default_seconds,
                "enabled": _celery_beat_entry_enabled(beat_key, interval_seconds),
                "beat_registered": _celery_beat_entry_enabled(beat_key, interval_seconds),
                "note": "Celery beat schedule is fixed at worker start; restart workers after interval changes.",
            }
        )
    return out


def build_celery_beat_schedule(app_config: Optional[Dict[str, Any]] = None) -> Dict[str, Dict[str, Any]]:
    """Beat entries for tasks with interval_seconds > 0 (scan_arbitrage omitted when <= 0)."""
    from core.runtime_config import get_effective_app_config_dict

    cfg = app_config if isinstance(app_config, dict) else get_effective_app_config_dict()
    schedule: Dict[str, Dict[str, Any]] = {}
    for spec in CELERY_BEAT_TASKS:
        beat_key = spec["beat_key"]
        interval_seconds = get_celery_beat_interval_seconds(beat_key, cfg)
        if not _celery_beat_entry_enabled(beat_key, interval_seconds):
            continue
        schedule[beat_key] = {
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


def _build_effective_interval_by_symbol(app_config: Dict[str, Any]) -> Dict[str, int]:
    config_no = get_config_no_from_env()
    allowed = get_allowed_stocks_from_config(app_config, config_no=config_no)
    out: Dict[str, int] = {}
    for sym in allowed:
        out[sym] = resolve_fetch_interval_seconds(
            app_config,
            symbol=sym,
            config_bucket="stocks_configs",
        )
    return out


def _build_fetch_section(app_config: Dict[str, Any]) -> Dict[str, Any]:
    stocks_configs = app_config.get("stocks_configs")
    app_configs_typo = app_config.get("app_configs")
    backup = app_config.get("stocks_configs_backup")

    backup_count = 0
    if isinstance(backup, dict):
        backup_count = len(backup)

    default_seconds = get_fetch_default_seconds(app_config)
    scheduling = app_config.get("scheduling")
    config_fetch = None
    fetch_seconds_by_tier_config = None
    if isinstance(scheduling, dict):
        config_fetch = scheduling.get("fetch_default_seconds")
        fetch_seconds_by_tier_config = scheduling.get("fetch_seconds_by_tier")

    tier_by_symbol = build_stock_tier_by_symbol(app_config)

    return {
        "default_env_var": FETCH_DEFAULT_ENV_VAR,
        "default_config_value": config_fetch,
        "default_interval_seconds": default_seconds,
        "default_default_seconds": FETCH_DEFAULT_SECONDS,
        "fetch_seconds_by_tier_config": fetch_seconds_by_tier_config,
        "fetch_seconds_by_tier_effective": get_fetch_seconds_by_tier(app_config),
        "stock_tier_by_symbol": tier_by_symbol,
        "stock_tier_by_symbol_count": len(tier_by_symbol),
        "effective_interval_by_symbol": _build_effective_interval_by_symbol(app_config),
        "fetch_resolution_precedence": [
            "stocks_configs / app_configs per-key fetch_interval_seconds",
            "scheduling.fetch_seconds_by_tier for symbol tier (A/B/C)",
            "scheduling.fetch_default_seconds",
        ],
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


def _build_rate_limit_section(app_config: Dict[str, Any]) -> Dict[str, Any]:
    limiter = RateLimiter()
    max_items, window, max_batch_size, config_source = limiter._resolve_limits()
    egress_ips, egress_multiplier, max_items_effective = limiter._egress_rate_fields()
    max_concurrent_http, http_config_source = resolve_max_concurrent_http()
    tsetmc_request_timeout_seconds, timeout_config_source = (
        resolve_tsetmc_request_timeout_seconds()
    )
    return {
        "app_config_keys": {
            "rate_limit_max_items": app_config.get("rate_limit_max_items"),
            "rate_limit_window": app_config.get("rate_limit_window"),
            "max_batch_size": app_config.get("max_batch_size"),
            "max_concurrent_http": app_config.get("max_concurrent_http"),
            "tsetmc_request_timeout_seconds": app_config.get(
                "tsetmc_request_timeout_seconds"
            ),
            "egress_ips": app_config.get("egress_ips"),
        },
        "effective": {
            "max_items": max_items_effective,
            "max_items_configured": max_items,
            "window_seconds": window,
            "max_batch_size": max_batch_size,
            "max_concurrent_http": max_concurrent_http,
            "tsetmc_request_timeout_seconds": tsetmc_request_timeout_seconds,
            "egress_ips_count": len(egress_ips),
            "egress_multiplier": egress_multiplier,
        },
        "config_source": config_source,
        "http_concurrency_config_source": http_config_source,
        "tsetmc_request_timeout_config_source": timeout_config_source,
    }


def _parse_reader_type(app_config: Dict[str, Any]) -> Optional[str]:
    if not isinstance(app_config, dict):
        return None
    v = app_config.get("reader_type")
    if isinstance(v, str):
        s = v.strip()
        return s if s else None
    return None


def _build_profile_section(app_config: Dict[str, Any]) -> Dict[str, Any]:
    config_no = get_config_no_from_env()
    allowed = get_allowed_stocks_from_config(app_config, config_no=config_no)
    arb = get_arb_underlyings_from_config(app_config)
    effective_arb = get_effective_arb_underlyings_from_config(app_config, config_no=config_no)
    return {
        "reader_type": _parse_reader_type(app_config),
        "config_no": config_no,
        "config_no_sources": ["app_config.config_no", "CONFIG_NO", "APP_CONFIG_NO"],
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
        "config_source": get_config_source(),
        "celery_beat": _build_celery_beat_section(app_config),
        "fetch": _build_fetch_section(app_config),
        "metrics": {
            "staleness_thresholds_seconds": get_staleness_thresholds_seconds(app_config),
            "staleness_thresholds_source": "app_config.metrics",
        },
        "rate_limit": _build_rate_limit_section(app_config),
        "market_hours": build_market_hours_snapshot(app_config),
        "profile": _build_profile_section(app_config),
        "runtime_flags": {
            "SORT_BY": get_sort_by(app_config),
            "scan_arbitrage_interval_seconds": get_scan_arbitrage_interval_seconds(app_config),
            "scan_arbitrage_enabled": is_scan_arbitrage_enabled(app_config),
            "DEBUG": DEBUG,
            "TEST_Mode": TEST_Mode,
        },
        "celery_restart_required_after_scheduling_put": True,
    }


def build_interval_config_summary(app_config: Dict[str, Any]) -> Dict[str, Any]:
    """Compact summary for embedding in GET /metrics/get_staleness."""
    celery = _build_celery_beat_section(app_config)
    fetch = _build_fetch_section(app_config)
    rate_limit = _build_rate_limit_section(app_config)
    profile = _build_profile_section(app_config)
    return {
        "config_source": get_config_source(),
        "celery_beat_interval_seconds": {
            entry["beat_key"]: entry["interval_seconds"] for entry in celery
        },
        "fetch_default_interval_seconds": fetch["default_interval_seconds"],
        "fetch_seconds_by_tier": fetch.get("fetch_seconds_by_tier_effective"),
        "stock_tier_by_symbol_count": fetch.get("stock_tier_by_symbol_count"),
        "config_no": profile["config_no"],
        "allowed_stocks_count": profile["allowed_stocks_count"],
        "staleness_thresholds_seconds": get_staleness_thresholds_seconds(app_config),
        "rate_limit_effective": rate_limit["effective"],
        "rate_limit_config_source": rate_limit["config_source"],
    }
