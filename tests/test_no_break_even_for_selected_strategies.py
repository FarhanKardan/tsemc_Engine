from strategy_framework.models import Opportunity
from strategy_framework.strategy_type import StrategyType


def test_no_break_even_fields_for_long_box_short_box_and_conversion():
    for st in (StrategyType.LONG_BOX, StrategyType.SHORT_BOX, StrategyType.CONVERSION):
        opp = Opportunity(
            strategy_type=st,
            underlying_asset="X",
            underlying_price=100.0,
            expiry_date="20250101",
            max_profit=1.0,
            max_loss=1.0,
            break_even=123.45,
            break_even_lower=1.23,
            break_even_upper=4.56,
        )

        dumped = opp.model_dump(mode="json")
        assert dumped["break_even"] is None
        assert dumped["break_even_lower"] is None
        assert dumped["break_even_upper"] is None


