"""Pytest configuration: ensure sibling solon_strategy_framework is importable."""
from __future__ import annotations

import sys
from pathlib import Path

_pkg_root = Path(__file__).resolve().parents[1] / "solon_strategy_framework"
if _pkg_root.is_dir() and str(_pkg_root) not in sys.path:
    sys.path.insert(0, str(_pkg_root))
