from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence

from solon_strategy.default_registry import build_default_registry
from solon_strategy.interface import StrategyConfig
from solon_strategy.models import Opportunity
from solon_strategy.scanner import FilterRule, SortRule, scan_symbol_with_registry
from solon_strategy.strategy_type import StrategyType

from adapters.tsetmc.strategy_inputs import (
    build_expiry_scan_inputs,
    resolve_underlying_inscode,
    resolve_underlying_price,
)
from core.app_config_loader import load_app_config
from core.app_config_utils import get_commission_rates_pct_for_symbol
from core.redis_client import get_value_json
from services.tsetmc_service import TsetmcService


@dataclass
class StrategyScanRequest:
    symbol: str
    strategy_type: StrategyType
    expiry_date: Optional[str] = None
    filters: Optional[Sequence[FilterRule]] = None
    sort: Optional[Sequence[SortRule]] = None
    top_n: Optional[int] = None
    strategy_config: Optional[StrategyConfig] = None


class StrategyScannerService:
    """
    Unified scanner (SCAN-001):
    - Loads optionchain + overview + underlying snapshot from Redis via TsetmcService
    - Maps TSETMC shapes to canonical ExpirySlice via adapters.tsetmc
    - Runs one selected strategy per request
    - Applies filter/sort/top-N, returns results (no merging across strategies)
    """

    def __init__(self, tsetmc_service: TsetmcService):
        self.tsetmc_service = tsetmc_service
        self.registry = build_default_registry()

    async def scan(self, req: StrategyScanRequest) -> List[Opportunity]:
        if not req.symbol:
            return []

        optionchain_by_symbol = await self.tsetmc_service.get_optionchain_by_symbol(req.symbol)
        overview = await self.tsetmc_service.get_overview()
        underlying = await self.tsetmc_service.get_underlying_overview_by_symbol(req.symbol)

        app_config = get_value_json("app_config")
        if not isinstance(app_config, dict):
            app_config = load_app_config()

        s0 = resolve_underlying_price(
            symbol=req.symbol,
            underlying_snapshot=underlying,
            overview=overview,
        )
        if s0 is None:
            return []

        expiries = build_expiry_scan_inputs(
            symbol=req.symbol,
            optionchain_by_symbol=optionchain_by_symbol,
            overview=overview,
            expiry_date=req.expiry_date,
        )
        if not expiries:
            return []

        cfg = req.strategy_config or StrategyConfig()
        rates = get_commission_rates_pct_for_symbol(app_config or {}, symbol=req.symbol)
        ua_ref = resolve_underlying_inscode(
            symbol=req.symbol,
            underlying_snapshot=underlying,
            overview=overview,
        )

        return scan_symbol_with_registry(
            registry=self.registry.all(),
            strategy_type=req.strategy_type,
            symbol=req.symbol,
            underlying_price=float(s0),
            expiries=expiries,
            strategy_config=cfg,
            commission_rates_pct=dict(rates),
            underlying_instrument_ref=ua_ref,
            filters=req.filters,
            sort=req.sort,
            top_n=req.top_n,
        )
