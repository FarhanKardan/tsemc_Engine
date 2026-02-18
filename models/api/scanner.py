from __future__ import annotations

from typing import Any, List, Optional

from pydantic import BaseModel, Field

from strategy_framework.strategy_type import StrategyType


class ScanFilterModel(BaseModel):
    field: str = Field(..., description="Opportunity field name to filter on (e.g. max_profit_percent)")
    op: str = Field(..., description="One of: gte, lte, eq, in")
    value: Any = Field(..., description="Threshold / value")


class ScanSortModel(BaseModel):
    field: str = Field(..., description="Opportunity field name to sort on")
    desc: bool = True
    nulls_last: bool = True


class ScanRequestModel(BaseModel):
    symbol: str
    strategy_type: StrategyType
    expiry_date: Optional[str] = Field(
        default=None,
        description="Optional expiry in YYYYMMDD. When omitted, the scan runs over all expiries for the symbol; "
        "results are aggregated and then filters, sort, and top_n are applied on the combined list.",
    )

    # post-processing
    filters: List[ScanFilterModel] = Field(default_factory=list)
    sort: Optional[List[ScanSortModel]] = None
    top_n: Optional[int] = Field(
        default=None,
        description="Max number of opportunities to return. If not set, all matching records are returned.",
    )

    # strategy runtime config
    min_required_volume: int = 1
    day_count: int = 365


