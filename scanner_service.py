
import asyncio
import logging
import csv
import os
from datetime import datetime
from typing import List

from services.option_chain_service import OptionChainFetcher
from strategies.long_box import LongBoxStrategy, LongBoxOpportunity
from utils.data_aggregator import DataAggregator
from clients.tsetmc_client import TsetmcClient

# Setup basic logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("arbitrage_scanner.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("ArbitrageScanner")

class ArbitrageScanner:
    def __init__(self, symbols: List[str] = None, interval: int = 30):
        self.symbols = symbols or ["اهرم", "شستا", "خودرو", "فولاد"] 
        self.interval = interval
        self.fetcher = OptionChainFetcher()
        self.strategy = LongBoxStrategy()
        self.client = TsetmcClient()
        self.aggregator = DataAggregator()
        
        self.csv_file = "long_box_opportunities.csv"
        self._init_csv()

    def _init_csv(self):
        # Add Max_Contracts to headers
        headers = [
            "Timestamp", "Symbol", "Expiry", 
            "Strike_Low", "Strike_High", 
            "Profit", "Cost", "Spread_Value", 
            "Max_Contracts", "Details" # <-- Added Max_Contracts
        ]
        
        # If file exists, check if headers match, if not, maybe backup/overwrite?
        # For simplicity, if file doesn't exist, write headers.
        if not os.path.exists(self.csv_file):
            with open(self.csv_file, mode='w', newline='', encoding='utf-8-sig') as f:
                writer = csv.writer(f)
                writer.writerow(headers)

    def _log_opportunity(self, symbol: str, opp: LongBoxOpportunity):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        logger.info(f"💰 FOUND OPP: {symbol} {opp.expiry} | Profit: {opp.profit:,.0f} | Vol: {opp.max_contracts} | {opp.details}")
        
        with open(self.csv_file, mode='a', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow([
                timestamp, symbol, opp.expiry,
                opp.strike_low, opp.strike_high,
                opp.profit, opp.cost, opp.spread_value, 
                opp.max_contracts, opp.details
            ])

    async def run(self):
        logger.info(f"Starting Arbitrage Scanner for symbols: {self.symbols}")
        
        while True:
            cycle_start = datetime.now()
            logger.info("--- Starting Scan Cycle ---")
            
            try:
                logger.info("Fetching Market Overview...")
                overview_data = await self.client.get_overview()
                raw_items = overview_data.get("instrumentOptMarketWatch", [])
                grouped_data = self.aggregator.group_data(raw_items)
                
                for symbol in self.symbols:
                    if symbol not in grouped_data:
                        logger.warning(f"Symbol {symbol} not found in market overview.")
                        continue
                        
                    expiries = grouped_data[symbol]
                    logger.info(f"Scanning {symbol}: Found {len(expiries)} expiries.")
                    
                    for expiry in expiries.keys():
                        try:
                            logger.debug(f"Fetching chain for {symbol} {expiry}...")
                            chain_data = await self.fetcher.get_option_chain(symbol, expiry)
                            
                            # Reformat for strategy
                            strategy_input = { expiry: {} }
                            
                            for strike, data in chain_data["strikes"].items():
                                # Need to pass VOLUME back to strategy
                                strategy_input[expiry][strike] = {
                                    "Call_ob": {
                                        "bestLimits": [{
                                            "pMeDem": data["call"].get("best_bid"),
                                            "qTitMeDem": data["call"].get("bid_vol"), # <-- Add Bid Vol
                                            "pMeOf": data["call"].get("best_ask"),
                                            "qTitMeOf": data["call"].get("ask_vol")   # <-- Add Ask Vol
                                        }]
                                    },
                                    "Put_ob": {
                                        "bestLimits": [{
                                            "pMeDem": data["put"].get("best_bid"),
                                            "qTitMeDem": data["put"].get("bid_vol"),
                                            "pMeOf": data["put"].get("best_ask"),
                                            "qTitMeOf": data["put"].get("ask_vol")
                                        }]
                                    }
                                }
                            
                            # Run Strategy (Require min volume = 1, or higher if configured)
                            best_opp = self.strategy.find_best_opportunity(strategy_input, min_required_volume=1)
                            
                            if best_opp and best_opp.profit > 0:
                                self._log_opportunity(symbol, best_opp)
                            else:
                                logger.debug(f"No opportunity for {symbol} {expiry}")
                                
                        except Exception as e:
                            logger.error(f"Error processing {symbol} {expiry}: {e}")
                            
            except Exception as e:
                logger.exception(f"Cycle Error: {e}")
            
            elapsed = (datetime.now() - cycle_start).total_seconds()
            sleep_time = max(0, self.interval - elapsed)
            logger.info(f"Cycle finished. Sleeping for {sleep_time:.1f} seconds.")
            await asyncio.sleep(sleep_time)

if __name__ == "__main__":
    # Clean previous CSV if it lacks new columns? 
    # Or just let it append (might have misaligned columns if not handled).
    # For now, let's just run.
    scanner = ArbitrageScanner(interval=60)
    try:
        asyncio.run(scanner.run())
    except KeyboardInterrupt:
        logger.info("Scanner stopped by user.")
