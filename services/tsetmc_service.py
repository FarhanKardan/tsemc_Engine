from time import perf_counter, time
from datetime import datetime
import asyncio
import json
import os
from typing import Optional
from core.custom_logger import get_logger
from core.decorators import require_allowed_symbol_name
from factories.tsetmc_factory import create_client
from core.redis_client import get_value, set_value, get_redis_client, get_value_json
from utils.instrument_utils import get_contract_name, sort_by_field ,get_instrument_name,get_instrument_strikeprice,get_info_for_optionchain_item,get_instrument_expiry
from models.queue_item import QueueItemModel, QueueItemDataModel
from models.enums.queue_type import QueueTypeENUM
from models.enums.orderbook_type import OrderBookENUM
from core.rate_limiter import RateLimiter
from core.queue_manager import RedisQueueManager
from core.app_config_utils import get_allowed_stocks
from core.app_config_utils import get_staleness_thresholds_seconds
from core.runtime_config import get_fetch_default_seconds, get_sort_by
from services.staleness_metrics import build_staleness_metrics
from services.tsetmc_http_metrics import record_process_queue_batch
from core.debug_agent_log import agent_debug_log
from core.queue_dedupe import item_dedupe_key
from utils.cache_timestamps import (
    apply_fetch_and_change_stamps,
    orderbook_changed,
    overview_row_changed,
    recompute_strike_aggregate_stamps,
    underlying_data_changed,
)

logger = get_logger()
STOCK_NAME_KEY = "lval30_UA"


