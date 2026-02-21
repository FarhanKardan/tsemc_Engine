"""
Compute opportunity moneyness (DeepITM, ITM, ATM, OTM, DeepOTM) from strategy type,
underlying price, and strike(s). Used by the scanner to fill Opportunity.moneyness.
"""
from __future__ import annotations

from typing import List, Optional

from strategy_framework.models import Moneyness
from strategy_framework.strategy_type import StrategyType

# Percentage distance from spot: |S-K|/S
ATM_PCT = 0.02   # within 2% → ATM
DEEP_PCT = 0.05  # 2–5% → ITM/OTM, >5% → Deep ITM/OTM


def _pct_distance(s: float, k: float) -> float:
    """|S - K| / S; 0 if S <= 0."""
    if s <= 0:
        return 0.0
    return abs(s - k) / s


def _band_from_pct(is_itm: bool, pct: float) -> Moneyness:
    """Map percentage distance and ITM/OTM to DeepITM, ITM, ATM, OTM, DeepOTM."""
    if pct <= ATM_PCT:
        return "ATM"
    if pct <= DEEP_PCT:
        return "ITM" if is_itm else "OTM"
    return "DeepITM" if is_itm else "DeepOTM"


def _moneyness_call(s: float, k: float) -> Moneyness:
    """Call: ITM when S > K, OTM when S < K."""
    if s <= 0:
        return "ATM"
    pct = _pct_distance(s, k)
    is_itm = s > k
    return _band_from_pct(is_itm, pct)


def _moneyness_put(s: float, k: float) -> Moneyness:
    """Put: ITM when S < K, OTM when S > K."""
    if s <= 0:
        return "ATM"
    pct = _pct_distance(s, k)
    is_itm = s < k
    return _band_from_pct(is_itm, pct)


def compute_moneyness(
    strategy_type: StrategyType,
    underlying_price: float,
    strike_prices: List[float],
) -> Optional[Moneyness]:
    """
    Compute moneyness for an opportunity from strategy type, spot, and strikes.
    Returns None if strikes are missing or invalid (caller can leave Opportunity.moneyness unset).
    """
    s = float(underlying_price)
    strikes = list(strike_prices) if strike_prices else []

    # Arbitrage / no single reference strike
    if strategy_type in (StrategyType.LONG_BOX, StrategyType.SHORT_BOX, StrategyType.BOX, StrategyType.CONVERSION):
        return "ATM"

    if not strikes:
        return None

    # Single-strike call
    if strategy_type in (StrategyType.LONG_CALL, StrategyType.SHORT_CALL, StrategyType.COVERED_CALL):
        return _moneyness_call(s, strikes[0])

    # Single-strike put
    if strategy_type in (StrategyType.LONG_PUT, StrategyType.SHORT_PUT, StrategyType.PROTECTIVE_PUT):
        return _moneyness_put(s, strikes[0])

    # Bull/Bear call spread: short call strike. Bull = higher K (index 1), Bear = lower K (index 0)
    if strategy_type == StrategyType.BULL_CALL_SPREAD:
        if len(strikes) < 2:
            return None
        return _moneyness_call(s, strikes[1])
    if strategy_type == StrategyType.BEAR_CALL_SPREAD:
        return _moneyness_call(s, strikes[0])

    # Bull/Bear put spread: short put. Bull = higher K (index 1), Bear = lower K (index 0)
    if strategy_type == StrategyType.BULL_PUT_SPREAD:
        if len(strikes) < 2:
            return None
        return _moneyness_put(s, strikes[1])
    if strategy_type == StrategyType.BEAR_PUT_SPREAD:
        return _moneyness_put(s, strikes[0])

    # Straddle / Short straddle: single K; call moneyness if S >= K else put moneyness
    if strategy_type in (StrategyType.STRADDLE, StrategyType.SHORT_STRADDLE):
        k = strikes[0]
        return _moneyness_call(s, k) if s >= k else _moneyness_put(s, k)

    # Strangle / Short strangle: [Kp, Kc] with Kp < Kc; midpoint decides put vs call
    if strategy_type in (StrategyType.STRANGLE, StrategyType.SHORT_STRANGLE):
        if len(strikes) < 2:
            return None
        kp, kc = strikes[0], strikes[1]
        mid = (kp + kc) / 2.0
        if s <= mid:
            return _moneyness_put(s, kp)
        return _moneyness_call(s, kc)

    # Iron condor / Inverse iron condor: K1, K2, K3, K4; short put K2, short call K3
    if strategy_type in (StrategyType.IRON_CONDOR, StrategyType.INVERSE_IRON_CONDOR):
        if len(strikes) < 4:
            return None
        k2, k3 = strikes[1], strikes[2]
        mid = (k2 + k3) / 2.0
        if s < mid:
            return _moneyness_put(s, k2)
        return _moneyness_call(s, k3)

    # Iron butterfly / Inverse iron butterfly: K1, K2, K3; center K2
    if strategy_type in (StrategyType.IRON_BUTTERFLY, StrategyType.INVERSE_IRON_BUTTERFLY):
        if len(strikes) < 3:
            return None
        k2 = strikes[1]
        return _moneyness_call(s, k2) if s >= k2 else _moneyness_put(s, k2)

    return None
