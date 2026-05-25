import aiohttp
from fastapi import HTTPException
from yarl import URL
import asyncio
import json
from typing import Optional
from core.custom_logger import get_logger
from core.http_concurrency import resolve_max_concurrent_http
from services.tsetmc_http_metrics import record_tsetmc_http_event

logger = get_logger()


class TsetmcClient:
    BASE_URL = "http://cdn.tsetmc.com"

    def __init__(self):
        self._session: Optional[aiohttp.ClientSession] = None
        self._semaphore: Optional[asyncio.Semaphore] = None
        self._semaphore_limit: Optional[int] = None

    def _ensure_semaphore(self) -> asyncio.Semaphore:
        limit, _ = resolve_max_concurrent_http()
        if self._semaphore is None or self._semaphore_limit != limit:
            self._semaphore = asyncio.Semaphore(limit)
            self._semaphore_limit = limit
        return self._semaphore

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=60)
            self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session

    async def close(self) -> None:
        if self._session is not None and not self._session.closed:
            await self._session.close()
        self._session = None

    async def fetch_data(
        self,
        endpoint: str,
        params: dict = None,
        operation: str = "unknown",
    ) -> dict:
        url = f"{self.BASE_URL}/{endpoint}"
        request_url = str(URL(url).with_query(params)) if params else url
        status_code = 0
        try:
            session = await self._get_session()
            sem = self._ensure_semaphore()
            async with sem:
                async with session.get(url, params=params) as response:
                    status_code = response.status
                    if response.status != 200:
                        logger.error(f"Failed to fetch data from {url}, status code: {response.status}")
                        logger.info(f"Response text: {await response.text()}")
                        raise HTTPException(status_code=response.status, detail="Error fetching data from Tsetmc")
                    raw = await response.read()
                    try:
                        text = raw.decode("utf-8")
                    except Exception:
                        text = raw.decode("utf-8", errors="replace")

                    data = json.loads(text)
                    return data
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error in fetch_data: {e}")
        finally:
            record_tsetmc_http_event(operation, status_code, request_url)

    async def get_overview(self) -> dict:
        try:
            res1, res2, res3 = await asyncio.gather(
                self.fetch_data(
                    "api/Instrument/GetInstrumentOptionMarketWatch/0",
                    operation="get_overview",
                ),
                self.fetch_data(
                    "api/Instrument/GetInstrumentOptionMarketWatch/1",
                    operation="get_overview",
                ),
                self.fetch_data(
                    "api/Instrument/GetInstrumentOptionMarketWatch/2",
                    operation="get_overview",
                ),
            )

            final_list = []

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
            return {"instrumentOptMarketWatch": []}

    async def get_orderbook(self, stock_id: str) -> dict:
        try:
            res = await self.fetch_data(
                f"api/BestLimits/{stock_id}",
                operation="get_orderbook",
            )
            return res
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error in get_orderbook: {e}")
            return None

    async def search_underlying(self, instrument: str) -> dict:
        try:
            res = await self.fetch_data(
                f"api/Instrument/GetInstrumentSearch/{instrument}",
                operation="search_underlying",
            )
            if res and "instrumentSearch" in res:
                return res["instrumentSearch"][0] if len(res["instrumentSearch"]) > 0 else {}
            return {}
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error in search_underlying: {e}")
            return {}

    async def fetch_underlying(self, insCode: str) -> dict:
        try:
            res = await self.fetch_data(
                f"api/ClosingPrice/GetClosingPriceInfo/{insCode}",
                operation="fetch_underlying",
            )
            if res and "closingPriceInfo" in res:
                return res["closingPriceInfo"]
            return {}
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error in fetch_underlying: {e}")
            return {}
