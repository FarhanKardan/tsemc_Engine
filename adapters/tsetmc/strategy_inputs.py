from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

from solon_strategy.inputs import BookLevel, ExpirySlice, OptionLegMarket, QuoteBook, StrikeMarket
from solon_strategy.scanner import ExpiryScanInput, remaining_days_by_expiry


DEFAULT_UNDERLYING_SNAPSHOT_PRICE_KEYS: Tuple[str, ...] = (
    "pDrCotVal",
    "pClosing",
    "price",
)

DEFAULT_OVERVIEW_UNDERLYING_PRICE_KEYS: Tuple[str, ...] = (
    "pDrCotVal_UA",
    "pClosing_UA",
    "price_UA",
)


def _to_float_or_none(x: Any) -> Optional[float]:
    try:
        if x is None:
            return None
        return float(x)
    except Exception:
        return None


def _to_int_or_none(x: Any) -> Optional[int]:
    try:
        if x is None:
            return None
        return int(x)
    except Exception:
        return None


def _to_str_or_none(x: Any) -> Optional[str]:
    if x is None:
        return None
    if isinstance(x, str):
        s = x.strip()
        return s if s else None
    try:
        return str(x)
    except Exception:
        return None


def _map_quote_book(ob: Any) -> Optional[QuoteBook]:
    if not isinstance(ob, dict):
        return None
    rows = ob.get("bestLimits")
    if not isinstance(rows, list):
        return None
    levels: List[BookLevel] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        bp = _to_float_or_none(row.get("pMeDem"))
        ap = _to_float_or_none(row.get("pMeOf"))
        bq = _to_int_or_none(row.get("qTitMeDem"))
        aq = _to_int_or_none(row.get("qTitMeOf"))
        levels.append(BookLevel(bid_price=bp, ask_price=ap, bid_quantity=bq, ask_quantity=aq))
    return QuoteBook(
        levels=levels,
        as_of_timestamp=_to_int_or_none(ob.get("last_changed_timestamp")),
        as_of_datetime=_to_str_or_none(ob.get("last_changed_datetime")),
        last_fetched_timestamp=_to_int_or_none(ob.get("last_fetched_timestamp")),
        last_fetched_datetime=_to_str_or_none(ob.get("last_fetched_datetime")),
    )


def map_expiry_slice(tsetmc_expiry_dict: dict) -> ExpirySlice:
    """Map latest_optionchain[symbol][expiry] dict to canonical ExpirySlice."""
    strikes: List[StrikeMarket] = []
    if not isinstance(tsetmc_expiry_dict, dict):
        return ExpirySlice(strikes=[])

    for strike_key, row in tsetmc_expiry_dict.items():
        if not isinstance(row, dict):
            continue
        sp = _to_float_or_none(row.get("strike_price"))
        if sp is None:
            try:
                sp = float(strike_key)
            except Exception:
                continue

        call_name = _to_str_or_none(row.get("calls_contract_name"))
        put_name = _to_str_or_none(row.get("puts_contract_name"))
        call_leg = None
        put_leg = None
        if call_name:
            call_leg = OptionLegMarket(
                contract_name=call_name,
                instrument_ref=_to_str_or_none(row.get("calls_insCode")),
                book=_map_quote_book(row.get("call_orderbook")),
            )
        if put_name:
            put_leg = OptionLegMarket(
                contract_name=put_name,
                instrument_ref=_to_str_or_none(row.get("puts_insCode")),
                book=_map_quote_book(row.get("put_orderbook")),
            )
        strikes.append(StrikeMarket(strike=float(sp), call=call_leg, put=put_leg))

    strikes.sort(key=lambda s: s.strike)
    return ExpirySlice(strikes=strikes)


def resolve_underlying_price(
    *,
    symbol: str,
    underlying_snapshot: Optional[dict],
    overview: Optional[dict],
    snapshot_price_keys: Sequence[str] = DEFAULT_UNDERLYING_SNAPSHOT_PRICE_KEYS,
    overview_price_keys: Sequence[str] = DEFAULT_OVERVIEW_UNDERLYING_PRICE_KEYS,
) -> Optional[float]:
    if isinstance(underlying_snapshot, dict):
        data = underlying_snapshot.get("data")
        if isinstance(data, dict):
            for k in snapshot_price_keys:
                v = _to_float_or_none(data.get(k))
                if v is not None and v > 0:
                    return v

    if isinstance(overview, dict):
        for item in overview.values():
            if not isinstance(item, dict):
                continue
            if item.get("lval30_UA") != symbol:
                continue
            for k in overview_price_keys:
                v = _to_float_or_none(item.get(k))
                if v is not None and v > 0:
                    return v
    return None


def resolve_underlying_inscode(
    *,
    symbol: str,
    underlying_snapshot: Optional[dict],
    overview: Optional[dict],
) -> Optional[str]:
    if isinstance(underlying_snapshot, dict):
        for k in ("insCode", "_insCode", "uaInsCode", "underlying_code"):
            v = underlying_snapshot.get(k)
            if isinstance(v, str) and v:
                return v
        data = underlying_snapshot.get("data")
        if isinstance(data, dict):
            for k in ("insCode", "_insCode", "uaInsCode", "underlying_code"):
                v = data.get(k)
                if isinstance(v, str) and v:
                    return v

    if isinstance(overview, dict):
        for item in overview.values():
            if not isinstance(item, dict):
                continue
            if item.get("lval30_UA") != symbol:
                continue
            v = item.get("uaInsCode") or item.get("underlying_code")
            if isinstance(v, str) and v:
                return v
    return None


def remaining_days_from_overview(
    *,
    symbol: str,
    expiry_date: str,
    overview: Optional[dict],
) -> Optional[int]:
    if not isinstance(overview, dict):
        return None
    for item in overview.values():
        if not isinstance(item, dict):
            continue
        if item.get("lval30_UA") != symbol:
            continue
        if str(item.get("endDate") or "") != str(expiry_date):
            continue
        try:
            rd = int(item.get("remainedDay"))
        except Exception:
            rd = None
        if rd is not None and rd >= 0:
            return rd
    return None


def build_expiry_scan_inputs(
    *,
    symbol: str,
    optionchain_by_symbol: dict,
    overview: Optional[dict],
    expiry_date: Optional[str] = None,
    now: Optional[date] = None,
) -> List[ExpiryScanInput]:
    if not isinstance(optionchain_by_symbol, dict):
        return []

    expiries = [expiry_date] if expiry_date else list(optionchain_by_symbol.keys())
    out: List[ExpiryScanInput] = []
    for exp in expiries:
        if not exp:
            continue
        raw = optionchain_by_symbol.get(exp)
        if not isinstance(raw, dict):
            continue
        rd = remaining_days_from_overview(symbol=symbol, expiry_date=str(exp), overview=overview)
        if rd is None:
            rd = remaining_days_by_expiry(expiry_date=str(exp), now=now)
        out.append(
            ExpiryScanInput(
                expiry_date=str(exp),
                expiry=map_expiry_slice(raw),
                remaining_days_to_expiry=rd,
            )
        )
    return out
