from unittest.mock import patch

from services.arbitrage_scanner_service import ArbitrageScannerService


def test_arbitrage_scanner_symbols_effective_list(monkeypatch):
    app_config = {
        "arb_underlyings": ["اهرم", "شستا", "فولاد"],
        "allowed_stocks_by_config_no": {"2": ["اهرم", "فولاد"]},
    }
    monkeypatch.setenv("CONFIG_NO", "2")
    with patch("core.app_config_utils.get_value_json", return_value=app_config):
        scanner = ArbitrageScannerService()
    assert scanner.symbols == ["اهرم", "فولاد"]


def test_arbitrage_scanner_symbols_empty_when_no_arb_list():
    with patch(
        "core.app_config_utils.get_value_json",
        return_value={"allowed_stocks": ["اهرم"]},
    ):
        scanner = ArbitrageScannerService()
    assert scanner.symbols == []
