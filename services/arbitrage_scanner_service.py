from datetime import datetime
from typing import Any, Dict, List, Optional, Set

import aiohttp

from adapters.tsetmc.strategy_inputs import (
    map_expiry_slice,
    remaining_days_from_overview,
    resolve_underlying_price,
)
from core.app_config_store import get_effective_app_config
from core.app_config_utils import (
    get_arb_underlyings_outside_allowed,
    get_commission_rates_pct_for_symbol,
    get_effective_arb_underlyings,
)
from core.custom_logger import get_logger
from core.redis_client import get_redis_client
from services.arb_opportunity_mapper import (
    map_fetcher_chain_to_tsetmc_expiry,
    opportunity_to_legacy_arb_payload,
    pick_best_long_box_opportunity,
)
from services.arb_opportunity_sink import dispatch_opportunity, resolve_arb_sink_config
from services.option_chain_service import OptionChainFetcher
from services.tsetmc_service import TsetmcService
from solon_strategy.interface import StrategyConfig, StrategyContext
from solon_strategy.models import Opportunity
from solon_strategy.strategies.box import LongBoxStrategy
from utils.data_aggregator import DataAggregator
from utils.instrument_utils import is_expiry_expired

logger = get_logger()


def _overview_items_to_lookup(overview_data: Dict[str, Any]) -> Dict[str, Any]:
    items = overview_data.get("instrumentOptMarketWatch") or []
    if not isinstance(items, list):
        return {}
    return {str(i): item for i, item in enumerate(items) if isinstance(item, dict)}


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
            overview_lookup = _overview_items_to_lookup(overview_data)
            raw_items = overview_data.get("instrumentOptMarketWatch", [])
            grouped_data = self.aggregator.group_data(raw_items)

            timeout = aiohttp.ClientTimeout(total=30.0)
            async with aiohttp.ClientSession(timeout=timeout) as webhook_session:
                for symbol in self.symbols:
                    await self._process_symbol(
                        symbol, grouped_data, overview_lookup, webhook_session
                    )

        except Exception as e:
            logger.exception(f"Arbitrage Scan Failed: {e}")

    async def _process_symbol(
        self,
        symbol: str,
        grouped_data: Dict[str, Any],
        overview_lookup: Dict[str, Any],
        webhook_session: aiohttp.ClientSession,
    ):
        if symbol not in grouped_data:
            return

        expiries = grouped_data[symbol]
        for expiry in expiries.keys():
            chain_items = expiries.get(expiry) or []
            end_date = None
            if isinstance(chain_items, list):
                for item in chain_items:
                    if isinstance(item, dict) and item.get("endDate"):
                        end_date = str(item["endDate"])
                        break
            if end_date and is_expiry_expired(
                expiry_yyyymmdd=end_date,
                overview_items=chain_items if isinstance(chain_items, list) else None,
                symbol=symbol,
            ):
                continue
            try:
                await self._analyze_expiry(
                    symbol, expiry, overview_lookup, webhook_session
                )
            except Exception as e:
                logger.error(f"Error scanning {symbol} {expiry}: {e}")

    async def _analyze_expiry(
        self,
        symbol: str,
        expiry: str,
        overview_lookup: Dict[str, Any],
        webhook_session: aiohttp.ClientSession,
    ):
        chain_data = await self.fetcher.get_option_chain(symbol, expiry)
        if not chain_data or not chain_data.get("strikes"):
            return

        tsetmc_expiry = map_fetcher_chain_to_tsetmc_expiry(chain_data)
        expiry_slice = map_expiry_slice(tsetmc_expiry)

        s0 = resolve_underlying_price(
            symbol=symbol,
            underlying_snapshot=None,
            overview=overview_lookup,
        )
        if s0 is None:
            return

        remaining_days = remaining_days_from_overview(
            symbol=symbol,
            expiry_date=expiry,
            overview=overview_lookup,
        )

        app_config = get_effective_app_config(redact_secrets=False)
        rates = get_commission_rates_pct_for_symbol(app_config or {}, symbol=symbol)
        config = StrategyConfig(
            min_required_volume=1,
            commission_rates_pct=dict(rates),
        )
        ctx = StrategyContext(
            underlying_asset=symbol,
            expiry_date=expiry,
            remaining_days_to_expiry=remaining_days,
            underlying_price=float(s0),
        )

        opportunities = self.strategy.find_opportunities(
            ctx=ctx,
            expiry=expiry_slice,
            config=config,
        )
        best_opp = pick_best_long_box_opportunity(opportunities)
        if best_opp is not None:
            await self._handle_opportunity(best_opp, symbol, webhook_session)

    async def _handle_opportunity(
        self,
        opp: Opportunity,
        symbol: str,
        webhook_session: aiohttp.ClientSession,
    ):
        strikes = sorted(float(x) for x in (opp.strike_prices or [])[:2])
        if len(strikes) < 2:
            return
        k1, k2 = strikes[0], strikes[1]
        opp_id = f"{symbol}:{opp.expiry_date}:{k1}:{k2}"
        redis_key = f"sent_opp:{opp_id}"

        already_sent = False
        if self.redis_client:
            already_sent = self.redis_client.exists(redis_key)

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        profit_display = opp.max_profit
        if profit_display != "inf":
            try:
                profit_display = f"{float(profit_display):,.0f}"
            except (TypeError, ValueError):
                profit_display = str(profit_display)
        logger.info(
            f"FOUND OPP: {symbol} {opp.expiry_date} | Profit: {profit_display} | Sent: {already_sent}"
        )

        opp_dict = opportunity_to_legacy_arb_payload(
            opp, symbol=symbol, timestamp=timestamp
        )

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
