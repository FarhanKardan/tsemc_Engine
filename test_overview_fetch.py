
import asyncio
import json
import sys
import os

# Add parent directory to path to import modules
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from clients.tsetmc_client import TsetmcClient

async def fetch_and_display_overview():
    print("Fetching market overview...")
    client = TsetmcClient()
    
    try:
        # This method fetches both pages (1 and 2) and combines them
        data = await client.get_overview()
        items = data.get("instrumentOptMarketWatch", [])
        
        print(f"\n✅ Fetched {len(items)} instruments in overview.")
        
        if items:
            print("\n--- All Instruments ---")
            for i, item in enumerate(items):
                # Extract some key fields for display
                name = item.get("lVal18AFC_P") or item.get("lVal18AFC_C") or "Unknown"
                desc = item.get("lVal30_P") or item.get("lVal30_C") or ""
                ins_code_c = item.get("insCode_C")
                ins_code_p = item.get("insCode_P")
                
                print(f"#{i+1} Name: {name}")
                print(f"   Desc: {desc}")
                print(f"   Call ID: {ins_code_c}")
                print(f"   Put ID:  {ins_code_p}")
                print("-" * 30)
        else:
            print("Overview list is empty.")
            
    except Exception as e:
        print(f"An error occurred: {e}")

if __name__ == "__main__":
    asyncio.run(fetch_and_display_overview())

