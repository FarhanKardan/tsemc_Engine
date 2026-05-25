import json
import asyncio
from core.redis_client import get_redis_client
from core.custom_logger import get_logger
from core.queue_dedupe import item_dedupe_key
from models.queue_item import QueueItemModel, QueueItemDataModel
from models.enums.queue_type import QueueTypeENUM

logger = get_logger()


class RedisQueueManager:
    QUEUE_KEY = "tsetmc:queue"
    PROCESSING_KEY = "tsetmc:processing"
    PENDING_KEY = "tsetmc:queue:pending"

    def __init__(self):
        self._redis = get_redis_client()

    # -------------------------
    # Serialization
    # -------------------------
    def _serialize_item(self, item: QueueItemModel) -> str:
        try:
            return item.json()
        except Exception:
            try:
                return json.dumps(item.dict())
            except Exception:
                return json.dumps({
                    "instrument": item.instrument,
                    "type": str(item.type),
                    "data": getattr(item.data, "dict", lambda: item.data)()
                })

    def _deserialize_item(self, raw: str) -> QueueItemModel:
        try:
            if isinstance(raw, bytes):
                raw = raw.decode()
            obj = json.loads(raw)
            data = obj.get("data")

            # Parse queue type robustly:
            # - Newer payloads may store Enum name (string)
            # - Older payloads may store Enum value (int)
            raw_type = obj.get("type")
            if isinstance(raw_type, str) and raw_type in QueueTypeENUM.__members__:
                qtype = QueueTypeENUM[raw_type]
            else:
                try:
                    qtype = QueueTypeENUM(int(raw_type))
                except Exception:
                    qtype = raw_type

            # Parse data based on queue type:
            # - ORDERBOOK expects QueueItemDataModel (id, orderbook_type)
            # - Underlying discovery jobs carry dict payloads (instrument/insCode/etc)
            qdata = None
            if data:
                if qtype == QueueTypeENUM.ORDERBOOK:
                    qdata = QueueItemDataModel(**data)
                else:
                    # Keep raw dict payloads for SEARCH_UNDERLYING/FETCH_UNDERLYING and future types.
                    qdata = data if isinstance(data, dict) else getattr(data, "dict", lambda: data)()

            return QueueItemModel(instrument=obj.get("instrument"), type=qtype, data=qdata)
        except Exception:
            logger.exception(f"Failed to deserialize item: {raw}")
            raise

    def _dedupe_key_from_raw(self, raw_payload) -> str | None:
        try:
            item = self._deserialize_item(raw_payload)
            return item_dedupe_key(item)
        except Exception:
            return None

    def _release_pending_key(self, raw_payload) -> None:
        key = self._dedupe_key_from_raw(raw_payload)
        if key is None:
            return
        try:
            self._redis.srem(self.PENDING_KEY, key)
        except Exception:
            logger.exception("Failed to release pending dedupe key")

    # -------------------------
    # Queue Operations
    # -------------------------
    def _try_enqueue(self, item: QueueItemModel) -> bool:
        """SADD pending + RPUSH when new. Returns True if enqueued, False if duplicate."""
        if self._redis is None:
            return False
        payload = self._serialize_item(item)
        dedupe_key = item_dedupe_key(item)
        try:
            if self._redis.sadd(self.PENDING_KEY, dedupe_key) == 0:
                return False
            self._redis.rpush(self.QUEUE_KEY, payload)
            return True
        except Exception:
            logger.exception("Failed to enqueue item")
            try:
                self._redis.srem(self.PENDING_KEY, dedupe_key)
            except Exception:
                pass
            return False

    async def add_to_queue(self, item: QueueItemModel) -> bool:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._try_enqueue, item)

    def add_to_queue_threadsafe(self, item: QueueItemModel) -> bool:
        return self._try_enqueue(item)

    def get_queue_length(self) -> int:
        try:
            return self._redis.llen(self.QUEUE_KEY)
        except Exception:
            logger.exception("Failed to get queue length")
            return 0

    def get_processing_length(self) -> int:
        try:
            return self._redis.llen(self.PROCESSING_KEY)
        except Exception:
            logger.exception("Failed to get processing queue length")
            return 0

    async def pop_batch(self, batch_size: int) -> list[tuple[QueueItemModel, str]]:
        """
        Move items from QUEUE to PROCESSING list and return (item, raw_payload) tuples.
        Pending dedupe keys stay reserved until remove_from_processing.
        """
        loop = asyncio.get_event_loop()

        def _pop():
            raw_items = []
            for _ in range(batch_size):
                payload = self._redis.rpoplpush(self.QUEUE_KEY, self.PROCESSING_KEY)
                if not payload:
                    break
                raw_items.append(payload)
            return raw_items

        raw_items = await loop.run_in_executor(None, _pop)

        items = []
        for raw in raw_items:
            try:
                item = self._deserialize_item(raw)
                items.append((item, raw))
            except Exception:
                self.remove_from_processing(raw)

        return items

    def remove_from_processing(self, raw_payload) -> None:
        try:
            self._redis.lrem(self.PROCESSING_KEY, 1, raw_payload)
        except Exception:
            logger.exception("Failed to remove item from processing list")
        self._release_pending_key(raw_payload)

    def get_queue_snapshot(self) -> list[QueueItemModel]:
        try:
            raw_items = self._redis.lrange(self.QUEUE_KEY, 0, -1)
            return [self._deserialize_item(raw) for raw in raw_items]
        except Exception:
            return []

    def get_processing_snapshot(self) -> list[QueueItemModel]:
        try:
            raw_items = self._redis.lrange(self.PROCESSING_KEY, 0, -1)
            return [self._deserialize_item(raw) for raw in raw_items]
        except Exception:
            return []
