from __future__ import annotations

import copy
import ipaddress
import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from core.app_config_loader import (
    apply_config_profile_derivations,
    apply_env_security_overrides,
    load_app_config,
)
from core.app_config_utils import (
    StockTierConflictError,
    build_stock_tier_by_symbol,
    iter_allowed_stock_lists,
    normalize_allowed_stock_entry,
    parse_allowed_stock_entry_with_tier,
)
from core.market_hours import parse_hh_mm
from zoneinfo import ZoneInfo
from core.custom_logger import get_logger
from core.redis_client import get_value_json, set_value

logger = get_logger()

REDIS_APP_CONFIG_KEY = "app_config"
REDIS_VERSION_KEY = "app_config:version"

ENV_ONLY_TOP_LEVEL_KEYS: Set[str] = {
    "allowed_ips",
    "allowed_origins",
    "incoming_api_key",
}

ALLOWED_TOP_LEVEL_KEYS: Set[str] = {
    "reader_type",
    "arb_underlyings",
    "allowed_stocks",
    "allowed_stocks_by_config_no",
    "commissions_by_symbol",
    "commissions_by_symbol_backup",
    "metrics",
    "stocks_configs",
    "stocks_configs_backup",
    "app_configs",
    "config_no",
    "sort_by",
    "rate_limit_max_items",
    "rate_limit_window",
    "max_batch_size",
    "max_concurrent_http",
    "tsetmc_request_timeout_seconds",
    "commission_defaults",
    "scheduling",
    "tsetmc_http_metrics_last_n",
    "tsetmc_http_metrics_last_m",
    "tsetmc_http_metrics_last_y",
    "egress_ips",
    "market_hours",
}

REDACTED_KEY = "***"

PUT_RESPONSE_WRAPPER_KEYS: Set[str] = {
    "status",
    "message",
    "config_source",
}

_CONFIG_SHAPE_KEYS: Set[str] = {
    "reader_type",
    "config_no",
    "allowed_stocks_by_config_no",
    "sort_by",
    "scheduling",
    "market_hours",
}

REQUIRED_TOP_LEVEL_KEYS: Tuple[str, ...] = ()


class AppConfigValidationError(ValueError):
    pass


def get_app_config_path() -> Path:
    return Path(os.getenv("APP_CONFIG_PATH") or "configs/app_config.json")


def get_effective_app_config(*, redact_secrets: bool = False) -> Dict[str, Any]:
    cfg = get_value_json(REDIS_APP_CONFIG_KEY)
    if not isinstance(cfg, dict):
        cfg = load_app_config()
    else:
        cfg = apply_env_security_overrides(apply_config_profile_derivations(cfg))
    if redact_secrets:
        return redact_app_config_for_response(cfg)
    return copy.deepcopy(cfg)


def redact_app_config_for_response(cfg: Dict[str, Any]) -> Dict[str, Any]:
    out = copy.deepcopy(cfg)
    if "incoming_api_key" in out:
        out["incoming_api_key"] = REDACTED_KEY
    return out


def normalize_put_app_config_payload(raw: Any) -> Dict[str, Any]:
    """
    Accept a bare config object or a GET /config/app_config response.

    - Unwraps ``data`` when the body looks like an API envelope.
    - Drops env-only keys and response metadata so a GET payload can be PUT back.
    """
    if not isinstance(raw, dict):
        raise AppConfigValidationError("app_config must be a JSON object")

    payload: Dict[str, Any] = raw
    data = raw.get("data")
    if isinstance(data, dict) and _CONFIG_SHAPE_KEYS & set(data.keys()):
        payload = data

    out = copy.deepcopy(payload)
    for key in PUT_RESPONSE_WRAPPER_KEYS:
        out.pop(key, None)
    for key in ENV_ONLY_TOP_LEVEL_KEYS:
        out.pop(key, None)
    return out


