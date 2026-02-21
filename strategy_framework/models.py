from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Literal, Optional

# Moneyness is filled by the scanner from strategy type, underlying_price, and strike_prices.
Moneyness = Literal["DeepITM", "ITM", "ATM", "OTM", "DeepOTM"]

from pydantic import BaseModel, Field, field_serializer, model_serializer

from strategy_framework.strategy_type import StrategyType
from strategy_framework.types import ExecutionPriceType, InstrumentType, NumberOrInf, Side


def _round2(x: float) -> float:
    """
    Round to 2 decimal places using HALF_UP (finance-friendly).
    We round at serialization time (not at calculation time) to preserve internal precision.
    """

    return float(Decimal(str(float(x))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _round2_optional(x: Optional[float]) -> Optional[float]:
    if x is None:
        return None
    return _round2(float(x))


def _round2_number_or_inf(x: NumberOrInf) -> NumberOrInf:
    if x == "inf":
        return x
    return _round2(float(x))


def _round2_optional_number_or_inf(x: Optional[NumberOrInf]) -> Optional[NumberOrInf]:
    if x is None:
        return None
    return _round2_number_or_inf(x)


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

    # Per-leg commission amount (Rials, per 1 contract). Filled centrally in scanner.
    commission: Optional[float] = None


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

    contract_names: list[str] = Field(default_factory=list)
    orderbook: list[ExecutionLeg] = Field(default_factory=list)
    strike_prices: list[float] = Field(default_factory=list)

    # Derived by scanner from strategy_type, underlying_price, and strike_prices.
    moneyness: Optional[Moneyness] = None

    remaining_days_to_expiry: Optional[int] = None
    expiry_date: str

    margin: Optional[float] = None
    # Total margin for opening the opportunity at `max_contracts` size (when known).
    # When margin is per-1-contract, margin_total = margin * max_contracts.
    margin_total: Optional[float] = None
    RiskReward: Optional[NumberOrInf] = None

    # UI hint: whether user is allowed to remove margin for this strategy.
    allow_remove_margin: bool = False

    # Debug / computation helpers (optional)
    net_debit: Optional[float] = None
    net_credit: Optional[float] = None
    total_buy_commission: Optional[float] = None
    total_sell_commission: Optional[float] = None
    total_commission: Optional[float] = None
    break_even: Optional[float] = None
    break_even_lower: Optional[float] = None
    break_even_upper: Optional[float] = None
    max_contracts: Optional[int] = None

    # --- Serialization helpers: round calculated numeric fields to 2dp on JSON output ---
    @field_serializer(
        "max_profit",
        "max_loss",
        when_used="json",
    )
    def _ser_money_number_or_inf(self, v: NumberOrInf) -> NumberOrInf:
        return _round2_number_or_inf(v)

    @field_serializer(
        "max_profit_percent",
        "max_loss_percent",
        "ytm",
        "RiskReward",
        when_used="json",
    )
    def _ser_optional_number_or_inf(self, v: Optional[NumberOrInf]) -> Optional[NumberOrInf]:
        return _round2_optional_number_or_inf(v)

    @field_serializer(
        "net_debit",
        "net_credit",
        "margin",
        "margin_total",
        "total_buy_commission",
        "total_sell_commission",
        "total_commission",
        "break_even",
        "break_even_lower",
        "break_even_upper",
        when_used="json",
    )
    def _ser_optional_float(self, v: Optional[float]) -> Optional[float]:
        return _round2_optional(v)

    @field_serializer("strike_prices", when_used="json")
    def _ser_strike_prices(self, v: list[float]) -> list[float]:
        return [_round2(float(x)) for x in (v or [])]

    @model_serializer(mode="wrap", when_used="json")
    def _ser_opportunity_json(self, handler):
        """
        Customize JSON output without mutating internal values.

        Requirement:
        - LONG_BOX, SHORT_BOX, CONVERSION must NOT have break-even fields in output.
        """

        data = handler(self)
        if self.strategy_type in (StrategyType.LONG_BOX, StrategyType.SHORT_BOX, StrategyType.CONVERSION):
            # Keep keys present for UI compatibility, but force null values.
            data["break_even"] = None
            data["break_even_lower"] = None
            data["break_even_upper"] = None
        return data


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
    - If max_profit is inf and max_loss is finite => inf
    - If max_loss is inf and max_profit is finite => 0.0 (profit/inf -> 0)
    - If both are inf => inf
    """

    if max_profit == "inf" and max_loss == "inf":
        return "inf"
    if max_profit == "inf":
        return "inf"
    if max_loss == "inf":
        return 0.0
    try:
        ml = float(max_loss)
        mp = float(max_profit)
    except Exception:
        return None
    if ml <= 0:
        return "inf" if mp > 0 else None
    return mp / ml


