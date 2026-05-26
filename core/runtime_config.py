from __future__ import annotations

import os
from typing import Any, Dict, List, Literal, Optional

from core.app_config_loader import load_app_config
from core.redis_client import get_value_json

ConfigBucket = Literal["stocks_configs", "app_configs"]

# Celery beat_key -> legacy env var (bootstrap fallback only)
CELERY_BEAT_ENV_VARS: Dict[str, str] = {
    "update_overview": "UPDATE_OVERVIEW_TASK_INTERVAL",
    "update_orderbook": "UPDATE_ORDERBOOK_TASK_INTERVAL",
    "process_queue": "PROCESS_QUEUE_TASK_INTERVAL",
    "scan_arbitrage": "SCAN_ARBITRAGE_TASK_INTERVAL",
}

CELERY_BEAT_DEFAULTS: Dict[str, int] = {
    "update_overview": 60,
    "update_orderbook": 30,
    "process_queue": 30,
    "scan_arbitrage": 20,
}

FETCH_DEFAULT_SECONDS = 60
DEFAULT_SORT_BY = "qTotTran5J_P"


def _to_int(val: Any, default: int) -> int:
    if val is None:
        return default
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not str(raw).strip():
        return default
    return _to_int(raw, default)


def get_effective_app_config_dict() -> Dict[str, Any]:
    """Redis app_config at runtime; else load from file (+ env bootstrap overrides)."""
    cfg = get_value_json("app_config")
    if isinstance(cfg, dict):
        return cfg
    return load_app_config()


def get_config_no(app_config: Optional[Dict[str, Any]] = None) -> Optional[str]:
    cfg = app_config if isinstance(app_config, dict) else get_effective_app_config_dict()
    raw = cfg.get("config_no")
    if raw is not None and str(raw).strip():
        return str(raw).strip()
    v = os.getenv("CONFIG_NO") or os.getenv("APP_CONFIG_NO")
    return str(v).strip() if v and str(v).strip() else None


def get_sort_by(app_config: Optional[Dict[str, Any]] = None) -> str:
    cfg = app_config if isinstance(app_config, dict) else get_effective_app_config_dict()
    raw = cfg.get("sort_by")
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return os.getenv("SORT_BY", DEFAULT_SORT_BY).strip() or DEFAULT_SORT_BY


def get_fetch_default_seconds(app_config: Optional[Dict[str, Any]] = None) -> int:
    cfg = app_config if isinstance(app_config, dict) else get_effective_app_config_dict()
    scheduling = cfg.get("scheduling")
    if isinstance(scheduling, dict):
        raw = scheduling.get("fetch_default_seconds")
        if raw is not None:
            return max(0, _to_int(raw, FETCH_DEFAULT_SECONDS))
    return _env_int("FETCH_INTERVAL_SECONDS", FETCH_DEFAULT_SECONDS)


def get_fetch_seconds_by_tier(app_config: Optional[Dict[str, Any]] = None) -> Dict[str, int]:
    """Tier name (uppercase) -> fetch interval seconds from scheduling.fetch_seconds_by_tier."""
    cfg = app_config if isinstance(app_config, dict) else get_effective_app_config_dict()
    scheduling = cfg.get("scheduling")
    if not isinstance(scheduling, dict):
        return {}
    raw = scheduling.get("fetch_seconds_by_tier")
    if not isinstance(raw, dict):
        return {}
    out: Dict[str, int] = {}
    for tier, seconds in raw.items():
        tier_key = str(tier).strip().upper()
        if not tier_key:
            continue
        out[tier_key] = max(0, _to_int(seconds, 0))
    return out


def resolve_fetch_interval_seconds(
    app_config: Dict[str, Any],
    *,
    symbol: Optional[str] = None,
    config_key: Optional[str] = None,
    config_bucket: ConfigBucket = "stocks_configs",
) -> int:
    """
    Resolve per-fetch throttle interval:
    1) stocks_configs / app_configs per-key fetch_interval_seconds
    2) scheduling.fetch_seconds_by_tier for symbol's tier
    3) scheduling.fetch_default_seconds
    """
    bucket = app_config.get(config_bucket)
    if config_key and isinstance(bucket, dict):
        entry = bucket.get(config_key)
        if isinstance(entry, dict) and entry.get("fetch_interval_seconds") is not None:
            return max(0, _to_int(entry.get("fetch_interval_seconds"), FETCH_DEFAULT_SECONDS))

    from core.app_config_utils import get_stock_tier_for_symbol

    tier = get_stock_tier_for_symbol(app_config, symbol)
    if tier:
        by_tier = get_fetch_seconds_by_tier(app_config)
        if tier in by_tier:
            return by_tier[tier]

    return get_fetch_default_seconds(app_config)


