import os
import time
from typing import Any, Dict, Optional, Tuple

from core.custom_logger import get_logger
from core.egress_config import resolve_egress_ips
from core.rate_limit_lua import RATE_LIMIT_KEY, TOKEN_BUCKET_LUA
from core.redis_client import get_redis_client, get_value_json

logger = get_logger()


class RateLimiter:
    """Shared token-bucket rate limiter backed by Redis (all workers + API)."""

    def __init__(self):
        self.max_items = int(os.getenv("RATE_LIMIT_MAX_ITEMS", 1200))
        self.window = int(os.getenv("RATE_LIMIT_WINDOW", 60))
        self.max_batch_size = int(os.getenv("MAX_BATCH_SIZE", 30))
        self._refill_rate = self._calc_refill_rate()

    def _calc_refill_rate(self) -> float:
        if self.window > 0:
            return self.max_items / self.window
        return 0.0

    def _resolve_limits(self) -> Tuple[int, int, int, str]:
        """
        Apply env defaults, then optional Redis app_config overrides.
        Returns (max_items, window, max_batch_size, config_source).
        """
        max_items = int(os.getenv("RATE_LIMIT_MAX_ITEMS", 1200))
        window = int(os.getenv("RATE_LIMIT_WINDOW", 60))
        max_batch_size = int(os.getenv("MAX_BATCH_SIZE", 30))
        config_source = "env"

        try:
            app_config = get_value_json("app_config")
            if app_config:
                if "rate_limit_max_items" in app_config:
                    max_items = int(app_config["rate_limit_max_items"])
                    config_source = "redis_app_config"
                if "rate_limit_window" in app_config:
                    window = int(app_config["rate_limit_window"])
                    config_source = "redis_app_config"
                if "max_batch_size" in app_config:
                    max_batch_size = int(app_config["max_batch_size"])
                    config_source = "redis_app_config"
        except Exception:
            pass

        self.max_items = max_items
        self.window = window
        self.max_batch_size = max_batch_size
        self._refill_rate = self._calc_refill_rate()
        return max_items, window, max_batch_size, config_source

    def _egress_rate_fields(self) -> Tuple[list[str], int, int]:
        ips, _, multiplier = resolve_egress_ips()
        configured = self.max_items
        effective = configured * multiplier if multiplier > 1 else configured
        return ips, multiplier, effective

    def _run_bucket(self, consume: int) -> Optional[Tuple[float, float]]:
        redis = get_redis_client()
        if redis is None:
            logger.warning("RateLimiter: Redis unavailable; failing closed (0 tokens)")
            return None

        _, window, _, _ = self._resolve_limits()
        _, _, effective_max_items = self._egress_rate_fields()
        try:
            result = redis.eval(
                TOKEN_BUCKET_LUA,
                1,
                RATE_LIMIT_KEY,
                str(time.time()),
                str(effective_max_items),
                str(window),
                str(consume),
            )
            if not result or len(result) < 2:
                return None
            return float(result[0]), float(result[1])
        except Exception:
            logger.exception("RateLimiter: Redis token-bucket eval failed")
            return None

    def get_available_tokens(self) -> int:
        """Refill shared bucket and return integer available tokens."""
        state = self._run_bucket(0)
        if state is None:
            return 0
        return int(state[0])

    def consume(self, amount: int):
        """Refill then consume tokens from the shared bucket."""
        if amount <= 0:
            return
        self._run_bucket(amount)

    @property
    def batch_size(self):
        return self.max_batch_size

    def get_status(self) -> Dict[str, Any]:
        """Full debug snapshot of the shared token bucket (read-only consume=0)."""
        max_items, window, max_batch_size, config_source = self._resolve_limits()
        egress_ips, egress_multiplier, max_items_effective = self._egress_rate_fields()
        refill_rate = max_items_effective / window if window > 0 else 0.0
        state = self._run_bucket(0)
        egress_base = {
            "egress_ips": egress_ips,
            "egress_ips_count": len(egress_ips),
            "egress_multiplier": egress_multiplier,
            "max_items_configured": max_items,
            "max_items_effective": max_items_effective,
        }

        if state is None:
            return {
                "available_tokens": 0,
                "tokens_raw": 0.0,
                "max_items": max_items_effective,
                "window_seconds": window,
                "max_batch_size": max_batch_size,
                "refill_rate_per_second": refill_rate,
                "next_batch_size": 0,
                "last_refill_unix": 0.0,
                "config_source": config_source,
                "redis_available": False,
                **egress_base,
            }

        tokens_raw, last_refill = state
        available = int(tokens_raw)
        return {
            "available_tokens": available,
            "tokens_raw": tokens_raw,
            "max_items": max_items_effective,
            "window_seconds": window,
            "max_batch_size": max_batch_size,
            "refill_rate_per_second": refill_rate,
            "next_batch_size": min(max_batch_size, available),
            "last_refill_unix": last_refill,
            "config_source": config_source,
            "redis_available": True,
            **egress_base,
        }
