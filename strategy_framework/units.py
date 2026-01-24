from __future__ import annotations

from typing import Optional

from strategy_framework.constants import CONTRACT_SIZE
from strategy_framework.types import NumberOrInf


def to_contract_money(x: Optional[float]) -> Optional[float]:
    """
    Convert a per-1-underlying-unit cash value (Rials) into per-1-contract total.
    """

    if x is None:
        return None
    return float(x) * float(CONTRACT_SIZE)


def to_contract_number_or_inf(x: NumberOrInf) -> NumberOrInf:
    """
    Convert a per-1-underlying-unit cash value (Rials) into per-1-contract total.
    Leaves 'inf' unchanged.
    """

    if x == "inf":
        return x
    return float(x) * float(CONTRACT_SIZE)


