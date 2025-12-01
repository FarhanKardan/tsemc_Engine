
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)

# Type aliases for clarity
# The input structure is expected to be:
# {
#   "Expiry T1": {
#       strike_price (float/str): {
#           "Put_ob": OrderBookDict,
#           "Call_ob": OrderBookDict
#       },
#       ...
#   },
#   ...
# }
OrderBook = Dict[str, Any]
StrikeData = Dict[str, OrderBook]  # Keys: "Put_ob", "Call_ob"
OptionChain = Dict[Any, StrikeData] # Key: Strike Price
InputData = Dict[str, OptionChain]  # Key: Expiry

@dataclass
class LongBoxOpportunity:
    expiry: str
    strike_low: float
    strike_high: float
    profit: float
    cost: float
    spread_value: float
    details: str

class LongBoxStrategy:
    """
    Strategy to find the most profitable Long Box arbitrage opportunity.
    
    A Long Box spread consists of:
    1. Bull Call Spread (Buy Call Low Strike, Sell Call High Strike)
    2. Bear Put Spread (Buy Put High Strike, Sell Put Low Strike)
    
    Payoff at expiration is (High Strike - Low Strike).
    Profit = (High Strike - Low Strike) - Net Debit Paid.
    """

    def find_best_opportunity(self, data: InputData) -> Optional[LongBoxOpportunity]:
        """
        Analyzes the provided option chain data and returns the single most profitable 
        Long Box opportunity found across all expiries.
        """
        best_opp: Optional[LongBoxOpportunity] = None
        max_profit = -float('inf')

        for expiry, chain in data.items():
            # Filter and sort strikes
            # Ensure keys can be converted to floats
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

            # Iterate through all combinations of Low Strike (K1) and High Strike (K2)
            for i in range(n):
                for j in range(i + 1, n):
                    k1 = valid_strikes[i]
                    k2 = valid_strikes[j]
                    
                    opp = self._calculate_box_profit(expiry, k1, k2, strike_map)
                    
                    if opp and opp.profit > max_profit:
                        max_profit = opp.profit
                        best_opp = opp

        return best_opp

    def _calculate_box_profit(self, expiry: str, k1: float, k2: float, chain_map: Dict[float, StrikeData]) -> Optional[LongBoxOpportunity]:
        """
        Calculates the cost and profit of a Long Box spread for strikes K1 and K2.
        K1 < K2 is assumed.
        """
        try:
            # Retrieve Orderbooks
            data_k1 = chain_map[k1]
            data_k2 = chain_map[k2]
            
            # Component 1: Bull Call Spread -> Buy C(k1), Sell C(k2)
            # We need Ask for C(k1) and Bid for C(k2)
            c_k1_ask = self._get_best_ask(data_k1.get("Call_ob"))
            c_k2_bid = self._get_best_bid(data_k2.get("Call_ob"))
            
            # Component 2: Bear Put Spread -> Buy P(k2), Sell P(k1)
            # We need Ask for P(k2) and Bid for P(k1)
            p_k2_ask = self._get_best_ask(data_k2.get("Put_ob"))
            p_k1_bid = self._get_best_bid(data_k1.get("Put_ob"))

            # Check if all required prices exist
            if None in (c_k1_ask, c_k2_bid, p_k2_ask, p_k1_bid):
                return None

            # Calculate Net Debit (Cost to enter)
            # Cost = (Buy C1 + Buy P2) - (Sell C2 + Sell P1)
            #      = (Ask C1 + Ask P2) - (Bid C2 + Bid P1)
            buy_cost = c_k1_ask + p_k2_ask
            sell_credit = c_k2_bid + p_k1_bid
            net_cost = buy_cost - sell_credit

            # Calculate Profit
            # Payoff = K2 - K1
            # Profit = Payoff - Net Cost
            spread_value = k2 - k1
            profit = spread_value - net_cost

            return LongBoxOpportunity(
                expiry=expiry,
                strike_low=k1,
                strike_high=k2,
                profit=profit,
                cost=net_cost,
                spread_value=spread_value,
                details=(
                    f"Box {k1}-{k2}: "
                    f"Buy C@{c_k1_ask}, Sell C@{c_k2_bid}, "
                    f"Buy P@{p_k2_ask}, Sell P@{p_k1_bid}"
                )
            )

        except Exception as e:
            # Log error if needed, skip this pair
            return None

    def _get_best_ask(self, ob: Optional[OrderBook]) -> Optional[float]:
        """Returns the lowest seller price (Ask/Offer) from the orderbook."""
        if not ob or "bestLimits" not in ob or not ob["bestLimits"]:
            return None
        
        # TSETMC structure: "bestLimits" is a list of rows.
        # Typically row[0] is the best price.
        # "pMeOf" is the Price Me Offer (Seller Price)
        row = ob["bestLimits"][0]
        price = row.get("pMeOf")
        return float(price) if price and price > 0 else None

    def _get_best_bid(self, ob: Optional[OrderBook]) -> Optional[float]:
        """Returns the highest buyer price (Bid/Demand) from the orderbook."""
        if not ob or "bestLimits" not in ob or not ob["bestLimits"]:
            return None
        
        # "pMeDem" is the Price Me Demand (Buyer Price)
        row = ob["bestLimits"][0]
        price = row.get("pMeDem")
        return float(price) if price and price > 0 else None

