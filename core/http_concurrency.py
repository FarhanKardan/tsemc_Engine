"""Resolve max concurrent TSETMC HTTP requests from env and Redis app_config."""

import os
from typing import Tuple

from core.redis_client import get_value_json

DEFAULT_MAX_CONCURRENT_HTTP = 50


def resolve_max_concurrent_http() -> Tuple[int, str]:
    """
    Returns (limit, config_source) where config_source is 'env' or 'redis_app_config'.
    """
    limit = int(os.getenv("MAX_CONCURRENT_HTTP", DEFAULT_MAX_CONCURRENT_HTTP))
    config_source = "env"
    try:
        app_config = get_value_json("app_config")
        if app_config and "max_concurrent_http" in app_config:
            limit = int(app_config["max_concurrent_http"])
            config_source = "redis_app_config"
    except Exception:
        pass
    return max(1, min(limit, 500)), config_source
