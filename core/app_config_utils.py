from __future__ import annotations

import os
from typing import Any, Dict, List, Optional, TypedDict

from core.redis_client import get_value_json
from core.runtime_config import get_commission_defaults, get_config_no as resolve_config_no


class CommissionRatesPct(TypedDict, total=False):
    """
    Commission rates expressed in percent units.
    Example: 0.00125 means 0.00125% (so amount = base * rate/100).
    """

    underlying_buy: Optional[float]
    underlying_sell: Optional[float]
    option_buy: Optional[float]
    option_sell: Optional[float]


def _to_float_or_none(x: Any) -> Optional[float]:
    try:
        if x is None:
            return None
        s = str(x).strip()
        if not s:
            return None
        return float(s)
    except Exception:
        return None


def get_commission_rates_pct_for_symbol(app_config: Dict[str, Any], *, symbol: str) -> CommissionRatesPct:
    """
    Resolve commission rates for a given underlying symbol from:
    1) app_config["commissions_by_symbol"][symbol] (per-field)
    2) env defaults (per-field)

    Env vars (percent units):
    - DEFAULT_UNDERLYING_BUY_COMMISSION_PCT
    - DEFAULT_UNDERLYING_SELL_COMMISSION_PCT
    - DEFAULT_OPTION_BUY_COMMISSION_PCT
    - DEFAULT_OPTION_SELL_COMMISSION_PCT
    """

    sym = (symbol or "").strip()
    cfg_map = app_config.get("commissions_by_symbol") if isinstance(app_config, dict) else None
    sym_cfg = cfg_map.get(sym) if isinstance(cfg_map, dict) and sym in cfg_map else None
    sym_cfg = sym_cfg if isinstance(sym_cfg, dict) else {}

    defaults = get_commission_defaults(app_config) if isinstance(app_config, dict) else {}

    def _get(key: str) -> Optional[float]:
        v = _to_float_or_none(sym_cfg.get(key))
        if v is not None:
            return v
        return defaults.get(key)

    return CommissionRatesPct(
        underlying_buy=_get("underlying_buy"),
        underlying_sell=_get("underlying_sell"),
        option_buy=_get("option_buy"),
        option_sell=_get("option_sell"),
    )


def get_config_no_from_env() -> Optional[str]:
    """Active profile id: app_config.config_no (Redis/file), then CONFIG_NO env."""
    app_config = get_value_json("app_config")
    if isinstance(app_config, dict):
        return resolve_config_no(app_config)
    return resolve_config_no({})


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


def _parse_symbol_list(val: Any) -> List[str]:
    if isinstance(val, list):
        return [str(x) for x in val if x is not None]
    if isinstance(val, str):
        return [x.strip() for x in val.split(",") if x.strip()]
    return []


def get_arb_underlyings_from_config(app_config: Dict[str, Any]) -> List[str]:
    """Global arb scan list from app_config['arb_underlyings']. Missing/empty => []."""
    if not isinstance(app_config, dict):
        return []
    return _parse_symbol_list(app_config.get("arb_underlyings"))


def get_arb_underlyings() -> List[str]:
    """Read arb_underlyings from Redis app_config."""
    app_config = get_value_json("app_config") or None
    if not isinstance(app_config, dict):
        return []
    return get_arb_underlyings_from_config(app_config)


def get_effective_arb_underlyings_from_config(
    app_config: Dict[str, Any],
    *,
    config_no: Optional[str] = None,
) -> List[str]:
    """
    Symbols to scan: arb_underlyings intersected with allowed fetch list.
    Preserves arb_underlyings order. Empty when arb list is missing/empty.
    """
    arb = get_arb_underlyings_from_config(app_config)
    if not arb:
        return []
    cn = config_no if config_no is not None else resolve_config_no(app_config)
    allowed = set(get_allowed_stocks_from_config(app_config, config_no=cn))
    return [s for s in arb if s in allowed]


def get_effective_arb_underlyings(*, config_no: Optional[str] = None) -> List[str]:
    app_config = get_value_json("app_config") or None
    if not isinstance(app_config, dict):
        return []
    return get_effective_arb_underlyings_from_config(app_config, config_no=config_no)


def get_arb_underlyings_outside_allowed_from_config(
    app_config: Dict[str, Any],
    *,
    config_no: Optional[str] = None,
) -> List[str]:
    """Symbols listed for arb but not in this node's allowed/fetch list."""
    arb = get_arb_underlyings_from_config(app_config)
    if not arb:
        return []
    cn = config_no if config_no is not None else resolve_config_no(app_config)
    allowed = set(get_allowed_stocks_from_config(app_config, config_no=cn))
    return [s for s in arb if s not in allowed]


def get_arb_underlyings_outside_allowed(*, config_no: Optional[str] = None) -> List[str]:
    app_config = get_value_json("app_config") or None
    if not isinstance(app_config, dict):
        return []
    return get_arb_underlyings_outside_allowed_from_config(app_config, config_no=config_no)


def get_allowed_stocks(*, config_no: Optional[str] = None) -> List[str]:
    """
    Reads app_config from Redis and resolves allowed stocks for this machine.
    If config_no is not provided, uses CONFIG_NO/APP_CONFIG_NO env var.
    """

    app_config = get_value_json("app_config") or None
    if not isinstance(app_config, dict):
        return []

    cn = config_no if config_no is not None else resolve_config_no(app_config)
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
