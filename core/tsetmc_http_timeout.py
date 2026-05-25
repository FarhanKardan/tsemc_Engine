"""Resolve max TSETMC HTTP request timeout from env and Redis app_config."""

import os
from typing import Tuple

from core.redis_client import get_value_json

DEFAULT_TSETMC_REQUEST_TIMEOUT_SECONDS = 60
MIN_TSETMC_REQUEST_TIMEOUT_SECONDS = 1
MAX_TSETMC_REQUEST_TIMEOUT_SECONDS = 300


def resolve_tsetmc_request_timeout_seconds() -> Tuple[float, str]:
    """
    Returns (timeout_seconds, config_source) where config_source is 'env' or 'redis_app_config'.
    """
    timeout = float(
        os.getenv(
            "TSETMC_REQUEST_TIMEOUT_SECONDS",
            DEFAULT_TSETMC_REQUEST_TIMEOUT_SECONDS,
        )
    )
    config_source = "env"
    try:
        app_config = get_value_json("app_config")
        if app_config and "tsetmc_request_timeout_seconds" in app_config:
            timeout = float(app_config["tsetmc_request_timeout_seconds"])
            config_source = "redis_app_config"
    except Exception:
        pass
    clamped = max(
        MIN_TSETMC_REQUEST_TIMEOUT_SECONDS,
        min(timeout, MAX_TSETMC_REQUEST_TIMEOUT_SECONDS),
    )
    return clamped, config_source
