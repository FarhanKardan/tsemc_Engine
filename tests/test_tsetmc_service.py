import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from services.tsetmc_service import TsetmcService, STOCK_NAME_KEY
from models.enums.queue_type import QueueTypeENUM
from models.enums.orderbook_type import OrderBookENUM
from models.queue_item import QueueItemDataModel, QueueItemModel
import json

@pytest.mark.asyncio
async def test_add_to_queue_and_process_overview():
    # Mock client
    mock_client = AsyncMock()
    mock_client.get_overview.return_value = {
        "instrumentOptMarketWatch": [
            {STOCK_NAME_KEY: "اهرم", "qTotTran5J_P": 100, "lVal18AFC_P": "test_contract"}
        ]
    }

    # Mock Redis client for value getting (config/overview)
    mock_redis = MagicMock()
    # First call: app_config, Second call: current overview (empty)
    mock_redis.get.side_effect = [
        json.dumps({"allowed_stocks": ["اهرم"]}).encode(), 
        None
    ]

    # Mock Queue Manager
    mock_queue_manager = MagicMock()
    mock_queue_manager.get_queue_length.return_value = 1
    mock_queue_manager.add_to_queue = AsyncMock(return_value=True)
    mock_queue_manager.pop_batch = AsyncMock(
        return_value=[(QueueItemModel(instrument="1", type=QueueTypeENUM.OVERVIEW), "raw_payload")]
    )

    # Mock Rate Limiter
    mock_rate_limiter = MagicMock()
    mock_rate_limiter.get_available_tokens.return_value = 10
    mock_rate_limiter.batch_size = 10

    with patch("services.tsetmc_service.create_client", return_value=mock_client), \
         patch("services.tsetmc_service.get_redis_client", return_value=mock_redis), \
         patch("services.tsetmc_service.RedisQueueManager", return_value=mock_queue_manager), \
         patch("services.tsetmc_service.RateLimiter", return_value=mock_rate_limiter), \
         patch("services.tsetmc_service.get_allowed_stocks", return_value=["اهرم"]), \
         patch("services.tsetmc_service.get_value", return_value=None):

        service = TsetmcService()
        
        # Test add_to_queue
        await service.add_to_queue("1", QueueTypeENUM.OVERVIEW)
        mock_queue_manager.add_to_queue.assert_called_once()

        # Test process_queue
        await service.process_queue()

        # Verify client was called
        mock_client.get_overview.assert_awaited_once()
        
        # Verify redis.set (for overview update)
        # We need to check if set_value was called. set_value calls redis.set
        assert mock_redis.set.called

@pytest.mark.asyncio
async def test_rate_limit_skips_processing():
    mock_queue_manager = MagicMock()
    mock_queue_manager.get_queue_length.return_value = 5
    mock_queue_manager.pop_batch = AsyncMock()
    
    # Mock Rate Limiter with 0 tokens
    mock_rate_limiter = MagicMock()
    mock_rate_limiter.get_available_tokens.return_value = 0
    
    with patch("services.tsetmc_service.RedisQueueManager", return_value=mock_queue_manager), \
         patch("services.tsetmc_service.RateLimiter", return_value=mock_rate_limiter), \
         patch("services.tsetmc_service.create_client"):

        service = TsetmcService()
        
        with patch("services.tsetmc_service.record_process_queue_batch") as record_batch:
            await service.process_queue()
            record_batch.assert_not_called()
        
        # Should NOT pop from queue if no tokens
        mock_queue_manager.pop_batch.assert_not_called()


@pytest.mark.asyncio
async def test_process_queue_dedupes_overview_in_batch():
    mock_client = AsyncMock()
    mock_client.get_overview.return_value = {
        "instrumentOptMarketWatch": [
            {STOCK_NAME_KEY: "اهرم", "qTotTran5J_P": 100, "lVal18AFC_P": "test_contract"}
        ]
    }

    mock_redis = MagicMock()
    mock_redis.get.return_value = None

    item = QueueItemModel(instrument="OVERVIEW", type=QueueTypeENUM.OVERVIEW)
    mock_queue_manager = MagicMock()
    mock_queue_manager.get_queue_length.return_value = 2
    mock_queue_manager.pop_batch = AsyncMock(return_value=[(item, "raw1"), (item, "raw2")])

    mock_rate_limiter = MagicMock()
    mock_rate_limiter.get_available_tokens.return_value = 10
    mock_rate_limiter.batch_size = 10

    with patch("services.tsetmc_service.create_client", return_value=mock_client), \
         patch("services.tsetmc_service.get_redis_client", return_value=mock_redis), \
         patch("services.tsetmc_service.RedisQueueManager", return_value=mock_queue_manager), \
         patch("services.tsetmc_service.RateLimiter", return_value=mock_rate_limiter), \
         patch("services.tsetmc_service.get_allowed_stocks", return_value=["اهرم"]), \
         patch("services.tsetmc_service.get_value", return_value=None):

        service = TsetmcService()
        await service.process_queue()

        mock_client.get_overview.assert_awaited_once()
        mock_rate_limiter.consume.assert_called_once_with(1)
        assert mock_queue_manager.remove_from_processing.call_count == 2


