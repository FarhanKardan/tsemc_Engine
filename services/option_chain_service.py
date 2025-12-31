
import asyncio
import logging
from typing import Dict, List, Any, Optional
from clients.tsetmc_client import TsetmcClient
from utils.data_aggregator import DataAggregator
from core.decorators import require_allowed_symbol_name

logger = logging.getLogger(__name__)

class OptionChainFetcher:
    def __init__(self, client: Optional[TsetmcClient] = None):
        self.client = client or TsetmcClient()
        self.aggregator = DataAggregator()

    @require_allowed_symbol_name()
    async def get_option_chain(self, symbol_name: str, expiry_date: str) -> Dict[str, Any]:
        """
        Builds a complete option chain for a given symbol and expiry.
        
        Returns:
            {
                "symbol": "اهرم",
                "expiry": "1404/09/26",
                "strikes": {
                    "18000": {
                        "call": { ...orderbook... },
                        "put": { ...orderbook... },
                        "ids": {"call": "...", "put": "..."}
                    },
                    ...
                }
            }
        """
        # 1. Get Overview to find all strikes for this symbol/expiry
        overview_data = await self.client.get_overview()
        raw_items = overview_data.get("instrumentOptMarketWatch", [])
        
        # 2. Group data to find relevant items
        grouped = self.aggregator.group_data(raw_items)
        chain_items = grouped.get(symbol_name, {}).get(expiry_date, [])
        
        if not chain_items:
            logger.warning(f"No items found for {symbol_name} expiring on {expiry_date}")
            return {}

        # 3. Prepare tasks to fetch orderbooks for all strikes
        tasks = []
        strike_map = {} # Maps index in tasks to strike price and type

        for item in chain_items:
            # Extract strike price from description
            # Desc format: "Type Symbol-Strike-Expiry" -> "اختيارف اهرم-18000-1404/09/26"
            desc = item.get("lVal30_P") or item.get("lVal30_C")
            if not desc: 
                continue
                
            try:
                parts = desc.split("-")
                # Strike is usually the middle part (index 1) if split by '-' has 3 parts
                # But sometimes description can be tricky. Let's assume standard format.
                if len(parts) >= 3:
                    strike_price = parts[1]
                else:
                    continue
            except:
                continue

            # We need both Call and Put IDs
            call_id = item.get("insCode_C")
            put_id = item.get("insCode_P")
            
            # Initialize structure for this strike if not exists
            if strike_price not in strike_map:
                strike_map[strike_price] = {
                    "ids": {"call": call_id, "put": put_id},
                    "call_task_idx": None,
                    "put_task_idx": None
                }

            # Queue Call Fetch
            if call_id:
                tasks.append(self.client.get_orderbook(call_id))
                strike_map[strike_price]["call_task_idx"] = len(tasks) - 1
            
            # Queue Put Fetch
            if put_id:
                tasks.append(self.client.get_orderbook(put_id))
                strike_map[strike_price]["put_task_idx"] = len(tasks) - 1

        # 4. Fetch all orderbooks in parallel
        logger.info(f"Fetching {len(tasks)} orderbooks for {symbol_name} chain...")
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # 5. Assemble the final structure
        final_strikes = {}
        
        for strike, info in strike_map.items():
            call_res = None
            put_res = None
            
            if info["call_task_idx"] is not None:
                res = results[info["call_task_idx"]]
                if not isinstance(res, Exception):
                    call_res = self._simplify_orderbook(res)
            
            if info["put_task_idx"] is not None:
                res = results[info["put_task_idx"]]
                if not isinstance(res, Exception):
                    put_res = self._simplify_orderbook(res)
            
            final_strikes[strike] = {
                "call": call_res,
                "put": put_res,
                "ids": info["ids"]
            }

        return {
            "symbol": symbol_name,
            "expiry": expiry_date,
            "strikes": final_strikes
        }

    def _simplify_orderbook(self, raw_ob: dict) -> dict:
        """Extracts just the top of the book (Best Bid/Ask) for cleaner output."""
        if not raw_ob or "bestLimits" not in raw_ob or not raw_ob["bestLimits"]:
            return {"best_bid": 0, "best_ask": 0, "bid_vol": 0, "ask_vol": 0}
        
        top_row = raw_ob["bestLimits"][0]
        return {
            "best_bid": top_row.get("pMeDem", 0), # Buyer Price
            "bid_vol": top_row.get("qTitMeDem", 0),
            "best_ask": top_row.get("pMeOf", 0),  # Seller Price
            "ask_vol": top_row.get("qTitMeOf", 0)
        }

