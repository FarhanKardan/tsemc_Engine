import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from services.tsetmc_service import TsetmcService, STOCK_NAME_KEY
from models.enums.queue_type import QueueTypeENUM
from models.enums.orderbook_type import OrderBookENUM
from models.queue_item import QueueItemDataModel
import json

@pytest.mark.asyncio
async def test_add_to_queue_and_process_overview():
    # Mock client and redis
    mock_client = AsyncMock()
    mock_client.get_overview.return_value = {
        "instrumentOptMarketWatch": [
            {STOCK_NAME_KEY: "1", "qTotTran5J_P": 100}
        ]
    }

    mock_redis = MagicMock()
    mock_redis.get_value.return_value = json.dumps({"allowed_stocks": [STOCK_NAME_KEY]})

    with patch("services.tsetmc_service.create_client", return_value=mock_client), \
         patch("services.tsetmc_service.get_redis_client", return_value=mock_redis):

        service = TsetmcService()
        # Add overview item to queue
        await service.add_to_queue("1", QueueTypeENUM.OVERVIEW)

        # Process queue
        await service.process_queue()

        # Verify redis.set_value was called once
        assert mock_redis.set_value.call_count == 1
        key, value = mock_redis.set_value.call_args[0]
        assert key == "overview"
        overview_data = json.loads(value)
        assert "1" in overview_data
        assert overview_data["1"]["qTotTran5J_P"] == 100

@pytest.mark.asyncio
async def test_add_to_queue_and_process_orderbook_call():
    # Mock client and redis
    mock_client = AsyncMock()
    mock_client.get_orderbook.return_value = {"isCall_B": True, "price": 123}

    mock_redis = MagicMock()
    mock_redis.get_value.return_value = json.dumps({"allowed_stocks": [STOCK_NAME_KEY]})

    with patch("services.tsetmc_service.create_client", return_value=mock_client), \
         patch("services.tsetmc_service.get_redis_client", return_value=mock_redis):

        service = TsetmcService()
        data_model = QueueItemDataModel(orderbook_type=OrderBookENUM.CALL)
        await service.add_to_queue("1", QueueTypeENUM.ORDERBOOK, data_model)

        # Process queue
        await service.process_queue()

        # Verify redis.set_value was called once
        assert mock_redis.set_value.call_count == 1
        key, value = mock_redis.set_value.call_args[0]
        overview_data = json.loads(value)
        assert "1" in overview_data
        assert "call_orderbook" in overview_data["1"]
        assert overview_data["1"]["call_orderbook"]["price"] == 123

@pytest.mark.asyncio
async def test_token_bucket_rate_limit():
    # Ensure rate limiting works
    mock_client = AsyncMock()
    mock_client.get_overview.return_value = {
        "instrumentOptMarketWatch": [{STOCK_NAME_KEY: str(i), "qTotTran5J_P": i} for i in range(5)]
    }
    mock_redis = MagicMock()
    mock_redis.get_value.return_value = json.dumps({"allowed_stocks": [STOCK_NAME_KEY]})

    with patch("services.tsetmc_service.create_client", return_value=mock_client), \
         patch("services.tsetmc_service.get_redis_client", return_value=mock_redis):

        service = TsetmcService()
        # Simulate tokens exhausted
        service._tokens = 0

        # Add multiple overview items
        for i in range(5):
            await service.add_to_queue(str(i), QueueTypeENUM.OVERVIEW)

        # Process queue — should skip due to 0 tokens
        await service.process_queue()
        mock_redis.set_value.assert_not_called()

        # Refill tokens manually
        service._tokens = 5
        await service.process_queue()
        # Now redis should be called
        assert mock_redis.set_value.call_count == 1
