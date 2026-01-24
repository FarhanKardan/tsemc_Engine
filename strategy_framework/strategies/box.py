from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from strategy_framework.interface import Strategy, StrategyConfig, StrategyContext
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


def _get_strike_info(strikes: LatestOptionChainExpirySlice, strike_key: str) -> Optional[dict]:
    v = strikes.get(strike_key)
    return v if isinstance(v, dict) else None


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
class LongBoxStrategy(Strategy):
    """
    LONG_BOX strategy implementation.

    Produces ALL long box candidates for the given expiry slice.
    """

    type: StrategyType = StrategyType.LONG_BOX

    def find_opportunities(
        self,
        *,
        ctx: StrategyContext,
        strikes: LatestOptionChainExpirySlice,
        config: StrategyConfig,
    ) -> List[Opportunity]:
        # Parse and sort strikes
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

        for i in range(n):
            k1_val, k1_key = strike_vals[i]
            info1 = _get_strike_info(strikes, k1_key)
            if not info1:
                continue

            for j in range(i + 1, n):
                k2_val, k2_key = strike_vals[j]
                info2 = _get_strike_info(strikes, k2_key)
                if not info2:
                    continue

                opp = self._long_box_candidate(
                    ctx=ctx,
                    k1=k1_val,
                    info1=info1,
                    k2=k2_val,
                    info2=info2,
                    config=config,
                )
                if opp is not None:
                    out.append(opp)

        return out

    def _long_box_candidate(
        self,
        *,
        ctx: StrategyContext,
        k1: float,
        info1: dict,
        k2: float,
        info2: dict,
        config: StrategyConfig,
    ) -> Optional[Opportunity]:
        """
        Long Box legs (K1 < K2), same expiry:
        - Buy Call K1 @ ask
        - Sell Call K2 @ bid
        - Buy Put  K2 @ ask
        - Sell Put K1 @ bid
        """
        call1_name = str(info1.get("calls_contract_name") or "")
        put1_name = str(info1.get("puts_contract_name") or "")
        call2_name = str(info2.get("calls_contract_name") or "")
        put2_name = str(info2.get("puts_contract_name") or "")
        if not (call1_name and put1_name and call2_name and put2_name):
            return None

        call1_ob = info1.get("call_orderbook") if isinstance(info1.get("call_orderbook"), dict) else None
        put1_ob = info1.get("put_orderbook") if isinstance(info1.get("put_orderbook"), dict) else None
        call2_ob = info2.get("call_orderbook") if isinstance(info2.get("call_orderbook"), dict) else None
        put2_ob = info2.get("put_orderbook") if isinstance(info2.get("put_orderbook"), dict) else None

        # Build legs (and prices/volumes). Skip if any leg not executable.
        leg_bc, bc_price, bc_vol, err = _mk_leg(
            leg_type=InstrumentType.CALL,
            side=Side.BUY,
            strike=k1,
            contract_name=call1_name,
            best_limits_blob=call1_ob,
        )
        if err:
            return None
        leg_sp, sp_price, sp_vol, err = _mk_leg(
            leg_type=InstrumentType.PUT,
            side=Side.SELL,
            strike=k1,
            contract_name=put1_name,
            best_limits_blob=put1_ob,
        )
        if err:
            return None
        leg_sc, sc_price, sc_vol, err = _mk_leg(
            leg_type=InstrumentType.CALL,
            side=Side.SELL,
            strike=k2,
            contract_name=call2_name,
            best_limits_blob=call2_ob,
        )
        if err:
            return None
        leg_bp, bp_price, bp_vol, err = _mk_leg(
            leg_type=InstrumentType.PUT,
            side=Side.BUY,
            strike=k2,
            contract_name=put2_name,
            best_limits_blob=put2_ob,
        )
        if err:
            return None

        # Liquidity constraint
        vols = [bc_vol, sp_vol, sc_vol, bp_vol]
        if any(v is None for v in vols):
            return None
        max_contracts = min(int(v) for v in vols)  # type: ignore[arg-type]
        if max_contracts < int(config.min_required_volume):
            return None

        net_debit = float(bc_price) + float(bp_price) - float(sc_price) - float(sp_price)
        width = float(k2 - k1)
        profit = width - net_debit

        max_profit = max(profit, 0.0)
        max_loss = max(-profit, 0.0)

        # Percent/yield (only meaningful when net_debit > 0, but we keep candidate anyway)
        if net_debit > 0:
            profit_percent = (profit / net_debit) * 100.0
            max_profit_percent = (max_profit / net_debit) * 100.0
            max_loss_percent = (max_loss / net_debit) * 100.0
            ytm = profit / net_debit
            annualized = (
                ytm * (float(config.day_count) / float(ctx.remaining_days_to_expiry))
                if ctx.remaining_days_to_expiry and ctx.remaining_days_to_expiry > 0
                else None
            )
            notes = None
        else:
            profit_percent = None
            max_profit_percent = None
            max_loss_percent = None
            ytm = None
            annualized = None
            notes = "net_debit<=0; percent/yield skipped"

        contract_names = [call1_name, call2_name, put2_name, put1_name]
        legs = [leg_bc, leg_sc, leg_bp, leg_sp]
        # Align orderbook summaries with contract_names order
        orderbook = [leg_bc, leg_sc, leg_bp, leg_sp]

        opp = Opportunity(
            strategy_type=self.type,
            underlying_asset=ctx.underlying_asset,
            underlying_price=float(ctx.underlying_price),
            expiry_date=ctx.expiry_date,
            remaining_days_to_expiry=ctx.remaining_days_to_expiry,
            strike_prices=[float(k1), float(k2)],
            contract_names=contract_names,
            orderbook=orderbook,  # type: ignore[arg-type]
            net_debit=to_contract_money(net_debit),
            max_profit=to_contract_number_or_inf(max_profit),
            max_profit_percent=max_profit_percent,
            max_loss=to_contract_number_or_inf(max_loss),
            max_loss_percent=max_loss_percent,
            ytm=ytm,
            annualized_yield=annualized,
            max_contracts=max_contracts,
            RiskReward=safe_rr(to_contract_number_or_inf(max_profit), to_contract_number_or_inf(max_loss)),
            notes=notes,
        )
        return opp


