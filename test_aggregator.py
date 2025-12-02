
import asyncio
import json
import sys
import os

# Add parent directory to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from clients.tsetmc_client import TsetmcClient
from utils.data_aggregator import DataAggregator

async def test_aggregation():
    print("Fetching data...")
    client = TsetmcClient()
    data = await client.get_overview()
    raw_items = data.get("instrumentOptMarketWatch", [])
    
    print(f"Fetched {len(raw_items)} items.")
    
    aggregator = DataAggregator()
    grouped = aggregator.group_data(raw_items)
    
    print("\n--- Aggregated Data Summary ---")
    for symbol, expiries in grouped.items():
        print(f"\nSymbol: {symbol}")
        for expiry, items in expiries.items():
            print(f"  Expiry: {expiry} -> {len(items)} strikes found")
            # Optional: Print first strike details
            if items:
                first = items[0]
                strike_desc = first.get("lVal30_P") or first.get("lVal30_C")
                print(f"    Sample: {strike_desc}")

if __name__ == "__main__":
    asyncio.run(test_aggregation())





