from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


class OrderbookLevelGeneric(BaseModel):
    """Single depth row (bid/ask side) normalized from provider bestLimits."""

    rank: Optional[int] = Field(default=None, description="1-based depth level")
    bid_quantity: Optional[int] = None
    bid_order_count: Optional[int] = None
    bid_price: Optional[int] = None
    ask_price: Optional[int] = None
    ask_order_count: Optional[int] = None
    ask_quantity: Optional[int] = None
    title: Optional[str] = None
    ins_code: Optional[str] = None


class OrderbookGeneric(BaseModel):
    last_update_timestamp: Optional[int] = None
    last_update_datetime: Optional[str] = None
    levels: List[OrderbookLevelGeneric] = Field(default_factory=list)


class OptionStrikeGeneric(BaseModel):
    strike: float
    puts_contract_name: Optional[str] = None
    calls_contract_name: Optional[str] = None
    puts_open_interests: Optional[int] = None
    calls_open_interests: Optional[int] = None
    puts_volume: Optional[int] = None
    calls_volume: Optional[int] = None
    puts_ins_code: Optional[str] = None
    calls_ins_code: Optional[str] = None
    puts_bid: Optional[int] = None
    puts_ask: Optional[int] = None
    calls_bid: Optional[int] = None
    calls_ask: Optional[int] = None
    put_orderbook: Optional[OrderbookGeneric] = None
    call_orderbook: Optional[OrderbookGeneric] = None


class OptionExpiryGeneric(BaseModel):
    expiry_yyyymmdd: str
    strikes: List[OptionStrikeGeneric] = Field(default_factory=list)


class OptionChainGeneric(BaseModel):
    """Normalized option chain for one underlying symbol."""

    symbol: Optional[str] = None
    expiries: List[OptionExpiryGeneric] = Field(default_factory=list)


class InstrumentStateGeneric(BaseModel):
    supervision_title: Optional[str] = Field(default=None, description="e.g. board state label from provider")


class UnderlyingSnapshotGeneric(BaseModel):
    """Underlying cash / index snapshot (reader-agnostic)."""

    symbol: Optional[str] = None
    ins_code: Optional[str] = None
    as_of_timestamp: Optional[int] = None
    as_of_datetime: Optional[str] = None
    state: Optional[InstrumentStateGeneric] = None
    close_price: Optional[int] = None
    last_session_date: Optional[int] = None
    session_time_hhmmss: Optional[int] = None
    price_yesterday: Optional[int] = None
    price_first: Optional[int] = None
    price_min: Optional[int] = None
    price_max: Optional[int] = None
    theoretical_price: Optional[int] = None
    trade_count: Optional[int] = None
    volume: Optional[int] = None
    turnover: Optional[int] = None
