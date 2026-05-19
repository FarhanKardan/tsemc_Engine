from dataclasses import dataclass

from solon_strategy.interface import StrategyConfig, StrategyContext
from solon_strategy.inputs import ExpirySlice
from solon_strategy.models import Opportunity
from solon_strategy.strategy_type import StrategyType

from tests.scan_test_helpers import scan_for_tests


@dataclass
class _OneOppStrategy:
    type: StrategyType

    def find_opportunities(self, *, ctx: StrategyContext, expiry: ExpirySlice, config: StrategyConfig):
        return [
            Opportunity(
                strategy_type=self.type,
                underlying_asset=ctx.underlying_asset,
                underlying_price=ctx.underlying_price,
                expiry_date=ctx.expiry_date,
                remaining_days_to_expiry=ctx.remaining_days_to_expiry,
                strike_prices=[1.0],
                contract_names=[],
                orderbook=[],
                max_profit=1.0,
                max_loss=1.0,
            )
        ]


def test_scanner_sets_allow_remove_margin_only_for_allowed_strategies():
    allowed = {
        StrategyType.BULL_CALL_SPREAD,
        StrategyType.STRADDLE,
        StrategyType.STRANGLE,
        StrategyType.CONVERSION,
        StrategyType.LONG_BOX,
        StrategyType.BEAR_PUT_SPREAD,
    }

    optionchain_by_symbol = {"20250101": {"1": {}}}
    overview = {"opt": {"lval30_UA": "X", "endDate": "20250101", "remainedDay": 10, "pClosing_UA": 100}}
    underlying_snapshot = {"data": {"pClosing": 123.0}}
    cfg = StrategyConfig(min_required_volume=1, day_count=365)

    for st in StrategyType:
        opps = scan_for_tests(
            strategy=_OneOppStrategy(type=st),
            symbol="X",
            optionchain_by_symbol=optionchain_by_symbol,
            overview=overview,
            underlying_snapshot=underlying_snapshot,
            strategy_config=cfg,
        )
        assert len(opps) == 1
        assert opps[0].strategy_type == st
        assert opps[0].allow_remove_margin is (st in allowed)
