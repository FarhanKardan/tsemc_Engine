from __future__ import annotations

from dataclasses import dataclass
from dataclasses import replace
from datetime import date, datetime
from time import time
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from core.app_config_utils import get_commission_rates_pct_for_symbol
from strategy_framework.interface import Strategy, StrategyConfig, StrategyContext
from strategy_framework.constants import CONTRACT_SIZE
from strategy_framework.margin import calculate_opportunity_margin
from strategy_framework.models import Opportunity
from strategy_framework.pnl import compute_opportunity_pnl
from strategy_framework.strategy_type import StrategyType
from strategy_framework.types import InstrumentType, Side
from strategy_framework.ytm import compute_annualized_ytm


DEFAULT_UNDERLYING_SNAPSHOT_PRICE_KEYS: Tuple[str, ...] = (
    # closingPriceInfo commonly includes pClosing; keep as first-choice constant.
    "pDrCotVal",
    # fallbacks (best-effort)
    "pClosing",
    "price",
)

DEFAULT_OVERVIEW_UNDERLYING_PRICE_KEYS: Tuple[str, ...] = (
    # confirmed name in planning docs
    "pDrCotVal_UA",
    # best-effort fallbacks (some feeds may use these)
    "pClosing_UA",
    "price_UA",
)


def _to_float_or_none(x: Any) -> Optional[float]:
    try:
        if x is None:
            return None
        v = float(x)
        return v
    except Exception:
        return None


def _number_or_inf_to_sortable(x: Any) -> Optional[float]:
    if x is None:
        return None
    if x == "inf":
        return float("inf")
    return _to_float_or_none(x)


def resolve_underlying_price(
    *,
    symbol: str,
    underlying_snapshot: Optional[dict],
    overview: Optional[dict],
    snapshot_price_keys: Sequence[str] = DEFAULT_UNDERLYING_SNAPSHOT_PRICE_KEYS,
    overview_price_keys: Sequence[str] = DEFAULT_OVERVIEW_UNDERLYING_PRICE_KEYS,
) -> Optional[float]:
    """
    Underlying price priority (confirmed):
    1) underlying_overview snapshot (TsetmcService.get_underlying_overview_by_symbol)
    2) overview's pClosing_UA
    """

    # snapshot shape in our repo:
    # underlying_overview[insCode] = {"data": closingPriceInfo, "last_update_*": ...}
    if isinstance(underlying_snapshot, dict):
        data = underlying_snapshot.get("data")
        if isinstance(data, dict):
            for k in snapshot_price_keys:
                v = _to_float_or_none(data.get(k))
                if v is not None and v > 0:
                    return v

    if isinstance(overview, dict):
        for item in overview.values():
            if not isinstance(item, dict):
                continue
            if item.get("lval30_UA") != symbol:
                continue
            for k in overview_price_keys:
                v = _to_float_or_none(item.get(k))
                if v is not None and v > 0:
                    return v

    return None


def remaining_days_by_expiry(*, expiry_date: str, now: Optional[date] = None) -> Optional[int]:
    """
    Compute remaining days to expiry using date-diff (preferred).

    expiry_date format: "YYYYMMDD" (e.g. "20260114" => 2026/01/14)
    """

    if not expiry_date:
        return None

    try:
        exp_str = str(expiry_date)
        exp_dt = datetime.strptime(exp_str, "%Y%m%d").date()
    except Exception:
        return None

    today = now or datetime.utcnow().date()
    delta = (exp_dt - today).days
    return max(int(delta), 0)


