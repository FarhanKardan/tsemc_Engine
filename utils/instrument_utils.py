from core.custom_logger import get_logger


logger=get_logger()


PUT_CONTRACT_NAME_KEY="lVal18AFC_P"

def get_contract_name(instrument: dict) -> str:
    return instrument.get(PUT_CONTRACT_NAME_KEY).replace("ط","")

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