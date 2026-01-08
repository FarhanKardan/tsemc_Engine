from __future__ import annotations

from datetime import date

from strategy_framework.scanner import remaining_days_by_expiry


def test_remaining_days_by_expiry_date_diff():
    # 2026-01-14 minus 2026-01-10 = 4 days
    assert remaining_days_by_expiry(expiry_date="20260114", now=date(2026, 1, 10)) == 4


def test_remaining_days_by_expiry_past_is_zero():
    assert remaining_days_by_expiry(expiry_date="20260101", now=date(2026, 1, 10)) == 0


def test_remaining_days_by_expiry_invalid_returns_none():
    assert remaining_days_by_expiry(expiry_date="bad", now=date(2026, 1, 10)) is None



