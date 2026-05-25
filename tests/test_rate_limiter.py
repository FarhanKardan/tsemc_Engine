import json
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

fakeredis = pytest.importorskip("fakeredis")

from core.rate_limit_lua import RATE_LIMIT_KEY
from core.rate_limiter import RateLimiter


@pytest.fixture
def fake_redis(monkeypatch):
    client = fakeredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr("core.rate_limiter.get_redis_client", lambda: client)
    client.delete(RATE_LIMIT_KEY)
    return client


@pytest.fixture
def limiter(fake_redis):
    return RateLimiter()


def test_get_status_initial_full_bucket(limiter, monkeypatch):
    monkeypatch.setattr("core.rate_limiter.get_value_json", lambda _k: None)
    status = limiter.get_status()
    assert status["redis_available"] is True
    assert status["available_tokens"] == limiter.max_items
    assert status["tokens_raw"] == float(limiter.max_items)
    assert status["config_source"] == "env"
    assert status["next_batch_size"] == min(limiter.max_batch_size, limiter.max_items)
    assert status["refill_rate_per_second"] == limiter.max_items / limiter.window


def test_get_status_uses_app_config(limiter, monkeypatch):
    monkeypatch.setattr(
        "core.rate_limiter.get_value_json",
        lambda _k: {
            "rate_limit_max_items": 100,
            "rate_limit_window": 10,
            "max_batch_size": 5,
        },
    )
    status = limiter.get_status()
    assert status["max_items"] == 100
    assert status["window_seconds"] == 10
    assert status["max_batch_size"] == 5
    assert status["config_source"] == "redis_app_config"
    assert status["available_tokens"] == 100


def test_consume_reduces_tokens(limiter, monkeypatch):
    monkeypatch.setattr("core.rate_limiter.get_value_json", lambda _k: None)
    limiter.get_available_tokens()
    limiter.consume(40)
    status = limiter.get_status()
    assert status["available_tokens"] == limiter.max_items - 40


def test_refill_adds_tokens_over_time(limiter, monkeypatch, fake_redis):
    monkeypatch.setenv("RATE_LIMIT_MAX_ITEMS", "100")
    monkeypatch.setenv("RATE_LIMIT_WINDOW", "10")
    monkeypatch.setattr("core.rate_limiter.get_value_json", lambda _k: None)
    limiter = RateLimiter()

    limiter.consume(100)
    assert limiter.get_available_tokens() == 0

    past = time.time() - 5
    fake_redis.hset(RATE_LIMIT_KEY, mapping={"tokens": "0", "last_refill": str(past)})

    # 5s at 10 tokens/s => ~50 tokens
    available = limiter.get_available_tokens()
    assert 45 <= available <= 55


def test_fail_closed_without_redis(monkeypatch):
    monkeypatch.setattr("core.rate_limiter.get_redis_client", lambda: None)
    limiter = RateLimiter()
    assert limiter.get_available_tokens() == 0
    status = limiter.get_status()
    assert status["redis_available"] is False
    assert status["available_tokens"] == 0


def test_effective_max_items_scales_with_egress_ips(limiter, monkeypatch, fake_redis):
    monkeypatch.setenv("RATE_LIMIT_MAX_ITEMS", "100")
    monkeypatch.setenv("RATE_LIMIT_WINDOW", "60")
    monkeypatch.setattr("core.rate_limiter.get_value_json", lambda _k: None)
    monkeypatch.setattr(
        "core.rate_limiter.resolve_egress_ips",
        lambda: (["203.0.113.1", "203.0.113.2", "203.0.113.3"], "env", 3),
    )
    limiter = RateLimiter()
    status = limiter.get_status()
    assert status["max_items_configured"] == 100
    assert status["max_items_effective"] == 300
    assert status["egress_multiplier"] == 3
    assert status["available_tokens"] == 300


def test_parallel_consume_does_not_overspend(limiter, monkeypatch):
    """Two consumers each taking 30 from a bucket of 40 should leave 0, not 10."""
    monkeypatch.setenv("RATE_LIMIT_MAX_ITEMS", "40")
    monkeypatch.setenv("RATE_LIMIT_WINDOW", "60")
    monkeypatch.setenv("MAX_BATCH_SIZE", "30")
    monkeypatch.setattr("core.rate_limiter.get_value_json", lambda _k: None)
    limiter = RateLimiter()

    def take_thirty():
        if limiter.get_available_tokens() >= 30:
            limiter.consume(30)

    with ThreadPoolExecutor(max_workers=2) as pool:
        pool.map(lambda _: take_thirty(), range(2))

    assert limiter.get_available_tokens() == 0
