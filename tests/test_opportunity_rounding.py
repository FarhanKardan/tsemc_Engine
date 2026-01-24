from strategy_framework.models import Opportunity, inf
from strategy_framework.strategy_type import StrategyType


def test_opportunity_model_dump_json_rounds_calculated_fields_half_up_to_2dp():
    opp = Opportunity(
        strategy_type=StrategyType.LONG_PUT,
        underlying_asset="X",
        underlying_price=123.456789,
        expiry_date="20250101",
        # Money-like fields (NumberOrInf)
        max_profit=1.005,  # half-up => 1.01
        max_loss=2.675,  # half-up => 2.68
        # Optional NumberOrInf
        max_profit_percent=12.3456,  # => 12.35
        max_loss_percent=None,
        ytm=0.33335,  # => 0.33 (half-up at 5 in 3rd dp depends; here 0.33335 -> 0.33)
        annualized_yield=0.335,  # => 0.34
        RiskReward=1.2345,  # => 1.23
        # Optional float fields
        net_debit=10.999,  # => 11.00 (serialized as 11.0 in JSON)
        net_credit=None,
        margin=100.555,  # => 100.56
        margin_total=None,
        break_even=99.995,  # => 100.00 (serialized as 100.0)
        break_even_lower=None,
        break_even_upper=101.234,  # => 101.23
        strike_prices=[100.001, 110.009],  # => [100.00, 110.01] (serialized as [100.0, 110.01])
    )

    dumped = opp.model_dump(mode="json")

    assert dumped["max_profit"] == 1.01
    assert dumped["max_loss"] == 2.68
    assert dumped["max_profit_percent"] == 12.35
    assert dumped["max_loss_percent"] is None
    assert dumped["annualized_yield"] == 0.34
    assert dumped["RiskReward"] == 1.23

    assert dumped["net_debit"] == 11.0
    assert dumped["net_credit"] is None
    assert dumped["margin"] == 100.56
    assert dumped["margin_total"] is None
    assert dumped["break_even"] == 100.0
    assert dumped["break_even_lower"] is None
    assert dumped["break_even_upper"] == 101.23
    assert dumped["strike_prices"] == [100.0, 110.01]


def test_opportunity_model_dump_json_does_not_round_inf():
    opp = Opportunity(
        strategy_type=StrategyType.LONG_CALL,
        underlying_asset="X",
        underlying_price=100.0,
        expiry_date="20250101",
        max_profit=inf(),
        max_loss=1.005,
    )

    dumped = opp.model_dump(mode="json")
    assert dumped["max_profit"] == "inf"
    assert dumped["max_loss"] == 1.01


