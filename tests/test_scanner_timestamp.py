from __future__ import annotations

from strategy_framework.interface import StrategyConfig, StrategyContext
from strategy_framework.models import Opportunity
from strategy_framework.scanner import scan_symbol_optionchain
from strategy_framework.strategy_type import StrategyType


class _DummyStrategy:
    type: StrategyType = StrategyType.LONG_CALL

    def find_opportunities(self, *, ctx: StrategyContext, strikes: dict, config: StrategyConfig):
        # Return one opportunity with missing timestamp (scanner should fill it).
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
    import strategy_framework.scanner as scanner_mod

    monkeypatch.setattr(scanner_mod, "time", lambda: 1_700_000_000.9)

    opps = scan_symbol_optionchain(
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


