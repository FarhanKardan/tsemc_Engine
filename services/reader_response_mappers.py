from __future__ import annotations

from typing import Any, Dict, List, Optional

from solon_strategy.generic_reader import (
    InstrumentStateGeneric,
    OptionChainGeneric,
    OptionExpiryGeneric,
    OptionStrikeGeneric,
    OrderbookGeneric,
    OrderbookLevelGeneric,
    UnderlyingSnapshotGeneric,
)


def _as_int(v: Any) -> Optional[int]:
    if v is None:
        return None
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, int):
        return v
    try:
        return int(v)
    except Exception:
        return None


def _as_float(v: Any) -> Optional[float]:
    if v is None:
        return None
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    try:
        return float(v)
    except Exception:
        return None


def _as_str(v: Any) -> Optional[str]:
    if v is None:
        return None
    if isinstance(v, str):
        s = v.strip()
        return s if s else None
    try:
        return str(v)
    except Exception:
        return None


def _map_orderbook_levels(rows: Any) -> List[OrderbookLevelGeneric]:
    out: List[OrderbookLevelGeneric] = []
    if not isinstance(rows, list):
        return out
    for row in rows:
        if not isinstance(row, dict):
            continue
        out.append(
            OrderbookLevelGeneric(
                rank=_as_int(row.get("number")),
                bid_quantity=_as_int(row.get("qTitMeDem")),
                bid_order_count=_as_int(row.get("zOrdMeDem")),
                bid_price=_as_int(row.get("pMeDem")),
                ask_price=_as_int(row.get("pMeOf")),
                ask_order_count=_as_int(row.get("zOrdMeOf")),
                ask_quantity=_as_int(row.get("qTitMeOf")),
                title=_as_str(row.get("title")),
                ins_code=_as_str(row.get("insCode")),
            )
        )
    return out


def _map_orderbook(ob: Any) -> Optional[OrderbookGeneric]:
    if not isinstance(ob, dict):
        return None
    limits = ob.get("bestLimits")
    return OrderbookGeneric(
        last_fetched_timestamp=_as_int(ob.get("last_fetched_timestamp")),
        last_fetched_datetime=_as_str(ob.get("last_fetched_datetime")),
        last_changed_timestamp=_as_int(ob.get("last_changed_timestamp")),
        last_changed_datetime=_as_str(ob.get("last_changed_datetime")),
        levels=_map_orderbook_levels(limits),
    )


def _map_strike_row(row: Any) -> Optional[OptionStrikeGeneric]:
    if not isinstance(row, dict):
        return None
    sp = _as_float(row.get("strike_price"))
    if sp is None:
        return None
    return OptionStrikeGeneric(
        strike=sp,
        last_fetched_timestamp=_as_int(row.get("last_fetched_timestamp")),
        last_fetched_datetime=_as_str(row.get("last_fetched_datetime")),
        last_changed_timestamp=_as_int(row.get("last_changed_timestamp")),
        last_changed_datetime=_as_str(row.get("last_changed_datetime")),
        puts_contract_name=_as_str(row.get("puts_contract_name")),
        calls_contract_name=_as_str(row.get("calls_contract_name")),
        puts_open_interests=_as_int(row.get("puts_open_interests")),
        calls_open_interests=_as_int(row.get("calls_open_interests")),
        puts_volume=_as_int(row.get("puts_volume")),
        calls_volume=_as_int(row.get("calls_volume")),
        puts_ins_code=_as_str(row.get("puts_insCode")),
        calls_ins_code=_as_str(row.get("calls_insCode")),
        puts_bid=_as_int(row.get("puts_buy_price")),
        puts_ask=_as_int(row.get("puts_sell_price")),
        calls_bid=_as_int(row.get("calls_buy_price")),
        calls_ask=_as_int(row.get("calls_sell_price")),
        put_orderbook=_map_orderbook(row.get("put_orderbook")),
        call_orderbook=_map_orderbook(row.get("call_orderbook")),
    )


def map_tsetmc_option_chain_by_symbol(symbol: str, raw: Any) -> OptionChainGeneric:
    """
    Map provider per-symbol option chain: { expiryYYYYMMDD: { strikeKey: row, ... }, ... }.
    """
    if not isinstance(raw, dict):
        return OptionChainGeneric(symbol=symbol or None, expiries=[])

    expiries: List[OptionExpiryGeneric] = []
    for exp_key in sorted(raw.keys(), key=lambda x: str(x)):
        exp_str = str(exp_key)
        bucket = raw.get(exp_key)
        if not isinstance(bucket, dict):
            continue
        strikes: List[OptionStrikeGeneric] = []
        for sk in sorted(bucket.keys(), key=lambda x: _as_float(x) or 0.0):
            row = bucket.get(sk)
            mapped = _map_strike_row(row)
            if mapped is not None:
                strikes.append(mapped)
        expiries.append(OptionExpiryGeneric(expiry_yyyymmdd=exp_str, strikes=strikes))

    return OptionChainGeneric(symbol=symbol or None, expiries=expiries)


