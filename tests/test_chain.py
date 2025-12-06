
import asyncio
import json
import sys
import os
import time

# Add parent directory to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from services.option_chain_service import OptionChainFetcher

async def test_chain_fetch():
    # Example: "اهرم" (Ahram) with expiry "1404/09/26"
    symbol = "اهرم"
    expiry = "1404/09/26"
    
    print(f"Building Option Chain for {symbol} - {expiry}...")
    start = time.time()
    
    fetcher = OptionChainFetcher()
    chain_data = await fetcher.get_option_chain(symbol, expiry)
    
    duration = time.time() - start
    print(f"Completed in {duration:.2f} seconds.\n")
    
    if not chain_data:
        print("No data found!")
        return

    print(f"Symbol: {chain_data['symbol']}")
    print(f"Expiry: {chain_data['expiry']}")
    print(f"{'Strike':<8} | {'Call Bid':<8} {'Size':<5} | {'Call Ask':<8} {'Size':<5} || {'Put Bid':<8} {'Size':<5} | {'Put Ask':<8} {'Size':<5}")
    print("-" * 80)
    
    # Sort strikes numerically
    sorted_strikes = sorted(chain_data["strikes"].items(), key=lambda x: float(x[0]))
    
    for strike, data in sorted_strikes:
        c = data["call"]
        p = data["put"]
        
        # Call Data
        c_bid_p = c.get("best_bid", 0)
        c_bid_v = c.get("bid_vol", 0)
        c_ask_p = c.get("best_ask", 0)
        c_ask_v = c.get("ask_vol", 0)

        # Put Data
        p_bid_p = p.get("best_bid", 0)
        p_bid_v = p.get("bid_vol", 0)
        p_ask_p = p.get("best_ask", 0)
        p_ask_v = p.get("ask_vol", 0)
        
        print(f"{strike:<8} | {c_bid_p:<8} {c_bid_v:<5} | {c_ask_p:<8} {c_ask_v:<5} || {p_bid_p:<8} {p_bid_v:<5} | {p_ask_p:<8} {p_ask_v:<5}")

if __name__ == "__main__":
    asyncio.run(test_chain_fetch())