def resolve_underlying_inscode(*, symbol: str, underlying_snapshot: Optional[dict], overview: Optional[dict]) -> Optional[str]:
    """
    Best-effort underlying insCode resolution (for filling UNDERLYING legs' OrderbookSource.insCode).
    Priority:
    1) underlying_snapshot fields (if present)
    2) overview uaInsCode / underlying_code
    """

    if isinstance(underlying_snapshot, dict):
        # Sometimes callers may include insCode at top-level or inside data.
        for k in ("insCode", "_insCode", "uaInsCode", "underlying_code"):
            v = underlying_snapshot.get(k)
            if isinstance(v, str) and v:
                return v
        data = underlying_snapshot.get("data")
        if isinstance(data, dict):
            for k in ("insCode", "_insCode", "uaInsCode", "underlying_code"):
                v = data.get(k)
                if isinstance(v, str) and v:
                    return v

    if isinstance(overview, dict):
        for item in overview.values():
            if not isinstance(item, dict):
                continue
            if item.get("lval30_UA") != symbol:
                continue
            v = item.get("uaInsCode") or item.get("underlying_code")
            if isinstance(v, str) and v:
                return v

    return None


@dataclass(frozen=True)
class FilterRule:
    field: str
    op: str  # one of: "gte","lte","eq","in"
    value: Any


@dataclass(frozen=True)
class SortRule:
    field: str
    desc: bool = True
    nulls_last: bool = True


DEFAULT_SORT: Tuple[SortRule, ...] = (
    SortRule("max_profit_percent", desc=True, nulls_last=True),
    SortRule("max_profit", desc=True, nulls_last=True),
    SortRule("max_contracts", desc=True, nulls_last=True),
)


def apply_filters(opps: Iterable[Opportunity], rules: Sequence[FilterRule]) -> List[Opportunity]:
    if not rules:
        return list(opps)

    out: List[Opportunity] = []
    for o in opps:
        ok = True
        for r in rules:
            v = getattr(o, r.field, None)
            if r.op == "gte":
                fv = _number_or_inf_to_sortable(v)
                tv = _to_float_or_none(r.value)
                if fv is None or tv is None or fv < tv:
                    ok = False
                    break
            elif r.op == "lte":
                fv = _number_or_inf_to_sortable(v)
                tv = _to_float_or_none(r.value)
                if fv is None or tv is None or fv > tv:
                    ok = False
                    break
            elif r.op == "eq":
                if v != r.value:
                    ok = False
                    break
            elif r.op == "in":
                try:
                    if v not in set(r.value):
                        ok = False
                        break
                except Exception:
                    ok = False
                    break
            else:
                raise ValueError(f"Unsupported filter op: {r.op}")
        if ok:
            out.append(o)
    return out


def _sort_key_for_rule(o: Opportunity, r: SortRule) -> Tuple[int, float]:
    v = getattr(o, r.field, None)
    fv = _number_or_inf_to_sortable(v)
    if fv is None:
        # nulls last by default
        return (1 if r.nulls_last else 0, 0.0)
    # encode desc into the key so we can keep reverse=False
    return (0, -fv if r.desc else fv)


def apply_sort(opps: Iterable[Opportunity], rules: Optional[Sequence[SortRule]] = None) -> List[Opportunity]:
    rs = list(rules) if rules else list(DEFAULT_SORT)
    return sorted(list(opps), key=lambda o: tuple(_sort_key_for_rule(o, r) for r in rs))


def apply_top_n(opps: Sequence[Opportunity], top_n: Optional[int]) -> List[Opportunity]:
    if top_n is None:
        return list(opps)
    try:
        n = int(top_n)
    except Exception:
        return list(opps)
    if n <= 0:
        return []
    return list(opps[:n])