def get_celery_beat_interval_seconds(
    beat_key: str,
    app_config: Optional[Dict[str, Any]] = None,
) -> int:
    cfg = app_config if isinstance(app_config, dict) else get_effective_app_config_dict()
    scheduling = cfg.get("scheduling")
    if isinstance(scheduling, dict):
        celery = scheduling.get("celery_beat")
        if isinstance(celery, dict) and beat_key in celery:
            return max(0, _to_int(celery.get(beat_key), CELERY_BEAT_DEFAULTS.get(beat_key, 60)))
    env_var = CELERY_BEAT_ENV_VARS.get(beat_key)
    default = CELERY_BEAT_DEFAULTS.get(beat_key, 60)
    if env_var:
        return max(0, _env_int(env_var, default))
    return default


def get_scan_arbitrage_interval_seconds(app_config: Optional[Dict[str, Any]] = None) -> int:
    return get_celery_beat_interval_seconds("scan_arbitrage", app_config)


def is_scan_arbitrage_enabled(app_config: Optional[Dict[str, Any]] = None) -> bool:
    return get_scan_arbitrage_interval_seconds(app_config) > 0


def get_commission_defaults(app_config: Dict[str, Any]) -> Dict[str, Optional[float]]:
    """Percent-unit defaults from app_config.commission_defaults, then env."""
    defaults_cfg = app_config.get("commission_defaults")
    defaults_cfg = defaults_cfg if isinstance(defaults_cfg, dict) else {}

    def _resolve(key: str, env_key: str) -> Optional[float]:
        raw = defaults_cfg.get(key)
        if raw is not None:
            try:
                return float(raw)
            except (TypeError, ValueError):
                pass
        env_raw = os.getenv(env_key)
        if env_raw is None or not str(env_raw).strip():
            return None
        try:
            return float(env_raw)
        except ValueError:
            return None

    return {
        "underlying_buy": _resolve("underlying_buy", "DEFAULT_UNDERLYING_BUY_COMMISSION_PCT"),
        "underlying_sell": _resolve("underlying_sell", "DEFAULT_UNDERLYING_SELL_COMMISSION_PCT"),
        "option_buy": _resolve("option_buy", "DEFAULT_OPTION_BUY_COMMISSION_PCT"),
        "option_sell": _resolve("option_sell", "DEFAULT_OPTION_SELL_COMMISSION_PCT"),
    }


def get_tsetmc_http_metrics_last_n(app_config: Optional[Dict[str, Any]] = None) -> int:
    cfg = app_config if isinstance(app_config, dict) else get_effective_app_config_dict()
    raw = cfg.get("tsetmc_http_metrics_last_n")
    if raw is not None:
        return max(1, _to_int(raw, 100))
    return max(1, _env_int("TSETMC_HTTP_METRICS_LAST_N", 100))


def get_tsetmc_http_metrics_last_m(app_config: Optional[Dict[str, Any]] = None) -> int:
    cfg = app_config if isinstance(app_config, dict) else get_effective_app_config_dict()
    raw = cfg.get("tsetmc_http_metrics_last_m")
    if raw is not None:
        return max(0, _to_int(raw, 50))
    return max(0, _env_int("TSETMC_HTTP_METRICS_LAST_M", 50))


def get_tsetmc_http_metrics_last_y(app_config: Optional[Dict[str, Any]] = None) -> int:
    cfg = app_config if isinstance(app_config, dict) else get_effective_app_config_dict()
    raw = cfg.get("tsetmc_http_metrics_last_y")
    if raw is not None:
        return max(1, _to_int(raw, 50))
    return max(1, _env_int("TSETMC_HTTP_METRICS_LAST_Y", 50))
