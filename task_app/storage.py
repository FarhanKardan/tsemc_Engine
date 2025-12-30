from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, Optional


def _default_data_path() -> Path:
    # Repo-local storage (committed) so planning is durable and shareable.
    return Path(__file__).resolve().parent / "data" / "plan.json"


def load_plan(path: Optional[str] = None) -> Dict[str, Any]:
    p = Path(path) if path else _default_data_path()
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def save_plan(plan: Any, path: Optional[str] = None) -> Path:
    p = Path(path) if path else _default_data_path()
    p.parent.mkdir(parents=True, exist_ok=True)

    payload: Any
    try:
        payload = asdict(plan)
    except Exception:
        payload = plan

    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


