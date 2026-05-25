import aiohttp
from fastapi import HTTPException
from yarl import URL
import asyncio
import itertools
import json
from typing import Dict, Optional, Tuple, Union
from core.custom_logger import get_logger
from core.egress_config import resolve_egress_ips
from core.http_concurrency import resolve_max_concurrent_http
from core.tsetmc_http_timeout import resolve_tsetmc_request_timeout_seconds
from services.tsetmc_http_metrics import record_tsetmc_http_event

logger = get_logger()

class TsetmcClient:
    BASE_URL = "http://cdn.tsetmc.com"

    def __init__(self):
        self._session: Optional[aiohttp.ClientSession] = None
        self._egress_sessions: Dict[str, aiohttp.ClientSession] = {}
        self._egress_ips_cache: Tuple[str, ...] = ()
        self._egress_cycle: Optional[itertools.cycle] = None
        self._semaphore: Optional[asyncio.Semaphore] = None
        self._semaphore_limit: Optional[int] = None
        self._semaphore_loop_id: Optional[int] = None
        self._session_loop_id: Optional[int] = None
        self._bound_loop_id: Optional[int] = None
        self._timeout_seconds: Optional[float] = None

    @staticmethod
    def _running_loop_id() -> Optional[int]:
        try:
            return id(asyncio.get_running_loop())
        except RuntimeError:
            return None

    def _reset_async_state_if_loop_changed(self) -> None:
        """Drop aiohttp/asyncio primitives bound to a prior (closed) event loop."""
        try:
            current_loop_id = id(asyncio.get_running_loop())
        except RuntimeError:
            return
        if self._bound_loop_id == current_loop_id:
            return
        self._session = None
        self._session_loop_id = None
        self._egress_sessions.clear()
        self._semaphore = None
        self._semaphore_limit = None
        self._semaphore_loop_id = None
        self._bound_loop_id = current_loop_id
        self._timeout_seconds = None

    def _client_timeout(self) -> aiohttp.ClientTimeout:
        seconds, _ = resolve_tsetmc_request_timeout_seconds()
        return aiohttp.ClientTimeout(total=seconds)

    async def _ensure_timeout_sessions(self) -> float:
        """Close cached sessions when configured timeout changes."""
        seconds, _ = resolve_tsetmc_request_timeout_seconds()
        if self._timeout_seconds == seconds:
            return seconds
        if self._session is not None and not self._session.closed:
            await self._session.close()
        self._session = None
        self._session_loop_id = None
        await self._close_sessions_dict(self._egress_sessions)
        self._egress_sessions.clear()
        self._timeout_seconds = seconds
        return seconds

    def _ensure_semaphore(self) -> asyncio.Semaphore:
        self._reset_async_state_if_loop_changed()
        loop_id = self._running_loop_id()
        limit, _ = resolve_max_concurrent_http()
        if (
            self._semaphore is None
            or self._semaphore_limit != limit
            or self._semaphore_loop_id != loop_id
        ):
            self._semaphore = asyncio.Semaphore(limit)
            self._semaphore_limit = limit
            self._semaphore_loop_id = loop_id
        return self._semaphore

    async def _close_sessions_dict(self, sessions: Dict[str, aiohttp.ClientSession]) -> None:
        for sess in sessions.values():
            if sess is not None and not sess.closed:
                await sess.close()

    async def _sync_egress_pool(self, ips: list[str]) -> None:
        key = tuple(ips)
        if key == self._egress_ips_cache:
            return
        self._egress_ips_cache = key
        self._egress_cycle = itertools.cycle(ips) if ips else None
        stale = set(self._egress_sessions.keys()) - set(ips)
        for ip in stale:
            sess = self._egress_sessions.pop(ip, None)
            if sess is not None and not sess.closed:
                await sess.close()

    async def _get_default_session(self) -> aiohttp.ClientSession:
        await self._ensure_timeout_sessions()
        loop_id = self._running_loop_id()
        if (
            self._session is None
            or self._session.closed
            or self._session_loop_id != loop_id
        ):
            if self._session is not None and not self._session.closed:
                await self._session.close()
            self._session = aiohttp.ClientSession(timeout=self._client_timeout())
            self._session_loop_id = loop_id
        return self._session

    async def _get_egress_session(self, ip: str) -> aiohttp.ClientSession:
        await self._ensure_timeout_sessions()
        sess = self._egress_sessions.get(ip)
        if sess is None or sess.closed:
            connector = aiohttp.TCPConnector(local_addr=(ip, 0))
            sess = aiohttp.ClientSession(
                timeout=self._client_timeout(),
                connector=connector,
            )
            self._egress_sessions[ip] = sess
        return sess

    def _next_egress_ip(self) -> Optional[str]:
        if self._egress_cycle is None:
            return None
        return next(self._egress_cycle)

    async def _request_with_session(
        self,
        session: aiohttp.ClientSession,
        url: str,
        params: dict | None,
    ) -> Tuple[int, dict, str]:
        async with session.get(url, params=params) as response:
            status_code = response.status
            if response.status != 200:
                logger.error(
                    "Failed to fetch data from %s, status code: %s",
                    url,
                    response.status,
                )
                logger.info("Response text: %s", await response.text())
                raise HTTPException(
                    status_code=response.status,
                    detail="Error fetching data from Tsetmc",
                )
            raw = await response.read()
            try:
                text = raw.decode("utf-8")
            except Exception:
                text = raw.decode("utf-8", errors="replace")
            return status_code, json.loads(text), text

    async def close(self) -> None:
        if self._session is not None and not self._session.closed:
            await self._session.close()
        self._session = None
        await self._close_sessions_dict(self._egress_sessions)
        self._egress_sessions.clear()
        self._egress_ips_cache = ()
        self._egress_cycle = None
        self._semaphore = None
        self._semaphore_limit = None
        self._semaphore_loop_id = None
        self._session_loop_id = None
        self._bound_loop_id = None
        self._timeout_seconds = None

    async def fetch_data(
        self,
        endpoint: str,
        params: dict = None,
        operation: str = "unknown",
        *,
        include_raw_body: bool = False,
    ) -> Union[dict, Tuple[Optional[dict], Optional[str], int]]:
        url = f"{self.BASE_URL}/{endpoint}"
        request_url = str(URL(url).with_query(params)) if params else url
        status_code = 0
        egress_ip: Optional[str] = None
        bind_fallback = False
        raw_text: Optional[str] = None

        ips, _, _ = resolve_egress_ips()
        await self._sync_egress_pool(ips)

        try:
            self._reset_async_state_if_loop_changed()
            sem = self._ensure_semaphore()
            async with sem:
                if ips:
                    egress_ip = self._next_egress_ip()
                    try:
                        session = await self._get_egress_session(egress_ip)
                        status_code, data, raw_text = await self._request_with_session(
                            session, url, params
                        )
                        if include_raw_body:
                            return data, raw_text, status_code
                        return data
                    except (OSError, aiohttp.ClientError) as bind_err:
                        logger.warning(
                            "egress bind/request failed for %s: %s; falling back to default session",
                            egress_ip,
                            bind_err,
                        )
                        bind_fallback = True
                        egress_ip = None

                session = await self._get_default_session()
                status_code, data, raw_text = await self._request_with_session(
                    session, url, params
                )
                if include_raw_body:
                    return data, raw_text, status_code
                return data
        except HTTPException as exc:
            status_code = exc.status_code
            if include_raw_body:
                return None, None, status_code
            raise
        except Exception as e:
            logger.error("Error in fetch_data: %s", e)
            if include_raw_body:
                return None, None, status_code
        finally:
            record_tsetmc_http_event(
                operation,
                status_code,
                request_url,
                egress_ip=egress_ip,
                bind_fallback=bind_fallback,
            )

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

    async def get_orderbook(self, stock_id: str, *, include_raw: bool = False):
        try:
            if include_raw:
                res, raw_text, http_status = await self.fetch_data(
                    f"api/BestLimits/{stock_id}",
                    operation="get_orderbook",
                    include_raw_body=True,
                )
                return res, raw_text, http_status
            res = await self.fetch_data(
                f"api/BestLimits/{stock_id}",
                operation="get_orderbook",
            )
            return res
        except HTTPException as exc:
            if include_raw:
                return None, None, exc.status_code
            raise
        except Exception as e:
            logger.error(f"Error in get_orderbook: {e}")
            return (None, None, 0) if include_raw else None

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
