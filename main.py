from fastapi import FastAPI,Query,Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from models.enums.queue_type import QueueTypeENUM
from starlette.middleware.base import BaseHTTPMiddleware

import json
from datetime import datetime
from typing import Optional
from core.configurations import init as init_config,DEBUG
from core.custom_logger import get_logger
from core.redis_client import init as redis_init , set_value,get_value,get_value_json
from services.tsetmc_service import TsetmcService

tsetmc_service = TsetmcService(singleton=True)



app = FastAPI(title="tsetmc aggregator", description="",version="1.0.0",openapi_tags=[])
logger=get_logger()


class IPCheckMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: FastAPI, allowed_ips: list):
        super().__init__(app)
        self.allowed_ips = allowed_ips

    async def dispatch(self, request: Request, call_next):
        client_ip = request.client.host
        if "*" in self.allowed_ips:
            # Allow all requests if "*" is in the list
            response = await call_next(request)
        elif client_ip not in self.allowed_ips:
            raise HTTPException(status_code=403, detail="Forbidden")
        else:
            response = await call_next(request)
        return response
    

with open('configs/app_config.json', 'r',encoding="utf-8") as file:
    data=json.load(file)
    allowed_ips=data["allowed_ips"]
    allowed_origins=data["allowed_origins"]

    app.add_middleware(CORSMiddleware, allow_origins=allowed_origins)
    app.add_middleware(IPCheckMiddleware, allowed_ips=allowed_ips)


@app.on_event("startup")
async def startup_event():
    await init_config()

@app.get("/overview/get_overview",tags=["overview"],summary="",responses={})
async def get_overview():
    return await tsetmc_service.get_overview()

@app.get("/overview/get_overview_by_symbol",tags=["overview"],summary="",responses={})
async def get_overview_by_symbol(symbol_name: str):
    return await tsetmc_service.get_overview_by_symbol(symbol_name)

@app.get("/overview/get_underlying_overview",tags=["overview"],summary="",responses={})
async def get_underlying_overview():
    return await tsetmc_service.get_underlying_overview() 

@app.get("/overview/get_underlying_overview_by_symbol",tags=["overview"],summary="",responses={})
async def get_underlying_overview_by_symbol(symbol_name: str):
    return await tsetmc_service.get_underlying_overview_by_symbol(symbol_name)

@app.get("/overview/get_optionchain",tags=["overview"],summary="",responses={})
async def get_optionchain():
    return get_value_json("latest_optionchain")

@app.get("/overview/get_optionchain_by_symbol",tags=["overview"],summary="",responses={})
async def get_optionchain_by_symbol(symbol_name: str):
    return await tsetmc_service.get_optionchain_by_symbol(symbol_name)



@app.get("/overview/update",tags=["overview"],summary="",responses={})
async def update_overview():
    logger.info("Queuing overview update task")
    #update_overview_task.delay()
    await tsetmc_service.add_to_queue("OVERVIEW", QueueTypeENUM.OVERVIEW)
    return {"status":True,"message":""}

@app.get("/orderbook/update",tags=["orderbook"],summary="",responses={})
async def update_orderbook():
    await tsetmc_service.check_for_orderbook_updates()
    return {"status":True,"message":""}


@app.get("/utils/process_queue",tags=["utils"],summary="",responses={})
async def process_queue():
    await tsetmc_service.process_queue()
    return {"status":True,"message":""}


@app.get("/utils/clear_overview",tags=["utils"],summary="",responses={})
async def clear_overview():
    set_value("overview","{}")
    return {"status":True,"message":""}

@app.get("/utils/get_queue",tags=["utils"],summary="",responses={})
async def get_queue():
    return {"status":True,"message":"","data":tsetmc_service._get_queue()}


@app.get("/report/get_average_orderbooks_interval",tags=["report"],summary="",responses={})
async def get_queue():
    return {"status":True,"message":"","data":get_value("average_orderbook_update_interval_seconds")}
        
        