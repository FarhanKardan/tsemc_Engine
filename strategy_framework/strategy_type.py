from __future__ import annotations

from enum import Enum


class StrategyType(str, Enum):
    # Keep these aligned with planning and user-confirmed names.
    LONG_CALL = "LONG_CALL"
    BULL_CALL_SPREAD = "BULL_CALL_SPREAD"
    BULL_PUT_SPREAD = "BULL_PUT_SPREAD"
    SHORT_PUT = "SHORT_PUT"
    LONG_PUT = "LONG_PUT"
    BEAR_CALL_SPREAD = "BEAR_CALL_SPREAD"
    BEAR_PUT_SPREAD = "BEAR_PUT_SPREAD"
    SHORT_CALL = "SHORT_CALL"
    STRADDLE = "STRADDLE"
    STRANGLE = "STRANGLE"
    INVERSE_IRON_CONDOR = "INVERSE_IRON_CONDOR"
    CONVERSION = "CONVERSION"
    # Split BOX into two separate strategies (confirmed by user)
    LONG_BOX = "LONG_BOX"
    SHORT_BOX = "SHORT_BOX"
    # Keep BOX for backward compatibility with older planning/docs.
    BOX = "BOX"
    SHORT_STRANGLE = "SHORT_STRANGLE"
    SHORT_STRADDLE = "SHORT_STRADDLE"


