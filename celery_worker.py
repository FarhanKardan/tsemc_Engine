
import json
import os
import asyncio
import csv
from datetime import datetime
from celery import Celery
from celery.schedules import crontab
from celery.utils.log import get_task_logger  
from custom_logger import setup_logging, get_logger
from services.tsetmc_service import TsetmcService
from redis_client import init as redis_init
from services.option_chain_service import OptionChainFetcher
from strategies.long_box import LongBoxStrategy
from clients.tsetmc_client import TsetmcClient
from utils.data_aggregator import DataAggregator

# Initialize components
redis_init()
setup_logging()
logger = get_logger()

celery = Celery(__name__)
celery.conf.broker_url = os.getenv("REDIS_URL", "redis://redis:6379/0")
celery.conf.result_backend = os.getenv("CELERY_RESULT_BACKEND", "redis://redis:6379/0")
celery.conf.result_expires = 60
celery.conf.timezone = 'Asia/Tehran'
celery.conf.enable_utc = False
celery.conf.worker_hijack_root_logger = False

# Services
tsetmc_service = TsetmcService()
option_chain_fetcher = OptionChainFetcher()
long_box_strategy = LongBoxStrategy()
aggregator = DataAggregator()
client = TsetmcClient()

CSV_FILE_PATH = "/app/logs/long_box_opportunities.csv"

def ensure_csv_exists():
    """Creates CSV file with headers if it doesn't exist."""
    if not os.path.exists(CSV_FILE_PATH):
        try:
            os.makedirs(os.path.dirname(CSV_FILE_PATH), exist_ok=True)
            with open(CSV_FILE_PATH, mode='w', newline='', encoding='utf-8-sig') as f:
                writer = csv.writer(f)
                writer.writerow([
                    "Timestamp", "Symbol", "Expiry", 
                    "Strike_Low", "Strike_High", 
                    "Profit", "Total_Profit", "Cost", "Spread_Value", # <-- Added Total_Profit
                    "Max_Contracts", "Details"
                ])
        except Exception as e:
            logger.error(f"Failed to init CSV: {e}")

def log_opportunity_to_csv(symbol, opp):
    """Appends opportunity to the persistent CSV file."""
    try:
        ensure_csv_exists()
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # Calculate Total Profit
        total_profit = opp.profit * opp.max_contracts
        
        with open(CSV_FILE_PATH, mode='a', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow([
                timestamp, symbol, opp.expiry,
                opp.strike_low, opp.strike_high,
                opp.profit, total_profit, opp.cost, opp.spread_value, # <-- Added total_profit
                opp.max_contracts, opp.details
            ])
    except Exception as e:
        logger.error(f"Failed to write to CSV: {e}")

def is_within_schedule():
    now = datetime.now()
    start_time = now.replace(hour=9, minute=0, second=0, microsecond=0)
    end_time = now.replace(hour=15, minute=0, second=0, microsecond=0)
    if os.getenv("IGNORE_SCHEDULE", "false").lower() == "true":
        return True
    return True 

@celery.on_after_configure.connect
def setup_periodic_tasks(sender, **kwargs):
    sender.add_periodic_task(60.0, update_overview_task.s(), name='update_overview')
    sender.add_periodic_task(5.0, update_orderbook_task.s(), name='update_orderbook')
    sender.add_periodic_task(1.0, process_queue.s(), name='process_queue')
    sender.add_periodic_task(30.0, scan_arbitrage_task.s(), name='scan_arbitrage')

@celery.task(name="tasks.update_overview")
def update_overview_task(*args, **kwargs):
    if is_within_schedule():
        asyncio.run(tsetmc_service.add_to_queue("OVERVIEW", "OVERVIEW"))

@celery.task(name="tasks.update_orderbook")
def update_orderbook_task(*args, **kwargs):
    if is_within_schedule():
        asyncio.run(tsetmc_service.check_for_orderbook_updates())

@celery.task(name="tasks.process_queue")
def process_queue(*args, **kwargs):
    if is_within_schedule():
        asyncio.run(tsetmc_service.process_queue())

@celery.task(name="tasks.scan_arbitrage")
def scan_arbitrage_task(*args, **kwargs):
    target_symbols = ["اهرم", "شستا", "خودرو", "فولاد"]
    logger.info(f"Starting Arbitrage Scan for: {target_symbols}")
    
    async def run_scan():
        try:
            overview_data = await client.get_overview()
            raw_items = overview_data.get("instrumentOptMarketWatch", [])
            grouped_data = aggregator.group_data(raw_items)
            
            for symbol in target_symbols:
                if symbol not in grouped_data:
                    continue
                    
                expiries = grouped_data[symbol]
                for expiry in expiries.keys():
                    try:
                        chain_data = await option_chain_fetcher.get_option_chain(symbol, expiry)
                        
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
                        
                        best_opp = long_box_strategy.find_best_opportunity(strategy_input, min_required_volume=1)
                        
                        if best_opp and best_opp.profit > 0:
                            total_profit = best_opp.profit * best_opp.max_contracts
                            logger.info(f"💰 FOUND OPP: {symbol} {expiry} | Profit: {best_opp.profit} | Total: {total_profit:,.0f} | Vol: {best_opp.max_contracts}")
                            
                            # WRITE TO CSV
                            log_opportunity_to_csv(symbol, best_opp)
                            
                    except Exception as e:
                        logger.error(f"Error scanning {symbol} {expiry}: {e}")
        except Exception as e:
            logger.error(f"Scan Task Failed: {e}")

    asyncio.run(run_scan())
