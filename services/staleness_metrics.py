from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def _normalize_ts_seconds(raw_ts: Any) -> Optional[float]:
    """
    Accept seconds or milliseconds timestamps. Return seconds as float.
    """
    try:
        ts = float(raw_ts)
    except Exception:
        return None
    if ts <= 0:
        return None
    # if looks like ms
    if ts > 10**12:
        ts = ts / 1000.0
    return ts


@dataclass(frozen=True)
class AgeStats:
    count_total: int
    count_valid_ts: int
    count_missing_ts: int
    avg_age_seconds: float
    max_age_seconds: float
    stale_over: Dict[str, int]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "count_total": self.count_total,
            "count_valid_ts": self.count_valid_ts,
            "count_missing_ts": self.count_missing_ts,
            "avg_age_seconds": self.avg_age_seconds,
            "max_age_seconds": self.max_age_seconds,
            "stale_over": dict(self.stale_over),
        }


def compute_age_stats_from_timestamps(
    *,
    now_ts_seconds: float,
    timestamps: List[Any],
    thresholds_seconds: List[int],
) -> AgeStats:
    thresholds: List[int] = []
    for x in thresholds_seconds or []:
        try:
            v = int(x)
        except Exception:
            continue
        if v > 0:
            thresholds.append(v)
    thresholds = sorted(set(thresholds))

    count_total = len(timestamps)
    ages: List[float] = []
    for t in timestamps:
        ts = _normalize_ts_seconds(t)
        if ts is None:
            continue
        age = now_ts_seconds - ts
        if age < 0:
            # clock skew; treat as 0
            age = 0.0
        ages.append(age)

    count_valid = len(ages)
    count_missing = count_total - count_valid
    if count_valid == 0:
        stale_over = {str(t): 0 for t in thresholds}
        return AgeStats(
            count_total=count_total,
            count_valid_ts=0,
            count_missing_ts=count_missing,
            avg_age_seconds=0.0,
            max_age_seconds=0.0,
            stale_over=stale_over,
        )

    avg_age = sum(ages) / count_valid
    max_age = max(ages)
    stale_over: Dict[str, int] = {}
    for t in thresholds:
        stale_over[str(t)] = sum(1 for a in ages if a > float(t))

    return AgeStats(
        count_total=count_total,
        count_valid_ts=count_valid,
        count_missing_ts=count_missing,
        avg_age_seconds=avg_age,
        max_age_seconds=max_age,
        stale_over=stale_over,
    )


def build_staleness_metrics(
    *,
    overview: Dict[str, Any],
    underlying_overview: Dict[str, Any],
    thresholds_seconds: List[int],
    now_ts_seconds: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Build staleness metrics payload for:
    - overview items
    - call/put orderbooks
    - underlying_overview entries
    """
    if now_ts_seconds is None:
        now_ts_seconds = datetime.now(tz=timezone.utc).timestamp()

    # overview timestamps (per option instrument row) — last successful fetch
    overview_fetched_ts = [
        v.get("last_fetched_timestamp") for v in overview.values() if isinstance(v, dict)
    ]
    overview_changed_ts = [
        v.get("last_changed_timestamp") for v in overview.values() if isinstance(v, dict)
    ]

    call_ob_fetched_ts = [
        (v.get("call_orderbook") or {}).get("last_fetched_timestamp")
        for v in overview.values()
        if isinstance(v, dict)
    ]
    put_ob_fetched_ts = [
        (v.get("put_orderbook") or {}).get("last_fetched_timestamp")
        for v in overview.values()
        if isinstance(v, dict)
    ]
    call_ob_changed_ts = [
        (v.get("call_orderbook") or {}).get("last_changed_timestamp")
        for v in overview.values()
        if isinstance(v, dict)
    ]
    put_ob_changed_ts = [
        (v.get("put_orderbook") or {}).get("last_changed_timestamp")
        for v in overview.values()
        if isinstance(v, dict)
    ]

    underlying_fetched_ts = [
        v.get("last_fetched_timestamp") for v in underlying_overview.values() if isinstance(v, dict)
    ]
    underlying_changed_ts = [
        v.get("last_changed_timestamp") for v in underlying_overview.values() if isinstance(v, dict)
    ]

    s_overview = compute_age_stats_from_timestamps(
        now_ts_seconds=now_ts_seconds, timestamps=overview_fetched_ts, thresholds_seconds=thresholds_seconds
    )
    s_call = compute_age_stats_from_timestamps(
        now_ts_seconds=now_ts_seconds, timestamps=call_ob_fetched_ts, thresholds_seconds=thresholds_seconds
    )
    s_put = compute_age_stats_from_timestamps(
        now_ts_seconds=now_ts_seconds, timestamps=put_ob_fetched_ts, thresholds_seconds=thresholds_seconds
    )
    s_under = compute_age_stats_from_timestamps(
        now_ts_seconds=now_ts_seconds, timestamps=underlying_fetched_ts, thresholds_seconds=thresholds_seconds
    )
    s_overview_changed = compute_age_stats_from_timestamps(
        now_ts_seconds=now_ts_seconds, timestamps=overview_changed_ts, thresholds_seconds=thresholds_seconds
    )
    s_call_changed = compute_age_stats_from_timestamps(
        now_ts_seconds=now_ts_seconds, timestamps=call_ob_changed_ts, thresholds_seconds=thresholds_seconds
    )
    s_put_changed = compute_age_stats_from_timestamps(
        now_ts_seconds=now_ts_seconds, timestamps=put_ob_changed_ts, thresholds_seconds=thresholds_seconds
    )
    s_under_changed = compute_age_stats_from_timestamps(
        now_ts_seconds=now_ts_seconds, timestamps=underlying_changed_ts, thresholds_seconds=thresholds_seconds
    )

    global_max = max(
        s_overview.max_age_seconds,
        s_call.max_age_seconds,
        s_put.max_age_seconds,
        s_under.max_age_seconds,
        s_overview_changed.max_age_seconds,
        s_call_changed.max_age_seconds,
        s_put_changed.max_age_seconds,
        s_under_changed.max_age_seconds,
    )

    return {
        "generated_ts": now_ts_seconds,
        "generated_at": datetime.fromtimestamp(now_ts_seconds, tz=timezone.utc).isoformat(),
        "thresholds_seconds": thresholds_seconds,
        "overview": s_overview.to_dict(),
        "orderbook_call": s_call.to_dict(),
        "orderbook_put": s_put.to_dict(),
        "underlying": s_under.to_dict(),
        "overview_changed": s_overview_changed.to_dict(),
        "orderbook_call_changed": s_call_changed.to_dict(),
        "orderbook_put_changed": s_put_changed.to_dict(),
        "underlying_changed": s_under_changed.to_dict(),
        "global": {"max_age_seconds": global_max},
    }


