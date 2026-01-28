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
class InverseIronCondorStrategy(Strategy):
    """
    INVERSE_IRON_CONDOR (debit, long-vol defined risk):
    - BUY PUT(K2) @ ask
    - SELL PUT(K1) @ bid
    - BUY CALL(K3) @ ask
    - SELL CALL(K4) @ bid
    with K1 < K2 < S0 < K3 < K4

    Confirmed:
    - net_debit = (P2_ask - P1_bid) + (C3_ask - C4_bid)
    - max_loss = net_debit
    - max_profit = max(K2-K1, K4-K3) - net_debit
    - break_even_lower = K2 - net_debit
    - break_even_upper = K3 + net_debit
    - ytm = max_profit/net_debit ; annualized_yield = ytm*(365/days)
    """

    type: StrategyType = StrategyType.INVERSE_IRON_CONDOR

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
        if n < 4:
            return out

        s0 = float(ctx.underlying_price)

        # Choose K1 < K2 < K3 < K4, with constraint K2 < S0 < K3
        for i in range(n):
            k1, k1_key = strike_vals[i]
            info1 = strikes.get(k1_key)
            if not isinstance(info1, dict):
                continue
            p1_name = str(info1.get("puts_contract_name") or "")
            p1_ob = info1.get("put_orderbook") if isinstance(info1.get("put_orderbook"), dict) else None
            if not p1_name:
                continue

            for j in range(i + 1, n):
                k2, k2_key = strike_vals[j]
                if not (k2 < s0):
                    continue
                info2 = strikes.get(k2_key)
                if not isinstance(info2, dict):
                    continue
                p2_name = str(info2.get("puts_contract_name") or "")
                p2_ob = info2.get("put_orderbook") if isinstance(info2.get("put_orderbook"), dict) else None
                if not p2_name:
                    continue

                for k in range(j + 1, n):
                    k3, k3_key = strike_vals[k]
                    if not (s0 < k3):
                        continue
                    info3 = strikes.get(k3_key)
                    if not isinstance(info3, dict):
                        continue
                    c3_name = str(info3.get("calls_contract_name") or "")
                    c3_ob = info3.get("call_orderbook") if isinstance(info3.get("call_orderbook"), dict) else None
                    if not c3_name:
                        continue

                    for m in range(k + 1, n):
                        k4, k4_key = strike_vals[m]
                        info4 = strikes.get(k4_key)
                        if not isinstance(info4, dict):
                            continue
                        c4_name = str(info4.get("calls_contract_name") or "")
                        c4_ob = info4.get("call_orderbook") if isinstance(info4.get("call_orderbook"), dict) else None
                        if not c4_name:
                            continue

                        opp = self._candidate(
                            ctx=ctx,
                            k1=k1,
                            p1_name=p1_name,
                            p1_ob=p1_ob,
                            k2=k2,
                            p2_name=p2_name,
                            p2_ob=p2_ob,
                            k3=k3,
                            c3_name=c3_name,
                            c3_ob=c3_ob,
                            k4=k4,
                            c4_name=c4_name,
                            c4_ob=c4_ob,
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
        k3: float,
        c3_name: str,
        c3_ob: Optional[dict],
        k4: float,
        c4_name: str,
        c4_ob: Optional[dict],
        config: StrategyConfig,
    ) -> Optional[Opportunity]:
        # SELL PUT(K1) @ bid
        leg_p1, p1_bid, p1_vol, err = _mk_leg(
            leg_type=InstrumentType.PUT,
            side=Side.SELL,
            strike=k1,
            contract_name=p1_name,
            best_limits_blob=p1_ob,
        )
        if err:
            return None

        # BUY PUT(K2) @ ask
        leg_p2, p2_ask, p2_vol, err = _mk_leg(
            leg_type=InstrumentType.PUT,
            side=Side.BUY,
            strike=k2,
            contract_name=p2_name,
            best_limits_blob=p2_ob,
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

        # SELL CALL(K4) @ bid
        leg_c4, c4_bid, c4_vol, err = _mk_leg(
            leg_type=InstrumentType.CALL,
            side=Side.SELL,
            strike=k4,
            contract_name=c4_name,
            best_limits_blob=c4_ob,
        )
        if err:
            return None

        max_contracts = min(int(p1_vol), int(p2_vol), int(c3_vol), int(c4_vol))
        if max_contracts < int(config.min_required_volume):
            return None

        wp = float(k2 - k1)
        wc = float(k4 - k3)
        net_debit = (float(p2_ask) - float(p1_bid)) + (float(c3_ask) - float(c4_bid))

        max_loss = net_debit
        max_profit = max(wp, wc) - net_debit
        break_even_lower = float(k2) - net_debit
        break_even_upper = float(k3) + net_debit

        if net_debit > 0:
            max_profit_percent = (max_profit / net_debit) * 100.0
            max_loss_percent = 100.0
            ytm = max_profit / net_debit
            annualized = (
                ytm * (float(config.day_count) / float(ctx.remaining_days_to_expiry))
                if ctx.remaining_days_to_expiry and ctx.remaining_days_to_expiry > 0
                else None
            )
            notes = None
        else:
            max_profit_percent = None
            max_loss_percent = None
            ytm = None
            annualized = None
            notes = "net_debit<=0; percent/yield skipped"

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
            strike_prices=[float(k1), float(k2), float(k3), float(k4)],
            contract_names=[p1_name, p2_name, c3_name, c4_name],
            orderbook=[leg_p1, leg_p2, leg_c3, leg_c4],
            net_debit=net_debit_c,
            max_profit=max_profit_c,
            max_profit_percent=max_profit_percent,
            max_loss=max_loss_c,
            max_loss_percent=max_loss_percent,
            ytm=ytm,
            annualized_yield=annualized,
            max_contracts=max_contracts,
            margin=None,
            RiskReward=safe_rr(max_profit_c, max_loss_c),
            break_even_lower=break_even_lower,
            break_even_upper=break_even_upper,
            notes=notes,
        )
        maybe_apply_commissions_and_adjust_break_evens(opp=opp, commission_rates_pct=config.commission_rates_pct)
        return opp


