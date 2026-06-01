from core.app_config_loader import load_app_config
from core.app_config_store import (
    AppConfigValidationError,
    get_config_source,
    get_effective_app_config,
    normalize_put_app_config_payload,
    set_app_config,
)
from fastapi import Body, FastAPI, Query, Request, HTTPException, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import StreamingResponse
from models.enums.queue_type import QueueTypeENUM
from starlette.middleware.base import BaseHTTPMiddleware

from datetime import datetime
from typing import Any, Dict, Literal, Optional, Sequence

import main_metadata
from core.configurations import init as init_config, DEBUG
from core.custom_logger import get_logger
from core.redis_client import init as redis_init, set_value, get_value, get_value_json
from core.interval_config_snapshot import (
    build_interval_config_snapshot,
    build_interval_config_summary,
)
from core.decorators import require_allowed_symbol_name, validate_symbol_or_raise
from services.reader_response_mappers import (
    map_tsetmc_option_chain_by_symbol,
    map_tsetmc_optionchain_all,
    map_tsetmc_underlying_overview_all,
    map_tsetmc_underlying_snapshot,
    serialize_generic,
)
from services.tsetmc_service import TsetmcService
from utils.instrument_utils import filter_optionchain_all, filter_optionchain_for_symbol
from utils.instrument_utils import filter_optionchain_all, filter_optionchain_for_symbol
from services.tsetmc_http_metrics import get_tsetmc_http_metrics as fetch_tsetmc_http_metrics
from services.strategy_scanner_service import StrategyScanRequest, StrategyScannerService
from services.arb_logs import delete_all_arb_logs, build_arb_logs_zip
from solon_strategy.interface import StrategyConfig
from solon_strategy.scanner import FilterRule, SortRule
from solon_strategy.models import Opportunity
from solon_strategy.strategy_type import StrategyType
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


def _configure_middleware() -> None:
    cfg = load_app_config()
    allowed_origins = cfg.get("allowed_origins") or ["*"]
    allowed_ips = cfg.get("allowed_ips") or ["*"]
    app.add_middleware(CORSMiddleware, allow_origins=allowed_origins)
    app.add_middleware(IPCheckMiddleware, allowed_ips=allowed_ips)
    app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=6)


_configure_middleware()

from solon_otel.fastapi_setup import configure_fastapi

configure_fastapi("iran_tsetmc_reader", app=app, instrument_aiohttp_client=True)


def _get_app_config() -> Dict[str, Any]:
    return get_effective_app_config(redact_secrets=False)


def _incoming_api_key() -> str:
    cfg = _get_app_config()
    key = (cfg or {}).get("incoming_api_key")
    if not key or not isinstance(key, str):
        raise RuntimeError("Missing incoming_api_key in app_config")
    return key


def require_incoming_api_token(api_token: Optional[str] = Header(default=None)) -> None:
    expected = _incoming_api_key()
    if not api_token or api_token != expected:
        raise HTTPException(status_code=401, detail="invalid api_token")


ResponseMode = Literal["generic", "provider"]
response_mode_query = Query(
    "generic",
    description=main_metadata.DATA_RESPONSE_MODE_DESCRIPTION,
)
include_expireds_query = Query(
    False,
    description="When false (default), expiry buckets that are expired are omitted.",
)


@app.get(
    "/config/app_config",
    tags=["config"],
    summary="Get effective app_config (incoming_api_key redacted)",
    responses={},
)
async def get_app_config_endpoint(_: None = Depends(require_incoming_api_token)):
    return {
        "status": True,
        "message": "",
        "data": get_effective_app_config(redact_secrets=True),
        "config_source": get_config_source(),
    }


@app.put(
    "/config/app_config",
    tags=["config"],
    summary="Replace app_config (Redis + configs/app_config.json)",
    responses={},
)
async def put_app_config_endpoint(
    body: Dict[str, Any] = Body(
        ...,
        description=(
            "Full app_config object. You may paste the GET /config/app_config JSON "
            "(the whole response or only the `data` object). Env-only keys "
            "(incoming_api_key, allowed_ips, allowed_origins) are ignored."
        ),
    ),
    _: None = Depends(require_incoming_api_token),
):
    try:
        _, source = set_app_config(normalize_put_app_config_payload(body))
    except AppConfigValidationError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    return {
        "status": True,
        "message": "app_config updated; restart Celery workers for beat interval changes",
        "data": get_effective_app_config(redact_secrets=True),
        "config_source": source,
    }


@app.on_event("startup")
async def startup_event():
    await init_config()