def scan_symbol_optionchain(
    *,
    strategy: Strategy,
    symbol: str,
    optionchain_by_symbol: dict,
    overview: Optional[dict],
    underlying_snapshot: Optional[dict],
    strategy_config: StrategyConfig,
    app_config: Optional[dict] = None,
    expiry_date: Optional[str] = None,
    filters: Optional[Sequence[FilterRule]] = None,
    sort: Optional[Sequence[SortRule]] = None,
    top_n: Optional[int] = None,
) -> List[Opportunity]:
    """
    Core scanner logic (no IO):
    - iterates (symbol, expiry)
    - resolves underlying price + days-to-expiry
    - runs exactly one strategy
    - filters/sorts/caps results
    """

    if not isinstance(optionchain_by_symbol, dict):
        return []

    def _remaining_days_from_overview(*, exp: str) -> Optional[int]:
        """
        Prefer overview.remainedDay when available (confirmed in planning/docs),
        fall back to date-diff based computation when not present.
        """
        if not isinstance(overview, dict):
            return None
        for item in overview.values():
            if not isinstance(item, dict):
                continue
            if item.get("lval30_UA") != symbol:
                continue
            if str(item.get("endDate") or "") != str(exp):
                continue
            try:
                rd = int(item.get("remainedDay"))
            except Exception:
                rd = None
            if rd is not None and rd >= 0:
                return rd
        return None

    s0 = resolve_underlying_price(symbol=symbol, underlying_snapshot=underlying_snapshot, overview=overview)
    if s0 is None:
        # If we cannot resolve S0 at all, it's safer to return no results.
        return []

    opps: List[Opportunity] = []

    underlying_inscode = resolve_underlying_inscode(symbol=symbol, underlying_snapshot=underlying_snapshot, overview=overview)

    allow_remove_margin_strategies = {
        StrategyType.BULL_CALL_SPREAD,
        StrategyType.STRADDLE,
        StrategyType.STRANGLE,
        StrategyType.CONVERSION,
        StrategyType.LONG_BOX,
        StrategyType.BEAR_PUT_SPREAD,
    }

    expiries = [expiry_date] if expiry_date else list(optionchain_by_symbol.keys())
    for exp in expiries:
        if not exp:
            continue
        expiry_slice = optionchain_by_symbol.get(exp)
        if not isinstance(expiry_slice, dict):
            continue

        # Build contract_name -> insCode mapping for this expiry slice (best-effort).
        contract_to_ins: Dict[str, str] = {}
        for _, info in expiry_slice.items():
            if not isinstance(info, dict):
                continue
            c_name = info.get("calls_contract_name")
            c_code = info.get("calls_insCode")
            if isinstance(c_name, str) and c_name and isinstance(c_code, str) and c_code:
                contract_to_ins[c_name] = c_code
            p_name = info.get("puts_contract_name")
            p_code = info.get("puts_insCode")
            if isinstance(p_name, str) and p_name and isinstance(p_code, str) and p_code:
                contract_to_ins[p_name] = p_code

        ctx = StrategyContext(
            underlying_asset=symbol,
            expiry_date=str(exp),
            remaining_days_to_expiry=_remaining_days_from_overview(exp=str(exp))
            or remaining_days_by_expiry(expiry_date=str(exp)),
            underlying_price=float(s0),
        )
        # Resolve and inject commission rates (percent units) so strategies can compute
        # commission-adjusted break-evens when desired.
        rates = get_commission_rates_pct_for_symbol(app_config or {}, symbol=symbol)
        cfg_for_symbol = replace(strategy_config, commission_rates_pct=dict(rates))
        batch = strategy.find_opportunities(ctx=ctx, strikes=expiry_slice, config=cfg_for_symbol)

        # Fill UI hint centrally for consistency across strategies.
        for o in batch:
            o.allow_remove_margin = o.strategy_type in allow_remove_margin_strategies

        # Fill insCode on orderbook legs (strategies don't currently set it).
        for o in batch:
            for leg in o.orderbook or []:
                if not leg.source or leg.source.insCode:
                    continue
                if leg.leg_type == InstrumentType.UNDERLYING:
                    if isinstance(underlying_inscode, str) and underlying_inscode:
                        leg.source.insCode = underlying_inscode
                    continue
                cn = getattr(leg, "contract_name", None)
                if isinstance(cn, str) and cn in contract_to_ins:
                    leg.source.insCode = contract_to_ins[cn]

        opps.extend(batch)

    # Stamp opportunities with scan-time epoch (seconds).
    found_at = str(int(time()))
    for o in opps:
        if not o.timestamp:
            o.timestamp = found_at

    # Populate commissions centrally (per-leg + totals), using app_config mapping + env defaults.
    # If a strategy already populated commissions (e.g. to adjust break-evens), we keep them.
    rates = get_commission_rates_pct_for_symbol(app_config or {}, symbol=symbol)
    for o in opps:
        already_has_all = True
        for leg in o.orderbook or []:
            if leg.commission is None:
                already_has_all = False
                break
        if already_has_all and o.total_commission is not None:
            # Trust strategy-populated values.
            continue

        missing = False
        buy_total = 0.0
        sell_total = 0.0
        for leg in o.orderbook or []:
            rate_pct: Optional[float]
            if leg.leg_type == InstrumentType.UNDERLYING:
                rate_pct = rates.get("underlying_buy") if leg.side == Side.BUY else rates.get("underlying_sell")
            else:
                rate_pct = rates.get("option_buy") if leg.side == Side.BUY else rates.get("option_sell")

            if rate_pct is None:
                leg.commission = None
                missing = True
                continue

            # Rates are percent units (e.g. 0.00125 means 0.00125%).
            try:
                base = float(CONTRACT_SIZE) * float(leg.execution_price)
                leg.commission = base * float(rate_pct) / 100.0
            except Exception:
                leg.commission = None
                missing = True
                continue

            if leg.side == Side.BUY:
                buy_total += float(leg.commission)
            else:
                sell_total += float(leg.commission)

        if missing:
            o.total_buy_commission = None
            o.total_sell_commission = None
            o.total_commission = None
        else:
            o.total_buy_commission = float(buy_total)
            o.total_sell_commission = float(sell_total)
            o.total_commission = float(buy_total + sell_total)

    # Populate margin centrally (so all strategies benefit) before filter/sort.
    for o in opps:
        o.margin = calculate_opportunity_margin(opp=o)
        if o.margin is not None and o.max_contracts is not None:
            try:
                o.margin_total = float(o.margin) * float(o.max_contracts)
            except Exception:
                o.margin_total = None

    # Fill mark_price for UNDERLYING legs that don't have it (for MTM PnL).
    for o in opps:
        try:
            s0 = float(o.underlying_price)
        except Exception:
            continue
        for leg in o.orderbook or []:
            if leg.leg_type == InstrumentType.UNDERLYING and leg.mark_price is None:
                leg.mark_price = s0

    # Compute PNL (mark-to-market: position value - cost - commissions) for each opportunity.
    for o in opps:
        o.pnl = compute_opportunity_pnl(o)

    # Compute annualized YTM centrally after commissions + margin are populated.
    for o in opps:
        o.ytm = compute_annualized_ytm(o, day_count=float(strategy_config.day_count))

    opps2 = apply_filters(opps, list(filters or []))
    opps3 = apply_sort(opps2, rules=sort)
    return apply_top_n(opps3, top_n)


def scan_symbol_with_registry(
    *,
    registry: Dict[StrategyType, Strategy],
    strategy_type: StrategyType,
    symbol: str,
    optionchain_by_symbol: dict,
    overview: Optional[dict],
    underlying_snapshot: Optional[dict],
    strategy_config: StrategyConfig,
    app_config: Optional[dict] = None,
    expiry_date: Optional[str] = None,
    filters: Optional[Sequence[FilterRule]] = None,
    sort: Optional[Sequence[SortRule]] = None,
    top_n: Optional[int] = None,
) -> List[Opportunity]:
    if strategy_type not in registry:
        raise KeyError(f"Strategy not registered: {strategy_type}")
    return scan_symbol_optionchain(
        strategy=registry[strategy_type],
        symbol=symbol,
        optionchain_by_symbol=optionchain_by_symbol,
        overview=overview,
        underlying_snapshot=underlying_snapshot,
        strategy_config=strategy_config,
        app_config=app_config,
        expiry_date=expiry_date,
        filters=filters,
        sort=sort,
        top_n=top_n,
    )


