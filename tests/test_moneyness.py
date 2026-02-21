"""Tests for strategy_framework.moneyness."""
from __future__ import annotations

import pytest

from strategy_framework.moneyness import ATM_PCT, DEEP_PCT, compute_moneyness
from strategy_framework.strategy_type import StrategyType


def test_single_strike_call_itm():
    # S > K → call ITM. S=110, K=100 → (110-100)/110 ≈ 9.1% → DeepITM
    assert compute_moneyness(StrategyType.LONG_CALL, 110.0, [100.0]) == "DeepITM"
    assert compute_moneyness(StrategyType.SHORT_CALL, 110.0, [100.0]) == "DeepITM"
    assert compute_moneyness(StrategyType.COVERED_CALL, 110.0, [100.0]) == "DeepITM"


def test_single_strike_call_otm():
    # S < K → call OTM. S=90, K=100 → (100-90)/90 ≈ 11.1% → DeepOTM
    assert compute_moneyness(StrategyType.LONG_CALL, 90.0, [100.0]) == "DeepOTM"


def test_single_strike_call_atm():
    # S ≈ K → ATM. S=100, K=100 → 0%
    assert compute_moneyness(StrategyType.LONG_CALL, 100.0, [100.0]) == "ATM"
    # Within 2%: S=101, K=100 → 1/101 < 2%
    assert compute_moneyness(StrategyType.LONG_CALL, 101.0, [100.0]) == "ATM"


def test_single_strike_call_itm_band():
    # S=103, K=100 → 3/103 ≈ 2.9% → between ATM and DEEP → ITM
    assert compute_moneyness(StrategyType.LONG_CALL, 103.0, [100.0]) == "ITM"


def test_single_strike_put_itm():
    # S < K → put ITM. S=90, K=100 → (100-90)/90 > 5% → DeepITM
    assert compute_moneyness(StrategyType.LONG_PUT, 90.0, [100.0]) == "DeepITM"
    # S=97, K=100 → 3/97 in (2%,5%] → ITM
    assert compute_moneyness(StrategyType.SHORT_PUT, 97.0, [100.0]) == "ITM"


def test_single_strike_put_atm():
    assert compute_moneyness(StrategyType.LONG_PUT, 100.0, [100.0]) == "ATM"


def test_bull_call_spread_short_strike():
    # Bull call: k1=100, k2=110; short call at k2. S=105 → call at 110 is OTM, (110-105)/105 in (2%,5%)
    assert compute_moneyness(StrategyType.BULL_CALL_SPREAD, 105.0, [100.0, 110.0]) == "OTM"


def test_bear_put_spread_short_strike():
    # Bear put: short put at k1 (lower). k1=92, k2=100. S=95 → put at 92 is OTM, (95-92)/95 ≈ 3.2% → OTM band
    assert compute_moneyness(StrategyType.BEAR_PUT_SPREAD, 95.0, [92.0, 100.0]) == "OTM"


def test_straddle_atm():
    # Single K=100, S=100
    assert compute_moneyness(StrategyType.STRADDLE, 100.0, [100.0]) == "ATM"
    assert compute_moneyness(StrategyType.SHORT_STRADDLE, 100.0, [100.0]) == "ATM"


def test_straddle_above_strike_uses_call():
    # S=110, K=100 → call moneyness → DeepITM
    assert compute_moneyness(StrategyType.STRADDLE, 110.0, [100.0]) == "DeepITM"


def test_straddle_below_strike_uses_put():
    # S=90, K=100 → put moneyness (S<K → put ITM, 10/90 > 5% → DeepITM)
    assert compute_moneyness(StrategyType.STRADDLE, 90.0, [100.0]) == "DeepITM"


def test_strangle_otm_between_strikes():
    # Kp=90, Kc=110; S=100 (midpoint) → use call at Kc: (110-100)/100 = 10% → DeepOTM for call
    assert compute_moneyness(StrategyType.STRANGLE, 100.0, [90.0, 110.0]) == "DeepOTM"
    # S=92 < mid 100 → put at Kp=90: (92-90)/92 ≈ 2.2% → in (ATM_PCT, DEEP_PCT], put OTM → OTM
    assert compute_moneyness(StrategyType.STRANGLE, 92.0, [90.0, 110.0]) == "OTM"


def test_iron_condor():
    # K1,K2,K3,K4 = 80,90,110,120. S=100 between K2,K3 → use call at K3: (110-100)/100=10% → DeepOTM
    assert compute_moneyness(StrategyType.IRON_CONDOR, 100.0, [80.0, 90.0, 110.0, 120.0]) == "DeepOTM"
    # S=85 < mid(90,110)=100 → put at K2=90: (90-85)/85 ≈ 5.9% → put ITM (S<K2) → DeepITM
    assert compute_moneyness(StrategyType.IRON_CONDOR, 85.0, [80.0, 90.0, 110.0, 120.0]) == "DeepITM"


def test_iron_butterfly_center():
    # K1=90, K2=100, K3=110. S=100 → call at K2, 0% → ATM
    assert compute_moneyness(StrategyType.IRON_BUTTERFLY, 100.0, [90.0, 100.0, 110.0]) == "ATM"
    assert compute_moneyness(StrategyType.INVERSE_IRON_BUTTERFLY, 100.0, [90.0, 100.0, 110.0]) == "ATM"


def test_box_and_conversion_atm():
    assert compute_moneyness(StrategyType.LONG_BOX, 100.0, [90.0, 110.0]) == "ATM"
    assert compute_moneyness(StrategyType.SHORT_BOX, 100.0, [90.0, 110.0]) == "ATM"
    assert compute_moneyness(StrategyType.BOX, 100.0, [90.0, 110.0]) == "ATM"
    assert compute_moneyness(StrategyType.CONVERSION, 100.0, [100.0]) == "ATM"


def test_empty_strikes_returns_none():
    assert compute_moneyness(StrategyType.LONG_CALL, 100.0, []) is None


def test_strangle_needs_two_strikes():
    assert compute_moneyness(StrategyType.STRANGLE, 100.0, [90.0]) is None


def test_iron_condor_needs_four_strikes():
    assert compute_moneyness(StrategyType.IRON_CONDOR, 100.0, [80.0, 90.0]) is None


def test_bull_call_spread_needs_two_strikes():
    assert compute_moneyness(StrategyType.BULL_CALL_SPREAD, 100.0, [100.0]) is None


def test_threshold_constants():
    assert 0 < ATM_PCT < DEEP_PCT
    assert ATM_PCT == 0.02
    assert DEEP_PCT == 0.05
