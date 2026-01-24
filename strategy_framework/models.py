from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field

from strategy_framework.strategy_type import StrategyType
from strategy_framework.types import ExecutionPriceType, InstrumentType, NumberOrInf, Side


class OrderbookSource(BaseModel):
    insCode: Optional[str] = None
    last_update_timestamp: Optional[int] = None
    last_update_datetime: Optional[str] = None


class ExecutionLeg(BaseModel):
    """
    Per-leg execution summary (this is what we output in Opportunity.orderbook[]).
    """

    leg_type: InstrumentType
    side: Side
    strike: Optional[float] = None
    contract_name: Optional[str] = None

    execution_price_type: ExecutionPriceType
    execution_price: float
    execution_volume: int

    source: OrderbookSource = Field(default_factory=OrderbookSource)

    # Per-leg margin contribution (BUY/UNDERLYING=0, SELL option legs computed).
    margin: Optional[float] = None


class Opportunity(BaseModel):
    """
    Unified Opportunity output model (aligns with docs/OPPORTUNITY_SCHEMA.md).
    """

    strategy_type: StrategyType
    timestamp: Optional[str] = None

    underlying_asset: str
    underlying_price: float

    max_profit: NumberOrInf
    max_profit_percent: Optional[NumberOrInf] = None
    max_loss: NumberOrInf
    max_loss_percent: Optional[NumberOrInf] = None

    ytm: Optional[NumberOrInf] = None
    annualized_yield: Optional[NumberOrInf] = None

    contract_names: list[str] = Field(default_factory=list)
    orderbook: list[ExecutionLeg] = Field(default_factory=list)
    strike_prices: list[float] = Field(default_factory=list)

    remaining_days_to_expiry: Optional[int] = None
    expiry_date: str

    margin: Optional[float] = None
    # Total margin for opening the opportunity at `max_contracts` size (when known).
    # When margin is per-1-contract, margin_total = margin * max_contracts.
    margin_total: Optional[float] = None
    RiskReward: Optional[NumberOrInf] = None

    # Debug / computation helpers (optional)
    net_debit: Optional[float] = None
    net_credit: Optional[float] = None
    break_even: Optional[float] = None
    break_even_lower: Optional[float] = None
    break_even_upper: Optional[float] = None
    max_contracts: Optional[int] = None
    notes: Optional[str] = None


def inf() -> str:
    """
    Use a JSON-safe infinity representation.
    We intentionally represent unbounded values as the string 'inf'.
    """

    return "inf"


def safe_rr(max_profit: NumberOrInf, max_loss: NumberOrInf) -> Optional[NumberOrInf]:
    """
    Computes RiskReward when meaningful.
    - If max_loss == 0 and max_profit > 0 => inf
    - If max_loss is inf => 0
    - If max_profit is inf and max_loss finite => inf
    """

    if max_loss == "inf":
        return 0.0
    if max_profit == "inf":
        return "inf"
    try:
        ml = float(max_loss)
        mp = float(max_profit)
    except Exception:
        return None
    if ml <= 0:
        return "inf" if mp > 0 else None
    return mp / ml