@app.get(
    "/data/get_overview",
    tags=["data"],
    summary="Full instrument overview (Redis)",
    description=(
        main_metadata.DATA_RESPONSE_MODE_DESCRIPTION
        + " Generic DTO for this payload is not implemented yet; `response_mode=generic` returns the same provider JSON."
    ),
    responses={},
)
async def get_overview(
    _: None = Depends(require_incoming_api_token),
    response_mode: ResponseMode = response_mode_query,
):
    _ = response_mode
    return await tsetmc_service.get_overview()


@app.get(
    "/data/get_overview_by_contract_name",
    tags=["data"],
    summary="Instrument overview slice for one symbol",
    description=(
        main_metadata.DATA_RESPONSE_MODE_DESCRIPTION
        + " Generic DTO for this payload is not implemented yet; `response_mode=generic` returns the same provider JSON."
    ),
    responses={},
)

async def get_overview_by_contract_name(
    symbol_name: str,
    _: None = Depends(require_incoming_api_token),
    response_mode: ResponseMode = response_mode_query,
):
    _ = response_mode
    return await tsetmc_service.get_overview_by_symbol(symbol_name)


@app.get(
    "/data/get_underlying_overview",
    tags=["data"],
    summary="Underlying snapshots keyed by insCode",
    description=main_metadata.DATA_RESPONSE_MODE_DESCRIPTION,
    responses={},
)
async def get_underlying_overview(
    _: None = Depends(require_incoming_api_token),
    response_mode: ResponseMode = response_mode_query,
):
    raw = await tsetmc_service.get_underlying_overview()
    if response_mode == "provider":
        return raw
    return serialize_generic(map_tsetmc_underlying_overview_all(raw))


@app.get(
    "/data/get_underlying_overview_by_symbol",
    tags=["data"],
    summary="Underlying snapshot for one symbol",
    description=main_metadata.DATA_RESPONSE_MODE_DESCRIPTION,
    responses=main_metadata.OPENAPI_GET_UNDERLYING_OVERVIEW_BY_SYMBOL,
)
@require_allowed_symbol_name()
async def get_underlying_overview_by_symbol(
    symbol_name: str,
    _: None = Depends(require_incoming_api_token),
    response_mode: ResponseMode = response_mode_query,
):
    raw = await tsetmc_service.get_underlying_overview_by_symbol(symbol_name)
    if response_mode == "provider":
        return raw
    return map_tsetmc_underlying_snapshot(symbol_name, raw).model_dump(mode="json")


@app.get(
    "/data/get_optionchain",
    tags=["data"],
    summary="Latest option chain for all symbols",
    description=(
        main_metadata.DATA_RESPONSE_MODE_DESCRIPTION
        + " Set `include_expireds=true` to return expired expiry buckets; default excludes them."
    ),
    responses={},
)
async def get_optionchain(
    _: None = Depends(require_incoming_api_token),
    response_mode: ResponseMode = response_mode_query,
    include_expireds: bool = include_expireds_query,
):
    raw = get_value_json("latest_optionchain") or {}
    if not include_expireds:
        overview = await tsetmc_service.get_overview()
        raw = filter_optionchain_all(raw, include_expireds=False, overview=overview)
    if response_mode == "provider":
        return raw
    return serialize_generic(map_tsetmc_optionchain_all(raw))


@app.get(
    "/data/get_optionchain_by_symbol",
    tags=["data"],
    summary="Option chain for one symbol",
    description=(
        main_metadata.DATA_RESPONSE_MODE_DESCRIPTION
        + " Set `include_expireds=true` to return expired expiry buckets; default excludes them."
    ),
    responses=main_metadata.OPENAPI_GET_OPTIONCHAIN_BY_SYMBOL,
)
@require_allowed_symbol_name()
async def get_optionchain_by_symbol(
    symbol_name: str,
    _: None = Depends(require_incoming_api_token),
    response_mode: ResponseMode = response_mode_query,
    include_expireds: bool = include_expireds_query,
):
    raw = await tsetmc_service.get_optionchain_by_symbol(symbol_name)
    if not include_expireds:
        overview = await tsetmc_service.get_overview()
        raw = filter_optionchain_for_symbol(
            raw,
            include_expireds=False,
            symbol=symbol_name,
            overview=overview,
        )
    if response_mode == "provider":
        return raw
    return map_tsetmc_option_chain_by_symbol(symbol_name, raw).model_dump(mode="json")


@app.get(
    "/data/get_symbols",
    tags=["data"],
    summary="Symbols map or allowed list",
    description=(
        main_metadata.DATA_RESPONSE_MODE_DESCRIPTION
        + " Generic DTO for this payload is not implemented yet; `response_mode=generic` returns the same provider JSON."
    ),
    responses={},
)
async def get_symbols(
    _: None = Depends(require_incoming_api_token),
    response_mode: ResponseMode = response_mode_query,
    use_app_config: bool = False,
):
    _ = response_mode
    return await tsetmc_service.get_symbols(use_app_config)