@dataclass(frozen=True)
class ShortBoxStrategy(Strategy):
    """
    SHORT_BOX strategy implementation.

    Produces ALL short box candidates for the given expiry slice.
    """

    type: StrategyType = StrategyType.SHORT_BOX

    def find_opportunities(
        self,
        *,
        ctx: StrategyContext,
        strikes: LatestOptionChainExpirySlice,
        config: StrategyConfig,
    ) -> List[Opportunity]:
        # Parse and sort strikes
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

        for i in range(n):
            k1_val, k1_key = strike_vals[i]
            info1 = _get_strike_info(strikes, k1_key)
            if not info1:
                continue

            for j in range(i + 1, n):
                k2_val, k2_key = strike_vals[j]
                info2 = _get_strike_info(strikes, k2_key)
                if not info2:
                    continue

                opp = self._short_box_candidate(
                    ctx=ctx,
                    k1=k1_val,
                    info1=info1,
                    k2=k2_val,
                    info2=info2,
                    config=config,
                )
                if opp is not None:
                    out.append(opp)

        return out

    def _short_box_candidate(
        self,
        *,
        ctx: StrategyContext,
        k1: float,
        info1: dict,
        k2: float,
        info2: dict,
        config: StrategyConfig,
    ) -> Optional[Opportunity]:
        """
        Short Box legs (K1 < K2), same expiry:
        - Sell Call K1 @ bid
        - Buy  Call K2 @ ask
        - Sell Put  K2 @ bid
        - Buy  Put  K1 @ ask
        """
        call1_name = str(info1.get("calls_contract_name") or "")
        put1_name = str(info1.get("puts_contract_name") or "")
        call2_name = str(info2.get("calls_contract_name") or "")
        put2_name = str(info2.get("puts_contract_name") or "")
        if not (call1_name and put1_name and call2_name and put2_name):
            return None

        call1_ob = info1.get("call_orderbook") if isinstance(info1.get("call_orderbook"), dict) else None
        put1_ob = info1.get("put_orderbook") if isinstance(info1.get("put_orderbook"), dict) else None
        call2_ob = info2.get("call_orderbook") if isinstance(info2.get("call_orderbook"), dict) else None
        put2_ob = info2.get("put_orderbook") if isinstance(info2.get("put_orderbook"), dict) else None

        # Legs (skip if any not executable)
        leg_sc1, sc1_price, sc1_vol, err = _mk_leg(
            leg_type=InstrumentType.CALL,
            side=Side.SELL,
            strike=k1,
            contract_name=call1_name,
            best_limits_blob=call1_ob,
        )
        if err:
            return None
        leg_bp2, bp2_price, bp2_vol, err = _mk_leg(
            leg_type=InstrumentType.CALL,
            side=Side.BUY,
            strike=k2,
            contract_name=call2_name,
            best_limits_blob=call2_ob,
        )
        if err:
            return None
        leg_sp2, sp2_price, sp2_vol, err = _mk_leg(
            leg_type=InstrumentType.PUT,
            side=Side.SELL,
            strike=k2,
            contract_name=put2_name,
            best_limits_blob=put2_ob,
        )
        if err:
            return None
        leg_bp1, bp1_price, bp1_vol, err = _mk_leg(
            leg_type=InstrumentType.PUT,
            side=Side.BUY,
            strike=k1,
            contract_name=put1_name,
            best_limits_blob=put1_ob,
        )
        if err:
            return None

        vols = [sc1_vol, bp2_vol, sp2_vol, bp1_vol]
        max_contracts = min(int(v) for v in vols)  # type: ignore[arg-type]
        if max_contracts < int(config.min_required_volume):
            return None

        net_credit = float(sc1_price) + float(sp2_price) - float(bp2_price) - float(bp1_price)
        width = float(k2 - k1)
        profit = net_credit - width

        max_profit = max(profit, 0.0)
        max_loss = max(-profit, 0.0)

        # As per spec: skip ytm/annualized until margin/capital rules exist.
        notes = "ytm/annualized_yield skipped until margin/capital rules exist"

        contract_names = [call1_name, call2_name, put2_name, put1_name]
        orderbook = [leg_sc1, leg_bp2, leg_sp2, leg_bp1]

        return Opportunity(
            strategy_type=self.type,
            underlying_asset=ctx.underlying_asset,
            underlying_price=float(ctx.underlying_price),
            expiry_date=ctx.expiry_date,
            remaining_days_to_expiry=ctx.remaining_days_to_expiry,
            strike_prices=[float(k1), float(k2)],
            contract_names=contract_names,
            orderbook=orderbook,  # type: ignore[arg-type]
            net_credit=to_contract_money(net_credit),
            max_profit=to_contract_number_or_inf(max_profit),
            max_loss=to_contract_number_or_inf(max_loss),
            ytm=None,
            annualized_yield=None,
            max_contracts=max_contracts,
            RiskReward=safe_rr(to_contract_number_or_inf(max_profit), to_contract_number_or_inf(max_loss)),
            notes=notes,
        )


# Backward compatible alias (older naming in code/history)
BoxStrategy = LongBoxStrategy


