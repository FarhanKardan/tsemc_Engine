from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

from strategy_framework.interface import Strategy, StrategyConfig, StrategyContext
from strategy_framework.breakeven_commission import maybe_apply_commissions_and_adjust_break_evens
from strategy_framework.models import ExecutionLeg, Opportunity, OrderbookSource, inf, safe_rr
from strategy_framework.pricing import NotExecutable, extract_execution_from_bestlimits
from strategy_framework.strategy_type import StrategyType
from strategy_framework.types import InstrumentType, LatestOptionChainExpirySlice, Side
from strategy_framework.units import to_contract_money, to_contract_number_or_inf


def _as_float_strike(k: str) -> Optional[float]:
    try:
        return float(k)
    except Exception:
        return None


def _mk_sell_call_leg(
    *,
    strike: float,
    contract_name: str,
    best_limits_blob: Optional[dict],
) -> Tuple[Optional[ExecutionLeg], Optional[float], Optional[int], Optional[NotExecutable]]:
    price, vol, price_type, err = extract_execution_from_bestlimits(side=Side.SELL, best_limits_blob=best_limits_blob)
    if err:
        return None, None, None, err

    src = OrderbookSource(
        insCode=None,
        last_update_timestamp=(best_limits_blob or {}).get("last_update_timestamp"),
        last_update_datetime=(best_limits_blob or {}).get("last_update_datetime"),
    )
    leg = ExecutionLeg(
        leg_type=InstrumentType.CALL,
        side=Side.SELL,
        strike=float(strike),
        contract_name=contract_name,
        execution_price_type=price_type,  # type: ignore[arg-type]
        execution_price=float(price),
        execution_volume=int(vol),
        source=src,
    )
    return leg, float(price), int(vol), None


@dataclass(frozen=True)
class ShortCallStrategy(Strategy):
    """
    SHORT_CALL:
    - SELL CALL(K) @ bid

    Confirmed:
    - net_credit = call_bid
    - max_profit = net_credit
    - max_loss = inf (unbounded)
    - break_even = K + net_credit
    - max_profit_percent = null
    - max_loss_percent = inf
    - ytm/annualized_yield skipped until margin formula exists
    """

    type: StrategyType = StrategyType.SHORT_CALL

    def find_opportunities(
        self,
        *,
        ctx: StrategyContext,
        strikes: LatestOptionChainExpirySlice,
        config: StrategyConfig,
    ) -> List[Opportunity]:
        out: List[Opportunity] = []

        for strike_key, info in strikes.items():
            if not isinstance(info, dict):
                continue
            k = _as_float_strike(strike_key)
            if k is None:
                continue

            call_name = str(info.get("calls_contract_name") or "")
            if not call_name:
                continue

            call_ob = info.get("call_orderbook") if isinstance(info.get("call_orderbook"), dict) else None
            leg, c_bid, c_vol, err = _mk_sell_call_leg(
                strike=k,
                contract_name=call_name,
                best_limits_blob=call_ob,
            )
            if err:
                continue

            max_contracts = int(c_vol)
            if max_contracts < int(config.min_required_volume):
                continue

            net_credit = float(c_bid)
            max_profit = net_credit
            break_even = float(k) + net_credit

            notes = "ytm/annualized_yield skipped until margin/capital formula exists"

            # Report cash values per 1 contract (contractSize=1000).
            net_credit_c = to_contract_money(net_credit)
            max_profit_c = to_contract_number_or_inf(max_profit)
            max_loss_c = to_contract_number_or_inf(inf())

            opp = Opportunity(
                strategy_type=self.type,
                underlying_asset=ctx.underlying_asset,
                underlying_price=float(ctx.underlying_price),
                expiry_date=ctx.expiry_date,
                remaining_days_to_expiry=ctx.remaining_days_to_expiry,
                strike_prices=[float(k)],
                contract_names=[call_name],
                orderbook=[leg],
                net_credit=net_credit_c,
                max_profit=max_profit_c,
                max_profit_percent=None,
                max_loss=max_loss_c,
                max_loss_percent=inf(),
                ytm=None,
                annualized_yield=None,
                max_contracts=max_contracts,
                margin=None,
                # Keep RiskReward aligned with existing expected semantics for SHORT_CALL.
                # (This is intentionally not using safe_rr.)
                RiskReward=inf(),
                break_even=break_even,
                notes=notes,
            )
            maybe_apply_commissions_and_adjust_break_evens(opp=opp, commission_rates_pct=config.commission_rates_pct)
            out.append(opp)

        return out


