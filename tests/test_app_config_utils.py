from core.app_config_utils import get_allowed_stocks_from_config


def test_get_allowed_stocks_from_config_prefers_by_config_no():
    cfg = {
        "allowed_stocks": ["X"],
        "allowed_stocks_by_config_no": {"2": ["فولاد", "اهرم"]},
    }
    assert get_allowed_stocks_from_config(cfg, config_no="2") == ["فولاد", "اهرم"]


def test_get_allowed_stocks_from_config_falls_back_to_allowed_stocks():
    cfg = {"allowed_stocks": ["اهرم"]}
    assert get_allowed_stocks_from_config(cfg, config_no="99") == ["اهرم"]


