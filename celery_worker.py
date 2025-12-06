import json
import os
from celery import Celery
from celery.schedules import crontab
from celery.utils.log import get_task_logger  
from celery.signals import after_setup_logger, after_setup_task_logger  
from core.custom_logger import setup_logging ,get_logger
import asyncio
from core.configurations import init as init_config
from models.enums.orderbook_type import OrderBookENUM
from models.enums.queue_type import QueueTypeENUM
from models.queue_item import QueueItemDataModel
from datetime import timedelta
from services.tsetmc_service import TsetmcService,STOCK_NAME_KEY
from core.redis_client import get_value as get_redis_value , get_redis_client , init as redis_init
from time import time
from datetime import datetime

"""this file responsible for configuring celery , celery tasks and workers"""

# Set up custom logging at the very beginning
redis_init()
setup_logging()
logger = get_logger()  # Get logger instance properly



celery = Celery(__name__)
celery.conf.broker_url = os.getenv("REDIS_URL")
celery.conf.result_backend = os.getenv("CELERY_RESULT_BACKEND")
celery.conf.result_expires = 60  # Results will expire after 60 seconds
celery.conf.timezone = 'Asia/Tehran'  # or your actual timezone
celery.conf.enable_utc = False

# Disable Celery's root logger hijacking to respect your custom config
celery.conf.worker_hijack_root_logger = False


# Global variable to track initialization
is_init = False

# Function to apply your logging config (reuse your setup_logging)
def configure_celery_logging(**kwargs):
    # Re-apply your config to the root logger and handlers
    redis_init()
    setup_logging()
    logger=get_logger()
    # Optionally, add a custom formatter to the celery.task logger for task metadata
    task_logger = kwargs.get('logger', None)
    if task_logger:
        # Clear existing handlers if needed and add yours
        for handler in task_logger.handlers[:]:
            task_logger.removeHandler(handler)
        # Add your queue_handler or other handlers here if not propagated from root
        from logging import getLogger, getHandlerByName
        queue_handler = getHandlerByName("queue_handler")
        if queue_handler:
            task_logger.addHandler(queue_handler)
        # Use your JSON formatter (it already handles custom fields)
        from core.custom_logger import MyJSONFormatter
        json_formatter = MyJSONFormatter(fmt_keys={
            "level": "levelname",
            "message": "message",
            "timestamp": "timestamp",
            "logger": "name",
            "module": "module",
            "function": "funcName",
            "line": "lineno",
            "thread_name": "threadName"
        })
        for handler in task_logger.handlers:
            handler.setFormatter(json_formatter)

# Connect to signals: Apply config after Celery sets up its loggers
after_setup_logger.connect(configure_celery_logging)
after_setup_task_logger.connect(configure_celery_logging)


from strategies.long_box import LongBoxStrategy, LongBoxOpportunity
from telegram_handler.telegram_sender import TelegramSender
from services.option_chain_service import OptionChainFetcher
from utils.data_aggregator import DataAggregator

# --- Beat schedule: multiple periodic entries ---
celery.conf.beat_schedule = {
    # run a single task every 30 seconds
    "update_overview": {
        "task": "tasks.update_overview",
        "schedule": timedelta(seconds=int(os.getenv("UPDATE_OVERVIEW_TASK_INTERVAL",60))),
        "args": ("heartbeat",),
    },
    "update_orderbook": {
        "task": "tasks.update_orderbook",
        "schedule": timedelta(seconds=int(os.getenv("UPDATE_ORDERBOOK_TASK_INTERVAL",30))),
        "args": ("heartbeat",),
    },
    "process_queue": {
        "task": "tasks.process_queue",
        "schedule": timedelta(seconds=int(os.getenv("PROCESS_QUEUE_TASK_INTERVAL",30))),
        "args": ("heartbeat",),
    },
    "scan_arbitrage": {
        "task": "tasks.scan_arbitrage",
        "schedule": timedelta(seconds=int(os.getenv("SCAN_ARBITRAGE_TASK_INTERVAL", 60))),
        "args": ("heartbeat",),
    },
    

    # run a chain (triggering a series) every minute
    # "chain-every-minute": {
    #     "task": "app.tasks.trigger_chain",  # this task launches the chain
    #     "schedule": crontab(minute="*/1"),
    #     "args": (),
    # },

    # # run a task at 3:00 AM every day
    # "daily-report": {
    #     "task": "app.tasks.generate_daily_report",
    #     "schedule": crontab(hour=3, minute=0),
    #     "args": (),
    # },
}


#its better to implement with crontab I think
def is_within_schedule():
    now = datetime.now()
    weekday = now.weekday()  # 0=Mon, ..., 4=Fri, 5=Sat, 6=Sun
    time_ok = 9 <= now.hour <= 13  # 8 AM to 1 PM inclusive
    if now.hour == 13:
        time_ok = (now.minute == 0 and now.second == 0)  # only exactly 13:00:00
    
    day_ok = weekday != 4  # exclude Friday
    day_ok = weekday != 3  # exclude Friday
    
    return day_ok and time_ok

tsetmc_service = TsetmcService(singleton=True)

@celery.task(name="tasks.update_overview")
def update_overview_task(*args, **kwargs):
    """
    Fetch latest overview and process queue.
    """

    if is_within_schedule():
        asyncio.run(tsetmc_service.add_to_queue("OVERVIEW", QueueTypeENUM.OVERVIEW))
    


@celery.task(name="tasks.update_orderbook")
def update_orderbook_task(*args, **kwargs):
    """
    Fetch orderbook for a given instrument and type.
    """
    if is_within_schedule():
        asyncio.run(tsetmc_service.check_for_orderbook_updates())



@celery.task(name="tasks.process_queue")
def process_queue(*args, **kwargs):
    if is_within_schedule():
        asyncio.run(tsetmc_service.process_queue())

@celery.task(name="tasks.scan_arbitrage")
def scan_arbitrage_task(*args, **kwargs):
    """
    Scan for arbitrage opportunities and send to Telegram.
    """
    # if is_within_schedule(): # Can uncomment this later to restrict to market hours
    asyncio.run(perform_arbitrage_scan())

async def perform_arbitrage_scan():
    logger.info("Starting Arbitrage Scan Task")
    try:
        symbols = ["اهرم", "شستا", "خودرو", "فولاد"]
        fetcher = OptionChainFetcher()
        strategy = LongBoxStrategy()
        client = TsetmcService(singleton=True).client # Re-use existing client if possible, or new TsetmcClient
        # Note: TsetmcService has self.client = TsetmcClient()
        # But here we might want a fresh or specific usage.
        # Let's use the aggregator and client directly or via scanner logic.
        # Ideally, we should refactor scanner_service.py logic into a reusable function or class method
        # that can be called here without re-implementing it.
        
        # For now, let's adapt the logic from scanner_service.py
        from clients.tsetmc_client import TsetmcClient
        # client = TsetmcClient() # Or use existing one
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

