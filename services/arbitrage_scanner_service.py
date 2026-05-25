from datetime import datetime
from typing import List, Dict, Any, Set

import aiohttp

from core.app_config_utils import (
    get_effective_arb_underlyings,
    get_arb_underlyings_outside_allowed,
)
from core.custom_logger import get_logger
from core.redis_client import get_redis_client
from services.tsetmc_service import TsetmcService
from services.option_chain_service import OptionChainFetcher
from services.arb_opportunity_sink import dispatch_opportunity, resolve_arb_sink_config
from strategies.long_box import LongBoxStrategy, LongBoxOpportunity
from utils.data_aggregator import DataAggregator

logger = get_logger()


class ArbitrageScannerService:
    def __init__(self, symbols: List[str] = None):
        self.symbols = symbols or self._load_symbols_from_config()

        self.tsetmc_service = TsetmcService(singleton=True)
        self.client = self.tsetmc_service.client
        self.fetcher = OptionChainFetcher()
        self.strategy = LongBoxStrategy()
        self.aggregator = DataAggregator()
        self.redis_client = get_redis_client()
        self._sink_config = resolve_arb_sink_config()
        self._sink_missing_logged = False
        self._warned_outside_allowed: Set[str] = set()

    def _load_symbols_from_config(self) -> List[str]:
        return get_effective_arb_underlyings()

    def _warn_arb_symbols_outside_allowed(self) -> None:
        for symbol in get_arb_underlyings_outside_allowed():
            if symbol not in self._warned_outside_allowed:
                logger.warning(
                    "arb_underlyings symbol %r is not in allowed_stocks for this node; skipping",
                    symbol,
                )
                self._warned_outside_allowed.add(symbol)

    async def scan(self):
        logger.info("Starting Arbitrage Scan Task")
        self._sink_config = resolve_arb_sink_config()
        self._sink_missing_logged = False
        self._warn_arb_symbols_outside_allowed()
        if not self.symbols:
            logger.info(
                "arb_underlyings empty or none intersect allowed_stocks; skipping scan"
            )
            return
        try:
            logger.info("Fetching Market Overview for Scan...")
            overview_data = await self.client.get_overview()
            raw_items = overview_data.get("instrumentOptMarketWatch", [])
            grouped_data = self.aggregator.group_data(raw_items)

            timeout = aiohttp.ClientTimeout(total=30.0)
            async with aiohttp.ClientSession(timeout=timeout) as webhook_session:
                for symbol in self.symbols:
                    await self._process_symbol(symbol, grouped_data, webhook_session)

        except Exception as e:
            logger.exception(f"Arbitrage Scan Failed: {e}")

    async def _process_symbol(
        self, symbol: str, grouped_data: Dict[str, Any], webhook_session: aiohttp.ClientSession
    ):
        if symbol not in grouped_data:
            return

        expiries = grouped_data[symbol]
        for expiry in expiries.keys():
            try:
                await self._analyze_expiry(symbol, expiry, webhook_session)
            except Exception as e:
                logger.error(f"Error scanning {symbol} {expiry}: {e}")

    async def _analyze_expiry(
        self, symbol: str, expiry: str, webhook_session: aiohttp.ClientSession
    ):
        chain_data = await self.fetcher.get_option_chain(symbol, expiry)

        strategy_input = {expiry: {}}
        for strike, data in chain_data["strikes"].items():
            strategy_input[expiry][strike] = {
                "Call_ob": {
                    "bestLimits": [{
                        "pMeDem": data["call"].get("best_bid"),
                        "qTitMeDem": data["call"].get("bid_vol"),
                        "pMeOf": data["call"].get("best_ask"),
                        "qTitMeOf": data["call"].get("ask_vol"),
                    }]
                },
                "Put_ob": {
                    "bestLimits": [{
                        "pMeDem": data["put"].get("best_bid"),
                        "qTitMeDem": data["put"].get("bid_vol"),
                        "pMeOf": data["put"].get("best_ask"),
                        "qTitMeOf": data["put"].get("ask_vol"),
                    }]
                },
            }

        best_opp = self.strategy.find_best_opportunity(strategy_input, min_required_volume=1)

        if best_opp and best_opp.profit > 0:
            await self._handle_opportunity(best_opp, symbol, webhook_session)

    async def _handle_opportunity(
        self, opp: LongBoxOpportunity, symbol: str, webhook_session: aiohttp.ClientSession
    ):
        opp_id = f"{symbol}:{opp.expiry}:{opp.strike_low}:{opp.strike_high}"
        redis_key = f"sent_opp:{opp_id}"

        already_sent = False
        if self.redis_client:
            already_sent = self.redis_client.exists(redis_key)

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        logger.info(
            f"FOUND OPP: {symbol} {opp.expiry} | Profit: {opp.profit:,.0f} "
            f"({opp.profit_percent:.2f}%) | Sent: {already_sent}"
        )

        opp_dict = {
            "Timestamp": timestamp,
            "Symbol": symbol,
            "Expiry": opp.expiry,
            "Strike_Low": opp.strike_low,
            "Strike_High": opp.strike_high,
            "Profit": opp.profit,
            "Profit_Percent": opp.profit_percent,
            "Cost": opp.cost,
            "Spread_Value": opp.spread_value,
            "Max_Contracts": opp.max_contracts,
            "Buy_Call_Price": opp.buy_call_price,
            "Buy_Call_Vol": opp.buy_call_vol,
            "Buy_Put_Price": opp.buy_put_price,
            "Buy_Put_Vol": opp.buy_put_vol,
            "Sell_Call_Price": opp.sell_call_price,
            "Sell_Call_Vol": opp.sell_call_vol,
            "Sell_Put_Price": opp.sell_put_price,
            "Sell_Put_Vol": opp.sell_put_vol,
        }

        if already_sent:
            logger.info(f"Skipping dispatch for {opp_id} (already sent recently)")
            return

        cfg = self._sink_config
        if not cfg.post_enabled and not cfg.file_enabled:
            if not self._sink_missing_logged:
                logger.warning(
                    "READER_WEBHOOK_URL or READER_WEBHOOK_BEARER_SECRET not set and "
                    "ARB_MIRROR_TO_LOGS is false; cannot dispatch opportunity"
                )
                self._sink_missing_logged = True
            return

        try:
            ok = await dispatch_opportunity(
                opp_dict,
                session=webhook_session,
                config=cfg,
            )
            if ok and cfg.post_enabled and self.redis_client:
                self.redis_client.set(redis_key, "1", ex=1800)
            elif ok and cfg.file_enabled and not cfg.post_enabled and self.redis_client:
                self.redis_client.set(redis_key, "1", ex=1800)
        except Exception as e:
            logger.error(f"Arb opportunity dispatch error: {e}")
