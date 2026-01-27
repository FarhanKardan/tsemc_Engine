from strategy_framework.interface import StrategyConfig, StrategyContext
from strategy_framework.strategies.protective_put import ProtectivePutStrategy
from strategy_framework.constants import CONTRACT_SIZE


def _bestlimits(bid: int, bid_vol: int, ask: int, ask_vol: int):
    return {
        "bestLimits": [
            {
                "pMeDem": bid,
                "qTitMeDem": bid_vol,
                "pMeOf": ask,
                "qTitMeOf": ask_vol,
            }
        ],
        "last_update_timestamp": 1,
        "last_update_datetime": "x",
    }


def test_protective_put_skips_when_leg_not_executable():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=100.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)
    strikes = {"90": {"puts_contract_name": "P90", "put_orderbook": {"bestLimits": []}}}
    assert ProtectivePutStrategy().find_opportunities(ctx=ctx, strikes=strikes, config=config) == []


def test_protective_put_computes_break_even_and_inf_profit():
    ctx = StrategyContext(
        underlying_asset="X",
        expiry_date="20250101",
        remaining_days_to_expiry=10,
        underlying_price=100.0,
    )
    config = StrategyConfig(min_required_volume=1, day_count=365)

    # K=95, put ask 3
    # net_debit = 103
    # break_even = 103
    # max_loss = net_debit - K = 8
    strikes = {
        "95": {
            "puts_contract_name": "P95",
            "put_orderbook": _bestlimits(bid=2, bid_vol=10, ask=3, ask_vol=9),
        }
    }

    opps = ProtectivePutStrategy().find_opportunities(ctx=ctx, strikes=strikes, config=config)
    assert len(opps) == 1
    opp = opps[0]
    assert opp.net_debit == 103.0 * CONTRACT_SIZE
    assert opp.max_profit == "inf"
    assert opp.max_loss == 8.0 * CONTRACT_SIZE
    assert opp.break_even == 103.0
    assert opp.max_contracts == 9


