"""Session debug logging (NDJSON). Remove after debug session."""
from __future__ import annotations

import json
import time
from typing import Any, Optional

_LOG_PATH = "debug-292794.log"
_SESSION_ID = "292794"


def agent_debug_log(
    *,
    location: str,
    message: str,
    data: Optional[dict[str, Any]] = None,
    hypothesis_id: str = "",
    run_id: str = "pre-fix",
) -> None:
    # region agent log
    try:
        payload = {
            "sessionId": _SESSION_ID,
            "runId": run_id,
            "hypothesisId": hypothesis_id,
            "location": location,
            "message": message,
            "data": data or {},
            "timestamp": int(time.time() * 1000),
        }
        with open(_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False) + "\n")
    except Exception:
        pass
    # endregion
