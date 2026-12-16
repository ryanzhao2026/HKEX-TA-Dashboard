import numpy as np

from indicators.nw_envelope import add_nw_envelope


def test_envelope_is_symmetric_around_the_fitted_line(daily_ohlcv):
    out = add_nw_envelope(daily_ohlcv.copy(), h=8.0, mult=3.0, prefix="NW_dy")
    assert {"NW_dy_y", "NW_dy_upper", "NW_dy_lower"} <= set(out.columns)
    np.testing.assert_allclose(out["NW_dy_upper"] - out["NW_dy_y"],
                               out["NW_dy_y"] - out["NW_dy_lower"])
    assert (out["NW_dy_upper"] > out["NW_dy_lower"]).all()


def test_prefix_is_honoured(daily_ohlcv):
    out = add_nw_envelope(daily_ohlcv.copy(), prefix="NW_wk")
    assert "NW_wk_upper" in out.columns and "NW_dy_upper" not in out.columns


def test_flat_series_has_zero_width():
    import pandas as pd
    df = pd.DataFrame({"Close": [10.0] * 30})
    out = add_nw_envelope(df, h=8.0, mult=3.0)
    np.testing.assert_allclose(out["NW_dy_upper"], 10.0)
    np.testing.assert_allclose(out["NW_dy_lower"], 10.0)
