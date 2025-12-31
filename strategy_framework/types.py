from __future__ import annotations

from enum import Enum
from typing import Dict, Literal, TypedDict, Union


class InstrumentType(str, Enum):
    UNDERLYING = "UNDERLYING"
    CALL = "CALL"
    PUT = "PUT"


class Side(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


ExecutionPriceType = Literal["ASK", "BID", "CLOSE"]
NumberOrInf = Union[float, Literal["inf"]]


class BestLimitRow(TypedDict, total=False):
    number: int
    qTitMeDem: int
    zOrdMeDem: int
    pMeDem: int
    pMeOf: int
    zOrdMeOf: int
    qTitMeOf: int
    title: str | None
    insCode: str | None


class BestLimitsBlob(TypedDict, total=False):
    bestLimits: list[BestLimitRow]
    last_update_timestamp: int
    last_update_datetime: str


# latest_optionchain slice type (per expiry):
# strikes[strike] = strike_info (see utils/instrument_utils.get_info_for_optionchain_item)
LatestOptionChainExpirySlice = Dict[str, dict]


