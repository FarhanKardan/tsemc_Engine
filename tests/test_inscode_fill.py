from __future__ import annotations

from strategy_framework.interface import StrategyConfig, StrategyContext
from strategy_framework.models import ExecutionLeg, Opportunity, OrderbookSource
from strategy_framework.scanner import scan_symbol_optionchain
from strategy_framework.strategy_type import StrategyType
from strategy_framework.types import InstrumentType, Side


class _OneLegStrategy:
    type: StrategyType = StrategyType.SHORT_CALL

    def find_opportunities(self, *, ctx: StrategyContext, strikes: dict, config: StrategyConfig):
        leg = ExecutionLeg(
            leg_type=InstrumentType.CALL,
            side=Side.SELL,
            strike=100.0,
            contract_name="CALL_CONTRACT",
            execution_price_type="BID",
            execution_price=1.0,
            execution_volume=1,
            source=OrderbookSource(insCode=None),
        )
        return [
            Opportunity(
                strategy_type=self.type,
                underlying_asset=ctx.underlying_asset,
                underlying_price=ctx.underlying_price,
                expiry_date=ctx.expiry_date,
                remaining_days_to_expiry=ctx.remaining_days_to_expiry,
                max_profit=0.0,
                max_loss=0.0,
                contract_names=["CALL_CONTRACT"],
                orderbook=[leg],
                strike_prices=[100.0],
                max_contracts=1,
            )
        ]


def test_scanner_fills_leg_source_inscode_from_optionchain():
    optionchain_by_symbol = {
        "20260114": {
            "100": {
                "calls_contract_name": "CALL_CONTRACT",
                "calls_insCode": "123",
                "puts_contract_name": "PUT_CONTRACT",
                "puts_insCode": "456",
            }
        }
    }

    opps = scan_symbol_optionchain(
        strategy=_OneLegStrategy(),
        symbol="SYM",
        optionchain_by_symbol=optionchain_by_symbol,
        overview={},
        underlying_snapshot={"data": {"pClosing": 100.0}},
        strategy_config=StrategyConfig(),
        expiry_date="20260114",
    )

    assert len(opps) == 1
    assert opps[0].orderbook[0].source.insCode == "123"


class _UnderlyingLegStrategy:
    type: StrategyType = StrategyType.CONVERSION

    def find_opportunities(self, *, ctx: StrategyContext, strikes: dict, config: StrategyConfig):
        leg = ExecutionLeg(
            leg_type=InstrumentType.UNDERLYING,
            side=Side.BUY,
            strike=None,
            contract_name=ctx.underlying_asset,
            execution_price_type="CLOSE",
            execution_price=ctx.underlying_price,
            execution_volume=0,
            source=OrderbookSource(insCode=None),
        )
        return [
            Opportunity(
                strategy_type=self.type,
                underlying_asset=ctx.underlying_asset,
                underlying_price=ctx.underlying_price,
                expiry_date=ctx.expiry_date,
                remaining_days_to_expiry=ctx.remaining_days_to_expiry,
                max_profit=0.0,
                max_loss=0.0,
                contract_names=[ctx.underlying_asset],
                orderbook=[leg],
                strike_prices=[],
                max_contracts=1,
            )
        ]


def test_scanner_fills_underlying_leg_inscode_from_overview():
    # overview items contain uaInsCode for the underlying symbol
    overview = {
        "any": {"lval30_UA": "SYM", "uaInsCode": "U123", "pClosing_UA": 100.0},
    }
    opps = scan_symbol_optionchain(
        strategy=_UnderlyingLegStrategy(),
        symbol="SYM",
        optionchain_by_symbol={"20260114": {}},
        overview=overview,
        underlying_snapshot=None,
        strategy_config=StrategyConfig(),
        expiry_date="20260114",
    )
    assert len(opps) == 1
    assert opps[0].orderbook[0].source.insCode == "U123"


