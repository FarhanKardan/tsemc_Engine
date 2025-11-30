from custom_logger import get_logger


logger=get_logger()


PUT_CONTRACT_NAME_KEY="lVal18AFC_P"

def get_instrument_name(instrument: dict) -> str | None:
    return instrument.get(PUT_CONTRACT_NAME_KEY).replace("ط","ا")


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