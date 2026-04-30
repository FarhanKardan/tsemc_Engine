"""
OpenAPI metadata: example payloads and shared `responses` fragments for FastAPI routes.

Example JSON is vendored under `sample_responces/openapi/`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

_ROOT = Path(__file__).resolve().parent


def _load_openapi_json(name: str) -> Any:
    path = _ROOT / "sample_responces" / "openapi" / name
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _json_examples(*, provider: Any, generic: Any) -> Dict[str, Any]:
    return {
        "application/json": {
            "examples": {
                "provider": {"summary": "Raw TSETMC / Redis shape", "value": provider},
                "generic": {"summary": "Reader-agnostic DTO (`response_mode=generic`)", "value": generic},
            }
        }
    }


_PROVIDER_UNDERLYING_BY_SYMBOL = _load_openapi_json("get_underlying_overview_by_symbol.json")
_PROVIDER_OPTIONCHAIN_BY_SYMBOL = _load_openapi_json("get_optionchain_by_symbol.json")

# Import mappers after JSON loads to keep import graph predictable (no cycle).
from services.reader_response_mappers import (  # noqa: E402
    map_tsetmc_option_chain_by_symbol,
    map_tsetmc_underlying_snapshot,
)

_GENERIC_UNDERLYING_BY_SYMBOL = map_tsetmc_underlying_snapshot(
    "اهرم",
    _PROVIDER_UNDERLYING_BY_SYMBOL,
).model_dump(mode="json")
_GENERIC_OPTIONCHAIN_BY_SYMBOL = map_tsetmc_option_chain_by_symbol(
    "اهرم",
    _PROVIDER_OPTIONCHAIN_BY_SYMBOL,
).model_dump(mode="json")

OPENAPI_GET_UNDERLYING_OVERVIEW_BY_SYMBOL: Dict[int, Dict[str, Any]] = {
    200: {
        "description": "Underlying snapshot for one symbol. Query `response_mode`: `generic` (default) or `provider`.",
        "content": _json_examples(
            provider=_PROVIDER_UNDERLYING_BY_SYMBOL,
            generic=_GENERIC_UNDERLYING_BY_SYMBOL,
        ),
    }
}

OPENAPI_GET_OPTIONCHAIN_BY_SYMBOL: Dict[int, Dict[str, Any]] = {
    200: {
        "description": "Option chain for one symbol. Query `response_mode`: `generic` (default) or `provider`.",
        "content": _json_examples(
            provider=_PROVIDER_OPTIONCHAIN_BY_SYMBOL,
            generic=_GENERIC_OPTIONCHAIN_BY_SYMBOL,
        ),
    }
}

DATA_RESPONSE_MODE_DESCRIPTION = (
    "Use `response_mode` query: **`generic`** (default) returns reader-agnostic DTOs where implemented; "
    "otherwise the response matches **`provider`** until a generic contract exists. "
    "**`provider`** always returns raw Redis / TSETMC-shaped JSON."
)
