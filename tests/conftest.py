import numpy as np
import pandas as pd
import pytest


@pytest.fixture(scope="session")
def daily_ohlcv():
    """确定性合成日线：420 根，足够让所有指标+周线合并+240 根图表全部走完热身。"""
    rng = np.random.default_rng(20261216)
    n = 420
    idx = pd.bdate_range("2024-01-02", periods=n)
    ret = rng.normal(0.0004, 0.013, n)
    close = 100 * np.cumprod(1 + ret)
    high = close * (1 + rng.uniform(0.002, 0.02, n))
    low = close * (1 - rng.uniform(0.002, 0.02, n))
    open_ = np.roll(close, 1) * 0.998
    open_[0] = close[0]
    df = pd.DataFrame({"Open": open_, "High": high, "Low": low, "Close": close}, index=idx)
    df.index.name = "Date"
    return df


@pytest.fixture(scope="session")
def weekly_ohlcv(daily_ohlcv):
    df = daily_ohlcv.resample("W-FRI").agg(
        {"Open": "first", "High": "max", "Low": "min", "Close": "last"}
    ).dropna()
    df.index.name = "Date"
    return df
