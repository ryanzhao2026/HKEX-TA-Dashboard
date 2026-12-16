import numpy as np

from indicators.macd import add_macd


def test_histogram_is_macd_minus_signal(daily_ohlcv):
    out = add_macd(daily_ohlcv.copy(), fast=12, slow=26, signal=9)
    np.testing.assert_allclose(out["MACD"] - out["MACD_Signal"], out["MACD_Hist"])
    np.testing.assert_allclose(out["MACD"],
                               out["Close"].ewm(span=12, adjust=False).mean()
                               - out["Close"].ewm(span=26, adjust=False).mean())


def test_missing_columns_or_nans(daily_ohlcv):
    out = add_macd(daily_ohlcv.copy())
    for c in ("MACD", "MACD_Signal", "MACD_Hist"):
        assert c in out.columns and out[c].notna().all()
