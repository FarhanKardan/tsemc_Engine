from __future__ import annotations

from strategy_framework.interface import StrategyConfig, StrategyContext
from strategy_framework.models import Opportunity, inf
from strategy_framework.scanner import scan_symbol_optionchain
from strategy_framework.strategy_type import StrategyType


class _InfProfitStrategy:
    type: StrategyType = StrategyType.LONG_CALL

    def find_opportunities(self, *, ctx: StrategyContext, strikes: dict, config: StrategyConfig):
        # Strategy returns max_profit=inf with yields unset; scanner should set yields to inf too.
        return [
            Opportunity(
                strategy_type=self.type,
                timestamp=None,
                underlying_asset=ctx.underlying_asset,
                underlying_price=ctx.underlying_price,
                expiry_date=ctx.expiry_date,
                remaining_days_to_expiry=ctx.remaining_days_to_expiry,
                max_profit=inf(),
                max_loss=0.0,
                contract_names=[],
                orderbook=[],
                strike_prices=[],
                ytm=None,
                annualized_yield=None,
                max_contracts=1,
            )
        ]


def test_max_profit_inf_forces_inf_yields():
    opps = scan_symbol_optionchain(
        strategy=_InfProfitStrategy(),
        symbol="SYM",
        optionchain_by_symbol={"20260114": {}},
        overview={"x": {"lval30_UA": "SYM", "uaInsCode": "U123", "pClosing_UA": 100.0}},
        underlying_snapshot=None,
        strategy_config=StrategyConfig(),
        expiry_date="20260114",
    )
    assert len(opps) == 1
    assert opps[0].max_profit == "inf"
    assert opps[0].ytm == "inf"
    assert opps[0].annualized_yield == "inf"


