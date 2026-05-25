from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from core.custom_logger import get_logger
from core.redis_client import get_redis_client
from core.runtime_config import (
    get_tsetmc_http_metrics_last_m,
    get_tsetmc_http_metrics_last_n,
    get_tsetmc_http_metrics_last_y,
)

logger = get_logger()

REDIS_EVENTS_KEY = "metrics:tsetmc_http:events"
REDIS_BATCHES_KEY = "metrics:tsetmc_http:batches"
REDIS_TOTAL_REQUESTS_KEY = "metrics:tsetmc_http:total_requests"

KNOWN_OPERATIONS = (
    "get_overview",
    "get_orderbook",
    "search_underlying",
    "fetch_underlying",
)

_MIN_WINDOW = 10
_MAX_WINDOW = 10_000

_MIN_LAST_M = 0
_MAX_LAST_M = 1_000

_MIN_LAST_Y = 1
_MAX_LAST_Y = 1_000


def get_http_metrics_window_size() -> int:
    n = get_tsetmc_http_metrics_last_n()
    return max(_MIN_WINDOW, min(_MAX_WINDOW, n))


def get_http_metrics_last_m() -> int:
    m = get_tsetmc_http_metrics_last_m()
    return max(_MIN_LAST_M, min(_MAX_LAST_M, m))


def get_http_metrics_last_y() -> int:
    y = get_tsetmc_http_metrics_last_y()
    return max(_MIN_LAST_Y, min(_MAX_LAST_Y, y))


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


def _batch_to_last_batch(ev: Dict[str, Any]) -> Dict[str, Any]:
    ts_raw = ev.get("ts")
    ts_val: Optional[float] = None
    if ts_raw is not None:
        try:
            ts_val = float(ts_raw)
        except (TypeError, ValueError):
            ts_val = None

    def _float(key: str) -> Optional[float]:
        raw = ev.get(key)
        if raw is None:
            return None
        try:
            return float(raw)
        except (TypeError, ValueError):
            return None

    def _int(key: str) -> int:
        raw = ev.get(key)
        try:
            return int(raw)
        except (TypeError, ValueError):
            return 0

    return {
        "ts": ts_val,
        "http_batch_seconds": _float("http_batch_seconds"),
        "process_queue_batch_seconds": _float("process_queue_batch_seconds"),
        "queue_items": _int("queue_items"),
        "unique_fetches": _int("unique_fetches"),
        "http_success_count": _int("http_success_count"),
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


def build_batch_metrics_section(
    batches: List[Dict[str, Any]],
    last_y: Optional[int] = None,
) -> Dict[str, Any]:
    y = get_http_metrics_last_y() if last_y is None else max(_MIN_LAST_Y, min(_MAX_LAST_Y, last_y))
    window = batches[:y]
    count = len(window)

    http_vals: List[float] = []
    pq_vals: List[float] = []
    for ev in window:
        h = ev.get("http_batch_seconds")
        p = ev.get("process_queue_batch_seconds")
        try:
            if h is not None:
                http_vals.append(float(h))
        except (TypeError, ValueError):
            pass
        try:
            if p is not None:
                pq_vals.append(float(p))
        except (TypeError, ValueError):
            pass

    avg_http = sum(http_vals) / len(http_vals) if http_vals else None
    avg_pq = sum(pq_vals) / len(pq_vals) if pq_vals else None

    return {
        "last_y": y,
        "batch_count": count,
        "avg_http_batch_seconds": avg_http,
        "avg_process_queue_batch_seconds": avg_pq,
        "last_batches": [_batch_to_last_batch(ev) for ev in window],
    }


def build_tsetmc_http_metrics_payload(
    events: List[Dict[str, Any]],
    window_size: int,
    total_requests: int = 0,
    last_m: Optional[int] = None,
    batches: Optional[List[Dict[str, Any]]] = None,
    last_y: Optional[int] = None,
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
    batch_list = batches if batches is not None else []

    return {
        "window_size": window_size,
        "last_m": m,
        "last_requests": build_last_requests(events, m),
        "event_count": len(events),
        "total_requests": total_requests,
        "total_by_status": dict(total),
        "by_operation": {op: dict(counts) for op, counts in by_op.items()},
        "by_egress_ip": _build_by_egress_ip(events),
        "batch": build_batch_metrics_section(batch_list, last_y),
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


def record_process_queue_batch(
    *,
    http_batch_seconds: float,
    process_queue_batch_seconds: float,
    queue_items: int,
    unique_fetches: int,
    http_success_count: int,
) -> None:
    client = get_redis_client()
    if client is None:
        return

    last_y = get_http_metrics_last_y()
    event: Dict[str, Any] = {
        "ts": datetime.now(timezone.utc).timestamp(),
        "http_batch_seconds": round(http_batch_seconds, 6),
        "process_queue_batch_seconds": round(process_queue_batch_seconds, 6),
        "queue_items": int(queue_items),
        "unique_fetches": int(unique_fetches),
        "http_success_count": int(http_success_count),
    }
    payload = json.dumps(event, ensure_ascii=False)
    try:
        pipe = client.pipeline()
        pipe.lpush(REDIS_BATCHES_KEY, payload)
        pipe.ltrim(REDIS_BATCHES_KEY, 0, last_y - 1)
        pipe.execute()
    except Exception as e:
        logger.warning("record_process_queue_batch failed: %s", e)


def _load_batches_from_redis(client: Any, last_y: int) -> List[Dict[str, Any]]:
    batches: List[Dict[str, Any]] = []
    try:
        raw_items = client.lrange(REDIS_BATCHES_KEY, 0, last_y - 1) or []
        for raw in raw_items:
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8")
            try:
                batches.append(json.loads(raw))
            except json.JSONDecodeError:
                continue
    except Exception as e:
        logger.warning("load tsetmc http batch metrics failed: %s", e)
    return batches


def get_tsetmc_http_metrics() -> Dict[str, Any]:
    window_size = get_http_metrics_window_size()
    last_y = get_http_metrics_last_y()
    client = get_redis_client()
    if client is None:
        return build_tsetmc_http_metrics_payload([], window_size, batches=[])

    events: List[Dict[str, Any]] = []
    total_requests = 0
    batches: List[Dict[str, Any]] = []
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
        batches = _load_batches_from_redis(client, last_y)
    except Exception as e:
        logger.warning("get_tsetmc_http_metrics failed: %s", e)

    return build_tsetmc_http_metrics_payload(
        events, window_size, total_requests, batches=batches, last_y=last_y
    )
