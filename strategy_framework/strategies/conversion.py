from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

from strategy_framework.interface import Strategy, StrategyConfig, StrategyContext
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


def _mk_option_leg(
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


def _mk_underlying_leg(*, side: Side, underlying_asset: str, underlying_price: float) -> ExecutionLeg:
    """
    Until we have a true underlying orderbook, we represent underlying execution using CLOSE.
    Liquidity for underlying is not enforced here; we enforce liquidity using option legs only.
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


@dataclass(frozen=True)
class ConversionStrategy(Strategy):
    """
    CONVERSION (cash-and-carry) strategy:
    - Buy underlying @ S0 (proxy: close)
    - Buy put(K) @ ask
    - Sell call(K) @ bid

    Payoff at expiry is locked to K (European, cash settlement),
    so this behaves like lending at an implied rate when mispriced.
    """

    type: StrategyType = StrategyType.CONVERSION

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

            opp = self._candidate(ctx=ctx, k=k, info=info, config=config)
            if opp is not None:
                out.append(opp)

        return out

    def _candidate(
        self,
        *,
        ctx: StrategyContext,
        k: float,
        info: dict,
        config: StrategyConfig,
    ) -> Optional[Opportunity]:
        call_name = str(info.get("calls_contract_name") or "")
        put_name = str(info.get("puts_contract_name") or "")
        if not (call_name and put_name):
            return None

        call_ob = info.get("call_orderbook") if isinstance(info.get("call_orderbook"), dict) else None
        put_ob = info.get("put_orderbook") if isinstance(info.get("put_orderbook"), dict) else None

        # Option legs must be executable (confirmed rule: otherwise skip)
        leg_put_buy, put_ask, put_vol, err = _mk_option_leg(
            leg_type=InstrumentType.PUT,
            side=Side.BUY,
            strike=k,
            contract_name=put_name,
            best_limits_blob=put_ob,
        )
        if err:
            return None

        leg_call_sell, call_bid, call_vol, err = _mk_option_leg(
            leg_type=InstrumentType.CALL,
            side=Side.SELL,
            strike=k,
            contract_name=call_name,
            best_limits_blob=call_ob,
        )
        if err:
            return None

        max_contracts = min(int(put_vol), int(call_vol))
        if max_contracts < int(config.min_required_volume):
            return None

        # Underlying leg (proxy execution at close)
        leg_underlying_buy = _mk_underlying_leg(
            side=Side.BUY,
            underlying_asset=ctx.underlying_asset,
            underlying_price=float(ctx.underlying_price),
        )

        # Economics (per 1 contract, Rials)
        # net_debit = S0 + P_ask - C_bid
        net_debit = float(ctx.underlying_price) + float(put_ask) - float(call_bid)
        profit = float(k) - net_debit

        max_profit = max(profit, 0.0)
        max_loss = max(-profit, 0.0)

        if net_debit > 0:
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
            max_profit_percent = None
            max_loss_percent = None
            ytm = None
            annualized = None
            notes = "net_debit<=0; percent/yield skipped"

        contract_names = [ctx.underlying_asset, put_name, call_name]
        orderbook = [leg_underlying_buy, leg_put_buy, leg_call_sell]

        # Report cash values per 1 contract (contractSize=1000).
        net_debit_c = to_contract_money(net_debit)
        max_profit_c = to_contract_number_or_inf(max_profit)
        max_loss_c = to_contract_number_or_inf(max_loss)

        return Opportunity(
            strategy_type=self.type,
            underlying_asset=ctx.underlying_asset,
            underlying_price=float(ctx.underlying_price),
            expiry_date=ctx.expiry_date,
            remaining_days_to_expiry=ctx.remaining_days_to_expiry,
            strike_prices=[float(k)],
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
            notes=notes,
        )


