import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from clients.tsetmc_client import TsetmcClient
from factories.tsetmc_factory import SingletonTsetmcFactory


def _mock_response(status=200, body=None):
    resp = MagicMock()
    resp.status = status
    resp.text = AsyncMock(return_value="")
    payload = body if body is not None else {"ok": True}
    resp.read = AsyncMock(return_value=json.dumps(payload).encode("utf-8"))
    resp.__aenter__ = AsyncMock(return_value=resp)
    resp.__aexit__ = AsyncMock(return_value=None)
    return resp


async def _fetch_once(client: TsetmcClient) -> dict:
    default_sess = MagicMock()
    default_sess.closed = False
    default_sess.get = MagicMock(return_value=_mock_response())
    with patch.object(client, "_get_default_session", AsyncMock(return_value=default_sess)):
        with patch("clients.tsetmc_client.resolve_egress_ips", lambda: ([], "none", 1)):
            with patch("clients.tsetmc_client.record_tsetmc_http_event"):
                return await client.fetch_data("api/test", operation="test_op")


async def _fetch_and_close(client: TsetmcClient) -> dict:
    try:
        return await _fetch_once(client)
    finally:
        await client.close()


def test_singleton_client_survives_multiple_asyncio_run_calls():
    """Celery tasks call asyncio.run() per task; singleton client must reset loop-bound state."""
    SingletonTsetmcFactory._client = None
    client = SingletonTsetmcFactory.get_client()

    first = asyncio.run(_fetch_and_close(client))
    second = asyncio.run(_fetch_and_close(client))

    assert first == {"ok": True}
    assert second == {"ok": True}
    assert client._session is None
    assert client._bound_loop_id is None


def test_semaphore_bound_to_running_loop_on_each_asyncio_run():
    """Semaphore must match the active loop (Celery calls asyncio.run per task)."""
    client = TsetmcClient()
    sem_ids: list[int | None] = []

    async def _capture_sem_loop():
        loop_id = id(asyncio.get_running_loop())
        await _fetch_once(client)
        assert client._semaphore_loop_id == loop_id
        sem_ids.append(client._semaphore_loop_id)

    asyncio.run(_capture_sem_loop())
    asyncio.run(_capture_sem_loop())

    assert sem_ids[0] is not None
    assert sem_ids[1] is not None


def test_close_resets_loop_bound_state():
    client = TsetmcClient()
    client._session = MagicMock()
    client._session.closed = False
    client._session.close = AsyncMock()
    client._bound_loop_id = 123

    async def _close():
        client._semaphore = asyncio.Semaphore(1)
        await client.close()

    asyncio.run(_close())

    assert client._session is None
    assert client._bound_loop_id is None
    assert client._semaphore is None
