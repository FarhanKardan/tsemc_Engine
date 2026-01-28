from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

from strategy_framework.interface import Strategy, StrategyConfig, StrategyContext
from strategy_framework.breakeven_commission import maybe_apply_commissions_and_adjust_break_evens
from strategy_framework.models import ExecutionLeg, Opportunity, OrderbookSource, inf
from strategy_framework.pricing import NotExecutable, extract_execution_from_bestlimits
from strategy_framework.strategy_type import StrategyType
from strategy_framework.types import InstrumentType, LatestOptionChainExpirySlice, Side
from strategy_framework.units import to_contract_money, to_contract_number_or_inf


def _as_float_strike(k: str) -> Optional[float]:
    try:
        return float(k)
    except Exception:
        return None


def _mk_leg(
    *,
    leg_type: InstrumentType,
    strike: float,
    contract_name: str,
    best_limits_blob: Optional[dict],
) -> Tuple[Optional[ExecutionLeg], Optional[float], Optional[int], Optional[NotExecutable]]:
    # Short strangle sells both legs -> BID execution
    price, vol, price_type, err = extract_execution_from_bestlimits(side=Side.SELL, best_limits_blob=best_limits_blob)
    if err:
        return None, None, None, err

    src = OrderbookSource(
        insCode=None,
        last_update_timestamp=(best_limits_blob or {}).get("last_update_timestamp"),
        last_update_datetime=(best_limits_blob or {}).get("last_update_datetime"),
    )
    leg = ExecutionLeg(
        leg_type=leg_type,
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
class ShortStrangleStrategy(Strategy):
    """
    SHORT_STRANGLE (credit):
    - SELL PUT(Kp) @ bid
    - SELL CALL(Kc) @ bid
    Constraint (confirmed): Kp < S0 < Kc

    As confirmed:
    - max_profit = net_credit
    - max_loss = inf
    - max_profit_percent = null
    - max_loss_percent = inf
    - skip ytm/annualized_yield until margin/capital formula exists
    """

    type: StrategyType = StrategyType.SHORT_STRANGLE

    def find_opportunities(
        self,
        *,
        ctx: StrategyContext,
        strikes: LatestOptionChainExpirySlice,
        config: StrategyConfig,
    ) -> List[Opportunity]:
        strike_vals: List[Tuple[float, str]] = []
        for k in strikes.keys():
            fv = _as_float_strike(k)
            if fv is None:
                continue
            strike_vals.append((fv, k))
        strike_vals.sort(key=lambda x: x[0])

        out: List[Opportunity] = []
        n = len(strike_vals)
        if n < 2:
            return out

        s0 = float(ctx.underlying_price)

        for i in range(n):
            kp, kp_key = strike_vals[i]
            if not (kp < s0):
                continue
            info_p = strikes.get(kp_key)
            if not isinstance(info_p, dict):
                continue
            put_name = str(info_p.get("puts_contract_name") or "")
            put_ob = info_p.get("put_orderbook") if isinstance(info_p.get("put_orderbook"), dict) else None
            if not put_name:
                continue

            for j in range(i + 1, n):
                kc, kc_key = strike_vals[j]
                if not (s0 < kc):
                    continue
                info_c = strikes.get(kc_key)
                if not isinstance(info_c, dict):
                    continue
                call_name = str(info_c.get("calls_contract_name") or "")
                call_ob = info_c.get("call_orderbook") if isinstance(info_c.get("call_orderbook"), dict) else None
                if not call_name:
                    continue

                opp = self._candidate(
                    ctx=ctx,
                    kp=kp,
                    put_name=put_name,
                    put_ob=put_ob,
                    kc=kc,
                    call_name=call_name,
                    call_ob=call_ob,
                    config=config,
                )
                if opp is not None:
                    out.append(opp)

        return out

    def _candidate(
        self,
        *,
        ctx: StrategyContext,
        kp: float,
        put_name: str,
        put_ob: Optional[dict],
        kc: float,
        call_name: str,
        call_ob: Optional[dict],
        config: StrategyConfig,
    ) -> Optional[Opportunity]:
        leg_put, p_bid, p_vol, err = _mk_leg(
            leg_type=InstrumentType.PUT,
            strike=kp,
            contract_name=put_name,
            best_limits_blob=put_ob,
        )
        if err:
            return None

        leg_call, c_bid, c_vol, err = _mk_leg(
            leg_type=InstrumentType.CALL,
            strike=kc,
            contract_name=call_name,
            best_limits_blob=call_ob,
        )
        if err:
            return None

        max_contracts = min(int(p_vol), int(c_vol))
        if max_contracts < int(config.min_required_volume):
            return None

        net_credit = float(p_bid) + float(c_bid)
        break_even_lower = float(kp) - net_credit
        break_even_upper = float(kc) + net_credit

        notes = "ytm/annualized_yield skipped until margin/capital formula exists"

        # Report cash values per 1 contract (contractSize=1000).
        net_credit_c = to_contract_money(net_credit)
        max_profit_c = to_contract_number_or_inf(net_credit)
        max_loss_c = to_contract_number_or_inf(inf())

        opp = Opportunity(
            strategy_type=self.type,
            underlying_asset=ctx.underlying_asset,
            underlying_price=float(ctx.underlying_price),
            expiry_date=ctx.expiry_date,
            remaining_days_to_expiry=ctx.remaining_days_to_expiry,
            strike_prices=[float(kp), float(kc)],
            contract_names=[put_name, call_name],
            orderbook=[leg_put, leg_call],
            net_credit=net_credit_c,
            max_profit=max_profit_c,
            max_profit_percent=None,
            max_loss=max_loss_c,
            max_loss_percent=inf(),
            ytm=None,
            annualized_yield=None,
            max_contracts=max_contracts,
            margin=None,
            RiskReward=None,
            break_even_lower=break_even_lower,
            break_even_upper=break_even_upper,
            notes=notes,
        )
        maybe_apply_commissions_and_adjust_break_evens(opp=opp, commission_rates_pct=config.commission_rates_pct)
        return opp


