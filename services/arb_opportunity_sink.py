"""Route detected arbitrage opportunities to core_backend and/or local JSONL logs."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import aiohttp

from core.custom_logger import get_logger
from telegram_handler.reader_webhook_client import post_json_with_retries

logger = get_logger()

ARB_LOGS_DIR = Path("logs/arb_opportunities")
SOURCE_READER = "tsetmc"


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None or not str(raw).strip():
        return default
    return str(raw).strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class ArbSinkConfig:
    webhook_url: Optional[str]
    webhook_bearer: Optional[str]
    mirror_to_logs: bool

    @property
    def post_enabled(self) -> bool:
        return bool(self.webhook_url and self.webhook_bearer)

    @property
    def file_enabled(self) -> bool:
        return (not self.post_enabled) or self.mirror_to_logs


def resolve_arb_sink_config() -> ArbSinkConfig:
    url = os.getenv("READER_WEBHOOK_URL", "").strip() or None
    bearer = os.getenv("READER_WEBHOOK_BEARER_SECRET", "").strip() or None
    mirror = _env_bool("ARB_MIRROR_TO_LOGS", default=False)
    return ArbSinkConfig(webhook_url=url, webhook_bearer=bearer, mirror_to_logs=mirror)


def _safe_filename_part(value: Any) -> str:
    text = str(value).strip()
    text = re.sub(r"[^\w.\-]+", "_", text, flags=re.UNICODE)
    return text[:80] or "unknown"


def opportunity_log_path(payload: dict[str, Any]) -> Path:
    ts = payload.get("Timestamp") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    ts_part = _safe_filename_part(ts.replace(" ", "T"))
    name = "_".join(
        [
            _safe_filename_part(payload.get("Symbol")),
            _safe_filename_part(payload.get("Expiry")),
            _safe_filename_part(payload.get("Strike_Low")),
            _safe_filename_part(payload.get("Strike_High")),
            ts_part,
        ]
    )
    return ARB_LOGS_DIR / f"{name}.jsonl"


def write_opportunity_jsonl(payload: dict[str, Any]) -> Path:
    ARB_LOGS_DIR.mkdir(parents=True, exist_ok=True)
    path = opportunity_log_path(payload)
    line = json.dumps(payload, ensure_ascii=False, default=str)
    path.write_text(line + "\n", encoding="utf-8")
    return path


async def dispatch_opportunity(
    payload: dict[str, Any],
    *,
    session: aiohttp.ClientSession | None = None,
    config: ArbSinkConfig | None = None,
) -> bool:
    """
    POST to reader webhook when configured; write JSONL when file_enabled.
    Returns True if POST succeeded when post_enabled, else True when file write ran.
    """
    cfg = config or resolve_arb_sink_config()
    body = {**payload, "source_reader": SOURCE_READER}

    post_ok = True
    if cfg.post_enabled:
        post_ok = await post_json_with_retries(
            cfg.webhook_url,  # type: ignore[arg-type]
            body,
            cfg.webhook_bearer,  # type: ignore[arg-type]
            session=session,
        )
        if not post_ok:
            logger.error(
                "Reader webhook POST failed after retries: %s",
                cfg.webhook_url,
            )

    if cfg.file_enabled:
        try:
            path = write_opportunity_jsonl(body)
            logger.info("Wrote arb opportunity log: %s", path)
        except OSError as exc:
            logger.error("Failed to write arb opportunity log: %s", exc)
            return False

    if cfg.post_enabled:
        return post_ok
    return cfg.file_enabled
