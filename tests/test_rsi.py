import numpy as np
import pandas as pd

from indicators.rsi import add_rsi


def test_pure_uptrend_returns_nan_today():
    """既有行为：loss 全 0 时 rs = gain/NaN = NaN，所以单边上涨窗口的 RSI 是 NaN。
    重构时必须保持（否则 golden 会变）；如要修正是独立议题，需同步更新基线。"""
    close = np.arange(1, 40, dtype=float)
    df = pd.DataFrame({"Close": close})
    out = add_rsi(df, window=14)
    assert np.isnan(out["RSI"].iloc[-1])


def test_rsi_is_nan_when_price_never_moves():
    df = pd.DataFrame({"Close": [10.0] * 40})
    out = add_rsi(df, window=14)
    assert np.isnan(out["RSI"].iloc[-1])


def test_rsi_stays_in_range(daily_ohlcv):
    out = add_rsi(daily_ohlcv.copy(), window=14)
    vals = out["RSI"].dropna()
    assert vals.between(0, 100).all() and len(vals) > 300
