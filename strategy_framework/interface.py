from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Protocol

from strategy_framework.models import Opportunity
from strategy_framework.strategy_type import StrategyType
from strategy_framework.types import LatestOptionChainExpirySlice


@dataclass(frozen=True)
class StrategyConfig:
    min_required_volume: int = 1
    day_count: int = 365
    # Optional commission rates (percent units), typically injected by the scanner.
    # Example: 0.00125 means 0.00125%.
    commission_rates_pct: Optional[Dict[str, Optional[float]]] = None


@dataclass(frozen=True)
class StrategyContext:
    """
    Scanner-resolved context for a (symbol, expiry) slice.
    """

    underlying_asset: str
    expiry_date: str
    remaining_days_to_expiry: Optional[int]
    underlying_price: float


class Strategy(Protocol):
    type: StrategyType

    def find_opportunities(
        self,
        *,
        ctx: StrategyContext,
        strikes: LatestOptionChainExpirySlice,
        config: StrategyConfig,
    ) -> List[Opportunity]:
        """
        Return ALL opportunities for the given (symbol, expiry) slice.
        Filtering/sorting/top-N is done by the scanner.
        """
        ...


