import os
import asyncio
from datetime import datetime
from core.custom_logger import get_logger
from core.redis_client import get_redis_client
from clients.tsetmc_client import TsetmcClient
from services.tsetmc_service import TsetmcService
from services.option_chain_service import OptionChainFetcher
from strategies.long_box import LongBoxStrategy
from utils.data_aggregator import DataAggregator
from telegram_handler.telegram_sender import TelegramSender

logger = get_logger()

async def perform_arbitrage_scan():
    logger.info("Starting Arbitrage Scan Task")
    try:
        symbols = ["اهرم", "شستا", "خودرو", "فولاد"]
        fetcher = OptionChainFetcher()
        strategy = LongBoxStrategy()
        
        # Use the existing TsetmcService singleton to reuse client/connection if possible
        tsetmc_service = TsetmcService(singleton=True)
        client = tsetmc_service.client
        
        aggregator = DataAggregator()
        telegram_sender = TelegramSender()
        csv_file = "long_box_opportunities.csv"
        
        # Check CSV headers
        if not os.path.exists(csv_file):
             headers = [
                "Timestamp", "Symbol", "Expiry", 
                "Strike_Low", "Strike_High", 
                "Profit", "Cost", "Spread_Value", 
                "Max_Contracts", "Details"
            ]
             with open(csv_file, mode='w', newline='', encoding='utf-8-sig') as f:
                import csv
                writer = csv.writer(f)
                writer.writerow(headers)

        logger.info("Fetching Market Overview for Scan...")
        overview_data = await client.get_overview()
        raw_items = overview_data.get("instrumentOptMarketWatch", [])
        grouped_data = aggregator.group_data(raw_items)
        
        for symbol in symbols:
            if symbol not in grouped_data:
                continue
                
            expiries = grouped_data[symbol]
            for expiry in expiries.keys():
                try:
                    chain_data = await fetcher.get_option_chain(symbol, expiry)
                    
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
                    
                    best_opp = strategy.find_best_opportunity(strategy_input, min_required_volume=1)
                    
                    if best_opp and best_opp.profit > 0:
                        # Generate unique ID for deduplication
                        opp_id = f"{symbol}:{best_opp.expiry}:{best_opp.strike_low}:{best_opp.strike_high}"
                        redis_key = f"sent_opp:{opp_id}"
                        
                        r_client = get_redis_client()
                        already_sent = False
                        if r_client:
                            already_sent = r_client.exists(redis_key)

                        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                        logger.info(f"💰 FOUND OPP: {symbol} {best_opp.expiry} | Profit: {best_opp.profit:,.0f} | Sent: {already_sent}")
                        
                        opp_dict = {
                            "Timestamp": timestamp,
                            "Symbol": symbol,
                            "Expiry": best_opp.expiry,
                            "Strike_Low": best_opp.strike_low,
                            "Strike_High": best_opp.strike_high,
                            "Profit": best_opp.profit,
                            "Cost": best_opp.cost,
                            "Spread_Value": best_opp.spread_value,
                            "Max_Contracts": best_opp.max_contracts,
                            "Details": best_opp.details
                        }

                        # Send Telegram
                        if not already_sent:
                            try:
                                msg = telegram_sender.format_opportunity_message(opp_dict)
                                telegram_sender.send_message(msg)
                                if r_client:
                                    # Cache for 30 minutes (1800 seconds) to avoid duplicates
                                    r_client.set(redis_key, "1", ex=1800)
                            except Exception as e:
                                logger.error(f"Telegram Send Error: {e}")
                        else:
                            logger.info(f"Skipping Telegram for {opp_id} (already sent recently)")

                        # Write CSV
                        import csv
                        with open(csv_file, mode='a', newline='', encoding='utf-8-sig') as f:
                            writer = csv.writer(f)
                            writer.writerow([
                                timestamp, symbol, best_opp.expiry,
                                best_opp.strike_low, best_opp.strike_high,
                                best_opp.profit, best_opp.cost, best_opp.spread_value, 
                                best_opp.max_contracts, best_opp.details
                            ])

                except Exception as e:
                    logger.error(f"Error scanning {symbol} {expiry}: {e}")

    except Exception as e:
        logger.exception(f"Arbitrage Scan Failed: {e}")

