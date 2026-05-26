import re
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from core.custom_logger import get_logger


logger=get_logger()

PUT_CONTRACT_NAME_KEY="lVal18AFC_P"
CONTRACT_STOCK_NAME_KEY="lval30_UA"

def get_contract_name(instrument: dict) -> str:
    put_contract = instrument.get(PUT_CONTRACT_NAME_KEY)
    if isinstance(put_contract, (list, tuple)):
        put_contract = "".join(str(part) for part in put_contract)
    else:
        put_contract = str(put_contract or "")

    digits = "".join(re.findall(r"\d+", put_contract))
    stock_name = instrument.get(CONTRACT_STOCK_NAME_KEY) or ""
    return f"{stock_name}{digits}"

def get_instrument_name(instrument: dict) -> str:
    return instrument.get("lval30_UA")

def get_instrument_strikeprice(instrument: dict) -> int:
    try:
        return int(instrument.get("strikePrice", 0))
    except (ValueError, TypeError):
        return -1

def get_instrument_expiry(instrument: dict) -> str:
    return instrument.get("endDate", "")

def get_instrument_putscontractname(instrument: dict) -> str:
    return instrument.get("lVal18AFC_P", "")
def get_instrument_callscontractname(instrument: dict) -> str:
    return instrument.get("lVal18AFC_C", "")

def _overview_items_for_symbol_expiry(
    *,
    symbol: Optional[str],
    expiry_yyyymmdd: str,
    overview: Optional[Dict[str, Any]],
) -> List[dict]:
    if not symbol or not expiry_yyyymmdd or not isinstance(overview, dict):
        return []
    exp = str(expiry_yyyymmdd)
    out: List[dict] = []
    for item in overview.values():
        if not isinstance(item, dict):
            continue
        if item.get("lval30_UA") != symbol:
            continue
        if str(item.get("endDate") or "") != exp:
            continue
        out.append(item)
    return out


def is_expiry_expired(
    *,
    expiry_yyyymmdd: str,
    overview_items: Optional[List[dict]] = None,
    symbol: Optional[str] = None,
    overview: Optional[Dict[str, Any]] = None,
    now: Optional[date] = None,
) -> bool:
    """
    True when an expiry bucket should be treated as expired.

    Priority: overview ``remainedDay`` <= 0 for matching rows; else Gregorian
    ``endDate`` strictly before today.
    """
    if not expiry_yyyymmdd:
        return False

    items = list(overview_items or [])
    if symbol and overview is not None:
        items.extend(
            _overview_items_for_symbol_expiry(
                symbol=symbol,
                expiry_yyyymmdd=expiry_yyyymmdd,
                overview=overview,
            )
        )
    seen: set[int] = set()
    unique_items: List[dict] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        oid = id(item)
        if oid in seen:
            continue
        seen.add(oid)
        unique_items.append(item)

    had_remained_day = False
    for item in unique_items:
        if "remainedDay" not in item:
            continue
        try:
            had_remained_day = True
            if int(item.get("remainedDay")) <= 0:
                return True
        except (TypeError, ValueError):
            continue
    if had_remained_day:
        return False

    try:
        exp_dt = datetime.strptime(str(expiry_yyyymmdd), "%Y%m%d").date()
    except Exception:
        return False
    today = now or datetime.utcnow().date()
    return exp_dt < today


def filter_optionchain_for_symbol(
    chain: dict,
    *,
    include_expireds: bool,
    symbol: Optional[str] = None,
    overview: Optional[Dict[str, Any]] = None,
    now: Optional[date] = None,
) -> dict:
    if include_expireds or not isinstance(chain, dict):
        return chain if isinstance(chain, dict) else {}
    out: Dict[str, Any] = {}
    for expiry_key, bucket in chain.items():
        if not expiry_key:
            continue
        if is_expiry_expired(
            expiry_yyyymmdd=str(expiry_key),
            symbol=symbol,
            overview=overview,
            now=now,
        ):
            continue
        out[expiry_key] = bucket
    return out


def filter_optionchain_all(
    chains: dict,
    *,
    include_expireds: bool,
    overview: Optional[Dict[str, Any]] = None,
    now: Optional[date] = None,
) -> dict:
    if include_expireds or not isinstance(chains, dict):
        return chains if isinstance(chains, dict) else {}
    out: Dict[str, Any] = {}
    for symbol, chain in chains.items():
        if not isinstance(chain, dict):
            continue
        filtered = filter_optionchain_for_symbol(
            chain,
            include_expireds=False,
            symbol=str(symbol) if symbol else None,
            overview=overview,
            now=now,
        )
        if filtered:
            out[symbol] = filtered
    return out


def get_info_for_optionchain_item(item: dict) -> dict:
    return {
        "strike_price": get_instrument_strikeprice(item),
        "puts_contract_name": get_instrument_putscontractname(item),
        "calls_contract_name": get_instrument_callscontractname(item),
        #open interests
        "puts_open_interests": item.get("oP_P", 0),
        "calls_open_interests": item.get("oP_C", 0),

        #volumes
        "puts_volume": item.get("qTotTran5J_P", 0),
        "calls_volume": item.get("qTotTran5J_C", 0),

        # Populate insCodes (used to fill Opportunity.orderbook[].source.insCode)
        "puts_insCode": item.get("insCode_P"),
        "calls_insCode": item.get("insCode_C"),
        "put_orderbook": item.get("put_orderbook", {}),
        "call_orderbook": item.get("call_orderbook", {}),
        "puts_sell_price": item.get("pMeOf_P", 0),
        "puts_buy_price": item.get("pMeDem_P", 0),
        "calls_sell_price": item.get("pMeOf_C", 0),
        "calls_buy_price": item.get("pMeDem_C", 0),
        "last_fetched_timestamp": item.get("last_fetched_timestamp", 0),
        "last_fetched_datetime": item.get("last_fetched_datetime", ""),
        "last_changed_timestamp": item.get("last_changed_timestamp", 0),
        "last_changed_datetime": item.get("last_changed_datetime", ""),
    }


def sort_key(item):
    value = item[1]
    if isinstance(value, dict):
        return value.get("pDrCotVal_C", 0)
    return value  # e.g., float/int

def sort_by_field(data: dict, field: str, reverse=False):
    """
    Sort dictionary by a given field contained inside each inner dictionary.

    :param data: Main dict (e.g., {name1: {...}, name2: {...}})
    :param field: The key to sort by (e.g., "pClosing_UA")
    :param reverse: Set True for descending order
    :return: A new OrderedDict sorted by the given field
    """
    # items() → (key, inner_dict)
    


    sorted_items = dict(sorted(data.items(), key=sort_key, reverse=True))
    

    return sorted_items