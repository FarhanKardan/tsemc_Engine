import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from telegram_handler.reader_webhook_client import post_json_with_retries


class _FakeResponse:
    def __init__(self, status: int):
        self.status = status

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def text(self):
        return "err"


class _FakeSession:
    """Session that fails the first two POSTs then returns 202."""

    def __init__(self):
        self.calls = 0

    def post(self, *args, **kwargs):
        self.calls += 1
        status = 503 if self.calls < 3 else 202
        return _FakeResponse(status)


@pytest.mark.asyncio
async def test_post_json_with_retries_succeeds_after_failures():
    sess = _FakeSession()
    with patch.object(asyncio, "sleep", new_callable=AsyncMock):
        ok = await post_json_with_retries(
            "http://example.invalid/webhook",
            {"Symbol": "X", "Timestamp": "2026-01-01"},
            "secret",
            session=sess,
            max_attempts=10,
            delay_seconds=0.5,
        )
    assert ok is True
    assert sess.calls == 3


@pytest.mark.asyncio
async def test_post_json_with_retries_drops_after_max_attempts():
    class _AlwaysFailSession:
        def post(self, *args, **kwargs):
            return _FakeResponse(500)

    sess = _AlwaysFailSession()
    with patch.object(asyncio, "sleep", new_callable=AsyncMock):
        ok = await post_json_with_retries(
            "http://example.invalid/webhook",
            {"a": 1},
            "secret",
            session=sess,
            max_attempts=4,
            delay_seconds=0.5,
        )
    assert ok is False
