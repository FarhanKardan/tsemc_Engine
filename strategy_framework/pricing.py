from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional, Tuple

from strategy_framework.types import BestLimitsBlob, ExecutionPriceType, Side


@dataclass(frozen=True)
class NotExecutable:
    reason: str


def _top_row(best_limits_blob: Optional[dict]) -> Optional[dict]:
    if not best_limits_blob:
        return None
    best_limits = best_limits_blob.get("bestLimits")
    if not isinstance(best_limits, list) or not best_limits:
        return None
    row = best_limits[0]
    return row if isinstance(row, dict) else None


def extract_execution_from_bestlimits(
    *,
    side: Side,
    best_limits_blob: Optional[dict],
) -> Tuple[Optional[float], Optional[int], Optional[ExecutionPriceType], Optional[NotExecutable]]:
    """
    Extracts executable (price, volume) from BestLimits top row.

    Confirmed rules:
    - BUY -> Ask: pMeOf / qTitMeOf
    - SELL -> Bid: pMeDem / qTitMeDem

    Not-executable if missing/zero/non-positive price or volume.
    """
    row = _top_row(best_limits_blob)
    if row is None:
        return None, None, None, NotExecutable("missing_or_empty_bestLimits")

    if side == Side.BUY:
        price = row.get("pMeOf")
        vol = row.get("qTitMeOf")
        price_type: ExecutionPriceType = "ASK"
    else:
        price = row.get("pMeDem")
        vol = row.get("qTitMeDem")
        price_type = "BID"

    try:
        price_f = float(price)
    except Exception:
        return None, None, None, NotExecutable("invalid_price")
    try:
        vol_i = int(vol)
    except Exception:
        return None, None, None, NotExecutable("invalid_volume")

    if price_f <= 0:
        return None, None, None, NotExecutable("non_positive_price")
    if vol_i <= 0:
        return None, None, None, NotExecutable("non_positive_volume")

    return price_f, vol_i, price_type, None