@app.get("/utils/health", tags=["utils"], summary="Liveness probe", responses={})
async def utils_health(_: None = Depends(require_incoming_api_token)):
    return {"status": True, "message": ""}


@app.get("/utils/update_overview",tags=["utils"],summary="",responses={})
async def update_overview(_: None = Depends(require_incoming_api_token)):
    logger.info("Queuing overview update task")
    #update_overview_task.delay()
    await tsetmc_service.add_to_queue("OVERVIEW", QueueTypeENUM.OVERVIEW)
    return {"status":True,"message":""}

@app.get("/utils/update_orderbook",tags=["utils"],summary="",responses={})
async def update_orderbook(_: None = Depends(require_incoming_api_token)):
    await tsetmc_service.check_for_orderbook_updates()
    return {"status":True,"message":""}


@app.get("/utils/process_queue",tags=["utils"],summary="",responses={})
async def process_queue(_: None = Depends(require_incoming_api_token)):
    await tsetmc_service.process_queue()
    return {"status":True,"message":""}


@app.get("/utils/clear_overview",tags=["utils"],summary="",responses={})
async def clear_overview(_: None = Depends(require_incoming_api_token)):
    set_value("overview","{}")
    return {"status":True,"message":""}

@app.get("/utils/get_queue",tags=["utils"],summary="",responses={})
async def get_queue(_: None = Depends(require_incoming_api_token)):
    return {"status":True,"message":"","data":tsetmc_service._get_queue()}


@app.get(
    "/utils/get_rate_limit",
    tags=["utils"],
    summary="Shared TSETMC token-bucket status and queue depth",
    responses={},
)
async def get_rate_limit(_: None = Depends(require_incoming_api_token)):
    return {"status": True, "message": "", "data": tsetmc_service.get_rate_limit_status()}


@app.get("/report/get_average_orderbooks_interval",tags=["utils"],summary="",responses={})
async def get_average_orderbooks_interval(_: None = Depends(require_incoming_api_token)):
    return {"status":True,"message":"","data":get_value("average_orderbook_update_interval_seconds")}


@app.get(
    "/metrics/get_info",
    tags=["metrics"],
    summary="Get interval and scheduling config snapshot (debug)",
    responses={},
)
async def get_info(_: None = Depends(require_incoming_api_token)):
    cfg = _get_app_config()
    return build_interval_config_snapshot(cfg if isinstance(cfg, dict) else {})


@app.get("/metrics/get_staleness", tags=["metrics"], summary="Get cache staleness metrics (overview/orderbooks/underlying)", responses={})
async def get_staleness_metrics(_: None = Depends(require_incoming_api_token)):
    staleness = get_value_json("metrics:staleness") or {}
    cfg = _get_app_config()
    summary = build_interval_config_summary(cfg if isinstance(cfg, dict) else {})
    return {**staleness, "config_intervals_summary": summary}


@app.get(
    "/metrics/get_tsetmc_http",
    tags=["metrics"],
    summary="Get TSETMC HTTP status histograms (last N), last M request URLs, process_queue batch timings (last Y), and lifetime total_requests",
    responses={},
)
async def get_tsetmc_http_metrics_endpoint(_: None = Depends(require_incoming_api_token)):
    return fetch_tsetmc_http_metrics()
        

@app.post(
    "/scanner/scan",
    tags=["scanner"],
    summary="Run one strategy scan for a symbol and return opportunities",
    description="If expiry_date is not provided, all expiries are scanned and then filters, sort, and top_n are applied on the combined results.",
    responses={},
)
async def scan(req: ScanRequestModel,_: None = Depends(require_incoming_api_token)):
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
    # When top_n is not set by the caller, pass None so the scanner returns all matching opportunities.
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
async def get_available_strategies(_: None = Depends(require_incoming_api_token)):
    return {"strategies": [st.value for st in strategy_scanner_service.registry.all().keys()]}


@app.delete(
    "/arbitrage/logs",
    tags=["arbitrage"],
    summary="Delete all local arb opportunity JSONL logs",
    responses={},
)
async def delete_arbitrage_logs(_: None = Depends(require_incoming_api_token)):
    deleted_count, bytes_freed = delete_all_arb_logs()
    return {
        "status": True,
        "deleted_count": deleted_count,
        "bytes_freed": bytes_freed,
    }


@app.get(
    "/arbitrage/logs/download",
    tags=["arbitrage"],
    summary="Download all arb opportunity JSONL logs as a zip archive",
    responses={},
)
async def download_arbitrage_logs(_: None = Depends(require_incoming_api_token)):
    buf, filename = build_arb_logs_zip()
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
