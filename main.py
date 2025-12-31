from fastapi import FastAPI,Query,Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from models.enums.queue_type import QueueTypeENUM
from starlette.middleware.base import BaseHTTPMiddleware

import json
from datetime import datetime
from typing import Optional, Sequence
from core.configurations import init as init_config,DEBUG
from core.custom_logger import get_logger
from core.redis_client import init as redis_init , set_value,get_value,get_value_json
from core.decorators import require_allowed_symbol_name, validate_symbol_or_raise
from services.tsetmc_service import TsetmcService
from services.strategy_scanner_service import StrategyScanRequest, StrategyScannerService
from strategy_framework.interface import StrategyConfig
from strategy_framework.scanner import FilterRule, SortRule
from strategy_framework.models import Opportunity
from strategy_framework.strategy_type import StrategyType
from models.api.scanner import ScanRequestModel

tsetmc_service = TsetmcService(singleton=True)
strategy_scanner_service = StrategyScannerService(tsetmc_service)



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

@app.get("/data/get_overview",tags=["data"],summary="",responses={})
async def get_overview():
    return await tsetmc_service.get_overview()

@app.get("/data/get_overview_by_symbol",tags=["data"],summary="",responses={})
@require_allowed_symbol_name()
async def get_overview_by_symbol(symbol_name: str):
    return await tsetmc_service.get_overview_by_symbol(symbol_name)

@app.get("/data/get_underlying_overview",tags=["data"],summary="",responses={})
async def get_underlying_overview():
    return await tsetmc_service.get_underlying_overview() 

@app.get("/data/get_underlying_overview_by_symbol",tags=["data"],summary="",responses={})
@require_allowed_symbol_name(allow_inscode=True)
async def get_underlying_overview_by_symbol(symbol_name: str):
    return await tsetmc_service.get_underlying_overview_by_symbol(symbol_name)

@app.get("/data/get_optionchain",tags=["data"],summary="",responses={})
async def get_optionchain():
    return get_value_json("latest_optionchain")

@app.get("/data/get_optionchain_by_symbol",tags=["data"],summary="",responses={})
@require_allowed_symbol_name()
async def get_optionchain_by_symbol(symbol_name: str):
    return await tsetmc_service.get_optionchain_by_symbol(symbol_name)

@app.get("/data/get_symbols",tags=["data"],summary="",responses={})
async def get_symbols(use_app_config: bool = False):
    return await tsetmc_service.get_symbols(use_app_config)



@app.get("/utils/update_overview",tags=["utils"],summary="",responses={})
async def update_overview():
    logger.info("Queuing overview update task")
    #update_overview_task.delay()
    await tsetmc_service.add_to_queue("OVERVIEW", QueueTypeENUM.OVERVIEW)
    return {"status":True,"message":""}

@app.get("/utils/update_orderbook",tags=["utils"],summary="",responses={})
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


@app.get("/report/get_average_orderbooks_interval",tags=["utils"],summary="",responses={})
async def get_average_orderbooks_interval():
    return {"status":True,"message":"","data":get_value("average_orderbook_update_interval_seconds")}


@app.get("/metrics/get_staleness", tags=["metrics"], summary="Get cache staleness metrics (overview/orderbooks/underlying)", responses={})
async def get_staleness_metrics():
    return get_value_json("metrics:staleness") or {}
        

@app.post("/scanner/scan", tags=["scanner"], summary="Run one strategy scan for a symbol and return opportunities", responses={})
async def scan(req: ScanRequestModel):
    # Validate symbol against app_config.allowed_stocks (policy match with symbol_name decorator).
    validate_symbol_or_raise(req.symbol, field_name="symbol")

    # Validate strategy is one of OUR implemented strategies (not just Enum value).
    available = set(strategy_scanner_service.registry.all().keys())
    if req.strategy_type not in available:
        raise HTTPException(status_code=400, detail=f"strategy_type not available: {req.strategy_type}")

    # Validate filter/sort fields exist in Opportunity model
    allowed_fields = set(Opportunity.model_fields.keys())
    for f in req.filters:
        if f.field not in allowed_fields:
            raise HTTPException(status_code=400, detail=f"unknown filter field: {f.field}")
    if req.sort:
        for s in req.sort:
            if s.field not in allowed_fields:
                raise HTTPException(status_code=400, detail=f"unknown sort field: {s.field}")

    cfg = StrategyConfig(min_required_volume=req.min_required_volume, day_count=req.day_count)
    filters: Sequence[FilterRule] = [FilterRule(field=f.field, op=f.op, value=f.value) for f in req.filters]
    sort: Optional[Sequence[SortRule]] = (
        [SortRule(field=s.field, desc=s.desc, nulls_last=s.nulls_last) for s in req.sort] if req.sort else None
    )

    return await strategy_scanner_service.scan(
        StrategyScanRequest(
            symbol=req.symbol,
            strategy_type=req.strategy_type,
            expiry_date=req.expiry_date,
            filters=filters,
            sort=sort,
            top_n=req.top_n,
            strategy_config=cfg,
        )
    )


@app.get(
    "/scanner/get_available_strategies",
    tags=["scanner"],
    summary="List all implemented StrategyType values supported by /scan",
    responses={},
)
async def get_available_strategies():
    return {"strategies": [st.value for st in strategy_scanner_service.registry.all().keys()]}


        