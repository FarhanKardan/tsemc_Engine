from __future__ import annotations

from solon_strategy.interface import StrategyConfig, StrategyContext
from solon_strategy.inputs import ExpirySlice
from solon_strategy.models import Opportunity, inf
from solon_strategy.strategy_type import StrategyType

from tests.scan_test_helpers import scan_for_tests


class _InfProfitStrategy:
    type: StrategyType = StrategyType.LONG_CALL

    def find_opportunities(self, *, ctx: StrategyContext, expiry: ExpirySlice, config: StrategyConfig):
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
                max_contracts=1,
            )
        ]


def test_max_profit_inf_forces_inf_yields():
    opps = scan_for_tests(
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
