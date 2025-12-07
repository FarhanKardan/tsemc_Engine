from time import time
from datetime import datetime
import asyncio
import json
import os
from core.custom_logger import get_logger
from factories.tsetmc_factory import create_client
from core.redis_client import get_value, set_value, get_redis_client, get_value_json
from utils.instrument_utils import get_contract_name, sort_by_field ,get_instrument_name,get_instrument_strikeprice,get_info_for_optionchain_item,get_instrument_expiry
from models.queue_item import QueueItemModel, QueueItemDataModel
from models.enums.queue_type import QueueTypeENUM
from models.enums.orderbook_type import OrderBookENUM

logger = get_logger()
STOCK_NAME_KEY = "lval30_UA"
SORT_BY = os.getenv("SORT_BY", "qTotTran5J_P")


class TsetmcService:
    MAX_BATCH_SIZE = int(os.getenv("MAX_BATCH_SIZE", 30))
    RATE_LIMIT_MAX_ITEMS = int(os.getenv("RATE_LIMIT_MAX_ITEMS", 1200))
    RATE_LIMIT_WINDOW = int(os.getenv("RATE_LIMIT_WINDOW", 60))
    TOKEN_REFILL_RATE = RATE_LIMIT_MAX_ITEMS / RATE_LIMIT_WINDOW

    # Redis queue keys
    QUEUE_KEY = "tsetmc:queue"
    PROCESSING_KEY = "tsetmc:processing"

    def __init__(self, singleton: bool = False):
        self.client = create_client(singleton=singleton)
        self._process_lock = asyncio.Lock()
        self._tokens = float(self.RATE_LIMIT_MAX_ITEMS)
        self._last_refill = float(time())
        self._loop = None
        try:
            self._loop = asyncio.get_event_loop()
        except RuntimeError:
            self._loop = None

        # Redis client
        self._redis = get_redis_client()

    # -------------------------
    # Token bucket
    # -------------------------
    def _update_rate_limits(self):
        """
        Dynamically update rate limits from app_config in Redis if available.
        """
        try:
            app_config = get_value_json("app_config")
            if app_config:
                self.RATE_LIMIT_MAX_ITEMS = int(app_config.get("rate_limit_max_items", self.RATE_LIMIT_MAX_ITEMS))
                self.RATE_LIMIT_WINDOW = int(app_config.get("rate_limit_window", self.RATE_LIMIT_WINDOW))
                self.MAX_BATCH_SIZE = int(app_config.get("max_batch_size", self.MAX_BATCH_SIZE))
                self.TOKEN_REFILL_RATE = self.RATE_LIMIT_MAX_ITEMS / self.RATE_LIMIT_WINDOW
        except Exception:
            pass # fallback to existing values if config read fails

    def _refill_tokens(self) -> None:
        self._update_rate_limits()
        now = time()
        elapsed = now - self._last_refill
        if elapsed <= 0:
            return
        self._tokens = min(
            float(self.RATE_LIMIT_MAX_ITEMS),
            self._tokens + elapsed * float(self.TOKEN_REFILL_RATE)
        )
        self._last_refill = now

    # -------------------------
    # Serialization helpers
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
        obj = json.loads(raw)
        data = obj.get("data")
        qdata = QueueItemDataModel(**data) if data else None
        qtype = QueueTypeENUM[obj.get("type")] if isinstance(obj.get("type"), str) and obj.get("type") in QueueTypeENUM.__members__ else obj.get("type")
        return QueueItemModel(instrument=obj.get("instrument"), type=qtype, data=qdata)

    # -------------------------
    # Producers
    # -------------------------
    async def add_to_queue(self, instrument: str, type: QueueTypeENUM, data: QueueItemDataModel = None):
        item = QueueItemModel(instrument=instrument, type=type, data=data)
        payload = self._serialize_item(item)
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, self._redis.rpush, self.QUEUE_KEY, payload)

    def add_to_queue_threadsafe(self, instrument: str, type: QueueTypeENUM, data: QueueItemDataModel = None):
        item = QueueItemModel(instrument=instrument, type=type, data=data)
        payload = self._serialize_item(item)
        try:
            self._redis.rpush(self.QUEUE_KEY, payload)
        except Exception:
            logger.exception("add_to_queue_threadsafe: failed to rpush")

    # -------------------------
    # Core async methods
    # -------------------------
    async def _update_overview(self):
        try:
            res = await self.client.get_overview()
        except Exception as e:
            logger.exception(f"_update_overview: failed to fetch overview: {e}")
            return None

        items = res.get("instrumentOptMarketWatch")
        return items or []

    async def _get_orderbook(self, stock_id: str) -> dict:
        try:
            return await self.client.get_orderbook(stock_id)
        except Exception as e:
            logger.exception(f"_get_orderbook: failed to fetch orderbook for {stock_id}: {e}")
            return None

    # -------------------------
    # Consumer
    # -------------------------
    async def process_queue(self):
        # check queue length
        try:
            qlen = self._redis.llen(self.QUEUE_KEY)
            if qlen == 0:
                return
        except Exception:
            logger.exception("process_queue: failed to llEN on redis")
            return

        async with self._process_lock:
            # refill tokens
            self._refill_tokens()
            available_tokens = int(self._tokens)
            if available_tokens <= 0:
                logger.warning("Rate limit: no tokens available now (token-bucket). Returning.")
                return

            num_to_process = min(self.MAX_BATCH_SIZE, available_tokens, qlen)
            if num_to_process <= 0:
                return

            # atomically move items to processing list
            loop = asyncio.get_event_loop()
            serialized_items = []

            def pop_batch():
                batch = []
                for _ in range(num_to_process):
                    payload = self._redis.rpoplpush(self.QUEUE_KEY, self.PROCESSING_KEY)
                    if not payload:
                        break
                    batch.append(payload.decode() if isinstance(payload, bytes) else payload)
                return batch

            serialized_items = await loop.run_in_executor(None, pop_batch)

            if not serialized_items:
                return

            self._tokens -= len(serialized_items)
            if self._tokens < 0:
                self._tokens = 0.0

        # build coroutines
        coros = []
        for raw in serialized_items:
            try:
                item = self._deserialize_item(raw)
            except Exception:
                logger.exception("Failed to deserialize queue item, removing from processing list")
                try:
                    self._redis.lrem(self.PROCESSING_KEY, 1, raw)
                except Exception:
                    pass
                continue

            if item.type == QueueTypeENUM.OVERVIEW:
                coros.append(self._update_overview())
            elif item.type == QueueTypeENUM.ORDERBOOK:
                coros.append(self._get_orderbook(item.data.id))
            else:
                async def _noop(): return None
                coros.append(_noop())

        results = await asyncio.gather(*coros, return_exceptions=True)

        # load current overview
        try:
            current_overview_raw = get_value("overview") or "{}"
            try:
                current_overview = json.loads(current_overview_raw)
            except Exception:
                current_overview = current_overview_raw if isinstance(current_overview_raw, dict) else {}
        except Exception:
            current_overview = {}

        try:
            allowed_stocks = json.loads(get_value("app_config") or "{}").get("allowed_stocks", [])
        except Exception:
            allowed_stocks = []

        changed = False

        for raw_payload, item, result in zip(serialized_items, [self._deserialize_item(r) for r in serialized_items], results):
            if isinstance(result, Exception):
                logger.exception(f"Error processing queue item {item}: {result}")
                continue

            # Process overview
            if item.type == QueueTypeENUM.OVERVIEW:
                overview_items = result or []
                for ov_item in overview_items:
                    try:
                        instrument_name = get_contract_name(ov_item)
                    except Exception:
                        continue

                    if ov_item[STOCK_NAME_KEY] in allowed_stocks:
                        if instrument_name in current_overview:
                            for key, value in ov_item.items():
                                current_overview[instrument_name][key] = value
                        else:
                            current_overview[instrument_name] = ov_item

                        if "put_orderbook" not in current_overview[instrument_name]:
                            current_overview[instrument_name]["put_orderbook"] = {}
                        if "call_orderbook" not in current_overview[instrument_name]:
                            current_overview[instrument_name]["call_orderbook"] = {}

                        current_overview[instrument_name].update({
                            "last_update_timestamp": int(time()),
                            "last_update_datetime": datetime.now().strftime('%Y/%m/%dT%H:%M:%S')
                        })
                    changed = True

            # Process orderbook
            elif item.type == QueueTypeENUM.ORDERBOOK:
                orderbook = result
                if not orderbook:
                    continue

                instrument_name = item.instrument
                if instrument_name not in current_overview:
                    current_overview[instrument_name] = {}

                if item.data.orderbook_type == OrderBookENUM.CALL:
                    current_overview[instrument_name]["call_orderbook"] = orderbook
                    current_overview[instrument_name]["call_orderbook"].update({
                    "last_update_timestamp": int(time()),
                    "last_update_datetime": datetime.now().strftime('%Y/%m/%dT%H:%M:%S')
                })
                else:
                    current_overview[instrument_name]["put_orderbook"] = orderbook
                    current_overview[instrument_name]["put_orderbook"].update({
                    "last_update_timestamp": int(time()),
                    "last_update_datetime": datetime.now().strftime('%Y/%m/%dT%H:%M:%S')
                })

                

                changed = True

            # acknowledge processed item
            try:
                self._redis.lrem(self.PROCESSING_KEY, 1, raw_payload)
            except Exception:
                logger.exception("Failed to remove item from processing list (LREM)")

        # write overview if changed
        if changed:
            try:
                set_value(
                    "overview",
                    json.dumps(sort_by_field(current_overview, SORT_BY, True))
                )
                self.update_optionchain(current_overview)
            except Exception as e:
                logger.exception(f"process_queue: Failed to write overview to redis: {e}")

    # -------------------------
    # Public helpers
    # -------------------------
    def update_optionchain(self, overview: dict):
        latest_optionchain = {}

        for _, value in overview.items():
            name = get_instrument_name(value)
            expiry = get_instrument_expiry(value)
            strike = str(get_instrument_strikeprice(value))   # stringify keys for JSON
            info = get_info_for_optionchain_item(value)

            # create nested dicts if not present
            if name not in latest_optionchain:
                latest_optionchain[name] = {}
            if expiry not in latest_optionchain[name]:
                latest_optionchain[name][expiry] = {}
            # assign or overwrite the info for this strike
            latest_optionchain[name][expiry][strike] = info

        set_value("latest_optionchain", json.dumps(latest_optionchain))

        

    async def get_overview(self):
        try:
            overview_raw = get_value("overview") or "{}"
            try:
                overview = json.loads(overview_raw)
            except Exception:
                overview = overview_raw if isinstance(overview_raw, dict) else {}
            return overview
        except Exception as e:
            logger.exception(f"get_overview: failed to get overview from redis: {e}")
            return {}

    async def check_for_orderbook_updates(self):
        app_config = get_value_json("app_config") or None
        if not app_config:
            return {"status": False, "message": "App config not found in redis."}

        current_overview = get_value_json("overview") or None
        if not current_overview:
            return {"status": False, "message": "Overview data not found in redis."}

        redis_client = get_redis_client()

        last_update_time_diffs = []
        now = time()

        for key, value in current_overview.items():
            fetch_interval_seconds = app_config.get("stocks_configs", {}) \
                .get(key, {}) \
                .get("fetch_interval_seconds", int(os.getenv("FETCH_INTERVAL_SECONDS", 60)))

            logger.info(f"Checking orderbook update for {key} with interval {fetch_interval_seconds} seconds")

            is_key_exist_in_redis = get_value(key) or None
            logger.info(f"Redis key existence for {key}: {is_key_exist_in_redis is not None}")

            # helper to read and normalize a timestamp (returns None if invalid)
            def _normalize_ts(raw_ts):
                try:
                    ts = int(raw_ts)
                except Exception:
                    return None
                if ts <= 0:
                    return None
                # If timestamp looks like milliseconds ( > ~10^12 ), convert to seconds
                if ts > 10**12:
                    return ts / 1000.0
                return float(ts)

            # CALL
            call_ts_raw = value.get("call_orderbook", {}).get("last_update_timestamp", 0)
            call_ts = _normalize_ts(call_ts_raw)
            if call_ts is not None:
                last_update_time_diffs.append(now - call_ts)
            else:
                logger.debug(f"Skipping invalid call timestamp for {key}: {call_ts_raw}")

            # PUT
            put_ts_raw = value.get("put_orderbook", {}).get("last_update_timestamp", 0)
            put_ts = _normalize_ts(put_ts_raw)
            if put_ts is not None:
                last_update_time_diffs.append(now - put_ts)
            else:
                logger.debug(f"Skipping invalid put timestamp for {key}: {put_ts_raw}")

            if is_key_exist_in_redis:
                continue

            redis_client.setex(key, fetch_interval_seconds, time())

            logger.info(f"Queuing orderbook update for {key}")

            await self.add_to_queue(
                instrument=key,
                type=QueueTypeENUM.ORDERBOOK,
                data=QueueItemDataModel(id=value["insCode_C"], orderbook_type=OrderBookENUM.CALL)
            )
            await self.add_to_queue(
                instrument=key,
                type=QueueTypeENUM.ORDERBOOK,
                data=QueueItemDataModel(id=value["insCode_P"], orderbook_type=OrderBookENUM.PUT)
            )

        valid_count = len(last_update_time_diffs)
        average_seconds = (sum(last_update_time_diffs) / valid_count) if valid_count > 0 else 0

        set_value("average_orderbook_update_interval_seconds", json.dumps({
            "average_seconds": average_seconds,
            "checked_stocks_count": valid_count
        }))

    
    
    # -------------------------
    # Snapshot helpers
    # -------------------------
    def _get_queue(self) -> list:
        """
        Return a list of queue items currently in the pending Redis queue (QUEUE_KEY).
        """
        try:
            # LRANGE 0 -1 gets all items in the list
            raw_items = self._redis.lrange(self.QUEUE_KEY, 0, -1)
            items = []
            for raw in raw_items:
                if isinstance(raw, bytes):
                    raw = raw.decode()
                try:
                    items.append(self._deserialize_item(raw))
                except Exception:
                    logger.exception("Failed to deserialize item in _get_queue")
            return items
        except Exception:
            logger.exception("Failed to get queue snapshot from Redis")
            return []

    def _get_processing_queue(self) -> list:
        """
        Return a list of queue items currently being processed (PROCESSING_KEY).
        """
        try:
            raw_items = self._redis.lrange(self.PROCESSING_KEY, 0, -1)
            items = []
            for raw in raw_items:
                if isinstance(raw, bytes):
                    raw = raw.decode()
                try:
                    items.append(self._deserialize_item(raw))
                except Exception:
                    logger.exception("Failed to deserialize item in _get_processing_queue")
            return items
        except Exception:
            logger.exception("Failed to get processing queue snapshot from Redis")
            return []
