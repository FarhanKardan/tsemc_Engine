from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from core.redis_client import get_value_json


def get_config_no_from_env() -> Optional[str]:
    v = os.getenv("CONFIG_NO") or os.getenv("APP_CONFIG_NO")
    return str(v).strip() if v and str(v).strip() else None


def get_allowed_stocks_from_config(
    app_config: Dict[str, Any],
    *,
    config_no: Optional[str] = None,
) -> List[str]:
    """
    Returns allowed stocks for a given config number using:
    - app_config["allowed_stocks_by_config_no"][config_no] (preferred)
    - fallback to app_config["allowed_stocks"] (backward compatible)
    """

    cn = (config_no or "").strip() or None
    profiles = app_config.get("allowed_stocks_by_config_no")
    if cn and isinstance(profiles, dict) and cn in profiles:
        val = profiles.get(cn)
        if isinstance(val, list):
            return [str(x) for x in val if x is not None]
        if isinstance(val, str):
            return [x.strip() for x in val.split(",") if x.strip()]

    allowed = app_config.get("allowed_stocks", []) or []
    if isinstance(allowed, list):
        return [str(x) for x in allowed if x is not None]
    if isinstance(allowed, str):
        return [x.strip() for x in allowed.split(",") if x.strip()]
    return []


def get_allowed_stocks(*, config_no: Optional[str] = None) -> List[str]:
    """
    Reads app_config from Redis and resolves allowed stocks for this machine.
    If config_no is not provided, uses CONFIG_NO/APP_CONFIG_NO env var.
    """

    app_config = get_value_json("app_config") or None
    if not isinstance(app_config, dict):
        return []

    cn = config_no if config_no is not None else get_config_no_from_env()
    return get_allowed_stocks_from_config(app_config, config_no=cn)


def is_symbol_allowed(symbol: str, *, config_no: Optional[str] = None) -> bool:
    sym = (symbol or "").strip()
    if not sym:
        return False
    return sym in set(get_allowed_stocks(config_no=config_no))


def get_staleness_thresholds_seconds(app_config: Dict[str, Any]) -> List[int]:
    """
    Read staleness thresholds from app_config.
    Location: app_config["metrics"]["staleness_thresholds_seconds"]
    """
    metrics = app_config.get("metrics")
    if not isinstance(metrics, dict):
        return [10, 30, 60, 300]
    raw = metrics.get("staleness_thresholds_seconds")
    if not isinstance(raw, list):
        return [10, 30, 60, 300]
    out: List[int] = []
    for x in raw:
        try:
            v = int(x)
        except Exception:
            continue
        if v > 0:
            out.append(v)

    out = sorted(set(out))
    return out if out else [10, 30, 60, 300]
