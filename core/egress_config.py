"""Resolve outbound egress IPv4 addresses from env and Redis app_config."""

from __future__ import annotations

import ipaddress
import os
import re
from typing import List, Tuple

from core.custom_logger import get_logger
from core.redis_client import get_value_json

logger = get_logger()

MAX_EGRESS_IPS = 16
_ENV_SPLIT_RE = re.compile(r"[\s,;]+")


def _parse_ipv4(value: str) -> str | None:
    text = (value or "").strip()
    if not text:
        return None
    try:
        addr = ipaddress.ip_address(text)
    except ValueError:
        return None
    if addr.version != 4:
        return None
    return str(addr)


def _normalize_ip_list(raw: object, *, source_label: str) -> List[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        candidates = [p for p in _ENV_SPLIT_RE.split(raw) if p]
    elif isinstance(raw, list):
        candidates = raw
    else:
        logger.warning("egress_ips from %s must be a list or string; ignoring", source_label)
        return []

    seen: set[str] = set()
    out: List[str] = []
    for item in candidates:
        if not isinstance(item, str):
            logger.warning("egress_ips entry ignored (not a string): %r", item)
            continue
        ip = _parse_ipv4(item)
        if ip is None:
            logger.warning("egress_ips entry ignored (invalid IPv4): %r", item)
            continue
        if ip in seen:
            continue
        seen.add(ip)
        out.append(ip)
        if len(out) >= MAX_EGRESS_IPS:
            logger.warning("egress_ips truncated to %s entries", MAX_EGRESS_IPS)
            break
    return out


def _ips_from_env() -> Tuple[List[str], str]:
    raw = os.getenv("EGRESS_IPS", "").strip()
    if not raw:
        return [], "env"
    return _normalize_ip_list(raw, source_label="EGRESS_IPS env"), "env"


def _ips_from_app_config() -> Tuple[List[str], str]:
    try:
        app_config = get_value_json("app_config")
    except Exception:
        app_config = None
    if not app_config or "egress_ips" not in app_config:
        return [], "redis_app_config"
    return _normalize_ip_list(app_config["egress_ips"], source_label="app_config"), "redis_app_config"


def resolve_egress_ips() -> Tuple[List[str], str, int]:
    """
    Returns (ips, config_source, multiplier).

    Precedence: Redis app_config egress_ips (if non-empty after normalize),
    else EGRESS_IPS env (if non-empty), else empty list.
    multiplier is max(1, len(ips)) for rate-limit scaling.
    """
    config_ips, config_source = _ips_from_app_config()
    if config_ips:
        return config_ips, config_source, max(1, len(config_ips))

    env_ips, _ = _ips_from_env()
    if env_ips:
        return env_ips, "env", max(1, len(env_ips))

    return [], "none", 1
