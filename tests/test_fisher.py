import numpy as np

from indicators.fisher import add_ft


def test_output_is_bounded_and_warmed_up(daily_ohlcv):
    out = add_ft(daily_ohlcv.copy(), window=8, lr_window=5, alpha=0.5, col_name="FT_Daily")
    assert "FT_Daily" in out.columns
    tail = out["FT_Daily"].dropna()
    assert len(tail) > 300
    assert tail.between(-1e-6, 100 + 1e-6).all()


def test_weekly_column_name_is_honoured(weekly_ohlcv):
    out = add_ft(weekly_ohlcv.copy(), col_name="FT_Weekly")
    assert "FT_Weekly" in out.columns and "FT_Daily" not in out.columns