def validate_app_config(payload: Any) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        raise AppConfigValidationError("app_config must be a JSON object")

    env_only = set(payload.keys()) & ENV_ONLY_TOP_LEVEL_KEYS
    if env_only:
        raise AppConfigValidationError(
            f"keys are configured via environment only: {sorted(env_only)}"
        )

    unknown = set(payload.keys()) - ALLOWED_TOP_LEVEL_KEYS
    if unknown:
        raise AppConfigValidationError(f"unknown top-level keys: {sorted(unknown)}")

    for key in REQUIRED_TOP_LEVEL_KEYS:
        if key not in payload:
            raise AppConfigValidationError(f"missing required key: {key}")

    if "arb_underlyings" in payload and not isinstance(payload["arb_underlyings"], list):
        raise AppConfigValidationError("arb_underlyings must be a list")

    for int_key, min_val, max_val in (
        ("rate_limit_max_items", 1, 1_000_000),
        ("rate_limit_window", 1, 86_400),
        ("max_batch_size", 1, 10_000),
        ("max_concurrent_http", 1, 500),
        ("tsetmc_request_timeout_seconds", 1, 300),
        ("tsetmc_http_metrics_last_n", 1, 100_000),
        ("tsetmc_http_metrics_last_m", 0, 1_000),
        ("tsetmc_http_metrics_last_y", 1, 1_000),
    ):
        if int_key in payload:
            _validate_positive_int(payload[int_key], int_key, min_val, max_val)

    scheduling = payload.get("scheduling")
    if scheduling is not None:
        if not isinstance(scheduling, dict):
            raise AppConfigValidationError("scheduling must be an object")
        if "fetch_default_seconds" in scheduling:
            _validate_positive_int(
                scheduling["fetch_default_seconds"],
                "scheduling.fetch_default_seconds",
                0,
                86_400,
            )
        fetch_by_tier = scheduling.get("fetch_seconds_by_tier")
        if fetch_by_tier is not None:
            _validate_fetch_seconds_by_tier(fetch_by_tier)
        celery = scheduling.get("celery_beat")
        if celery is not None:
            if not isinstance(celery, dict):
                raise AppConfigValidationError("scheduling.celery_beat must be an object")
            for beat_key, interval in celery.items():
                _validate_positive_int(
                    interval,
                    f"scheduling.celery_beat.{beat_key}",
                    0,
                    86_400,
                )

    commission_defaults = payload.get("commission_defaults")
    if commission_defaults is not None and not isinstance(commission_defaults, dict):
        raise AppConfigValidationError("commission_defaults must be an object")

    if "egress_ips" in payload:
        _validate_egress_ips(payload["egress_ips"])

    market_hours = payload.get("market_hours")
    if market_hours is not None:
        _validate_market_hours(market_hours)

    fetch_seconds_by_tier = _get_fetch_seconds_by_tier_from_payload(payload)
    _validate_allowed_stock_lists(payload, fetch_seconds_by_tier)
    try:
        build_stock_tier_by_symbol(payload, raise_on_conflict=True)
    except StockTierConflictError as e:
        raise AppConfigValidationError(str(e)) from e

    return copy.deepcopy(payload)


def _get_fetch_seconds_by_tier_from_payload(payload: Dict[str, Any]) -> Dict[str, int]:
    scheduling = payload.get("scheduling")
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
        try:
            out[tier_key] = int(seconds)
        except (TypeError, ValueError):
            continue
    return out


def _validate_fetch_seconds_by_tier(val: Any) -> None:
    if not isinstance(val, dict):
        raise AppConfigValidationError("scheduling.fetch_seconds_by_tier must be an object")
    if not val:
        raise AppConfigValidationError("scheduling.fetch_seconds_by_tier must not be empty")
    for tier, seconds in val.items():
        tier_key = str(tier).strip()
        if not tier_key:
            raise AppConfigValidationError(
                "scheduling.fetch_seconds_by_tier keys must be non-empty strings"
            )
        _validate_positive_int(
            seconds,
            f"scheduling.fetch_seconds_by_tier.{tier_key}",
            0,
            86_400,
        )


