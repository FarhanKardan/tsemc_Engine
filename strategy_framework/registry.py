from __future__ import annotations

from typing import Dict

from strategy_framework.interface import Strategy
from strategy_framework.strategy_type import StrategyType


class StrategyRegistry:
    def __init__(self) -> None:
        self._strategies: Dict[StrategyType, Strategy] = {}

    def register(self, strategy: Strategy) -> None:
        self._strategies[strategy.type] = strategy

    def get(self, strategy_type: StrategyType) -> Strategy:
        return self._strategies[strategy_type]

    def all(self) -> Dict[StrategyType, Strategy]:
        return dict(self._strategies)


