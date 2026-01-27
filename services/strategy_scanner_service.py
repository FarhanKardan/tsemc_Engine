from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence

from core.app_config_loader import load_app_config
from core.redis_client import get_value_json
from services.tsetmc_service import TsetmcService
from strategy_framework.default_registry import build_default_registry
from strategy_framework.interface import StrategyConfig
from strategy_framework.models import Opportunity
from strategy_framework.scanner import FilterRule, SortRule, scan_symbol_with_registry
from strategy_framework.strategy_type import StrategyType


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
    - Iterates (symbol, expiry) for that symbol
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

        cfg = req.strategy_config or StrategyConfig()

        return scan_symbol_with_registry(
            registry=self.registry.all(),
            strategy_type=req.strategy_type,
            symbol=req.symbol,
            optionchain_by_symbol=optionchain_by_symbol,
            overview=overview,
            underlying_snapshot=underlying,
            strategy_config=cfg,
            app_config=app_config,
            expiry_date=req.expiry_date,
            filters=req.filters,
            sort=req.sort,
            top_n=req.top_n,
        )


