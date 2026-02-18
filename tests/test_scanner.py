from dataclasses import dataclass

from strategy_framework.interface import StrategyConfig, StrategyContext
from strategy_framework.models import Opportunity
from strategy_framework.scanner import FilterRule, SortRule, scan_symbol_optionchain
from strategy_framework.strategy_type import StrategyType
from strategy_framework.types import LatestOptionChainExpirySlice


@dataclass(frozen=True)
class _FakeStrategy:
    type: StrategyType = StrategyType.LONG_PUT

    def find_opportunities(self, *, ctx: StrategyContext, strikes: LatestOptionChainExpirySlice, config: StrategyConfig):
        # Emit one opp per strike with deterministic values for sorting/filtering tests.
        out = []
        for k in strikes.keys():
            out.append(
                Opportunity(
                    strategy_type=self.type,
                    underlying_asset=ctx.underlying_asset,
                    underlying_price=ctx.underlying_price,
                    expiry_date=ctx.expiry_date,
                    remaining_days_to_expiry=ctx.remaining_days_to_expiry,
                    strike_prices=[float(k)],
                    contract_names=[f"X{k}"],
                    orderbook=[],
                    max_profit=float(k),
                    max_loss=1.0,
                    max_profit_percent=float(k),
                    max_loss_percent=100.0,
                    max_contracts=int(config.min_required_volume),
                )
            )
        return out


def test_scanner_resolves_underlying_from_snapshot_and_remaining_days_from_overview_and_sorts():
    strategy = _FakeStrategy()
    cfg = StrategyConfig(min_required_volume=1, day_count=365)

    optionchain_by_symbol = {
        "20250101": {"1": {}, "2": {}},
        "20250102": {"3": {}},
    }

    overview = {
        "opt1": {"lval30_UA": "X", "endDate": "20250101", "remainedDay": 10, "pClosing_UA": 999},
        "opt2": {"lval30_UA": "X", "endDate": "20250102", "remainedDay": 20, "pClosing_UA": 999},
    }
    underlying_snapshot = {"data": {"pClosing": 12345}}

    opps = scan_symbol_optionchain(
        strategy=strategy,
        symbol="X",
        optionchain_by_symbol=optionchain_by_symbol,
        overview=overview,
        underlying_snapshot=underlying_snapshot,
        strategy_config=cfg,
    )

    # default sort: max_profit_percent desc => strike 3 then 2 then 1
    assert [o.strike_prices[0] for o in opps] == [3.0, 2.0, 1.0]
    assert all(o.underlying_price == 12345.0 for o in opps)
    # PNL is mark-to-market; fake strategy has empty orderbook and no net_debit so pnl is None
    assert all(hasattr(o, "pnl") for o in opps)
    assert opps[0].pnl is None
    # ensure remained days came through per expiry
    by_exp = {o.expiry_date: o.remaining_days_to_expiry for o in opps}
    assert by_exp["20250101"] == 10
    assert by_exp["20250102"] == 20


def test_scanner_filters_and_topn():
    strategy = _FakeStrategy()
    cfg = StrategyConfig(min_required_volume=1, day_count=365)

    optionchain_by_symbol = {"20250101": {"1": {}, "2": {}, "3": {}}}
    overview = {"opt": {"lval30_UA": "X", "endDate": "20250101", "remainedDay": 10, "pClosing_UA": 100}}

    opps = scan_symbol_optionchain(
        strategy=strategy,
        symbol="X",
        optionchain_by_symbol=optionchain_by_symbol,
        overview=overview,
        underlying_snapshot=None,  # force overview fallback
        strategy_config=cfg,
        filters=[FilterRule(field="max_profit", op="gte", value=2)],
        sort=[SortRule(field="max_profit", desc=True)],
        top_n=1,
    )

    assert len(opps) == 1
    assert opps[0].max_profit == 3.0
    assert opps[0].underlying_price == 100.0


def test_scanner_all_expiries_then_filter_sort_topn():
    """When expiry_date is not set, scan runs over all expiries; filter/sort/top_n are applied on the combined list."""
    strategy = _FakeStrategy()
    cfg = StrategyConfig(min_required_volume=1, day_count=365)

    optionchain_by_symbol = {
        "20250101": {"1": {}, "2": {}},
        "20250102": {"3": {}, "4": {}},
    }
    overview = {
        "opt1": {"lval30_UA": "X", "endDate": "20250101", "remainedDay": 10, "pClosing_UA": 100},
        "opt2": {"lval30_UA": "X", "endDate": "20250102", "remainedDay": 20, "pClosing_UA": 100},
    }
    underlying_snapshot = {"data": {"pClosing": 100}}

    # No expiry_date => all expiries scanned; no filter/sort/top_n => all opportunities returned
    all_opps = scan_symbol_optionchain(
        strategy=strategy,
        symbol="X",
        optionchain_by_symbol=optionchain_by_symbol,
        overview=overview,
        underlying_snapshot=underlying_snapshot,
        strategy_config=cfg,
        expiry_date=None,
    )
    expiries_seen = {o.expiry_date for o in all_opps}
    assert expiries_seen == {"20250101", "20250102"}, "expected opportunities from both expiries"
    assert len(all_opps) == 4

    # Filter + sort + top_n applied on the combined list: max_profit >= 2, sort desc, top_n=1 => single best
    filtered = scan_symbol_optionchain(
        strategy=strategy,
        symbol="X",
        optionchain_by_symbol=optionchain_by_symbol,
        overview=overview,
        underlying_snapshot=underlying_snapshot,
        strategy_config=cfg,
        expiry_date=None,
        filters=[FilterRule(field="max_profit", op="gte", value=2)],
        sort=[SortRule(field="max_profit", desc=True)],
        top_n=1,
    )
    assert len(filtered) == 1
    assert filtered[0].max_profit == 4.0
    assert filtered[0].expiry_date == "20250102"
