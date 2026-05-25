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
