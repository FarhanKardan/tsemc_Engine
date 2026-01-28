from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

from strategy_framework.interface import Strategy, StrategyConfig, StrategyContext
from strategy_framework.breakeven_commission import maybe_apply_commissions_and_adjust_break_evens
from strategy_framework.models import ExecutionLeg, Opportunity, OrderbookSource, safe_rr
from strategy_framework.pricing import NotExecutable, extract_execution_from_bestlimits
from strategy_framework.strategy_type import StrategyType
from strategy_framework.types import InstrumentType, LatestOptionChainExpirySlice, Side
from strategy_framework.units import to_contract_money, to_contract_number_or_inf


def _as_float_strike(k: str) -> Optional[float]:
    try:
        return float(k)
    except Exception:
        return None


def _mk_underlying_leg(*, side: Side, underlying_asset: str, underlying_price: float) -> ExecutionLeg:
    """
    Underlying execution placeholder: CLOSE proxy (no orderbook yet).
    """

    return ExecutionLeg(
        leg_type=InstrumentType.UNDERLYING,
        side=side,
        strike=None,
        contract_name=underlying_asset,
        execution_price_type="CLOSE",
        execution_price=float(underlying_price),
        execution_volume=0,
        source=OrderbookSource(insCode=None),
    )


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
class CoveredCallStrategy(Strategy):
    """
    COVERED_CALL:
    - BUY UNDERLYING @ close (proxy)
    - SELL CALL(K) @ bid

    Yields are skipped for now.
    """

    type: StrategyType = StrategyType.COVERED_CALL

    def find_opportunities(
        self,
        *,
        ctx: StrategyContext,
        strikes: LatestOptionChainExpirySlice,
        config: StrategyConfig,
    ) -> List[Opportunity]:
        out: List[Opportunity] = []

        s0 = float(ctx.underlying_price)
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

            leg_call_sell, c_bid, c_vol, err = _mk_sell_call_leg(
                strike=k,
                contract_name=call_name,
                best_limits_blob=call_ob,
            )
            if err:
                continue

            max_contracts = int(c_vol)
            if max_contracts < int(config.min_required_volume):
                continue

            # Underlying leg (proxy at close)
            leg_underlying_buy = _mk_underlying_leg(
                side=Side.BUY,
                underlying_asset=ctx.underlying_asset,
                underlying_price=s0,
            )

            # Per-unit economics:
            # net_debit = S0 - C_bid
            net_debit = float(s0) - float(c_bid)
            max_profit = (float(k) - float(s0)) + float(c_bid)
            max_loss = float(s0) - float(c_bid)
            break_even = float(s0) - float(c_bid)

            # Keep max_loss non-negative (should be in normal markets).
            max_loss = max(float(max_loss), 0.0)

            if max_loss > 0:
                max_profit_percent = (float(max_profit) / float(max_loss)) * 100.0
                max_loss_percent = 100.0
            else:
                max_profit_percent = None
                max_loss_percent = None

            # Report cash values per 1 contract (contractSize=1000).
            net_debit_c = to_contract_money(net_debit)
            max_profit_c = to_contract_number_or_inf(max_profit)
            max_loss_c = to_contract_number_or_inf(max_loss)

            opp = Opportunity(
                strategy_type=self.type,
                underlying_asset=ctx.underlying_asset,
                underlying_price=float(ctx.underlying_price),
                expiry_date=ctx.expiry_date,
                remaining_days_to_expiry=ctx.remaining_days_to_expiry,
                strike_prices=[float(k)],
                contract_names=[ctx.underlying_asset, call_name],
                orderbook=[leg_underlying_buy, leg_call_sell],
                net_debit=net_debit_c,
                max_profit=max_profit_c,
                max_profit_percent=max_profit_percent,
                max_loss=max_loss_c,
                max_loss_percent=max_loss_percent,
                ytm=None,
                annualized_yield=None,
                max_contracts=max_contracts,
                margin=None,
                RiskReward=safe_rr(max_profit_c, max_loss_c),
                break_even=break_even,
                notes="ytm/annualized_yield skipped until margin/capital formula exists",
            )
            maybe_apply_commissions_and_adjust_break_evens(opp=opp, commission_rates_pct=config.commission_rates_pct)
            out.append(opp)

        return out


