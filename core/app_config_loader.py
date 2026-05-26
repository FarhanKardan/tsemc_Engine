from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional


def _split_csv(s: str) -> List[str]:
    return [x.strip() for x in (s or "").split(",") if x.strip()]


def _parse_allowed_list_env(env_name: str, *, default: Optional[List[str]] = None) -> List[str]:
    raw = os.getenv(env_name)
    if raw is None or not str(raw).strip():
        if default is not None:
            return list(default)
        raise ValueError(f"Missing required environment variable: {env_name}")
    s = str(raw).strip()
    if s == "*":
        return ["*"]
    parts = _split_csv(s)
    return parts if parts else (list(default) if default is not None else [])


def _symbols_from_allowed_profile(raw: Any) -> List[str]:
    """Symbol names only from profile list (strings or {symbol, tier} objects)."""
    if isinstance(raw, str):
        return _split_csv(raw)
    if not isinstance(raw, list):
        return []
    out: List[str] = []
    for entry in raw:
        if isinstance(entry, str):
            sym = entry.strip()
            if sym:
                out.append(sym)
        elif isinstance(entry, dict):
            sym_raw = entry.get("symbol")
            if sym_raw is None:
                continue
            sym = str(sym_raw).strip()
            if sym:
                out.append(sym)
    return out


def apply_env_security_overrides(base: Dict[str, Any]) -> Dict[str, Any]:
    """
    Inject security-sensitive settings from environment (not persisted in app_config.json).

    - INCOMING_API_KEY (required)
    - ALLOWED_IPS (default: *)
    - ALLOWED_ORIGINS (default: *)
    """
    out = copy.deepcopy(base)
    api_key = (os.getenv("INCOMING_API_KEY") or "").strip()
    if not api_key:
        raise ValueError("Missing required environment variable: INCOMING_API_KEY")
    out["incoming_api_key"] = api_key
    out["allowed_ips"] = _parse_allowed_list_env("ALLOWED_IPS", default=["*"])
    out["allowed_origins"] = _parse_allowed_list_env("ALLOWED_ORIGINS", default=["*"])
    return out


def apply_config_profile_derivations(base: Dict[str, Any]) -> Dict[str, Any]:
    """
    Resolve derived list fields from config_no profiles and env (not security keys).

    Used for Redis-backed config as well as file load so GET/PUT stay consistent.
    """
    out = copy.deepcopy(base)

    allowed_csv = os.getenv("ALLOWED_STOCKS")
    if allowed_csv:
        out["allowed_stocks"] = _split_csv(allowed_csv)
    else:
        config_no = out.get("config_no")
        if config_no is not None and str(config_no).strip():
            config_no = str(config_no).strip()
        else:
            config_no = os.getenv("CONFIG_NO") or os.getenv("APP_CONFIG_NO")
            if config_no:
                config_no = str(config_no).strip()
            else:
                config_no = None
        if config_no:
            profiles = out.get("allowed_stocks_by_config_no")
            if isinstance(profiles, dict) and str(config_no) in profiles:
                out["allowed_stocks"] = _symbols_from_allowed_profile(
                    profiles.get(str(config_no))
                )

    arb_csv = os.getenv("ARB_UNDERLYINGS")
    if arb_csv:
        out["arb_underlyings"] = _split_csv(arb_csv)

    return out


def load_app_config(path: Optional[str] = None) -> Dict[str, Any]:
    """
    Load the base app config JSON and apply environment overrides.

    Supported overrides:
    - APP_CONFIG_PATH: override config file path (default: configs/app_config.json)
    - ALLOWED_STOCKS: comma-separated symbols, overrides allowed_stocks directly
    - ARB_UNDERLYINGS: comma-separated symbols, overrides arb_underlyings
    - CONFIG_NO: select a predefined profile from config key `allowed_stocks_by_config_no`
    - INCOMING_API_KEY, ALLOWED_IPS, ALLOWED_ORIGINS: security (always from env)
    """

    config_path = path or os.getenv("APP_CONFIG_PATH") or "configs/app_config.json"
    p = Path(config_path)
    base: Dict[str, Any] = {}
    if p.exists():
        base = json.loads(p.read_text(encoding="utf-8"))

    base = apply_config_profile_derivations(base)
    return apply_env_security_overrides(base)
