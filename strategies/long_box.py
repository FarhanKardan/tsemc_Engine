
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)

# Input Data Structure:
# {
#   Expiry: {
#       Strike: {
#           "Call_ob": { "bestLimits": [{ "pMeOf": 100, "qTitMeOf": 50, ... }] },
#           "Put_ob":  { "bestLimits": [{ "pMeDem": 90, "qTitMeDem": 10, ... }] }
#       }
#   }
# }
OrderBook = Dict[str, Any]
StrikeData = Dict[str, OrderBook]
OptionChain = Dict[Any, StrikeData]
InputData = Dict[str, OptionChain]

@dataclass
class LongBoxOpportunity:
    expiry: str
    strike_low: float
    strike_high: float
    profit: float
    profit_percent: float
    cost: float
    spread_value: float
    max_contracts: int
    
    # Detailed Leg Info (Price, Volume)
    buy_call_price: float = 0.0
    buy_call_vol: int = 0
    buy_put_price: float = 0.0
    buy_put_vol: int = 0
    sell_call_price: float = 0.0
    sell_call_vol: int = 0
    sell_put_price: float = 0.0
    sell_put_vol: int = 0
    
    details: str = ""

class LongBoxStrategy:
    """
    Strategy to find the most profitable Long Box arbitrage opportunity,
    considering available liquidity (volume) across all 4 legs.
    """

    def find_best_opportunity(self, data: InputData, min_required_volume: int = 1) -> Optional[LongBoxOpportunity]:
        """
        Finds the best opportunity where all 4 legs have at least `min_required_volume`.
        """
        best_opp: Optional[LongBoxOpportunity] = None
        max_profit = -float('inf')

        for expiry, chain in data.items():
            valid_strikes = []
            strike_map = {}
            
            for k, v in chain.items():
                try:
                    s_val = float(k)
                    valid_strikes.append(s_val)
                    strike_map[s_val] = v
                except (ValueError, TypeError):
                    continue
            
            valid_strikes.sort()
            n = len(valid_strikes)
            
            if n < 2:
                continue

            for i in range(n):
                for j in range(i + 1, n):
                    k1 = valid_strikes[i]
                    k2 = valid_strikes[j]
                    
                    opp = self._calculate_box_profit(expiry, k1, k2, strike_map, min_required_volume)
                    
                    if opp and opp.profit > max_profit:
                        max_profit = opp.profit
                        best_opp = opp

        return best_opp

    def _calculate_box_profit(self, expiry: str, k1: float, k2: float, chain_map: Dict[float, StrikeData], min_vol: int) -> Optional[LongBoxOpportunity]:
        try:
            data_k1 = chain_map[k1]
            data_k2 = chain_map[k2]
            
            # --- Leg 1: Bull Call Spread (Buy C_k1, Sell C_k2) ---
            # Buy C_k1 (Need Ask)
            c_k1_ask, c_k1_vol = self._get_best_ask(data_k1.get("Call_ob"))
            # Sell C_k2 (Need Bid)
            c_k2_bid, c_k2_vol = self._get_best_bid(data_k2.get("Call_ob"))
            
            # --- Leg 2: Bear Put Spread (Buy P_k2, Sell P_k1) ---
            # Buy P_k2 (Need Ask)
            p_k2_ask, p_k2_vol = self._get_best_ask(data_k2.get("Put_ob"))
            # Sell P_k1 (Need Bid)
            p_k1_bid, p_k1_vol = self._get_best_bid(data_k1.get("Put_ob"))

            # 1. Check Price Existence
            if None in (c_k1_ask, c_k2_bid, p_k2_ask, p_k1_bid):
                return None
            
            # 2. Calculate Max Executable Contracts (Min Volume of all legs)
            max_contracts = min(c_k1_vol, c_k2_vol, p_k2_vol, p_k1_vol)
            
            # 3. Check Volume Constraint
            if max_contracts < min_vol:
                return None # Skip if liquidity is too low

            # 4. Calculate Profit
            buy_cost = c_k1_ask + p_k2_ask
            sell_credit = c_k2_bid + p_k1_bid
            net_cost = buy_cost - sell_credit
            spread_value = k2 - k1
            profit = spread_value - net_cost
            
            # Calculate Profit Percent
            if net_cost > 0:
                profit_percent = (profit / net_cost) * 100
            else:
                profit_percent = 0.0

            return LongBoxOpportunity(
                expiry=expiry,
                strike_low=k1,
                strike_high=k2,
                profit=profit,
                profit_percent=profit_percent,
                cost=net_cost,
                spread_value=spread_value,
                max_contracts=max_contracts,
                
                # Assign new fields
                buy_call_price=c_k1_ask,
                buy_call_vol=c_k1_vol,
                buy_put_price=p_k2_ask,
                buy_put_vol=p_k2_vol,
                sell_call_price=c_k2_bid,
                sell_call_vol=c_k2_vol,
                sell_put_price=p_k1_bid,
                sell_put_vol=p_k1_vol,
                
                details="" # No longer used for packing all info
            )

        except Exception:
            return None

    def _get_best_ask(self, ob: Optional[OrderBook]) -> Tuple[Optional[float], int]:
        """Returns (Price, Volume) for the best seller (Ask)."""
        if not ob or "bestLimits" not in ob or not ob["bestLimits"]:
            return None, 0
        row = ob["bestLimits"][0]
        price = row.get("pMeOf")
        vol = row.get("qTitMeOf", 0)
        return (float(price), int(vol)) if price and price > 0 else (None, 0)

    def _get_best_bid(self, ob: Optional[OrderBook]) -> Tuple[Optional[float], int]:
        """Returns (Price, Volume) for the best buyer (Bid)."""
        if not ob or "bestLimits" not in ob or not ob["bestLimits"]:
            return None, 0
        row = ob["bestLimits"][0]
        price = row.get("pMeDem")
        vol = row.get("qTitMeDem", 0)
        return (float(price), int(vol)) if price and price > 0 else (None, 0)