@pytest.mark.asyncio
async def test_process_queue_records_batch_metrics():
    mock_client = AsyncMock()
    mock_client.get_overview.return_value = {
        "instrumentOptMarketWatch": [
            {STOCK_NAME_KEY: "اهرم", "qTotTran5J_P": 100, "lVal18AFC_P": "test_contract"}
        ]
    }

    mock_redis = MagicMock()
    mock_redis.get.return_value = None

    item = QueueItemModel(instrument="OVERVIEW", type=QueueTypeENUM.OVERVIEW)
    mock_queue_manager = MagicMock()
    mock_queue_manager.get_queue_length.return_value = 1
    mock_queue_manager.pop_batch = AsyncMock(return_value=[(item, "raw1")])

    mock_rate_limiter = MagicMock()
    mock_rate_limiter.get_available_tokens.return_value = 10
    mock_rate_limiter.batch_size = 10

    with patch("services.tsetmc_service.create_client", return_value=mock_client), \
         patch("services.tsetmc_service.get_redis_client", return_value=mock_redis), \
         patch("services.tsetmc_service.RedisQueueManager", return_value=mock_queue_manager), \
         patch("services.tsetmc_service.RateLimiter", return_value=mock_rate_limiter), \
         patch("services.tsetmc_service.get_allowed_stocks", return_value=["اهرم"]), \
         patch("services.tsetmc_service.get_value", return_value=None), \
         patch("services.tsetmc_service.record_process_queue_batch") as record_batch:

        service = TsetmcService()
        await service.process_queue()

        record_batch.assert_called_once()
        kwargs = record_batch.call_args.kwargs
        assert kwargs["queue_items"] == 1
        assert kwargs["unique_fetches"] == 1
        assert kwargs["http_success_count"] == 1
        assert kwargs["http_batch_seconds"] >= 0
        assert kwargs["process_queue_batch_seconds"] >= kwargs["http_batch_seconds"]


@pytest.mark.asyncio
async def test_process_queue_consume_matches_successful_http():
    mock_client = AsyncMock()
    mock_client.get_orderbook.return_value = ({"bestLimits": []}, '{"bestLimits":[]}', 200)

    mock_redis = MagicMock()
    mock_redis.get.return_value = None

    item = QueueItemModel(
        instrument="k1",
        type=QueueTypeENUM.ORDERBOOK,
        data=QueueItemDataModel(id="99", orderbook_type=OrderBookENUM.CALL),
    )
    mock_queue_manager = MagicMock()
    mock_queue_manager.get_queue_length.return_value = 1
    mock_queue_manager.pop_batch = AsyncMock(return_value=[(item, "raw_ob")])

    mock_rate_limiter = MagicMock()
    mock_rate_limiter.get_available_tokens.return_value = 10
    mock_rate_limiter.batch_size = 10

    with patch("services.tsetmc_service.create_client", return_value=mock_client), \
         patch("services.tsetmc_service.get_redis_client", return_value=mock_redis), \
         patch("services.tsetmc_service.RedisQueueManager", return_value=mock_queue_manager), \
         patch("services.tsetmc_service.RateLimiter", return_value=mock_rate_limiter), \
         patch("services.tsetmc_service.get_value", return_value=None):

        service = TsetmcService()
        await service.process_queue()

        mock_client.get_orderbook.assert_awaited_once_with("99", include_raw=True)
        mock_rate_limiter.consume.assert_called_once_with(1)


@pytest.mark.asyncio
async def test_process_queue_empty_orderbook_still_acks():
    mock_client = AsyncMock()
    mock_client.get_orderbook.return_value = (None, None, 0)

    mock_redis = MagicMock()
    mock_redis.get.return_value = None

    item = QueueItemModel(
        instrument="k1",
        type=QueueTypeENUM.ORDERBOOK,
        data=QueueItemDataModel(id="99", orderbook_type=OrderBookENUM.PUT),
    )
    mock_queue_manager = MagicMock()
    mock_queue_manager.get_queue_length.return_value = 1
    mock_queue_manager.pop_batch = AsyncMock(return_value=[(item, "raw_fail")])

    mock_rate_limiter = MagicMock()
    mock_rate_limiter.get_available_tokens.return_value = 10
    mock_rate_limiter.batch_size = 10

    with patch("services.tsetmc_service.create_client", return_value=mock_client), \
         patch("services.tsetmc_service.get_redis_client", return_value=mock_redis), \
         patch("services.tsetmc_service.RedisQueueManager", return_value=mock_queue_manager), \
         patch("services.tsetmc_service.RateLimiter", return_value=mock_rate_limiter), \
         patch("services.tsetmc_service.get_value", return_value=None):

        service = TsetmcService()
        await service.process_queue()

        mock_queue_manager.remove_from_processing.assert_called_once_with("raw_fail")
        mock_rate_limiter.consume.assert_not_called()


