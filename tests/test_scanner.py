from dataclasses import dataclass, replace
from typing import List

from adapters.tsetmc.strategy_inputs import build_expiry_scan_inputs, resolve_underlying_price
from solon_strategy.scanner import ExpiryScanInput
from solon_strategy.interface import StrategyConfig, StrategyContext
from solon_strategy.inputs import ExpirySlice, StrikeMarket
from solon_strategy.models import Opportunity
from solon_strategy.scanner import FilterRule, SortRule, scan_symbol
from solon_strategy.strategy_type import StrategyType


@dataclass(frozen=True)
class _FakeStrategy:
    type: StrategyType = StrategyType.LONG_PUT

    def find_opportunities(
        self, *, ctx: StrategyContext, expiry: ExpirySlice, config: StrategyConfig
    ) -> List[Opportunity]:
        out = []
        for sm in expiry.strikes:
            k = float(sm.strike)
            out.append(
                Opportunity(
                    strategy_type=self.type,
                    underlying_asset=ctx.underlying_asset,
                    underlying_price=ctx.underlying_price,
                    expiry_date=ctx.expiry_date,
                    remaining_days_to_expiry=ctx.remaining_days_to_expiry,
                    strike_prices=[k],
                    contract_names=[f"X{k}"],
                    orderbook=[],
                    max_profit=k,
                    max_loss=1.0,
                    max_profit_percent=k,
                    max_loss_percent=100.0,
                    max_contracts=int(config.min_required_volume),
                )
            )
        return out


def _scan(
    *,
    strategy,
    symbol: str,
    optionchain_by_symbol: dict,
    overview: dict,
    underlying_snapshot: dict | None,
    cfg: StrategyConfig,
    **kwargs,
):
    s0 = resolve_underlying_price(
        symbol=symbol,
        underlying_snapshot=underlying_snapshot,
        overview=overview,
    )
    expiries = build_expiry_scan_inputs(
        symbol=symbol,
        optionchain_by_symbol=optionchain_by_symbol,
        overview=overview,
        expiry_date=kwargs.pop("expiry_date", None),
    )
    filled: List[ExpiryScanInput] = []
    for entry in expiries:
        if not entry.expiry.strikes:
            raw = optionchain_by_symbol.get(entry.expiry_date, {})
            strikes = [
                StrikeMarket(strike=float(k))
                for k in (raw.keys() if isinstance(raw, dict) else [])
                if _is_float_key(str(k))
            ]
            filled.append(replace(entry, expiry=ExpirySlice(strikes=strikes)))
        else:
            filled.append(entry)
    expiries = filled

    return scan_symbol(
        strategy=strategy,
        symbol=symbol,
        underlying_price=float(s0),
        expiries=expiries,
        strategy_config=cfg,
        commission_rates_pct={},
        **kwargs,
    )


def _is_float_key(k: str) -> bool:
    try:
        float(k)
        return True
    except Exception:
        return False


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

    opps = _scan(
        strategy=strategy,
        symbol="X",
        optionchain_by_symbol=optionchain_by_symbol,
        overview=overview,
        underlying_snapshot=underlying_snapshot,
        cfg=cfg,
    )

    assert [o.strike_prices[0] for o in opps] == [3.0, 2.0, 1.0]
    assert all(o.underlying_price == 12345.0 for o in opps)
    by_exp = {o.expiry_date: o.remaining_days_to_expiry for o in opps}
    assert by_exp["20250101"] == 10
    assert by_exp["20250102"] == 20


def test_scanner_filters_and_topn():
    strategy = _FakeStrategy()
    cfg = StrategyConfig(min_required_volume=1, day_count=365)

    optionchain_by_symbol = {"20250101": {"1": {}, "2": {}, "3": {}}}
    overview = {"opt": {"lval30_UA": "X", "endDate": "20250101", "remainedDay": 10, "pClosing_UA": 100}}

    opps = _scan(
        strategy=strategy,
        symbol="X",
        optionchain_by_symbol=optionchain_by_symbol,
        overview=overview,
        underlying_snapshot=None,
        cfg=cfg,
        filters=[FilterRule(field="max_profit", op="gte", value=2)],
        sort=[SortRule(field="max_profit", desc=True)],
        top_n=1,
    )

    assert len(opps) == 1
    assert opps[0].max_profit == 3.0
    assert opps[0].underlying_price == 100.0


def test_scanner_all_expiries_then_filter_sort_topn():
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

    all_opps = _scan(
        strategy=strategy,
        symbol="X",
        optionchain_by_symbol=optionchain_by_symbol,
        overview=overview,
        underlying_snapshot=underlying_snapshot,
        cfg=cfg,
        expiry_date=None,
    )
    expiries_seen = {o.expiry_date for o in all_opps}
    assert expiries_seen == {"20250101", "20250102"}
    assert len(all_opps) == 4

    filtered = _scan(
        strategy=strategy,
        symbol="X",
        optionchain_by_symbol=optionchain_by_symbol,
        overview=overview,
        underlying_snapshot=underlying_snapshot,
        cfg=cfg,
        expiry_date=None,
        filters=[FilterRule(field="max_profit", op="gte", value=2)],
        sort=[SortRule(field="max_profit", desc=True)],
        top_n=1,
    )
    assert len(filtered) == 1
    assert filtered[0].max_profit == 4.0
    assert filtered[0].expiry_date == "20250102"
