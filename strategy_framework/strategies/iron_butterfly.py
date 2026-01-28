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


def _choose_center_strike(strike_vals: List[Tuple[float, str]], *, s0: float) -> Tuple[float, str]:
    """
    Choose K2 as the strike closest to S0.
    Tie-break: prefer the higher strike (so with S0=105 and strikes 100/110, pick 110).
    """

    return min(strike_vals, key=lambda t: (abs(t[0] - s0), -t[0]))


def _mk_leg(
    *,
    leg_type: InstrumentType,
    side: Side,
    strike: float,
    contract_name: str,
    best_limits_blob: Optional[dict],
) -> Tuple[Optional[ExecutionLeg], Optional[float], Optional[int], Optional[NotExecutable]]:
    price, vol, price_type, err = extract_execution_from_bestlimits(side=side, best_limits_blob=best_limits_blob)
    if err:
        return None, None, None, err

    src = OrderbookSource(
        insCode=None,
        last_update_timestamp=(best_limits_blob or {}).get("last_update_timestamp"),
        last_update_datetime=(best_limits_blob or {}).get("last_update_datetime"),
    )
    leg = ExecutionLeg(
        leg_type=leg_type,
        side=side,
        strike=float(strike),
        contract_name=contract_name,
        execution_price_type=price_type,  # type: ignore[arg-type]
        execution_price=float(price),
        execution_volume=int(vol),
        source=src,
    )
    return leg, float(price), int(vol), None


