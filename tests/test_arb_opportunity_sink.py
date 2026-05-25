import json
from unittest.mock import AsyncMock, patch

import pytest

from core.interval_config_snapshot import (
    build_celery_beat_schedule,
    is_scan_arbitrage_enabled,
)
from services.arb_opportunity_sink import (
    ArbSinkConfig,
    resolve_arb_sink_config,
    write_opportunity_jsonl,
    dispatch_opportunity,
)


@pytest.fixture
def sample_payload():
    return {
        "Timestamp": "2026-05-25 12:00:00",
        "Symbol": "اهرم",
        "Expiry": "1404/08/15",
        "Strike_Low": 1000,
        "Strike_High": 2000,
        "Profit": 100,
    }


def test_resolve_arb_sink_config_local_only(monkeypatch):
    monkeypatch.delenv("READER_WEBHOOK_URL", raising=False)
    monkeypatch.delenv("READER_WEBHOOK_BEARER_SECRET", raising=False)
    monkeypatch.setenv("ARB_MIRROR_TO_LOGS", "false")
    cfg = resolve_arb_sink_config()
    assert not cfg.post_enabled
    assert cfg.file_enabled


def test_resolve_arb_sink_config_post_only(monkeypatch):
    monkeypatch.setenv("READER_WEBHOOK_URL", "http://backend/internal/readers/arbitrage/")
    monkeypatch.setenv("READER_WEBHOOK_BEARER_SECRET", "secret")
    monkeypatch.setenv("ARB_MIRROR_TO_LOGS", "false")
    cfg = resolve_arb_sink_config()
    assert cfg.post_enabled
    assert not cfg.file_enabled


def test_resolve_arb_sink_config_mirror(monkeypatch):
    monkeypatch.setenv("READER_WEBHOOK_URL", "http://backend/internal/readers/arbitrage/")
    monkeypatch.setenv("READER_WEBHOOK_BEARER_SECRET", "secret")
    monkeypatch.setenv("ARB_MIRROR_TO_LOGS", "true")
    cfg = resolve_arb_sink_config()
    assert cfg.post_enabled
    assert cfg.file_enabled


def test_write_opportunity_jsonl(tmp_path, monkeypatch, sample_payload):
    import services.arb_opportunity_sink as sink_mod

    monkeypatch.setattr(sink_mod, "ARB_LOGS_DIR", tmp_path)
    path = write_opportunity_jsonl({**sample_payload, "source_reader": "tsetmc"})
    assert path.exists()
    line = path.read_text(encoding="utf-8").strip()
    data = json.loads(line)
    assert data["Symbol"] == "اهرم"
    assert data["source_reader"] == "tsetmc"


@pytest.mark.asyncio
async def test_dispatch_opportunity_file_only(tmp_path, monkeypatch, sample_payload):
    import services.arb_opportunity_sink as sink_mod

    monkeypatch.setattr(sink_mod, "ARB_LOGS_DIR", tmp_path)
    cfg = ArbSinkConfig(webhook_url=None, webhook_bearer=None, mirror_to_logs=False)
    ok = await dispatch_opportunity(sample_payload, config=cfg)
    assert ok is True
    assert len(list(tmp_path.glob("*.jsonl"))) == 1


@pytest.mark.asyncio
async def test_dispatch_opportunity_post_only(monkeypatch, sample_payload):
    cfg = ArbSinkConfig(
        webhook_url="http://example.invalid/webhook",
        webhook_bearer="secret",
        mirror_to_logs=False,
    )
    with patch(
        "services.arb_opportunity_sink.post_json_with_retries",
        new_callable=AsyncMock,
        return_value=True,
    ) as mock_post:
        ok = await dispatch_opportunity(sample_payload, config=cfg)
    assert ok is True
    mock_post.assert_awaited_once()


def test_is_scan_arbitrage_enabled(monkeypatch):
    cfg_disabled = {"scheduling": {"celery_beat": {"scan_arbitrage": 0}}}
    assert is_scan_arbitrage_enabled(cfg_disabled) is False
    cfg_enabled = {"scheduling": {"celery_beat": {"scan_arbitrage": 20}}}
    assert is_scan_arbitrage_enabled(cfg_enabled) is True
    monkeypatch.setenv("SCAN_ARBITRAGE_TASK_INTERVAL", "0")
    assert is_scan_arbitrage_enabled({}) is False


def test_build_celery_beat_schedule_omits_scan_when_zero(monkeypatch):
    cfg = {
        "scheduling": {
            "celery_beat": {
                "scan_arbitrage": 0,
                "update_overview": 60,
            }
        }
    }
    schedule = build_celery_beat_schedule(cfg)
    assert "scan_arbitrage" not in schedule
    assert "update_overview" in schedule
