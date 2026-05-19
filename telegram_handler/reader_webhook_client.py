"""POST arbitrage payloads to core_backend reader webhook with retries."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import aiohttp

logger = logging.getLogger(__name__)


async def post_json_with_retries(
    url: str,
    payload: dict[str, Any],
    bearer: str,
    *,
    session: aiohttp.ClientSession | None = None,
    max_attempts: int = 10,
    delay_seconds: float = 0.5,
    timeout: float = 30.0,
) -> bool:
    """
    POST JSON with Bearer auth. On failure, wait delay_seconds and retry until
    max_attempts attempts, then return False.
    """
    headers = {
        "Authorization": f"Bearer {bearer}",
        "Content-Type": "application/json",
    }
    timeout_cfg = aiohttp.ClientTimeout(total=timeout)

    async def _one_attempt(sess: aiohttp.ClientSession) -> bool:
        try:
            async with sess.post(url, json=payload, headers=headers) as response:
                if 200 <= response.status < 300:
                    return True
                body = await response.text()
                logger.warning(
                    "Reader webhook POST failed: status=%s body=%s",
                    response.status,
                    body[:500],
                )
                return False
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Reader webhook POST error: %s", exc)
            return False

    async def _run_loop(sess: aiohttp.ClientSession) -> bool:
        for attempt in range(1, max_attempts + 1):
            if await _one_attempt(sess):
                if attempt > 1:
                    logger.info("Reader webhook succeeded on attempt %s", attempt)
                return True
            if attempt < max_attempts:
                await asyncio.sleep(delay_seconds)
        logger.error("Reader webhook dropped after %s attempts: %s", max_attempts, url)
        return False

    if session is not None:
        return await _run_loop(session)

    async with aiohttp.ClientSession(timeout=timeout_cfg) as sess:
        return await _run_loop(sess)