@dataclass(frozen=True)
class IronButterflyStrategy(Strategy):
    """
    IRON_BUTTERFLY (credit, defined risk):
    - BUY PUT(K1)  @ ask
    - SELL PUT(K2) @ bid
    - SELL CALL(K2) @ bid
    - BUY CALL(K3)  @ ask
    with K1 < K2 < K3

    Constraints:
    - require K1 < S0 < K3
    - choose K2 as the strike closest to S0 (center)

    Yields are skipped for now.
    """

    type: StrategyType = StrategyType.IRON_BUTTERFLY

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
        if n < 3:
            return out

        s0 = float(ctx.underlying_price)

        # Choose center K2 as closest strike to S0 (tie-break: higher strike).
        k2, k2_key = _choose_center_strike(strike_vals, s0=s0)
        # Require K1 < S0 < K3; thus k2 must have some lower and higher strikes around it.
        if not (strike_vals[0][0] < s0 < strike_vals[-1][0]):
            return out

        info2 = strikes.get(k2_key)
        if not isinstance(info2, dict):
            return out
        p2_name = str(info2.get("puts_contract_name") or "")
        c2_name = str(info2.get("calls_contract_name") or "")
        p2_ob = info2.get("put_orderbook") if isinstance(info2.get("put_orderbook"), dict) else None
        c2_ob = info2.get("call_orderbook") if isinstance(info2.get("call_orderbook"), dict) else None
        if not (p2_name and c2_name):
            return out

        # Iterate wings K1 < K2 < K3.
        for i in range(n):
            k1, k1_key = strike_vals[i]
            if not (k1 < k2 and k1 < s0):
                continue
            info1 = strikes.get(k1_key)
            if not isinstance(info1, dict):
                continue
            p1_name = str(info1.get("puts_contract_name") or "")
            p1_ob = info1.get("put_orderbook") if isinstance(info1.get("put_orderbook"), dict) else None
            if not p1_name:
                continue

            for j in range(n):
                k3, k3_key = strike_vals[j]
                if not (k2 < k3 and s0 < k3):
                    continue
                info3 = strikes.get(k3_key)
                if not isinstance(info3, dict):
                    continue
                c3_name = str(info3.get("calls_contract_name") or "")
                c3_ob = info3.get("call_orderbook") if isinstance(info3.get("call_orderbook"), dict) else None
                if not c3_name:
                    continue

                opp = self._candidate(
                    ctx=ctx,
                    k1=k1,
                    p1_name=p1_name,
                    p1_ob=p1_ob,
                    k2=k2,
                    p2_name=p2_name,
                    p2_ob=p2_ob,
                    c2_name=c2_name,
                    c2_ob=c2_ob,
                    k3=k3,
                    c3_name=c3_name,
                    c3_ob=c3_ob,
                    config=config,
                )
                if opp is not None:
                    out.append(opp)

        return out

    def _candidate(
        self,
        *,
        ctx: StrategyContext,
        k1: float,
        p1_name: str,
        p1_ob: Optional[dict],
        k2: float,
        p2_name: str,
        p2_ob: Optional[dict],
        c2_name: str,
        c2_ob: Optional[dict],
        k3: float,
        c3_name: str,
        c3_ob: Optional[dict],
        config: StrategyConfig,
    ) -> Optional[Opportunity]:
        # BUY PUT(K1) @ ask
        leg_p1, p1_ask, p1_vol, err = _mk_leg(
            leg_type=InstrumentType.PUT,
            side=Side.BUY,
            strike=k1,
            contract_name=p1_name,
            best_limits_blob=p1_ob,
        )
        if err:
            return None

        # SELL PUT(K2) @ bid
        leg_p2, p2_bid, p2_vol, err = _mk_leg(
            leg_type=InstrumentType.PUT,
            side=Side.SELL,
            strike=k2,
            contract_name=p2_name,
            best_limits_blob=p2_ob,
        )
        if err:
            return None

        # SELL CALL(K2) @ bid
        leg_c2, c2_bid, c2_vol, err = _mk_leg(
            leg_type=InstrumentType.CALL,
            side=Side.SELL,
            strike=k2,
            contract_name=c2_name,
            best_limits_blob=c2_ob,
        )
        if err:
            return None

        # BUY CALL(K3) @ ask
        leg_c3, c3_ask, c3_vol, err = _mk_leg(
            leg_type=InstrumentType.CALL,
            side=Side.BUY,
            strike=k3,
            contract_name=c3_name,
            best_limits_blob=c3_ob,
        )
        if err:
            return None

        max_contracts = min(int(p1_vol), int(p2_vol), int(c2_vol), int(c3_vol))
        if max_contracts < int(config.min_required_volume):
            return None

        net_credit = (float(p2_bid) + float(c2_bid)) - (float(p1_ask) + float(c3_ask))
        wing = max(float(k2 - k1), float(k3 - k2))
        max_profit = net_credit
        max_loss = wing - net_credit
        max_loss = max(float(max_loss), 0.0)

        break_even_lower = float(k2) - float(net_credit)
        break_even_upper = float(k2) + float(net_credit)

        if max_loss > 0:
            max_profit_percent = (float(max_profit) / float(max_loss)) * 100.0
            max_loss_percent = 100.0
        else:
            max_profit_percent = None
            max_loss_percent = None

        net_credit_c = to_contract_money(net_credit)
        max_profit_c = to_contract_number_or_inf(max_profit)
        max_loss_c = to_contract_number_or_inf(max_loss)

        opp = Opportunity(
            strategy_type=self.type,
            underlying_asset=ctx.underlying_asset,
            underlying_price=float(ctx.underlying_price),
            expiry_date=ctx.expiry_date,
            remaining_days_to_expiry=ctx.remaining_days_to_expiry,
            strike_prices=[float(k1), float(k2), float(k3)],
            contract_names=[p1_name, p2_name, c2_name, c3_name],
            orderbook=[leg_p1, leg_p2, leg_c2, leg_c3],  # type: ignore[arg-type]
            net_credit=net_credit_c,
            max_profit=max_profit_c,
            max_profit_percent=max_profit_percent,
            max_loss=max_loss_c,
            max_loss_percent=max_loss_percent,
            ytm=None,
            annualized_yield=None,
            max_contracts=max_contracts,
            margin=None,
            RiskReward=safe_rr(max_profit_c, max_loss_c),
            break_even_lower=break_even_lower,
            break_even_upper=break_even_upper,
            notes="ytm/annualized_yield skipped until margin/capital formula exists",
        )
        maybe_apply_commissions_and_adjust_break_evens(opp=opp, commission_rates_pct=config.commission_rates_pct)
        return opp


