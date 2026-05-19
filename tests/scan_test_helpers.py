"""Shared helpers for scanner integration tests in iran_tsetmc_reader."""
from __future__ import annotations

from dataclasses import replace
from typing import Any, Dict, List, Optional, Sequence

from adapters.tsetmc.strategy_inputs import (
    build_expiry_scan_inputs,
    resolve_underlying_inscode,
    resolve_underlying_price,
)
from solon_strategy.commission import CommissionRatesPct
from solon_strategy.inputs import ExpirySlice, StrikeMarket
from solon_strategy.interface import StrategyConfig
from solon_strategy.scanner import ExpiryScanInput, FilterRule, SortRule, scan_symbol


def scan_for_tests(
    *,
    strategy,
    symbol: str,
    optionchain_by_symbol: dict,
    overview: Optional[dict],
    underlying_snapshot: Optional[dict],
    strategy_config: StrategyConfig,
    commission_rates_pct: Optional[CommissionRatesPct] = None,
    expiry_date: Optional[str] = None,
    filters: Optional[Sequence[FilterRule]] = None,
    sort: Optional[Sequence[SortRule]] = None,
    top_n: Optional[int] = None,
) -> list:
    s0 = resolve_underlying_price(
        symbol=symbol,
        underlying_snapshot=underlying_snapshot,
        overview=overview,
    )
    if s0 is None:
        return []

    expiries = build_expiry_scan_inputs(
        symbol=symbol,
        optionchain_by_symbol=optionchain_by_symbol,
        overview=overview,
        expiry_date=expiry_date,
    )
    expiries = _ensure_fixture_strikes(expiries, optionchain_by_symbol)

    return scan_symbol(
        strategy=strategy,
        symbol=symbol,
        underlying_price=float(s0),
        expiries=expiries,
        strategy_config=strategy_config,
        commission_rates_pct=dict(commission_rates_pct or {}),
        underlying_instrument_ref=resolve_underlying_inscode(
            symbol=symbol,
            underlying_snapshot=underlying_snapshot,
            overview=overview,
        ),
        filters=filters,
        sort=sort,
        top_n=top_n,
    )


def _ensure_fixture_strikes(
    expiries: List[ExpiryScanInput],
    optionchain_by_symbol: Dict[str, Any],
) -> List[ExpiryScanInput]:
    out: List[ExpiryScanInput] = []
    for entry in expiries:
        if entry.expiry.strikes:
            out.append(entry)
            continue
        raw = optionchain_by_symbol.get(entry.expiry_date, {})
        strikes = []
        if isinstance(raw, dict):
            for k in raw.keys():
                try:
                    strikes.append(StrikeMarket(strike=float(k)))
                except Exception:
                    pass
        if not strikes:
            strikes = [StrikeMarket(strike=1.0)]
        out.append(replace(entry, expiry=ExpirySlice(strikes=strikes)))
    return out
