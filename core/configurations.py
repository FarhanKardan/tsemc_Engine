import os
import json
from core.custom_logger import setup_logging,get_logger


logger=get_logger()
DEBUG=os.getenv('DEBUG')

if DEBUG in ['True', 'true', '1', True]:
    DEBUG=True
else:
    DEBUG=False

TEST_Mode=os.getenv('TEST_Mode')
if TEST_Mode in ['True', 'true', '1', True]:
    TEST_Mode=True
else:
    TEST_Mode=False

async def init():
    setup_logging()
    #load default configs into redis
    


    logger.info("initialized")