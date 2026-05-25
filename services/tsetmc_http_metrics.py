from __future__ import annotations

import json
import os
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from core.custom_logger import get_logger
from core.redis_client import get_redis_client

logger = get_logger()

REDIS_EVENTS_KEY = "metrics:tsetmc_http:events"
REDIS_TOTAL_REQUESTS_KEY = "metrics:tsetmc_http:total_requests"

KNOWN_OPERATIONS = (
    "get_overview",
    "get_orderbook",
    "search_underlying",
    "fetch_underlying",
)

_MIN_WINDOW = 10
_MAX_WINDOW = 10_000
_DEFAULT_WINDOW = 100


def get_http_metrics_window_size() -> int:
    raw = os.getenv("TSETMC_HTTP_METRICS_LAST_N", str(_DEFAULT_WINDOW))
    try:
        n = int(raw)
    except (TypeError, ValueError):
        n = _DEFAULT_WINDOW
    return max(_MIN_WINDOW, min(_MAX_WINDOW, n))


def _parse_total_requests(raw: Optional[Any]) -> int:
    if raw is None:
        return 0
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    try:
        return max(0, int(raw))
    except (TypeError, ValueError):
        return 0


def build_tsetmc_http_metrics_payload(
    events: List[Dict[str, Any]],
    window_size: int,
    total_requests: int = 0,
) -> Dict[str, Any]:
    total: Counter[str] = Counter()
    by_op: Dict[str, Counter[str]] = {op: Counter() for op in KNOWN_OPERATIONS}

    for ev in events:
        status = ev.get("status", 0)
        try:
            status_key = str(int(status))
        except (TypeError, ValueError):
            status_key = "0"
        total[status_key] += 1

        op = ev.get("op") or "unknown"
        if op not in by_op:
            by_op[op] = Counter()
        by_op[op][status_key] += 1

    return {
        "window_size": window_size,
        "event_count": len(events),
        "total_requests": total_requests,
        "total_by_status": dict(total),
        "by_operation": {op: dict(counts) for op, counts in by_op.items()},
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


def record_tsetmc_http_event(operation: str, status_code: int) -> None:
    client = get_redis_client()
    if client is None:
        return

    window_size = get_http_metrics_window_size()
    payload = json.dumps(
        {
            "op": operation,
            "status": int(status_code),
            "ts": datetime.now(timezone.utc).timestamp(),
        },
        ensure_ascii=False,
    )
    try:
        pipe = client.pipeline()
        pipe.lpush(REDIS_EVENTS_KEY, payload)
        pipe.ltrim(REDIS_EVENTS_KEY, 0, window_size - 1)
        pipe.incr(REDIS_TOTAL_REQUESTS_KEY)
        pipe.execute()
    except Exception as e:
        logger.warning("record_tsetmc_http_event failed: %s", e)


def get_tsetmc_http_metrics() -> Dict[str, Any]:
    window_size = get_http_metrics_window_size()
    client = get_redis_client()
    if client is None:
        return build_tsetmc_http_metrics_payload([], window_size)

    events: List[Dict[str, Any]] = []
    total_requests = 0
    try:
        raw_items = client.lrange(REDIS_EVENTS_KEY, 0, window_size - 1) or []
        for raw in raw_items:
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8")
            try:
                events.append(json.loads(raw))
            except json.JSONDecodeError:
                continue
        total_requests = _parse_total_requests(client.get(REDIS_TOTAL_REQUESTS_KEY))
    except Exception as e:
        logger.warning("get_tsetmc_http_metrics failed: %s", e)

    return build_tsetmc_http_metrics_payload(events, window_size, total_requests)