def _validate_allowed_stock_lists(
    payload: Dict[str, Any],
    fetch_seconds_by_tier: Dict[str, int],
) -> None:
    known_tiers = set(fetch_seconds_by_tier.keys())

    for source, raw in iter_allowed_stock_lists(payload):
        if isinstance(raw, str):
            entries: List[Any] = [x.strip() for x in raw.split(",") if x.strip()]
        elif isinstance(raw, list):
            entries = raw
        else:
            raise AppConfigValidationError(f"{source} must be a list or comma-separated string")

        for idx, entry in enumerate(entries):
            if isinstance(entry, str):
                sym = entry.strip()
                if not sym:
                    raise AppConfigValidationError(
                        f"{source}[{idx}] must be a non-empty string or {{symbol, tier}} object"
                    )
                continue
            if isinstance(entry, dict):
                sym = normalize_allowed_stock_entry(entry)
                if not sym:
                    raise AppConfigValidationError(
                        f"{source}[{idx}] object must include non-empty symbol"
                    )
                _, tier = parse_allowed_stock_entry_with_tier(entry)
                if not tier:
                    raise AppConfigValidationError(
                        f"{source}[{idx}] object must include tier when using object form"
                    )
                if known_tiers and tier not in known_tiers:
                    raise AppConfigValidationError(
                        f"{source}[{idx}] tier {tier!r} is not defined in "
                        "scheduling.fetch_seconds_by_tier"
                    )
                continue
            raise AppConfigValidationError(
                f"{source}[{idx}] must be a string or {{symbol, tier}} object"
            )


def _validate_market_hours(val: Any) -> None:
    if not isinstance(val, dict):
        raise AppConfigValidationError("market_hours must be an object")

    if "enforce" in val and not isinstance(val["enforce"], bool):
        raise AppConfigValidationError("market_hours.enforce must be a boolean")

    if "timezone" in val:
        tz = val["timezone"]
        if not isinstance(tz, str) or not str(tz).strip():
            raise AppConfigValidationError("market_hours.timezone must be a non-empty string")
        try:
            ZoneInfo(str(tz).strip())
        except Exception as e:
            raise AppConfigValidationError(f"market_hours.timezone invalid: {tz!r}") from e

    for time_key in ("start", "end"):
        if time_key in val:
            try:
                parse_hh_mm(str(val[time_key]))
            except ValueError as e:
                raise AppConfigValidationError(f"market_hours.{time_key} {e}") from e

    excluded = val.get("excluded_weekdays")
    if excluded is not None:
        if not isinstance(excluded, list):
            raise AppConfigValidationError("market_hours.excluded_weekdays must be a list")
        for item in excluded:
            try:
                day = int(item)
            except (TypeError, ValueError) as e:
                raise AppConfigValidationError(
                    "market_hours.excluded_weekdays entries must be integers"
                ) from e
            if day < 0 or day > 6:
                raise AppConfigValidationError(
                    "market_hours.excluded_weekdays entries must be between 0 and 6"
                )


def _validate_egress_ips(val: Any) -> None:
    if not isinstance(val, list):
        raise AppConfigValidationError("egress_ips must be a list")
    if len(val) > 16:
        raise AppConfigValidationError("egress_ips must contain at most 16 entries")
    for item in val:
        if not isinstance(item, str):
            raise AppConfigValidationError("egress_ips entries must be strings")
        try:
            addr = ipaddress.ip_address(item.strip())
        except ValueError as e:
            raise AppConfigValidationError(f"egress_ips invalid IPv4: {item!r}") from e
        if addr.version != 4:
            raise AppConfigValidationError(f"egress_ips must be IPv4: {item!r}")


def _validate_positive_int(val: Any, field: str, min_val: int, max_val: int) -> None:
    try:
        n = int(val)
    except (TypeError, ValueError) as e:
        raise AppConfigValidationError(f"{field} must be an integer") from e
    if n < min_val or n > max_val:
        raise AppConfigValidationError(f"{field} must be between {min_val} and {max_val}")


def _atomic_write_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def set_app_config(payload: Dict[str, Any], *, config_path: Optional[Path] = None) -> Tuple[Dict[str, Any], str]:
    """
    Validate, persist to Redis and JSON file.
    Returns (effective_config, config_source) where config_source is 'redis'.
    """
    validated = validate_app_config(payload)
    resolved = apply_config_profile_derivations(validated)
    path = config_path or get_app_config_path()

    serialized = json.dumps(resolved, ensure_ascii=False)
    if set_value(REDIS_APP_CONFIG_KEY, serialized) is None:
        raise RuntimeError("Failed to write app_config to Redis")

    set_value(REDIS_VERSION_KEY, str(time.time()))
    _atomic_write_json(path, resolved)
    logger.info("app_config updated (redis + %s)", path)
    return resolved, "redis"


def get_config_source() -> str:
    if get_value_json(REDIS_APP_CONFIG_KEY) is not None:
        return "redis"
    return "file"
