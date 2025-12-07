import json
import asyncio
from core.redis_client import get_redis_client
from core.custom_logger import get_logger
from models.queue_item import QueueItemModel, QueueItemDataModel
from models.enums.queue_type import QueueTypeENUM

logger = get_logger()

class RedisQueueManager:
    QUEUE_KEY = "tsetmc:queue"
    PROCESSING_KEY = "tsetmc:processing"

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
            qdata = QueueItemDataModel(**data) if data else None
            qtype = QueueTypeENUM[obj.get("type")] if isinstance(obj.get("type"), str) and obj.get("type") in QueueTypeENUM.__members__ else obj.get("type")
            return QueueItemModel(instrument=obj.get("instrument"), type=qtype, data=qdata)
        except Exception:
            logger.exception(f"Failed to deserialize item: {raw}")
            raise

    # -------------------------
    # Queue Operations
    # -------------------------
    async def add_to_queue(self, item: QueueItemModel):
        payload = self._serialize_item(item)
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, self._redis.rpush, self.QUEUE_KEY, payload)

    def add_to_queue_threadsafe(self, item: QueueItemModel):
        payload = self._serialize_item(item)
        try:
            self._redis.rpush(self.QUEUE_KEY, payload)
        except Exception:
            logger.exception("add_to_queue_threadsafe: failed to rpush")

    def get_queue_length(self) -> int:
        try:
            return self._redis.llen(self.QUEUE_KEY)
        except Exception:
            logger.exception("Failed to get queue length")
            return 0

    async def pop_batch(self, batch_size: int) -> list[QueueItemModel]:
        """
        Atomically move items from QUEUE to PROCESSING list and return them deserialized.
        """
        loop = asyncio.get_event_loop()
        
        def _pop():
            batch = []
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
                # We attach the raw payload to the item or return a tuple so we can remove it later?
                # For simplicity, let's return a tuple (item, raw_payload)
                items.append((item, raw)) 
            except Exception:
                # If deserialization fails, remove from processing immediately
                self.remove_from_processing(raw)
        
        return items

    def remove_from_processing(self, raw_payload):
        try:
            self._redis.lrem(self.PROCESSING_KEY, 1, raw_payload)
        except Exception:
            logger.exception("Failed to remove item from processing list")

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

