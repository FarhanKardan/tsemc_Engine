import redis
import os
import json
from core.configurations import DEBUG
from core.custom_logger import get_logger,setup_logging
from time import time
from core.app_config_loader import load_app_config

setup_logging()
logger=get_logger()

redis_url = os.getenv('REDIS_URL')
redis_client = None


def _connect():
    global redis_client
    try:
        if DEBUG:
            logger.info("Connecting to local Redis instance at 127.0.0.1:6379")
            redis_client = redis.Redis(host='127.0.0.1', port=6379, db=0, socket_connect_timeout=5, socket_keepalive=True)
            
        else:
            logger.info(f"Connecting to Redis instance at {redis_url}")
            redis_client = redis.Redis.from_url(redis_url, socket_connect_timeout=5, socket_keepalive=True)
        
        # Test the connection before proceeding
        redis_client.ping()
        redis_client.set("init_time", time())
        logger.info("redis connected successfully")
            
    except Exception as e:
        logger.error(f"Redis connection failed: {e}")
        redis_client = None

def init():
    if not redis_client:
        _connect()


    try:
        cfg = load_app_config()
        redis_client.set("app_config", json.dumps(cfg, ensure_ascii=False))
    except Exception as e:
        logger.error(f"Init failed: {e}")

def get_redis_client():
    return redis_client

def get_value(key):
    if redis_client is None:
        logger.warning(f"Redis not connected; cannot get value for key '{key}'")
        return None
    try:
        value = redis_client.get(key)
        return value.decode() if value else None
    except Exception as e:
        logger.error(f"Error getting value for key '{key}': {e}")
        return None

def get_value_json(key):
    if redis_client is None:
        logger.warning(f"Redis not connected; cannot get value for key '{key}'")
        return None
    try:
        value = redis_client.get(key)
        return json.loads(value.decode()) if value else None
    except Exception as e:
        logger.error(f"Error getting value for key '{key}': {e}")
        return None

def set_value(key, value):
    if redis_client is None:
        logger.warning(f"Redis not connected; cannot set value for key '{key}'")
        return None
    try:
        return redis_client.set(key, value)
    except Exception as e:
        logger.error(f"Error setting value for key '{key}': {e}")
        return None

def delete_value(key):
    return redis_client.delete(key)

# ----------------------------------------------------
# RUN AUTOMATICALLY WHEN MODULE IS CREATED (IMPORTED)
# ----------------------------------------------------
_connect()
init()