def map_tsetmc_underlying_snapshot(symbol: Optional[str], raw: Any) -> UnderlyingSnapshotGeneric:
    """
    Map provider underlying snapshot (single entry): top-level timestamps + nested `data`.
    """
    if not isinstance(raw, dict):
        return UnderlyingSnapshotGeneric(symbol=symbol)

    data = raw.get("data")
    inst_state: Optional[InstrumentStateGeneric] = None
    if isinstance(data, dict):
        st = data.get("instrumentState")
        if isinstance(st, dict):
            inst_state = InstrumentStateGeneric(supervision_title=_as_str(st.get("cEtavalTitle")))

    ins_code: Optional[str] = None
    close_price: Optional[int] = None
    last_session_date: Optional[int] = None
    session_time: Optional[int] = None
    price_yesterday: Optional[int] = None
    price_first: Optional[int] = None
    price_min: Optional[int] = None
    price_max: Optional[int] = None
    theoretical: Optional[int] = None
    trade_count: Optional[int] = None
    volume: Optional[int] = None
    turnover: Optional[int] = None

    if isinstance(data, dict):
        ins_code = _as_str(data.get("insCode"))
        close_price = _as_int(data.get("pClosing"))
        last_session_date = _as_int(data.get("dEven"))
        session_time = _as_int(data.get("hEven"))
        price_yesterday = _as_int(data.get("priceYesterday"))
        price_first = _as_int(data.get("priceFirst"))
        price_min = _as_int(data.get("priceMin"))
        price_max = _as_int(data.get("priceMax"))
        theoretical = _as_int(data.get("pDrCotVal"))
        trade_count = _as_int(data.get("zTotTran"))
        volume = _as_int(data.get("qTotTran5J"))
        turnover = _as_int(data.get("qTotCap"))

    return UnderlyingSnapshotGeneric(
        symbol=symbol,
        ins_code=ins_code,
        last_fetched_timestamp=_as_int(raw.get("last_fetched_timestamp")),
        last_fetched_datetime=_as_str(raw.get("last_fetched_datetime")),
        last_changed_timestamp=_as_int(raw.get("last_changed_timestamp")),
        last_changed_datetime=_as_str(raw.get("last_changed_datetime")),
        state=inst_state,
        close_price=close_price,
        last_session_date=last_session_date,
        session_time_hhmmss=session_time,
        price_yesterday=price_yesterday,
        price_first=price_first,
        price_min=price_min,
        price_max=price_max,
        theoretical_price=theoretical,
        trade_count=trade_count,
        volume=volume,
        turnover=turnover,
    )


def map_tsetmc_underlying_overview_all(raw: Any) -> Dict[str, UnderlyingSnapshotGeneric]:
    """
    Map Redis `underlying_overview`: { insCode: snapshotDict, ... }.
    Keys are canonical ins codes; symbol inside payload may differ.
    """
    if not isinstance(raw, dict):
        return {}
    out: Dict[str, UnderlyingSnapshotGeneric] = {}
    for key, val in raw.items():
        if not isinstance(val, dict):
            continue
        k = _as_str(key) or str(key)
        snap = map_tsetmc_underlying_snapshot(symbol=None, raw=val)
        ic = snap.ins_code
        if ic is None or ic == "" or ic == "0":
            snap = snap.model_copy(update={"ins_code": k})
        out[k] = snap
    return out


def map_tsetmc_optionchain_all(raw: Any) -> Dict[str, OptionChainGeneric]:
    """
    Map Redis `latest_optionchain`: { symbolName: { expiry: { strike: row } }, ... }.
    """
    if not isinstance(raw, dict):
        return {}
    out: Dict[str, OptionChainGeneric] = {}
    for sym, chain in raw.items():
        s = _as_str(sym) or str(sym)
        out[s] = map_tsetmc_option_chain_by_symbol(s, chain)
    return out


def serialize_generic(obj: Any) -> Any:
    """Dump Pydantic v2 model or mapping of models to JSON-serializable structures."""
    if hasattr(obj, "model_dump"):
        return obj.model_dump(mode="json")
    if isinstance(obj, dict):
        return {k: serialize_generic(v) for k, v in obj.items()}
    return obj
