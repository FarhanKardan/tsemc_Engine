"""Map solon_strategy Long Box opportunities to legacy Celery/webhook payloads."""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from solon_strategy.constants import CONTRACT_SIZE
from solon_strategy.models import Opportunity
from solon_strategy.types import InstrumentType, Side


def map_fetcher_chain_to_tsetmc_expiry(chain_data: Dict[str, Any]) -> Dict[str, Any]:
    """Convert OptionChainFetcher output to latest_optionchain expiry dict for map_expiry_slice."""
    strikes_out: Dict[str, Any] = {}
    for strike_key, row in (chain_data.get("strikes") or {}).items():
        if not isinstance(row, dict):
            continue
        call = row.get("call") or {}
        put = row.get("put") or {}
        strikes_out[str(strike_key)] = {
            "strike_price": float(strike_key),
            "call_orderbook": {
                "bestLimits": [
                    {
                        "pMeDem": call.get("best_bid"),
                        "qTitMeDem": call.get("bid_vol"),
                        "pMeOf": call.get("best_ask"),
                        "qTitMeOf": call.get("ask_vol"),
                    }
                ]
            },
            "put_orderbook": {
                "bestLimits": [
                    {
                        "pMeDem": put.get("best_bid"),
                        "qTitMeDem": put.get("bid_vol"),
                        "pMeOf": put.get("best_ask"),
                        "qTitMeOf": put.get("ask_vol"),
                    }
                ]
            },
        }
    return strikes_out


def _leg_price_volume(
    opp: Opportunity,
    *,
    leg_type: InstrumentType,
    side: Side,
    strike: float,
) -> Tuple[float, int]:
    for leg in opp.orderbook:
        if (
            leg.leg_type == leg_type
            and leg.side == side
            and leg.strike is not None
            and float(leg.strike) == float(strike)
        ):
            return float(leg.execution_price), int(leg.execution_volume)
    return 0.0, 0


def opportunity_to_legacy_arb_payload(
    opp: Opportunity,
    *,
    symbol: str,
    timestamp: str,
) -> Dict[str, Any]:
    """
    Preserve the flat dict shape expected by core_backend / arb_opportunity_sink.

    Monetary fields use per-underlying-unit Rials (legacy), not per-contract totals.
    """
    if len(opp.strike_prices) < 2:
        raise ValueError("Long box opportunity requires at least two strikes")

    k1, k2 = sorted(float(x) for x in opp.strike_prices[:2])
    cs = float(CONTRACT_SIZE)

    net_debit_unit = float(opp.net_debit or 0.0) / cs
    max_profit_raw = opp.max_profit
    if max_profit_raw == "inf":
        profit_unit = float(k2 - k1) - net_debit_unit
    else:
        profit_unit = float(max_profit_raw) / cs

    spread_value = k2 - k1
    if net_debit_unit > 0:
        profit_percent = (profit_unit / net_debit_unit) * 100.0
    else:
        profit_percent = 0.0

    bc_p, bc_v = _leg_price_volume(opp, leg_type=InstrumentType.CALL, side=Side.BUY, strike=k1)
    sc_p, sc_v = _leg_price_volume(opp, leg_type=InstrumentType.CALL, side=Side.SELL, strike=k2)
    bp_p, bp_v = _leg_price_volume(opp, leg_type=InstrumentType.PUT, side=Side.BUY, strike=k2)
    sp_p, sp_v = _leg_price_volume(opp, leg_type=InstrumentType.PUT, side=Side.SELL, strike=k1)

    return {
        "Timestamp": timestamp,
        "Symbol": symbol,
        "Expiry": opp.expiry_date,
        "Strike_Low": k1,
        "Strike_High": k2,
        "Profit": profit_unit,
        "Profit_Percent": profit_percent,
        "Cost": net_debit_unit,
        "Spread_Value": spread_value,
        "Max_Contracts": int(opp.max_contracts or 0),
        "Buy_Call_Price": bc_p,
        "Buy_Call_Vol": bc_v,
        "Buy_Put_Price": bp_p,
        "Buy_Put_Vol": bp_v,
        "Sell_Call_Price": sc_p,
        "Sell_Call_Vol": sc_v,
        "Sell_Put_Price": sp_p,
        "Sell_Put_Vol": sp_v,
    }


def pick_best_long_box_opportunity(opportunities: list[Opportunity]) -> Optional[Opportunity]:
    """Select the opportunity with the highest max_profit (contract totals), profit > 0."""
    best: Optional[Opportunity] = None
    best_profit = -1.0
    for opp in opportunities:
        mp = opp.max_profit
        if mp == "inf":
            return opp
        try:
            profit_val = float(mp)
        except (TypeError, ValueError):
            continue
        if profit_val > 0 and profit_val > best_profit:
            best_profit = profit_val
            best = opp
    return best
