
import asyncio
import json
import sys
import os

# Add parent directory to path to import modules
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from clients.tsetmc_client import TsetmcClient

async def fetch_and_display_orderbook(symbol_id="44743274118027120"):
    print(f"Fetching orderbook for symbol: {symbol_id}...")
    client = TsetmcClient()
    
    try:
        data = await client.get_orderbook(symbol_id)
        
        if data:
            print("\n--- Orderbook Data ---")
            print(json.dumps(data, indent=2, ensure_ascii=False))
            
            # Optional: Print a simple table
            print("\n--- Table View ---")
            print(f"{'Bid Vol':<10} | {'Bid Price':<10} || {'Ask Price':<10} | {'Ask Vol':<10}")
            print("-" * 50)
            for row in data.get("bestLimits", []):
                bid_vol = row.get("qTitMeDem", 0)
                bid_price = row.get("pMeDem", 0)
                ask_price = row.get("pMeOf", 0)
                ask_vol = row.get("qTitMeOf", 0)
                print(f"{bid_vol:<10} | {bid_price:<10} || {ask_price:<10} | {ask_vol:<10}")
        else:
            print("No data received or error occurred.")
            
    except Exception as e:
        print(f"An error occurred: {e}")

if __name__ == "__main__":
    # You can pass a different ID as an argument if you want
    target_id = sys.argv[1] if len(sys.argv) > 1 else "44743274118027120"
    asyncio.run(fetch_and_display_orderbook(target_id))





