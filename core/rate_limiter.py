import time
import os
from core.redis_client import get_value_json
from core.custom_logger import get_logger

logger = get_logger()

class RateLimiter:
    def __init__(self):
        # Default limits
        self.max_items = int(os.getenv("RATE_LIMIT_MAX_ITEMS", 1200))
        self.window = int(os.getenv("RATE_LIMIT_WINDOW", 60))
        self.max_batch_size = int(os.getenv("MAX_BATCH_SIZE", 30))
        
        # Token bucket state
        self._tokens = float(self.max_items)
        self._last_refill = float(time.time())
        self._refill_rate = self.max_items / self.window

    def _update_config(self):
        """
        Dynamically update rate limits from app_config in Redis if available.
        """
        try:
            app_config = get_value_json("app_config")
            if app_config:
                self.max_items = int(app_config.get("rate_limit_max_items", self.max_items))
                self.window = int(app_config.get("rate_limit_window", self.window))
                self.max_batch_size = int(app_config.get("max_batch_size", self.max_batch_size))
                
                # Recalculate refill rate
                if self.window > 0:
                    self._refill_rate = self.max_items / self.window
        except Exception:
            # Fallback to existing values if config read fails or is invalid
            pass

    def _refill(self):
        self._update_config()
        now = time.time()
        elapsed = now - self._last_refill
        
        if elapsed <= 0:
            return

        added_tokens = elapsed * self._refill_rate
        self._tokens = min(float(self.max_items), self._tokens + added_tokens)
        self._last_refill = now

    def get_available_tokens(self) -> int:
        """
        Refills tokens and returns the current integer count of available tokens.
        """
        self._refill()
        return int(self._tokens)

    def consume(self, amount: int):
        """
        Consumes tokens. Safe to call even if amount > tokens (tokens will go negative/zero).
        Caller should check availability first.
        """
        self._tokens -= amount
        if self._tokens < 0:
            self._tokens = 0.0

    @property
    def batch_size(self):
        return self.max_batch_size

