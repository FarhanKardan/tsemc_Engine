import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from clients.tsetmc_client import TsetmcClient


def _mock_response(status=200, body=None):
    resp = MagicMock()
    resp.status = status
    resp.text = AsyncMock(return_value="")
    payload = body if body is not None else {"ok": True}
    resp.read = AsyncMock(return_value=json.dumps(payload).encode("utf-8"))
    resp.__aenter__ = AsyncMock(return_value=resp)
    resp.__aexit__ = AsyncMock(return_value=None)
    return resp


@pytest.mark.asyncio
async def test_fetch_without_egress_uses_default_session(monkeypatch):
    monkeypatch.setattr(
        "clients.tsetmc_client.resolve_egress_ips",
        lambda: ([], "none", 1),
    )
    client = TsetmcClient()
    default_sess = MagicMock()
    default_sess.closed = False
    default_sess.get = MagicMock(return_value=_mock_response())
    with patch.object(client, "_get_default_session", AsyncMock(return_value=default_sess)):
        with patch.object(client, "_get_egress_session", AsyncMock()) as egress_mock:
            with patch(
                "clients.tsetmc_client.record_tsetmc_http_event",
            ) as record_mock:
                data = await client.fetch_data("api/test", operation="test_op")
    assert data == {"ok": True}
    egress_mock.assert_not_called()
    default_sess.get.assert_called_once()
    record_mock.assert_called_once()
    assert record_mock.call_args.kwargs.get("egress_ip") is None


@pytest.mark.asyncio
async def test_fetch_round_robin_egress_sessions(monkeypatch):
    ips = ["203.0.113.1", "203.0.113.2"]
    monkeypatch.setattr(
        "clients.tsetmc_client.resolve_egress_ips",
        lambda: (ips, "env", 2),
    )
    client = TsetmcClient()
    sessions = {}

    async def fake_egress(ip):
        sess = MagicMock()
        sess.closed = False
        sess.get = MagicMock(return_value=_mock_response(body={"ip": ip}))
        sessions[ip] = sess
        return sess

    with patch.object(client, "_get_egress_session", side_effect=fake_egress):
        with patch(
            "clients.tsetmc_client.record_tsetmc_http_event",
        ):
            r1 = await client.fetch_data("a", operation="op")
            r2 = await client.fetch_data("b", operation="op")
    assert r1["ip"] == "203.0.113.1"
    assert r2["ip"] == "203.0.113.2"
    assert set(sessions.keys()) == set(ips)


@pytest.mark.asyncio
async def test_bind_fallback_on_oserror(monkeypatch):
    monkeypatch.setattr(
        "clients.tsetmc_client.resolve_egress_ips",
        lambda: (["203.0.113.5"], "env", 1),
    )
    client = TsetmcClient()
    default_sess = MagicMock()
    default_sess.closed = False
    default_sess.get = MagicMock(return_value=_mock_response())
    with patch.object(
        client,
        "_get_egress_session",
        AsyncMock(side_effect=OSError("cannot assign requested address")),
    ):
        with patch.object(client, "_get_default_session", AsyncMock(return_value=default_sess)):
            with patch(
                "clients.tsetmc_client.record_tsetmc_http_event",
            ) as record_mock:
                await client.fetch_data("api/x", operation="op")
    default_sess.get.assert_called_once()
    assert record_mock.call_args.kwargs.get("bind_fallback") is True


@pytest.mark.asyncio
async def test_fetch_data_include_raw_body_non_200_returns_status(monkeypatch):
    monkeypatch.setattr(
        "clients.tsetmc_client.resolve_egress_ips",
        lambda: ([], "none", 1),
    )
    client = TsetmcClient()

    async def fake_request(session, url, params):
        raise HTTPException(status_code=404, detail="Error fetching data from Tsetmc")

    with patch.object(client, "_request_with_session", side_effect=fake_request):
        with patch.object(client, "_get_default_session", AsyncMock(return_value=MagicMock())):
            with patch("clients.tsetmc_client.record_tsetmc_http_event") as record_mock:
                data, raw_text, http_status = await client.fetch_data(
                    "api/BestLimits/1",
                    operation="get_orderbook",
                    include_raw_body=True,
                )

    assert data is None
    assert raw_text is None
    assert http_status == 404
    record_mock.assert_called_once()
    assert record_mock.call_args[0][1] == 404
