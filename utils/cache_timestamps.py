from __future__ import annotations

import json
from typing import Any, Dict, Optional, Set

# Keys excluded when comparing market payload or overview rows.
METADATA_KEYS: Set[str] = {
    "last_fetched_timestamp",
    "last_fetched_datetime",
    "last_changed_timestamp",
    "last_changed_datetime",
    "last_update_timestamp",
    "last_update_datetime",
    "put_orderbook",
    "call_orderbook",
    "underlying_code",
}


def _payload_equal(a: Any, b: Any) -> bool:
    try:
        return json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)
    except Exception:
        return a == b


def _strip_metadata(row: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not isinstance(row, dict):
        return {}
    return {k: v for k, v in row.items() if k not in METADATA_KEYS}


def orderbook_changed(old: Optional[Dict[str, Any]], new: Optional[Dict[str, Any]]) -> bool:
    """True when bestLimits differ (ignoring stamp metadata on the book dict)."""
    if not isinstance(new, dict) or not new:
        return False
    if not isinstance(old, dict) or not old:
        return True
    old_limits = old.get("bestLimits")
    new_limits = new.get("bestLimits")
    return not _payload_equal(old_limits, new_limits)


def overview_row_changed(old: Optional[Dict[str, Any]], new: Optional[Dict[str, Any]]) -> bool:
    """True when TSETMC overview fields differ (excluding nested books and metadata)."""
    if not isinstance(new, dict) or not new:
        return False
    if not isinstance(old, dict) or not old:
        return True
    return not _payload_equal(_strip_metadata(old), _strip_metadata(new))


def underlying_data_changed(old: Optional[Dict[str, Any]], new: Optional[Dict[str, Any]]) -> bool:
    """True when underlying `data` payload differs."""
    if not isinstance(new, dict) or not new:
        return False
    old_data = (old or {}).get("data") if isinstance(old, dict) else None
    new_data = new.get("data")
    if new_data is None:
        return False
    if old_data is None:
        return True
    return not _payload_equal(old_data, new_data)


def _valid_timestamp(ts: Any) -> Optional[int]:
    try:
        value = int(ts)
    except (TypeError, ValueError):
        return None
    if value <= 0:
        return None
    return value


def ensure_changed_defaults(target: Dict[str, Any]) -> None:
    """Ensure last_changed_* exist (0 / empty) when content has not changed yet."""
    if "last_changed_timestamp" not in target:
        target["last_changed_timestamp"] = 0
    if "last_changed_datetime" not in target:
        target["last_changed_datetime"] = ""


def _stamp_candidates(row: Dict[str, Any]) -> list[Dict[str, Any]]:
    candidates: list[Dict[str, Any]] = [row]
    put_ob = row.get("put_orderbook")
    if isinstance(put_ob, dict):
        candidates.append(put_ob)
    call_ob = row.get("call_orderbook")
    if isinstance(call_ob, dict):
        candidates.append(call_ob)
    return candidates


def recompute_strike_aggregate_stamps(row: Dict[str, Any]) -> None:
    """
    Roll up last_fetched_* / last_changed_* on an overview strike row from itself and nested books.
    """
    best_fetched_ts: Optional[int] = None
    best_fetched_dt = ""
    best_changed_ts: Optional[int] = None
    best_changed_dt = ""

    for candidate in _stamp_candidates(row):
        fetched_ts = _valid_timestamp(candidate.get("last_fetched_timestamp"))
        if fetched_ts is not None and (best_fetched_ts is None or fetched_ts > best_fetched_ts):
            best_fetched_ts = fetched_ts
            dt = candidate.get("last_fetched_datetime")
            best_fetched_dt = dt if isinstance(dt, str) else ""

        changed_ts = _valid_timestamp(candidate.get("last_changed_timestamp"))
        if changed_ts is not None and (best_changed_ts is None or changed_ts > best_changed_ts):
            best_changed_ts = changed_ts
            dt = candidate.get("last_changed_datetime")
            best_changed_dt = dt if isinstance(dt, str) else ""

    if best_fetched_ts is not None:
        row["last_fetched_timestamp"] = best_fetched_ts
        row["last_fetched_datetime"] = best_fetched_dt
    else:
        row.setdefault("last_fetched_timestamp", 0)
        row.setdefault("last_fetched_datetime", "")

    if best_changed_ts is not None:
        row["last_changed_timestamp"] = best_changed_ts
        row["last_changed_datetime"] = best_changed_dt
    else:
        row["last_changed_timestamp"] = 0
        row["last_changed_datetime"] = ""


def apply_fetch_and_change_stamps(
    target: Dict[str, Any],
    *,
    now_ts: int,
    now_dt: str,
    content_changed: bool,
) -> None:
    """
    Set last_fetched_* on every successful apply; set last_changed_* only when content_changed.
    """
    target["last_fetched_timestamp"] = now_ts
    target["last_fetched_datetime"] = now_dt
    if content_changed:
        target["last_changed_timestamp"] = now_ts
        target["last_changed_datetime"] = now_dt
    else:
        ensure_changed_defaults(target)
