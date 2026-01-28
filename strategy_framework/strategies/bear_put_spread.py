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


def _mk_put_leg(
    *,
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
        leg_type=InstrumentType.PUT,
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
class BearPutSpreadStrategy(Strategy):
    """
    BEAR_PUT_SPREAD (debit):
    - BUY PUT(K1) @ ask   (higher strike)
    - SELL PUT(K2) @ bid  (lower strike)
    where K1 > K2
    """

    type: StrategyType = StrategyType.BEAR_PUT_SPREAD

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

        # Spec uses K1 > K2, so iterate higher strike as K1 and lower as K2
        for i in range(n):
            k2, k2_key = strike_vals[i]  # lower
            info2 = strikes.get(k2_key)
            if not isinstance(info2, dict):
                continue
            put2_name = str(info2.get("puts_contract_name") or "")
            put2_ob = info2.get("put_orderbook") if isinstance(info2.get("put_orderbook"), dict) else None
            if not put2_name:
                continue

            for j in range(i + 1, n):
                k1, k1_key = strike_vals[j]  # higher
                info1 = strikes.get(k1_key)
                if not isinstance(info1, dict):
                    continue
                put1_name = str(info1.get("puts_contract_name") or "")
                put1_ob = info1.get("put_orderbook") if isinstance(info1.get("put_orderbook"), dict) else None
                if not put1_name:
                    continue

                opp = self._candidate(
                    ctx=ctx,
                    k1=k1,
                    put1_name=put1_name,
                    put1_ob=put1_ob,
                    k2=k2,
                    put2_name=put2_name,
                    put2_ob=put2_ob,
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
        put1_name: str,
        put1_ob: Optional[dict],
        k2: float,
        put2_name: str,
        put2_ob: Optional[dict],
        config: StrategyConfig,
    ) -> Optional[Opportunity]:
        # BUY put(K1) @ ask
        leg_buy, p1_ask, p1_vol, err = _mk_put_leg(
            side=Side.BUY,
            strike=k1,
            contract_name=put1_name,
            best_limits_blob=put1_ob,
        )
        if err:
            return None

        # SELL put(K2) @ bid
        leg_sell, p2_bid, p2_vol, err = _mk_put_leg(
            side=Side.SELL,
            strike=k2,
            contract_name=put2_name,
            best_limits_blob=put2_ob,
        )
        if err:
            return None

        max_contracts = min(int(p1_vol), int(p2_vol))
        if max_contracts < int(config.min_required_volume):
            return None

        net_debit = float(p1_ask) - float(p2_bid)
        width = float(k1 - k2)
        max_profit = width - net_debit
        max_loss = net_debit
        break_even = float(k1) - net_debit

        if net_debit > 0:
            max_profit_percent = (max_profit / net_debit) * 100.0
            max_loss_percent = (max_loss / net_debit) * 100.0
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

        contract_names = [put1_name, put2_name]
        orderbook = [leg_buy, leg_sell]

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
            strike_prices=[float(k1), float(k2)],
            contract_names=contract_names,
            orderbook=orderbook,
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
            break_even=break_even,
            notes=notes,
        )
        maybe_apply_commissions_and_adjust_break_evens(opp=opp, commission_rates_pct=config.commission_rates_pct)
        return opp


