import os
import csv
import json
from datetime import datetime
from typing import List, Dict, Any, Optional

from core.custom_logger import get_logger
from core.redis_client import get_redis_client, get_value_json
from services.tsetmc_service import TsetmcService
from services.option_chain_service import OptionChainFetcher
from strategies.long_box import LongBoxStrategy, LongBoxOpportunity
from utils.data_aggregator import DataAggregator
from telegram_handler.telegram_sender import TelegramSender

logger = get_logger()

class ArbitrageScannerService:
    def __init__(self, symbols: List[str] = None, csv_file: str = "long_box_opportunities.csv"):
        self.symbols = symbols or self._load_symbols_from_config()
        self.csv_file = csv_file
        
        # Initialize dependencies
        self.tsetmc_service = TsetmcService(singleton=True)
        self.client = self.tsetmc_service.client
        self.fetcher = OptionChainFetcher()
        self.strategy = LongBoxStrategy()
        self.aggregator = DataAggregator()
        self.telegram_sender = TelegramSender()
        self.redis_client = get_redis_client()
        
        self._ensure_csv_headers()

    def _load_symbols_from_config(self) -> List[str]:
        # Try to load from Redis first
        config = get_value_json("app_config")
        if config and "allowed_stocks_backup" in config:
            return config["allowed_stocks_backup"]
            
        # Fallback to file system
        try:
            with open("configs/app_config.json", "r", encoding="utf-8") as f:
                config = json.load(f)
                return config.get("allowed_stocks_backup", ["اهرم", "شستا", "خودرو", "فولاد"])
        except Exception as e:
            logger.error(f"Failed to load symbols from config: {e}")
            return ["اهرم", "شستا", "خودرو", "فولاد"]

    def _ensure_csv_headers(self):
        # Always overwrite to ensure clean slate with new headers if headers changed, 
        # or if user requested cleanup.
        if not os.path.exists(self.csv_file):
            self._create_csv_with_headers()

    def _create_csv_with_headers(self):
        headers = [
            "Timestamp", "Symbol", "Expiry", 
            "Strike_Low", "Strike_High", 
            "Profit", "Profit_Percent", "Cost", "Spread_Value", 
            "Max_Contracts", 
            "Buy_Call_Price", "Buy_Call_Vol",
            "Buy_Put_Price", "Buy_Put_Vol",
            "Sell_Call_Price", "Sell_Call_Vol",
            "Sell_Put_Price", "Sell_Put_Vol"
        ]
        with open(self.csv_file, mode='w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow(headers)

    async def scan(self):
        logger.info("Starting Arbitrage Scan Task")
        try:
            logger.info("Fetching Market Overview for Scan...")
            overview_data = await self.client.get_overview()
            raw_items = overview_data.get("instrumentOptMarketWatch", [])
            grouped_data = self.aggregator.group_data(raw_items)
            
            for symbol in self.symbols:
                await self._process_symbol(symbol, grouped_data)
                
        except Exception as e:
            logger.exception(f"Arbitrage Scan Failed: {e}")

    async def _process_symbol(self, symbol: str, grouped_data: Dict[str, Any]):
        if symbol not in grouped_data:
            return

        expiries = grouped_data[symbol]
        for expiry in expiries.keys():
            try:
                await self._analyze_expiry(symbol, expiry)
            except Exception as e:
                logger.error(f"Error scanning {symbol} {expiry}: {e}")

    async def _analyze_expiry(self, symbol: str, expiry: str):
        chain_data = await self.fetcher.get_option_chain(symbol, expiry)
        
        strategy_input = { expiry: {} }
        for strike, data in chain_data["strikes"].items():
            strategy_input[expiry][strike] = {
                "Call_ob": {
                    "bestLimits": [{
                        "pMeDem": data["call"].get("best_bid"),
                        "qTitMeDem": data["call"].get("bid_vol"),
                        "pMeOf": data["call"].get("best_ask"),
                        "qTitMeOf": data["call"].get("ask_vol")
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
        
        best_opp = self.strategy.find_best_opportunity(strategy_input, min_required_volume=1)
        
        if best_opp and best_opp.profit > 0:
            await self._handle_opportunity(best_opp, symbol)

    async def _handle_opportunity(self, opp: LongBoxOpportunity, symbol: str):
        # Generate unique ID for deduplication
        opp_id = f"{symbol}:{opp.expiry}:{opp.strike_low}:{opp.strike_high}"
        redis_key = f"sent_opp:{opp_id}"
        
        already_sent = False
        if self.redis_client:
            already_sent = self.redis_client.exists(redis_key)

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        logger.info(f"💰 FOUND OPP: {symbol} {opp.expiry} | Profit: {opp.profit:,.0f} ({opp.profit_percent:.2f}%) | Sent: {already_sent}")
        
        opp_dict = {
            "Timestamp": timestamp,
            "Symbol": symbol,
            "Expiry": opp.expiry,
            "Strike_Low": opp.strike_low,
            "Strike_High": opp.strike_high,
            "Profit": opp.profit,
            "Profit_Percent": opp.profit_percent,
            "Cost": opp.cost,
            "Spread_Value": opp.spread_value,
            "Max_Contracts": opp.max_contracts,
            
            "Buy_Call_Price": opp.buy_call_price,
            "Buy_Call_Vol": opp.buy_call_vol,
            "Buy_Put_Price": opp.buy_put_price,
            "Buy_Put_Vol": opp.buy_put_vol,
            "Sell_Call_Price": opp.sell_call_price,
            "Sell_Call_Vol": opp.sell_call_vol,
            "Sell_Put_Price": opp.sell_put_price,
            "Sell_Put_Vol": opp.sell_put_vol
        }

        # Send Telegram
        if not already_sent:
            try:
                msg = self.telegram_sender.format_opportunity_message(opp_dict)
                await self.telegram_sender.send_message(msg)
                if self.redis_client:
                    # Cache for 30 minutes (1800 seconds)
                    self.redis_client.set(redis_key, "1", ex=1800)
            except Exception as e:
                logger.error(f"Telegram Send Error: {e}")
        else:
            logger.info(f"Skipping Telegram for {opp_id} (already sent recently)")

        # Write CSV
        self._write_to_csv(opp, symbol, timestamp)

    def _write_to_csv(self, opp: LongBoxOpportunity, symbol: str, timestamp: str):
        if not os.path.exists(self.csv_file):
            self._create_csv_with_headers()
            
        with open(self.csv_file, mode='a', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow([
                timestamp, symbol, opp.expiry,
                opp.strike_low, opp.strike_high,
                opp.profit, f"{opp.profit_percent:.2f}%", opp.cost, opp.spread_value, 
                opp.max_contracts,
                opp.buy_call_price, opp.buy_call_vol,
                opp.buy_put_price, opp.buy_put_vol,
                opp.sell_call_price, opp.sell_call_vol,
                opp.sell_put_price, opp.sell_put_vol
            ])
