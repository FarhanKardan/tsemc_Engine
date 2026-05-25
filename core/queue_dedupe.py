"""Stable dedupe keys for TSETMC queue items (enqueue + in-batch fetch grouping)."""

from models.queue_item import QueueItemModel, QueueItemDataModel
from models.enums.queue_type import QueueTypeENUM
from models.enums.orderbook_type import OrderBookENUM


def item_dedupe_key(item: QueueItemModel) -> str:
    if item.type == QueueTypeENUM.OVERVIEW:
        return "overview"

    if item.type == QueueTypeENUM.ORDERBOOK:
        stock_id = ""
        side = "UNKNOWN"
        if isinstance(item.data, QueueItemDataModel):
            stock_id = item.data.id or ""
            side = item.data.orderbook_type.name if item.data.orderbook_type else "UNKNOWN"
        elif isinstance(item.data, dict):
            stock_id = str(item.data.get("id") or "")
            ob_type = item.data.get("orderbook_type")
            if isinstance(ob_type, str):
                side = ob_type
            elif isinstance(ob_type, int):
                try:
                    side = OrderBookENUM(ob_type).name
                except Exception:
                    side = str(ob_type)
            else:
                side = str(ob_type) if ob_type is not None else "UNKNOWN"
        return f"orderbook:{item.instrument}:{side}:{stock_id}"

    if item.type == QueueTypeENUM.SEARCH_UNDERLYING:
        symbol = item.instrument
        if isinstance(item.data, dict):
            symbol = item.data.get("instrument") or symbol
        elif item.data is not None:
            symbol = getattr(item.data, "instrument", None) or symbol
        return f"search:{item.instrument}:{symbol}"

    if item.type == QueueTypeENUM.FETCH_UNDERLYING:
        inscode = item.instrument
        if isinstance(item.data, dict):
            inscode = item.data.get("insCode") or inscode
        elif item.data is not None:
            inscode = getattr(item.data, "insCode", None) or inscode
        return f"fetch:{inscode}"

    return f"unknown:{item.type}:{item.instrument}"
