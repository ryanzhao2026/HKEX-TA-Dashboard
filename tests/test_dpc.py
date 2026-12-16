import numpy as np
import pytest

from indicators.donchian import add_dpc, dpc_project

COLS = {"DPC_Upper", "DPC_Mid", "DPC_Lower", "DPC_MidSlope",
        "DPC_RngSlope", "DPC_Bull", "DPC_Bear"}


def test_bands_are_rolling_extremes(daily_ohlcv):
    out = add_dpc(daily_ohlcv.copy(), length=20)
    assert COLS <= set(out.columns)
    np.testing.assert_allclose(out["DPC_Upper"], daily_ohlcv["High"].rolling(20).max())
    np.testing.assert_allclose(out["DPC_Lower"], daily_ohlcv["Low"].rolling(20).min())


def test_no_signal_inside_the_cooldown(daily_ohlcv):
    out = add_dpc(daily_ohlcv.copy(), length=20)
    assert out["DPC_Bull"].iloc[:20].sum() == 0 and out["DPC_Bear"].iloc[:20].sum() == 0
    assert set(out["DPC_Bull"].unique()) <= {0, 1}


def test_projection_returns_steps_plus_one_points(daily_ohlcv):
    out = add_dpc(daily_ohlcv.copy(), length=20)
    last = out.iloc[-1]
    up, md, lo = dpc_project(last["DPC_Upper"], last["DPC_Mid"], last["DPC_Lower"],
                             30, last["DPC_MidSlope"], last["DPC_RngSlope"])
    assert len(up) == len(md) == len(lo) == 31
    # b=0 时 md + (hi-lo)/2 只是浮点意义下接近 hi，必须用 approx
    assert up[0] == pytest.approx(last["DPC_Upper"])
    assert lo[0] == pytest.approx(last["DPC_Lower"])


def test_projection_is_empty_when_slopes_are_nan(daily_ohlcv):
    out = add_dpc(daily_ohlcv.copy(), length=20)
    last = out.iloc[-1]
    assert dpc_project(last["DPC_Upper"], last["DPC_Mid"], last["DPC_Lower"],
                       30, np.nan, last["DPC_RngSlope"]) == ([], [], [])
