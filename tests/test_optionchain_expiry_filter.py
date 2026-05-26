from datetime import date

from utils.instrument_utils import (
    filter_optionchain_all,
    filter_optionchain_for_symbol,
    is_expiry_expired,
)


def test_is_expiry_expired_remained_day_zero():
    assert is_expiry_expired(
        expiry_yyyymmdd="20260101",
        overview_items=[{"endDate": "20260101", "remainedDay": 0}],
    )


def test_is_expiry_expired_remained_day_positive():
    assert not is_expiry_expired(
        expiry_yyyymmdd="20260218",
        overview_items=[{"endDate": "20260218", "remainedDay": 24}],
    )


def test_is_expiry_expired_calendar_fallback_past():
    assert is_expiry_expired(
        expiry_yyyymmdd="20250101",
        overview_items=[],
        now=date(2026, 1, 10),
    )


def test_is_expiry_expired_calendar_fallback_today_not_expired():
    assert not is_expiry_expired(
        expiry_yyyymmdd="20260110",
        overview_items=[],
        now=date(2026, 1, 10),
    )


def test_is_expiry_expired_uses_overview_lookup():
    overview = {
        "1": {
            "lval30_UA": "اهرم",
            "endDate": "20260101",
            "remainedDay": 0,
        }
    }
    assert is_expiry_expired(
        expiry_yyyymmdd="20260101",
        symbol="اهرم",
        overview=overview,
    )


def test_filter_optionchain_for_symbol_excludes_expired():
    chain = {
        "20250101": {"1000": {}},
        "20260218": {"12000": {}},
    }
    overview = {
        "a": {"lval30_UA": "X", "endDate": "20250101", "remainedDay": 0},
        "b": {"lval30_UA": "X", "endDate": "20260218", "remainedDay": 10},
    }
    out = filter_optionchain_for_symbol(
        chain,
        include_expireds=False,
        symbol="X",
        overview=overview,
        now=date(2026, 1, 10),
    )
    assert set(out.keys()) == {"20260218"}


def test_filter_optionchain_for_symbol_include_expireds_true():
    chain = {"20250101": {"1000": {}}, "20260218": {"12000": {}}}
    out = filter_optionchain_for_symbol(
        chain,
        include_expireds=True,
        symbol="X",
        overview={},
    )
    assert out == chain


def test_filter_optionchain_all_two_symbols():
    chains = {
        "س": {"20250101": {}, "20260218": {}},
        "ت": {"20250101": {}},
    }
    overview = {
        "1": {"lval30_UA": "س", "endDate": "20250101", "remainedDay": 0},
        "2": {"lval30_UA": "س", "endDate": "20260218", "remainedDay": 5},
        "3": {"lval30_UA": "ت", "endDate": "20250101", "remainedDay": 0},
    }
    out = filter_optionchain_all(
        chains,
        include_expireds=False,
        overview=overview,
        now=date(2026, 1, 10),
    )
    assert set(out.keys()) == {"س"}
    assert set(out["س"].keys()) == {"20260218"}
