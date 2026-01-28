import pytest

from strategy_framework.models import Opportunity, inf
from strategy_framework.strategy_type import StrategyType
from strategy_framework.ytm import compute_annualized_ytm


def test_debit_finite_ytm_is_annualized_and_net_of_commissions():
    # net_debit=4000, max_profit=6000 (per 1 contract)
    # commissions: total=200, buy=150
    # profit_after_commission=5800
    # capital_after_commission=4150
    # ytm = (5800/4150)*(365/10)
    opp = Opportunity(
        strategy_type=StrategyType.BULL_CALL_SPREAD,
        underlying_asset="X",
        underlying_price=100.0,
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        max_profit=6000.0,
        max_loss=4000.0,
        net_debit=4000.0,
        total_commission=200.0,
        total_buy_commission=150.0,
        margin=0.0,
    )
    v = compute_annualized_ytm(opp)
    assert v == pytest.approx((5800.0 / 4150.0) * (365.0 / 10.0))


def test_credit_ytm_uses_margin_and_net_of_commissions():
    # credit strategy yield uses margin as capital base.
    # profit_after_commission = 5000-200=4800
    # capital_after_commission = margin(20000)+buy_commission(50)=20050
    opp = Opportunity(
        strategy_type=StrategyType.SHORT_PUT,
        underlying_asset="X",
        underlying_price=100.0,
        expiry_date="20250101",
        remaining_days_to_expiry=20,
        max_profit=5000.0,
        max_loss=10000.0,
        margin=20000.0,
        total_commission=200.0,
        total_buy_commission=50.0,
    )
    v = compute_annualized_ytm(opp)
    assert v == pytest.approx((4800.0 / 20050.0) * (365.0 / 20.0))


def test_mixed_ytm_uses_net_debit_plus_margin_plus_buy_commission():
    opp = Opportunity(
        strategy_type=StrategyType.COVERED_CALL,
        underlying_asset="X",
        underlying_price=100.0,
        expiry_date="20250101",
        remaining_days_to_expiry=30,
        max_profit=7000.0,
        max_loss=9000.0,
        net_debit=93000.0,
        margin=15000.0,
        total_commission=500.0,
        total_buy_commission=300.0,
    )
    profit_after = 7000.0 - 500.0
    capital_after = (93000.0 + 15000.0) + 300.0
    v = compute_annualized_ytm(opp)
    assert v == pytest.approx((profit_after / capital_after) * (365.0 / 30.0))


def test_inf_profit_strategies_force_inf_ytm():
    opp = Opportunity(
        strategy_type=StrategyType.LONG_CALL,
        underlying_asset="X",
        underlying_price=100.0,
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        max_profit=inf(),
        max_loss=1000.0,
        total_commission=1.0,
        total_buy_commission=1.0,
    )
    assert compute_annualized_ytm(opp) == "inf"


