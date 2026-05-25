from __future__ import annotations

import json
import os
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from core.custom_logger import get_logger
from core.redis_client import get_redis_client
from core.runtime_config import get_tsetmc_http_metrics_last_m, get_tsetmc_http_metrics_last_n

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

_MIN_LAST_M = 0
_MAX_LAST_M = 1_000


def get_http_metrics_window_size() -> int:
    n = get_tsetmc_http_metrics_last_n()
    return max(_MIN_WINDOW, min(_MAX_WINDOW, n))


def get_http_metrics_last_m() -> int:
    m = get_tsetmc_http_metrics_last_m()
    return max(_MIN_LAST_M, min(_MAX_LAST_M, m))


def _parse_total_requests(raw: Optional[Any]) -> int:
    if raw is None:
        return 0
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    try:
        return max(0, int(raw))
    except (TypeError, ValueError):
        return 0


def _event_to_last_request(ev: Dict[str, Any]) -> Dict[str, Any]:
    status = ev.get("status", 0)
    try:
        status_int = int(status)
    except (TypeError, ValueError):
        status_int = 0

    ts_raw = ev.get("ts")
    ts_val: Optional[float] = None
    if ts_raw is not None:
        try:
            ts_val = float(ts_raw)
        except (TypeError, ValueError):
            ts_val = None

    url = ev.get("url")
    egress_ip = ev.get("egress_ip")
    return {
        "url": url if isinstance(url, str) else None,
        "status": status_int,
        "op": ev.get("op") or "unknown",
        "ts": ts_val,
        "egress_ip": egress_ip if isinstance(egress_ip, str) else None,
        "bind_fallback": bool(ev.get("bind_fallback")),
    }


def _egress_label(ev: Dict[str, Any]) -> str:
    if ev.get("bind_fallback"):
        return "fallback"
    ip = ev.get("egress_ip")
    if isinstance(ip, str) and ip:
        return ip
    return "default"


def _build_by_egress_ip(events: List[Dict[str, Any]]) -> Dict[str, Dict[str, int]]:
    out: Dict[str, Counter[str]] = {}
    for ev in events:
        label = _egress_label(ev)
        status = ev.get("status", 0)
        try:
            status_key = str(int(status))
        except (TypeError, ValueError):
            status_key = "0"
        if label not in out:
            out[label] = Counter()
        out[label][status_key] += 1
    return {label: dict(counts) for label, counts in out.items()}


def build_last_requests(events: List[Dict[str, Any]], last_m: int) -> List[Dict[str, Any]]:
    if last_m <= 0:
        return []
    return [_event_to_last_request(ev) for ev in events[:last_m]]


def build_tsetmc_http_metrics_payload(
    events: List[Dict[str, Any]],
    window_size: int,
    total_requests: int = 0,
    last_m: Optional[int] = None,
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

    m = get_http_metrics_last_m() if last_m is None else max(_MIN_LAST_M, min(_MAX_LAST_M, last_m))

    return {
        "window_size": window_size,
        "last_m": m,
        "last_requests": build_last_requests(events, m),
        "event_count": len(events),
        "total_requests": total_requests,
        "total_by_status": dict(total),
        "by_operation": {op: dict(counts) for op, counts in by_op.items()},
        "by_egress_ip": _build_by_egress_ip(events),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


def record_tsetmc_http_event(
    operation: str,
    status_code: int,
    url: str = "",
    *,
    egress_ip: Optional[str] = None,
    bind_fallback: bool = False,
) -> None:
    client = get_redis_client()
    if client is None:
        return

    window_size = get_http_metrics_window_size()
    event: Dict[str, Any] = {
        "op": operation,
        "status": int(status_code),
        "ts": datetime.now(timezone.utc).timestamp(),
    }
    if url:
        event["url"] = url
    if egress_ip:
        event["egress_ip"] = egress_ip
    if bind_fallback:
        event["bind_fallback"] = True
    payload = json.dumps(event, ensure_ascii=False)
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
