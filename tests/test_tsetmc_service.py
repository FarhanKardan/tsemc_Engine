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
    mock_queue_manager = AsyncMock()
    mock_queue_manager.get_queue_length.return_value = 1
    # Return one item when popped
    mock_item = QueueItemModel(instrument="1", type=QueueTypeENUM.OVERVIEW)
    mock_queue_manager.pop_batch.return_value = [(mock_item, "raw_payload")]

    # Mock Rate Limiter
    mock_rate_limiter = MagicMock()
    mock_rate_limiter.get_available_tokens.return_value = 10
    mock_rate_limiter.batch_size = 10

    with patch("services.tsetmc_service.create_client", return_value=mock_client), \
         patch("services.tsetmc_service.get_redis_client", return_value=mock_redis), \
         patch("services.tsetmc_service.RedisQueueManager", return_value=mock_queue_manager), \
         patch("services.tsetmc_service.RateLimiter", return_value=mock_rate_limiter), \
         patch("services.tsetmc_service.get_value", side_effect=lambda k: json.dumps({"allowed_stocks": ["اهرم"]}) if k == "app_config" else None):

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
    mock_queue_manager = AsyncMock()
    mock_queue_manager.get_queue_length.return_value = 5
    
    # Mock Rate Limiter with 0 tokens
    mock_rate_limiter = MagicMock()
    mock_rate_limiter.get_available_tokens.return_value = 0
    
    with patch("services.tsetmc_service.RedisQueueManager", return_value=mock_queue_manager), \
         patch("services.tsetmc_service.RateLimiter", return_value=mock_rate_limiter), \
         patch("services.tsetmc_service.create_client"):

        service = TsetmcService()
        
        await service.process_queue()
        
        # Should NOT pop from queue if no tokens
        mock_queue_manager.pop_batch.assert_not_called()
