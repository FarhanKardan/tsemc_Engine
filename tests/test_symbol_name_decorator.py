import pytest

from fastapi import HTTPException

import core.decorators as dec
from core.decorators import require_allowed_symbol_name


@require_allowed_symbol_name()
async def _dummy(symbol_name: str) -> str:
    return symbol_name


@require_allowed_symbol_name(allow_inscode=True)
async def _dummy_allow_inscode(symbol_name: str) -> str:
    return symbol_name


@pytest.mark.asyncio
async def test_decorator_allows_allowed_symbol_async(monkeypatch):
    def fake_get_value_json(key: str):
        if key == "app_config":
            return {"allowed_stocks": ["اهرم"]}
        return None

    monkeypatch.setattr(dec, "get_value_json", fake_get_value_json)

    assert await _dummy("اهرم") == "اهرم"


@pytest.mark.asyncio
async def test_decorator_blocks_unknown_symbol(monkeypatch):
    def fake_get_value_json(key: str):
        if key == "app_config":
            return {"allowed_stocks": ["اهرم"]}
        return None

    monkeypatch.setattr(dec, "get_value_json", fake_get_value_json)

    with pytest.raises(HTTPException) as e:
        await _dummy("فولاد")
    assert e.value.status_code == 403


@pytest.mark.asyncio
async def test_decorator_allows_inscode_only_if_maps_to_allowed(monkeypatch):
    def fake_get_value_json(key: str):
        if key == "app_config":
            return {"allowed_stocks": ["اهرم"]}
        if key == "underlying_symbol_to_inscode":
            return {"اهرم": "17914401175772326"}
        return None

    monkeypatch.setattr(dec, "get_value_json", fake_get_value_json)

    assert await _dummy_allow_inscode("17914401175772326") == "17914401175772326"


@pytest.mark.asyncio
async def test_decorator_blocks_inscode_if_not_mapped_to_allowed(monkeypatch):
    def fake_get_value_json(key: str):
        if key == "app_config":
            return {"allowed_stocks": ["اهرم"]}
        if key == "underlying_symbol_to_inscode":
            return {"اهرم": "11111111111111111"}
        return None

    monkeypatch.setattr(dec, "get_value_json", fake_get_value_json)

    with pytest.raises(HTTPException) as e:
        await _dummy_allow_inscode("17914401175772326")
    assert e.value.status_code == 403