class TsetmcService:
    def __init__(self, singleton: bool = False):
        self.client = create_client(singleton=singleton)
        self._process_lock = asyncio.Lock()
        
        # Initialize Core Components
        self.rate_limiter = RateLimiter()
        self.queue_manager = RedisQueueManager()

        self._loop = None
        try:
            self._loop = asyncio.get_event_loop()
        except RuntimeError:
            self._loop = None

        # Redis client (retaining for other ops, though queue_manager handles queueing)
        self._redis = get_redis_client()

    def _redis_set(self, key: str, value: str):
        """
        Test-friendly Redis write helper.

        In production we typically use `core.redis_client.set_value`, but our unit tests
        patch `services.tsetmc_service.get_redis_client` and expect this service to write
        through the instance client.
        """
        if self._redis is None:
            return set_value(key, value)
        try:
            return self._redis.set(key, value)
        except Exception:
            # fall back to global helper (which logs appropriately)
            return set_value(key, value)

    def _refresh_staleness_metrics(self) -> None:
        """
        Compute cache staleness metrics (overview/orderbooks/underlying) and store to Redis.
        Low overhead: single pass over cached dicts; no network calls.
        """
        try:
            app_config = get_value_json("app_config") or {}
            thresholds = get_staleness_thresholds_seconds(app_config) if isinstance(app_config, dict) else [10, 30, 60, 300]

            overview = get_value_json("overview") or {}
            underlying_overview = get_value_json("underlying_overview") or {}

            if not isinstance(overview, dict):
                overview = {}
            if not isinstance(underlying_overview, dict):
                underlying_overview = {}

            payload = build_staleness_metrics(
                overview=overview,
                underlying_overview=underlying_overview,
                thresholds_seconds=thresholds,
            )
            self._redis_set("metrics:staleness", json.dumps(payload, ensure_ascii=False))
        except Exception as e:
            logger.exception(f"_refresh_staleness_metrics: failed: {e}")

    # -------------------------
    # Producers
    # -------------------------
    async def add_to_queue(self, instrument: str, type: QueueTypeENUM, data: Optional[QueueItemDataModel | dict] = None):
        item = QueueItemModel(instrument=instrument, type=type, data=data)
        await self.queue_manager.add_to_queue(item)

    def add_to_queue_threadsafe(self, instrument: str, type: QueueTypeENUM, data: Optional[QueueItemDataModel | dict] = None):
        item = QueueItemModel(instrument=instrument, type=type, data=data)
        self.queue_manager.add_to_queue_threadsafe(item)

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
    
    async def _search_underlying(self, instrument: str) -> dict:
        try:
            return await self.client.search_underlying(instrument)
        except Exception as e:
            logger.exception(f"_search_underlying: failed to search underlying for {instrument}: {e}")
            return None
    
    async def _fetch_underlying(self, insCode: str) -> dict:
        try:
            return await self.client.fetch_underlying(insCode)
        except Exception as e:
            logger.exception(f"_fetch_underlying: failed to fetch underlying for {insCode}: {e}")
            return None

    async def _fetch_for_queue_item(self, item: QueueItemModel):
        if item.type == QueueTypeENUM.OVERVIEW:
            return await self._update_overview()
        if item.type == QueueTypeENUM.ORDERBOOK:
            return await self._get_orderbook(item.data.id)
        if item.type == QueueTypeENUM.SEARCH_UNDERLYING:
            symbol = None
            if isinstance(item.data, dict):
                symbol = item.data.get("instrument")
            else:
                symbol = getattr(item.data, "instrument", None)
            return await self._search_underlying(symbol or item.instrument)
        if item.type == QueueTypeENUM.FETCH_UNDERLYING:
            inscode = None
            if isinstance(item.data, dict):
                inscode = item.data.get("insCode")
            else:
                inscode = getattr(item.data, "insCode", None)
            return await self._fetch_underlying(inscode or item.instrument)
        return None

    @staticmethod
    def _fetch_http_success(item_type: QueueTypeENUM, result) -> bool:
        if isinstance(result, Exception):
            return False
        if item_type == QueueTypeENUM.ORDERBOOK:
            return bool(result)
        return result is not None

    def _finish_queue_item(self, raw_payload) -> None:
        self.queue_manager.remove_from_processing(raw_payload)

    # -------------------------
    # Consumer
    # -------------------------
    async def process_queue(self):
        # check queue length
        queue_len_before = self.queue_manager.get_queue_length()
        if queue_len_before == 0:
            return

        async with self._process_lock:
            available_tokens = self.rate_limiter.get_available_tokens()
            # region agent log
            agent_debug_log(
                location="tsetmc_service.py:process_queue:entry",
                message="process_queue starting batch",
                data={
                    "queue_length": queue_len_before,
                    "available_tokens": available_tokens,
                    "batch_size_cap": self.rate_limiter.batch_size,
                },
                hypothesis_id="A,B",
            )
            # endregion
            if available_tokens <= 0:
                logger.warning("Rate limit: no tokens available now (token-bucket). Returning.")
                # region agent log
                agent_debug_log(
                    location="tsetmc_service.py:process_queue:rate_limited",
                    message="process_queue blocked by rate limiter",
                    data={"queue_length": queue_len_before},
                    hypothesis_id="A",
                )
                # endregion
                return

            num_to_process = min(self.rate_limiter.batch_size, available_tokens)
            if num_to_process <= 0:
                return

            # Fetch batch from queue manager
            # Returns list of (QueueItemModel, raw_payload)
            queue_items = await self.queue_manager.pop_batch(num_to_process)
            
            if not queue_items:
                return

        t_full_start = perf_counter()

        # In-batch dedupe: one HTTP fetch per dedupe key
        groups: dict[str, list] = {}
        for item, raw_payload in queue_items:
            key = item_dedupe_key(item)
            groups.setdefault(key, []).append((item, raw_payload))

        fetch_keys = list(groups.keys())
        coros = [self._fetch_for_queue_item(groups[key][0][0]) for key in fetch_keys]
        t_http_start = perf_counter()
        fetch_results = await asyncio.gather(*coros, return_exceptions=True)
        http_batch_seconds = perf_counter() - t_http_start
        result_by_key = dict(zip(fetch_keys, fetch_results))

        success_count = sum(
            1
            for key in fetch_keys
            if self._fetch_http_success(groups[key][0][0].type, result_by_key[key])
        )
        if success_count > 0:
            self.rate_limiter.consume(success_count)

        valid_items = [item for item, _ in queue_items]
        raw_payloads = [raw for _, raw in queue_items]

        orderbook_applied = 0
        orderbook_errors = 0
        items_acked_dropped = 0
        ahrm_ob_sample = None

        # load current overview
        try:
            current_overview_raw = get_value("overview") or "{}"
            try:
                current_overview = json.loads(current_overview_raw)
            except Exception:
                current_overview = current_overview_raw if isinstance(current_overview_raw, dict) else {}
        except Exception:
            current_overview = {}
        
        # load underlying  overview
        try:
            underlying_overview_raw = get_value("underlying_overview") or "{}"
            try:
                underlying_overview = json.loads(underlying_overview_raw)
            except Exception:
                underlying_overview = underlying_overview_raw if isinstance(underlying_overview_raw, dict) else {}
        except Exception:
            underlying_overview = {}

        # load underlying symbol -> insCode mapping
        try:
            underlying_symbol_to_inscode_raw = get_value("underlying_symbol_to_inscode") or "{}"
            try:
                underlying_symbol_to_inscode = json.loads(underlying_symbol_to_inscode_raw)
            except Exception:
                underlying_symbol_to_inscode = (
                    underlying_symbol_to_inscode_raw
                    if isinstance(underlying_symbol_to_inscode_raw, dict)
                    else {}
                )
        except Exception:
            underlying_symbol_to_inscode = {}

        allowed_stocks = get_allowed_stocks()

        changed = False

        for raw_payload, item in zip(raw_payloads, valid_items):
            result = result_by_key[item_dedupe_key(item)]
            try:
                if isinstance(result, Exception):
                    logger.exception(f"Error processing queue item {item}: {result}")
                    items_acked_dropped += 1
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
                            old_row = current_overview.get(instrument_name)
                            if instrument_name in current_overview:
                                for key, value in ov_item.items():
                                    current_overview[instrument_name][key] = value
                            else:
                                current_overview[instrument_name] = dict(ov_item)

                            if "put_orderbook" not in current_overview[instrument_name]:
                                current_overview[instrument_name]["put_orderbook"] = {}
                            if "call_orderbook" not in current_overview[instrument_name]:
                                current_overview[instrument_name]["call_orderbook"] = {}

                            if "underlying_code" not in current_overview[instrument_name]:
                                current_overview[instrument_name]["underlying_code"] = current_overview[instrument_name].get("uaInsCode")

                            ob_ts = int(time())
                            ob_dt = datetime.now().strftime('%Y/%m/%dT%H:%M:%S')
                            row_changed = overview_row_changed(old_row, current_overview[instrument_name])
                            apply_fetch_and_change_stamps(
                                current_overview[instrument_name],
                                now_ts=ob_ts,
                                now_dt=ob_dt,
                                content_changed=row_changed,
                            )
                            recompute_strike_aggregate_stamps(current_overview[instrument_name])

                            ua_inscode = current_overview[instrument_name].get("uaInsCode")
                            if ua_inscode:
                                underlying_symbol_to_inscode[get_instrument_name(current_overview[instrument_name])] = ua_inscode
                                if ua_inscode not in underlying_overview:
                                    underlying_overview[ua_inscode] = {}

                            if ua_inscode and ua_inscode in underlying_overview:
                                old_under = underlying_overview.get(ua_inscode)
                                if "data" not in underlying_overview[ua_inscode]:
                                    underlying_overview[ua_inscode]["data"] = {}
                                under_changed = underlying_data_changed(old_under, underlying_overview[ua_inscode])
                                apply_fetch_and_change_stamps(
                                    underlying_overview[ua_inscode],
                                    now_ts=ob_ts,
                                    now_dt=ob_dt,
                                    content_changed=under_changed,
                                )

                            changed = True

                # Process orderbook
                elif item.type == QueueTypeENUM.ORDERBOOK:
                    orderbook = result
                    if not orderbook:
                        orderbook_errors += 1
                        items_acked_dropped += 1
                        logger.warning(f"Empty orderbook for queue item {item}")
                        continue

                    instrument_name = item.instrument
                    if instrument_name not in current_overview:
                        current_overview[instrument_name] = {}

                    ob_ts = int(time())
                    ob_dt = datetime.now().strftime('%Y/%m/%dT%H:%M:%S')
                    if item.data.orderbook_type == OrderBookENUM.CALL:
                        old_ob = current_overview[instrument_name].get("call_orderbook")
                        book_changed = orderbook_changed(old_ob, orderbook)
                        current_overview[instrument_name]["call_orderbook"] = orderbook
                        apply_fetch_and_change_stamps(
                            current_overview[instrument_name]["call_orderbook"],
                            now_ts=ob_ts,
                            now_dt=ob_dt,
                            content_changed=book_changed,
                        )
                    else:
                        old_ob = current_overview[instrument_name].get("put_orderbook")
                        book_changed = orderbook_changed(old_ob, orderbook)
                        current_overview[instrument_name]["put_orderbook"] = orderbook
                        apply_fetch_and_change_stamps(
                            current_overview[instrument_name]["put_orderbook"],
                            now_ts=ob_ts,
                            now_dt=ob_dt,
                            content_changed=book_changed,
                        )
                    recompute_strike_aggregate_stamps(current_overview[instrument_name])
                    orderbook_applied += 1
                    row = current_overview.get(instrument_name) or {}
                    if ahrm_ob_sample is None and get_instrument_name(row) == "اهرم":
                        side_key = (
                            "call_orderbook"
                            if item.data.orderbook_type == OrderBookENUM.CALL
                            else "put_orderbook"
                        )
                        ob = row.get(side_key) or {}
                        ahrm_ob_sample = {
                            "instrument_key": instrument_name,
                            "side": item.data.orderbook_type.name,
                            "last_fetched_timestamp": ob.get("last_fetched_timestamp"),
                            "last_fetched_datetime": ob.get("last_fetched_datetime"),
                            "last_changed_timestamp": ob.get("last_changed_timestamp"),
                            "last_changed_datetime": ob.get("last_changed_datetime"),
                        }
                    changed = True

                elif item.type == QueueTypeENUM.SEARCH_UNDERLYING:
                    underlying = result
                    if underlying == {}:
                        items_acked_dropped += 1
                        logger.warning(f"Empty underlying search for queue item {item}")
                        continue

                    instrument_name = item.instrument
                    if instrument_name not in current_overview:
                        current_overview[instrument_name] = {}

                    current_overview[instrument_name]["underlying_code"] = underlying["insCode"]

                    underlying_symbol = None
                    if isinstance(item.data, dict):
                        underlying_symbol = item.data.get("instrument")
                    else:
                        underlying_symbol = getattr(item.data, "instrument", None)
                    if underlying_symbol:
                        underlying_symbol_to_inscode[underlying_symbol] = underlying["insCode"]

                    if underlying["insCode"] not in underlying_overview:
                        underlying_overview[underlying["insCode"]] = {}

                    ins_code = underlying["insCode"]
                    old_under = underlying_overview.get(ins_code)
                    underlying_overview[ins_code]["data"] = underlying
                    ob_ts = int(time())
                    ob_dt = datetime.now().strftime('%Y/%m/%dT%H:%M:%S')
                    under_changed = underlying_data_changed(old_under, underlying_overview[ins_code])
                    apply_fetch_and_change_stamps(
                        underlying_overview[ins_code],
                        now_ts=ob_ts,
                        now_dt=ob_dt,
                        content_changed=under_changed,
                    )
                    changed = True

                elif item.type == QueueTypeENUM.FETCH_UNDERLYING:
                    underlying = result
                    if underlying == {}:
                        items_acked_dropped += 1
                        logger.warning(f"Empty underlying fetch for queue item {item}")
                        continue

                    instrument_name = item.instrument
                    if instrument_name not in underlying_overview:
                        underlying_overview[instrument_name] = {}

                    old_under = underlying_overview.get(instrument_name)
                    underlying_overview[instrument_name]["data"] = underlying
                    ob_ts = int(time())
                    ob_dt = datetime.now().strftime('%Y/%m/%dT%H:%M:%S')
                    under_changed = underlying_data_changed(old_under, underlying_overview[instrument_name])
                    apply_fetch_and_change_stamps(
                        underlying_overview[instrument_name],
                        now_ts=ob_ts,
                        now_dt=ob_dt,
                        content_changed=under_changed,
                    )
                    changed = True







            

            finally:
                self._finish_queue_item(raw_payload)

        # region agent log
        agent_debug_log(
            location="tsetmc_service.py:process_queue:batch_done",
            message="process_queue batch finished",
            data={
                "processed_items": len(valid_items),
                "unique_fetches": len(fetch_keys),
                "http_success_count": success_count,
                "orderbook_applied": orderbook_applied,
                "orderbook_errors": orderbook_errors,
                "items_acked_dropped": items_acked_dropped,
                "queue_length_after": self.queue_manager.get_queue_length(),
                "ahrm_orderbook_sample": ahrm_ob_sample,
            },
            hypothesis_id="B,E,F",
        )
        # endregion

        # write overview if changed
        if changed:
            try:
                app_cfg = get_value_json("app_config") or {}
                sort_by = get_sort_by(app_cfg if isinstance(app_cfg, dict) else {})
                self._redis_set("overview", json.dumps(sort_by_field(current_overview, sort_by, True)))
                self._redis_set("underlying_overview", json.dumps(sort_by_field(underlying_overview, sort_by, True)))
                self._redis_set(
                    "underlying_symbol_to_inscode",
                    json.dumps(underlying_symbol_to_inscode, ensure_ascii=False),
                )
                self.update_optionchain(current_overview)
                self._refresh_staleness_metrics()
            except Exception as e:
                logger.exception(f"process_queue: Failed to write overview to redis: {e}")

        record_process_queue_batch(
            http_batch_seconds=http_batch_seconds,
            process_queue_batch_seconds=perf_counter() - t_full_start,
            queue_items=len(valid_items),
            unique_fetches=len(fetch_keys),
            http_success_count=success_count,
        )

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

        self._redis_set("latest_optionchain", json.dumps(latest_optionchain))

        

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
    
    @require_allowed_symbol_name()
    async def get_overview_by_symbol(self,symbol_name: str):
        overview = get_value_json("overview") 
        if not overview:
            return {}
        return overview.get(symbol_name, {})
    
    async def get_underlying_overview(self):
        underlying_overview = get_value_json("underlying_overview") 
        if not underlying_overview:
            return {}
        return underlying_overview
    
    @require_allowed_symbol_name(allow_inscode=True)
    async def get_underlying_overview_by_symbol(self,symbol_name: str):
        """
        Lookup underlying data by either:
        - insCode (canonical key in `underlying_overview`), OR
        - raw symbol name (via `underlying_symbol_to_inscode` mapping stored in Redis).
        """
        if not symbol_name:
            return {}

        underlying_overview = get_value_json("underlying_overview") or {}
        # direct insCode lookup
        if symbol_name in underlying_overview:
            return underlying_overview.get(symbol_name, {})

        symbol_to_inscode = get_value_json("underlying_symbol_to_inscode") or {}
        inscode = symbol_to_inscode.get(symbol_name)
        if inscode and inscode in underlying_overview:
            return underlying_overview.get(inscode, {})

        return {}    
    

    async def get_optionchain(self):
        try:
            optionchain_raw = get_value("latest_optionchain") or "{}"
            try:
                optionchain = json.loads(optionchain_raw)
            except Exception:
                optionchain = optionchain_raw if isinstance(optionchain_raw, dict) else {}
            return optionchain
        except Exception as e:
            logger.exception(f"get_optionchain: failed to get optionchain from redis: {e}")
            return {}
    
    @require_allowed_symbol_name()
    async def get_optionchain_by_symbol(self,symbol_name: str):
        optionchain = get_value_json("latest_optionchain") 
        if not optionchain:
            return {}
        return optionchain.get(symbol_name, {}) 

    async def get_symbols(self,use_app_config: bool = False):
        if use_app_config:
            return get_allowed_stocks()
        else:
            return get_value_json("underlying_symbol_to_inscode") 
    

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
        queued_count = 0
        skipped_redis_count = 0
        ahrm_staleness = []

        # region agent log
        agent_debug_log(
            location="tsetmc_service.py:check_for_orderbook_updates:entry",
            message="check_for_orderbook_updates tick",
            data={
                "overview_instruments": len(current_overview),
                "queue_length": self.queue_manager.get_queue_length(),
                "available_tokens": self.rate_limiter.get_available_tokens(),
                "fetch_interval_default": get_fetch_default_seconds(app_config),
                "stocks_configs_keys": len(app_config.get("stocks_configs") or {}),
            },
            hypothesis_id="A,B,C,D",
        )
        # endregion

        for key, value in current_overview.items():
            fetch_interval_seconds = app_config.get("stocks_configs", {}) \
                .get(key, {}) \
                .get("fetch_interval_seconds", get_fetch_default_seconds(app_config))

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
            call_ts_raw = value.get("call_orderbook", {}).get("last_fetched_timestamp", 0)
            call_ts = _normalize_ts(call_ts_raw)
            if call_ts is not None:
                last_update_time_diffs.append(now - call_ts)
            else:
                logger.debug(f"Skipping invalid call timestamp for {key}: {call_ts_raw}")

            # PUT
            put_ts_raw = value.get("put_orderbook", {}).get("last_fetched_timestamp", 0)
            put_ts = _normalize_ts(put_ts_raw)
            if put_ts is not None:
                last_update_time_diffs.append(now - put_ts)
            else:
                logger.debug(f"Skipping invalid put timestamp for {key}: {put_ts_raw}")

            if is_key_exist_in_redis:
                skipped_redis_count += 1
                if get_instrument_name(value) == "اهرم":
                    call_age = (now - call_ts) if call_ts is not None else None
                    put_age = (now - put_ts) if put_ts is not None else None
                    ahrm_staleness.append({
                        "key": key,
                        "fetch_interval_seconds": fetch_interval_seconds,
                        "call_age_seconds": call_age,
                        "put_age_seconds": put_age,
                    })
                continue

            redis_client.setex(key, fetch_interval_seconds, time())

            logger.info(f"Queuing orderbook update for {key}")
            queued_count += 2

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

            if  value["underlying_code"] is None:
                await self.add_to_queue(
                    instrument=key,
                    type=QueueTypeENUM.SEARCH_UNDERLYING,
                    data={"instrument":get_instrument_name(value)}
                )


        valid_count = len(last_update_time_diffs)
        average_seconds = (sum(last_update_time_diffs) / valid_count) if valid_count > 0 else 0

        set_value("average_orderbook_update_interval_seconds", json.dumps({
            "average_seconds": average_seconds,
            "checked_stocks_count": valid_count
        }))
        # region agent log
        ahrm_ages = [
            max(s.get("call_age_seconds") or 0, s.get("put_age_seconds") or 0)
            for s in ahrm_staleness
        ]
        agent_debug_log(
            location="tsetmc_service.py:check_for_orderbook_updates:exit",
            message="check_for_orderbook_updates summary",
            data={
                "queued_orderbook_tasks": queued_count,
                "skipped_redis_throttle": skipped_redis_count,
                "avg_staleness_seconds": average_seconds,
                "ahrm_max_staleness_seconds": max(ahrm_ages) if ahrm_ages else None,
                "ahrm_throttled_sample": ahrm_staleness[:3],
                "queue_length_after": self.queue_manager.get_queue_length(),
            },
            hypothesis_id="A,C,D,E",
        )
        # endregion
        # Also store full staleness metrics snapshot
        self._refresh_staleness_metrics()
    
    async def check_for_underlying_updates(self):

        app_config = get_value_json("app_config") or None
        if not app_config:
            return {"status": False, "message": "App config not found in redis."}

        underlying_overview = get_value_json("underlying_overview") or {}
        if not underlying_overview:
            return {"status": False, "message": "Underlying overview data not found in redis."}
        
        redis_client = get_redis_client()
        last_update_time_diffs = []
        now = time()

        

        for key, value in underlying_overview.items():
            
            underlying_key=f'underlying_{key}'


            fetch_interval_seconds = app_config.get("app_configs", {}) \
                .get(underlying_key, {}) \
                .get("fetch_interval_seconds", get_fetch_default_seconds(app_config))

            logger.info(f"Checking underlying update for {underlying_key} with interval {fetch_interval_seconds} seconds")
            
            is_key_exist_in_redis = get_value(underlying_key) or None
            if is_key_exist_in_redis:
                continue
            redis_client.setex(underlying_key, fetch_interval_seconds, time())

            await self.add_to_queue(
                instrument=key,
                type=QueueTypeENUM.FETCH_UNDERLYING,
                data={"insCode":key}
            )

            valid_count = len(last_update_time_diffs)
            average_seconds = (sum(last_update_time_diffs) / valid_count) if valid_count > 0 else 0

            set_value("average_underlying_update_interval_seconds", json.dumps({
                "average_seconds": average_seconds,
                "checked_underlying_count": valid_count
            }))
            # Also store full staleness metrics snapshot
            self._refresh_staleness_metrics()


        

    
    
    # -------------------------
    # Snapshot helpers
    # -------------------------
    def _get_queue(self) -> list:
        return self.queue_manager.get_queue_snapshot()

    def _get_processing_queue(self) -> list:
        return self.queue_manager.get_processing_snapshot()

    def get_rate_limit_status(self) -> dict:
        data = self.rate_limiter.get_status()
        data["queue_length"] = self.queue_manager.get_queue_length()
        return data
