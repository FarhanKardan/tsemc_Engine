import pytest
import logging
import json
from clients import tsetmc_client as client_module

logger = logging.getLogger(__name__)

@pytest.mark.asyncio
async def test_get_overview():
    c = client_module.TsetmcClient()
    res = await c.get_overview()

    stock_names = [item["lVal18AFC_C"] for item in res["instrumentOptMarketWatch"]]
    logger.info(stock_names)

    with open("stock_names.txt", "w", encoding="utf-8") as f:
        for name in stock_names:
            f.write(name + "\n")
    # assert 1==2


@pytest.mark.asyncio
async def test_get_orderbook():
    c = client_module.TsetmcClient()
    res_overview = await c.get_overview()
    logger.info(json.dumps(res_overview)[:100])
    items = (res_overview or {}).get("instrumentOptMarketWatch") or []
    if not items:
        pytest.skip("No overview data available (offline / blocked network); skipping live orderbook test.")
    res = await c.get_orderbook(items[0]["insCode_C"])
    logger.info(res)