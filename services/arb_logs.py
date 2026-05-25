"""Manage local arb opportunity JSONL logs under logs/arb_opportunities/."""

from __future__ import annotations

import io
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Tuple

from services.arb_opportunity_sink import ARB_LOGS_DIR


def list_arb_log_files() -> List[Path]:
    if not ARB_LOGS_DIR.is_dir():
        return []
    return sorted(
        p for p in ARB_LOGS_DIR.iterdir() if p.is_file() and p.suffix == ".jsonl"
    )


def delete_all_arb_logs() -> Tuple[int, int]:
    """Delete all *.jsonl files in the arb logs directory. Returns (count, bytes_freed)."""
    deleted = 0
    bytes_freed = 0
    for path in list_arb_log_files():
        size = path.stat().st_size
        path.unlink()
        deleted += 1
        bytes_freed += size
    return deleted, bytes_freed


def build_arb_logs_zip() -> Tuple[io.BytesIO, str]:
    """Build an in-memory zip of all arb log files. Returns (buffer, download_filename)."""
    buf = io.BytesIO()
    files = list_arb_log_files()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in files:
            zf.write(path, arcname=path.name)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    filename = f"arb_opportunities_{stamp}.zip"
    buf.seek(0)
    return buf, filename