@pytest.mark.asyncio
async def test_check_for_orderbook_updates_uses_tier_interval():
    app_config = {
        "allowed_stocks": [{"symbol": "اهرم", "tier": "B"}],
        "scheduling": {
            "fetch_default_seconds": 1,
            "fetch_seconds_by_tier": {"A": 1, "B": 5, "C": 10},
        },
        "stocks_configs": {},
    }
    overview = {
        "contract1": {
            STOCK_NAME_KEY: "اهرم",
            "insCode_C": "1",
            "insCode_P": "2",
            "call_orderbook": {"last_fetched_timestamp": 0},
            "put_orderbook": {"last_fetched_timestamp": 0},
            "underlying_code": "ua1",
        }
    }

    mock_redis = MagicMock()

    def fake_get_value_json(key):
        if key == "app_config":
            return app_config
        if key == "overview":
            return overview
        return None

    with patch("services.tsetmc_service.get_value_json", side_effect=fake_get_value_json), \
         patch("services.tsetmc_service.get_redis_client", return_value=mock_redis), \
         patch("services.tsetmc_service.get_value", return_value=None), \
         patch("services.tsetmc_service.set_value"), \
         patch.object(TsetmcService, "_refresh_staleness_metrics"), \
         patch.object(TsetmcService, "add_to_queue", new_callable=AsyncMock):

        service = TsetmcService()
        await service.check_for_orderbook_updates()

        mock_redis.setex.assert_called_once()
        assert mock_redis.setex.call_args[0][1] == 5


@pytest.mark.asyncio
async def test_check_for_orderbook_updates_stocks_configs_override():
    app_config = {
        "allowed_stocks": [{"symbol": "اهرم", "tier": "B"}],
        "scheduling": {
            "fetch_default_seconds": 1,
            "fetch_seconds_by_tier": {"A": 1, "B": 5, "C": 10},
        },
        "stocks_configs": {"contract1": {"fetch_interval_seconds": 99}},
    }
    overview = {
        "contract1": {
            STOCK_NAME_KEY: "اهرم",
            "insCode_C": "1",
            "insCode_P": "2",
            "call_orderbook": {"last_fetched_timestamp": 0},
            "put_orderbook": {"last_fetched_timestamp": 0},
            "underlying_code": "ua1",
        }
    }

    mock_redis = MagicMock()

    def fake_get_value_json(key):
        if key == "app_config":
            return app_config
        if key == "overview":
            return overview
        return None

    with patch("services.tsetmc_service.get_value_json", side_effect=fake_get_value_json), \
         patch("services.tsetmc_service.get_redis_client", return_value=mock_redis), \
         patch("services.tsetmc_service.get_value", return_value=None), \
         patch("services.tsetmc_service.set_value"), \
         patch.object(TsetmcService, "_refresh_staleness_metrics"), \
         patch.object(TsetmcService, "add_to_queue", new_callable=AsyncMock):

        service = TsetmcService()
        await service.check_for_orderbook_updates()

        assert mock_redis.setex.call_args[0][1] == 99


@pytest.mark.asyncio
async def test_process_queue_empty_orderbook_logs_raw_response():
    mock_client = AsyncMock()
    raw_body = "{}"
    mock_client.get_orderbook.return_value = (None, raw_body, 404)

    mock_redis = MagicMock()
    mock_redis.get.return_value = None

    item = QueueItemModel(
        instrument="k1",
        type=QueueTypeENUM.ORDERBOOK,
        data=QueueItemDataModel(id="31681969084754469", orderbook_type=OrderBookENUM.CALL),
    )
    mock_queue_manager = MagicMock()
    mock_queue_manager.get_queue_length.return_value = 1
    mock_queue_manager.pop_batch = AsyncMock(return_value=[(item, "raw_empty")])

    mock_rate_limiter = MagicMock()
    mock_rate_limiter.get_available_tokens.return_value = 10
    mock_rate_limiter.batch_size = 10

    with patch("services.tsetmc_service.create_client", return_value=mock_client), \
         patch("services.tsetmc_service.get_redis_client", return_value=mock_redis), \
         patch("services.tsetmc_service.RedisQueueManager", return_value=mock_queue_manager), \
         patch("services.tsetmc_service.RateLimiter", return_value=mock_rate_limiter), \
         patch("services.tsetmc_service.get_value", return_value=None), \
         patch("services.tsetmc_service.logger") as mock_logger:

        service = TsetmcService()
        await service.process_queue()

        mock_logger.warning.assert_called_once()
        warning_args = mock_logger.warning.call_args.args
        call_kwargs = mock_logger.warning.call_args.kwargs
        assert warning_args[2] == 404
        assert call_kwargs["extra"]["raw_response"] == raw_body
        assert call_kwargs["extra"]["ins_code"] == "31681969084754469"
        assert call_kwargs["extra"]["http_status"] == 404
