import os

import pytest

from solon_strategy.interface import StrategyConfig, StrategyContext
from solon_strategy.models import ExecutionLeg, Opportunity, OrderbookSource
from tests.scan_test_helpers import scan_for_tests
from solon_strategy.strategy_type import StrategyType
from solon_strategy.types import InstrumentType, Side

from core.app_config_utils import get_commission_rates_pct_for_symbol


def test_get_commission_rates_pct_env_defaults(monkeypatch):
    monkeypatch.setenv("DEFAULT_UNDERLYING_BUY_COMMISSION_PCT", "0.00125")
    monkeypatch.setenv("DEFAULT_UNDERLYING_SELL_COMMISSION_PCT", "0.0015")
    monkeypatch.setenv("DEFAULT_OPTION_BUY_COMMISSION_PCT", "0.002")
    monkeypatch.setenv("DEFAULT_OPTION_SELL_COMMISSION_PCT", "0.003")

    rates = get_commission_rates_pct_for_symbol({}, symbol="اهرم")
    assert rates["underlying_buy"] == 0.00125
    assert rates["underlying_sell"] == 0.0015
    assert rates["option_buy"] == 0.002
    assert rates["option_sell"] == 0.003


def test_get_commission_rates_pct_per_field_fallback(monkeypatch):
    monkeypatch.setenv("DEFAULT_UNDERLYING_BUY_COMMISSION_PCT", "0.01")
    monkeypatch.setenv("DEFAULT_UNDERLYING_SELL_COMMISSION_PCT", "0.02")
    monkeypatch.setenv("DEFAULT_OPTION_BUY_COMMISSION_PCT", "0.03")
    monkeypatch.setenv("DEFAULT_OPTION_SELL_COMMISSION_PCT", "0.04")

    cfg = {
        "commissions_by_symbol": {
            "اهرم": {
                "underlying_buy": 0.1,  # override
                # underlying_sell missing -> env
                "option_buy": "0.5",  # override as string
                # option_sell missing -> env
            }
        }
    }

    rates = get_commission_rates_pct_for_symbol(cfg, symbol="اهرم")
    assert rates["underlying_buy"] == 0.1
    assert rates["underlying_sell"] == 0.02
    assert rates["option_buy"] == 0.5
    assert rates["option_sell"] == 0.04


class _StubStrategy:
    type = StrategyType.CONVERSION

    def find_opportunities(self, *, ctx: StrategyContext, expiry, config: StrategyConfig):
        underlying_leg = ExecutionLeg(
            leg_type=InstrumentType.UNDERLYING,
            side=Side.BUY,
            strike=None,
            contract_name=ctx.underlying_asset,
            execution_price_type="CLOSE",
            execution_price=100.0,
            execution_volume=0,
            source=OrderbookSource(),
        )
        put_leg = ExecutionLeg(
            leg_type=InstrumentType.PUT,
            side=Side.BUY,
            strike=100.0,
            contract_name="P1",
            execution_price_type="ASK",
            execution_price=10.0,
            execution_volume=10,
            source=OrderbookSource(),
        )
        call_leg = ExecutionLeg(
            leg_type=InstrumentType.CALL,
            side=Side.SELL,
            strike=100.0,
            contract_name="C1",
            execution_price_type="BID",
            execution_price=20.0,
            execution_volume=10,
            source=OrderbookSource(),
        )

        return [
            Opportunity(
                strategy_type=self.type,
                underlying_asset=ctx.underlying_asset,
                underlying_price=float(ctx.underlying_price),
                expiry_date=ctx.expiry_date,
                remaining_days_to_expiry=ctx.remaining_days_to_expiry,
                strike_prices=[100.0],
                contract_names=["P1", "C1"],
                orderbook=[underlying_leg, put_leg, call_leg],
                max_profit=0.0,
                max_loss=0.0,
                max_contracts=1,
            )
        ]


def test_scanner_commission_per_leg_and_totals(monkeypatch):
    # Ensure env is clean for this test.
    for k in (
        "DEFAULT_UNDERLYING_BUY_COMMISSION_PCT",
        "DEFAULT_UNDERLYING_SELL_COMMISSION_PCT",
        "DEFAULT_OPTION_BUY_COMMISSION_PCT",
        "DEFAULT_OPTION_SELL_COMMISSION_PCT",
    ):
        monkeypatch.delenv(k, raising=False)

    app_config = {
        "commissions_by_symbol": {
            "اهرم": {
                "underlying_buy": 0.001,
                "underlying_sell": 0.001,
                "option_buy": 0.002,
                "option_sell": 0.003,
            }
        }
    }

    rates = get_commission_rates_pct_for_symbol(app_config, symbol="اهرم")
    out = scan_for_tests(
        strategy=_StubStrategy(),
        symbol="اهرم",
        optionchain_by_symbol={"20260101": {}},
        overview={},
        underlying_snapshot={"data": {"pDrCotVal": 100}},
        strategy_config=StrategyConfig(),
        commission_rates_pct=rates,
    )
    assert len(out) == 1
    opp = out[0]

    # Commission math (per 1 contract, CONTRACT_SIZE=1000):
    # underlying BUY: 1000*100*0.001/100 = 1.0
    # put BUY:        1000*10*0.002/100  = 0.2
    # call SELL:      1000*20*0.003/100  = 0.6
    assert opp.orderbook[0].commission == 1.0
    assert opp.orderbook[1].commission == 0.2
    assert opp.orderbook[2].commission == 0.6

    assert opp.total_buy_commission == 1.2
    assert opp.total_sell_commission == 0.6
    assert opp.total_commission == pytest.approx(1.8)


