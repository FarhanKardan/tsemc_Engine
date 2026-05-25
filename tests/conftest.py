"""Pytest configuration: ensure sibling solon_strategy_framework is importable."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

_repo_root = Path(__file__).resolve().parents[1]
_pkg_root = _repo_root / "solon_strategy_framework"
if str(_repo_root) not in sys.path:
    sys.path.insert(0, str(_repo_root))
if _pkg_root.is_dir() and str(_pkg_root) not in sys.path:
    sys.path.insert(0, str(_pkg_root))


@pytest.fixture(autouse=True)
def _security_env_vars(monkeypatch):
    """Default env security settings for tests (override in individual tests if needed)."""
    monkeypatch.setenv("INCOMING_API_KEY", os.getenv("INCOMING_API_KEY", "test-token-123"))
    monkeypatch.setenv("ALLOWED_IPS", os.getenv("ALLOWED_IPS", "*"))
    monkeypatch.setenv("ALLOWED_ORIGINS", os.getenv("ALLOWED_ORIGINS", "*"))
