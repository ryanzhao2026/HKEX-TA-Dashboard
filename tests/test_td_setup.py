import numpy as np
import pandas as pd

from indicators.td_sequential import add_td_sequential


def _df(close):
    close = np.asarray(close, dtype=float)
    return pd.DataFrame({"Open": close, "High": close, "Low": close, "Close": close})


def test_nine_consecutive_higher_closes_marks_setup_9():
    df = _df(np.arange(1, 20, dtype=float))          # 单调上升
    out = add_td_sequential(df)
    assert out["Setup_Label"].iloc[12] == 9           # i=4..12 连续 9 根 close>close[-4]
    assert out["Setup_Label"].iloc[1] == 0            # i<4 不参与


def test_columns_and_dtypes(daily_ohlcv):
    out = add_td_sequential(daily_ohlcv.copy())
    for c in ("Setup_Label", "Countdown", "TDST_Support", "TDST_Resistance", "Perfected"):
        assert c in out.columns
    assert out["Setup_Label"].abs().max() <= 9
    assert out["Countdown"].abs().max() <= 13


def test_counts_are_zero_before_warmup(daily_ohlcv):
    out = add_td_sequential(daily_ohlcv.copy())
    assert (out["Setup_Label"].iloc[:4] == 0).all()
