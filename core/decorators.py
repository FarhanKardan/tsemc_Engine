from __future__ import annotations

import inspect
from functools import wraps
from typing import Any, Callable, Optional, TypeVar, cast

from fastapi import HTTPException

from core.app_config_utils import get_allowed_stocks_from_config, get_config_no_from_env
from core.redis_client import get_value_json

F = TypeVar("F", bound=Callable[..., Any])


def _is_inscode(s: str) -> bool:
    # TSETMC insCode is numeric-as-string.
    return s.isdigit() and len(s) >= 10


def _validate_symbol_name_or_raise(symbol_name: str, *, allow_inscode: bool) -> None:
    sym = (symbol_name or "").strip()
    if not sym:
        raise HTTPException(status_code=400, detail="symbol_name is required")

    app_config = get_value_json("app_config") or None
    if not app_config:
        # Refuse queries if config is missing (safe default).
        raise HTTPException(status_code=503, detail="app_config not available")

    # IMPORTANT: resolve allowed stocks via allowed_stocks_by_config_no + CONFIG_NO (preferred),
    # with backward compatible fallback to allowed_stocks. Do NOT re-read Redis here.
    allowed_set = set(get_allowed_stocks_from_config(app_config, config_no=get_config_no_from_env()))

    # Raw symbol allowed.
    if sym in allowed_set:
        return

    # Optional: allow insCode only if it belongs to an allowed symbol.
    if allow_inscode and _is_inscode(sym):
        mapping = get_value_json("underlying_symbol_to_inscode") or {}
        if isinstance(mapping, dict):
            for k, v in mapping.items():
                if str(k) in allowed_set and str(v) == sym:
                    return

    raise HTTPException(status_code=403, detail=f"symbol not allowed: {sym}")


def validate_symbol_or_raise(symbol: str, *, allow_inscode: bool = False, field_name: str = "symbol") -> None:
    """
    Validate a symbol-like input against `app_config.allowed_stocks`.
    This is the same policy as `require_allowed_symbol_name`, but usable from code paths
    that don't use the `symbol_name` parameter (e.g. POST bodies like /scan).
    """

    sym = (symbol or "").strip()
    if not sym:
        raise HTTPException(status_code=400, detail=f"{field_name} is required")

    # Reuse the same logic; keep error semantics aligned.
    _validate_symbol_name_or_raise(sym, allow_inscode=allow_inscode)


def require_allowed_symbol_name(*, allow_inscode: bool = False) -> Callable[[F], F]:
    """
    Decorator: validate any function with a `symbol_name` parameter against app_config.allowed_stocks.
    - If `allow_inscode=True`, accept numeric insCode only when it maps to an allowed symbol via
      `underlying_symbol_to_inscode` (symbol -> insCode) in Redis.
    """

    def deco(fn: F) -> F:
        sig = inspect.signature(fn)

        if inspect.iscoroutinefunction(fn):

            @wraps(fn)
            async def aw(*args: Any, **kwargs: Any):
                bound = sig.bind_partial(*args, **kwargs)
                sym = bound.arguments.get("symbol_name")
                _validate_symbol_name_or_raise(str(sym) if sym is not None else "", allow_inscode=allow_inscode)
                return await cast(Any, fn)(*args, **kwargs)

            return cast(F, aw)

        @wraps(fn)
        def sw(*args: Any, **kwargs: Any):
            bound = sig.bind_partial(*args, **kwargs)
            sym = bound.arguments.get("symbol_name")
            _validate_symbol_name_or_raise(str(sym) if sym is not None else "", allow_inscode=allow_inscode)
            return fn(*args, **kwargs)

        return cast(F, sw)

    return deco


