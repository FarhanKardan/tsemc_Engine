import json

import pytest

fakeredis = pytest.importorskip("fakeredis")

from core.queue_dedupe import item_dedupe_key
from core.queue_manager import RedisQueueManager
from models.enums.orderbook_type import OrderBookENUM
from models.enums.queue_type import QueueTypeENUM
from models.queue_item import QueueItemDataModel, QueueItemModel


def test_item_dedupe_key_overview():
    item = QueueItemModel(instrument="OVERVIEW", type=QueueTypeENUM.OVERVIEW)
    assert item_dedupe_key(item) == "overview"


def test_item_dedupe_key_orderbook():
    item = QueueItemModel(
        instrument="key1",
        type=QueueTypeENUM.ORDERBOOK,
        data=QueueItemDataModel(id="123", orderbook_type=OrderBookENUM.CALL),
    )
    assert item_dedupe_key(item) == "orderbook:key1:CALL:123"


def test_item_dedupe_key_search_underlying():
    item = QueueItemModel(
        instrument="key1",
        type=QueueTypeENUM.SEARCH_UNDERLYING,
        data={"instrument": "اهرم"},
    )
    assert item_dedupe_key(item) == "search:key1:اهرم"


@pytest.fixture
def queue_manager(monkeypatch):
    client = fakeredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr("core.queue_manager.get_redis_client", lambda: client)
    client.delete(RedisQueueManager.QUEUE_KEY, RedisQueueManager.PROCESSING_KEY, RedisQueueManager.PENDING_KEY)
    return RedisQueueManager(), client


@pytest.mark.asyncio
async def test_add_to_queue_skips_duplicate_pending(queue_manager):
    mgr, client = queue_manager
    item = QueueItemModel(instrument="OVERVIEW", type=QueueTypeENUM.OVERVIEW)

    assert await mgr.add_to_queue(item) is True
    assert await mgr.add_to_queue(item) is False
    assert client.llen(RedisQueueManager.QUEUE_KEY) == 1
    assert client.scard(RedisQueueManager.PENDING_KEY) == 1


@pytest.mark.asyncio
async def test_remove_from_processing_releases_pending_key(queue_manager):
    mgr, client = queue_manager
    item = QueueItemModel(instrument="OVERVIEW", type=QueueTypeENUM.OVERVIEW)
    await mgr.add_to_queue(item)

    batch = await mgr.pop_batch(1)
    assert len(batch) == 1
    assert client.scard(RedisQueueManager.PENDING_KEY) == 1

    _, raw = batch[0]
    mgr.remove_from_processing(raw)
    assert client.llen(RedisQueueManager.PROCESSING_KEY) == 0
    assert client.scard(RedisQueueManager.PENDING_KEY) == 0

    assert await mgr.add_to_queue(item) is True


def test_add_to_queue_threadsafe_dedupe(queue_manager):
    mgr, _ = queue_manager
    item = QueueItemModel(
        instrument="k",
        type=QueueTypeENUM.ORDERBOOK,
        data=QueueItemDataModel(id="1", orderbook_type=OrderBookENUM.PUT),
    )
    assert mgr.add_to_queue_threadsafe(item) is True
    assert mgr.add_to_queue_threadsafe(item) is False
