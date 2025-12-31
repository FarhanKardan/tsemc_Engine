import aiohttp
from fastapi import HTTPException
from datetime import datetime, timedelta
import time
from typing import Tuple
import asyncio
import json
from core.custom_logger import get_logger

logger=get_logger()

class TsetmcClient:
    BASE_URL = "http://cdn.tsetmc.com"

    def __init__(self):
        pass

    async def fetch_data(self, endpoint: str, params: dict = None) -> dict:
        url = f"{self.BASE_URL}/{endpoint}"
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, params=params) as response:
                    if response.status != 200:
                        logger.error(f"Failed to fetch data from {url}, status code: {response.status}")
                        logger.info(f"Response text: {await response.text()}")
                        raise HTTPException(status_code=response.status, detail="Error fetching data from Tsetmc")
                    # Read raw bytes and decode as UTF-8 to ensure correct decoding
                    raw = await response.read()
                    try:
                        text = raw.decode("utf-8")
                    except Exception:
                        # Fallback: replace invalid bytes to avoid raising
                        text = raw.decode("utf-8", errors="replace")
                    
                    #logger.info(f"Response text: {await response.text()}")
                    data = json.loads(text)
                    return data
        except Exception as e:
            logger.error(f"Error in fetch_data: {e}")
            #raise HTTPException(status_code=500, detail="Internal Server Error")
    

    async def get_overview(self) -> dict:
        #https://cdn.tsetmc.com/api/Instrument/GetInstrumentOptionMarketWatch/1
        try:
            res1, res2,res3 = await asyncio.gather(
                self.fetch_data("api/Instrument/GetInstrumentOptionMarketWatch/0"),
                self.fetch_data("api/Instrument/GetInstrumentOptionMarketWatch/1"),
                self.fetch_data("api/Instrument/GetInstrumentOptionMarketWatch/2"),
            )

            final_list=[]

            if res1:
                final_list.extend(res1.get("instrumentOptMarketWatch", []) or [])
            elif res2:
                final_list.extend(res2.get("instrumentOptMarketWatch", []) or [])
            elif res3:
                final_list.extend(res3.get("instrumentOptMarketWatch", []) or [])
            
            return {"instrumentOptMarketWatch": final_list}


        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error in get_overview: {e}")
            #raise HTTPException(status_code=500, detail="Internal Server Error")
            return {"instrumentOptMarketWatch": []}

    async def get_orderbook(self, stock_id: str) -> dict:
        #https://cdn.tsetmc.com/api/BestLimits/44743274118027120
        try:
            res= await self.fetch_data(f"api/BestLimits/{stock_id}")
            return res
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error in get_orderbook: {e}")
            #raise HTTPException(status_code=500, detail="Internal Server Error")
            return None
    
    async def search_underlying(self, instrument: str) -> dict:
        # https://cdn.tsetmc.com/api/Instrument/SearchUnderlying?instrument=اهرم

        try:
            res= await self.fetch_data("api/Instrument/SearchUnderlying", {"instrument": instrument})
            if "instrumentSearch" in res:
                return res["instrumentSearch"][0] if len(res["instrumentSearch"]) > 0 else {}
            return {}
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error in search_underlying: {e}")
            #raise HTTPException(status_code=500, detail="Internal Server Error")
            return {}
    
    async def fetch_underlying(self, insCode: str) -> dict:
        # https://cdn.tsetmc.com/api/ClosingPrice/GetClosingPriceInfo/17914401175772326

        try:
            res= await self.fetch_data(f"api/ClosingPrice/GetClosingPriceInfo/{insCode}")
            if "closingPriceInfo" in res:
                return res["closingPriceInfo"]
            return {}
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error in search_underlying: {e}")
            #raise HTTPException(status_code=500, detail="Internal Server Error")
            return {}

    # async def get_stock_info(self, stock_id: str) -> dict:
    #     cache_key = f"stock_info:{stock_id}"
    #     cached_data = self.redis_client.get(cache_key)
    #     if cached_data:
    #         return json.loads(cached_data)

    #     endpoint = "api/StockInfo"
    #     params = {"id": stock_id}
    #     data = await self.fetch_data(endpoint, params)

    #     self.redis_client.set(cache_key, json.dumps(data), ex=3600)  # Cache for 1 hour
    #     return data
