from __future__ import annotations

from solon_strategy.interface import StrategyConfig, StrategyContext
from solon_strategy.inputs import ExpirySlice
from solon_strategy.models import Opportunity
from solon_strategy.strategy_type import StrategyType

from tests.scan_test_helpers import scan_for_tests


class _DummyStrategy:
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
                max_profit=0.0,
                max_loss=0.0,
                contract_names=[],
                orderbook=[],
                strike_prices=[],
                max_contracts=1,
            )
        ]


def test_scanner_stamps_epoch_timestamp(monkeypatch):
    import solon_strategy.scanner as scanner_mod

    monkeypatch.setattr(scanner_mod, "time", lambda: 1_700_000_000.9)

    opps = scan_for_tests(
        strategy=_DummyStrategy(),
        symbol="SYM",
        optionchain_by_symbol={"20260114": {}},
        overview={},
        underlying_snapshot={"data": {"pClosing": 100.0}},
        strategy_config=StrategyConfig(),
        expiry_date="20260114",
    )

    assert len(opps) == 1
    assert opps[0].timestamp == "1700000000"
