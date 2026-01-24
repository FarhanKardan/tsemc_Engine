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


def _mk_buy_put_leg(
    *,
    strike: float,
    contract_name: str,
    best_limits_blob: Optional[dict],
) -> Tuple[Optional[ExecutionLeg], Optional[float], Optional[int], Optional[NotExecutable]]:
    price, vol, price_type, err = extract_execution_from_bestlimits(side=Side.BUY, best_limits_blob=best_limits_blob)
    if err:
        return None, None, None, err

    src = OrderbookSource(
        insCode=None,
        last_update_timestamp=(best_limits_blob or {}).get("last_update_timestamp"),
        last_update_datetime=(best_limits_blob or {}).get("last_update_datetime"),
    )
    leg = ExecutionLeg(
        leg_type=InstrumentType.PUT,
        side=Side.BUY,
        strike=float(strike),
        contract_name=contract_name,
        execution_price_type=price_type,  # type: ignore[arg-type]
        execution_price=float(price),
        execution_volume=int(vol),
        source=src,
    )
    return leg, float(price), int(vol), None


@dataclass(frozen=True)
class LongPutStrategy(Strategy):
    """
    LONG_PUT:
    - BUY PUT(K) @ ask

    Confirmed:
    - net_debit = put_ask
    - max_profit = K - net_debit
    - max_loss = net_debit
    - break_even = K - net_debit
    - ytm = max_profit/net_debit
    - annualized_yield = ytm * (365 / remaining_days_to_expiry)
    """

    type: StrategyType = StrategyType.LONG_PUT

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

            put_name = str(info.get("puts_contract_name") or "")
            if not put_name:
                continue

            put_ob = info.get("put_orderbook") if isinstance(info.get("put_orderbook"), dict) else None
            leg, p_ask, p_vol, err = _mk_buy_put_leg(
                strike=k,
                contract_name=put_name,
                best_limits_blob=put_ob,
            )
            if err:
                continue

            max_contracts = int(p_vol)
            if max_contracts < int(config.min_required_volume):
                continue

            net_debit = float(p_ask)
            max_profit = float(k) - net_debit
            max_loss = net_debit
            break_even = float(k) - net_debit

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

            out.append(
                Opportunity(
                    strategy_type=self.type,
                    underlying_asset=ctx.underlying_asset,
                    underlying_price=float(ctx.underlying_price),
                    expiry_date=ctx.expiry_date,
                    remaining_days_to_expiry=ctx.remaining_days_to_expiry,
                    strike_prices=[float(k)],
                    contract_names=[put_name],
                    orderbook=[leg],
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
            )

        return out


