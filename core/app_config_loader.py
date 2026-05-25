from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional


def _split_csv(s: str) -> List[str]:
    return [x.strip() for x in (s or "").split(",") if x.strip()]


def load_app_config(path: Optional[str] = None) -> Dict[str, Any]:
    """
    Load the base app config JSON and apply environment overrides.

    Supported overrides:
    - APP_CONFIG_PATH: override config file path (default: configs/app_config.json)
    - ALLOWED_STOCKS: comma-separated symbols, overrides allowed_stocks directly
    - ARB_UNDERLYINGS: comma-separated symbols, overrides arb_underlyings
    - CONFIG_NO: select a predefined profile from config key `allowed_stocks_by_config_no`
    """

    config_path = path or os.getenv("APP_CONFIG_PATH") or "configs/app_config.json"
    p = Path(config_path)
    base: Dict[str, Any] = {}
    if p.exists():
        base = json.loads(p.read_text(encoding="utf-8"))

    # 1) Direct override for fetch list.
    allowed_csv = os.getenv("ALLOWED_STOCKS")
    if allowed_csv:
        base["allowed_stocks"] = _split_csv(allowed_csv)
    else:
        # 2) Profile selection: app_config.config_no, then env CONFIG_NO (legacy).
        config_no = base.get("config_no")
        if config_no is not None and str(config_no).strip():
            config_no = str(config_no).strip()
        else:
            config_no = os.getenv("CONFIG_NO") or os.getenv("APP_CONFIG_NO")
        if config_no:
            profiles = base.get("allowed_stocks_by_config_no")
            if isinstance(profiles, dict) and str(config_no) in profiles:
                prof_val = profiles.get(str(config_no))
                if isinstance(prof_val, list):
                    base["allowed_stocks"] = prof_val
                elif isinstance(prof_val, str):
                    base["allowed_stocks"] = _split_csv(prof_val)

    arb_csv = os.getenv("ARB_UNDERLYINGS")
    if arb_csv:
        base["arb_underlyings"] = _split_csv(arb_csv)

    return base


