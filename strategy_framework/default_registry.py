from __future__ import annotations

from strategy_framework.registry import StrategyRegistry
from strategy_framework.strategies.bear_call_spread import BearCallSpreadStrategy
from strategy_framework.strategies.bear_put_spread import BearPutSpreadStrategy
from strategy_framework.strategies.box import LongBoxStrategy, ShortBoxStrategy
from strategy_framework.strategies.bull_call_spread import BullCallSpreadStrategy
from strategy_framework.strategies.bull_put_spread import BullPutSpreadStrategy
from strategy_framework.strategies.conversion import ConversionStrategy
from strategy_framework.strategies.inverse_iron_condor import InverseIronCondorStrategy
from strategy_framework.strategies.long_call import LongCallStrategy
from strategy_framework.strategies.long_put import LongPutStrategy
from strategy_framework.strategies.short_call import ShortCallStrategy
from strategy_framework.strategies.short_put import ShortPutStrategy
from strategy_framework.strategies.short_straddle import ShortStraddleStrategy
from strategy_framework.strategies.short_strangle import ShortStrangleStrategy
from strategy_framework.strategies.straddle import StraddleStrategy
from strategy_framework.strategies.strangle import StrangleStrategy


def build_default_registry() -> StrategyRegistry:
    reg = StrategyRegistry()

    # Single legs
    reg.register(LongCallStrategy())
    reg.register(LongPutStrategy())
    reg.register(ShortPutStrategy())
    reg.register(ShortCallStrategy())

    # Spreads
    reg.register(BullCallSpreadStrategy())
    reg.register(BearPutSpreadStrategy())
    reg.register(BullPutSpreadStrategy())
    reg.register(BearCallSpreadStrategy())

    # Multi-legs / combos
    reg.register(StraddleStrategy())
    reg.register(ShortStraddleStrategy())
    reg.register(StrangleStrategy())
    reg.register(ShortStrangleStrategy())

    # Boxes / conversion / condor
    reg.register(LongBoxStrategy())
    reg.register(ShortBoxStrategy())
    reg.register(ConversionStrategy())
    reg.register(InverseIronCondorStrategy())

    return reg


