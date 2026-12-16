"""Pure vectorized indicator functions (ported verbatim from the notebook)."""

import numpy as np
import pandas as pd


def add_nw_envelope(df, h=8.0, mult=3.0, prefix='NW_dy'):
    src = df['Close'].to_numpy()
    n = len(src)
    idx = np.arange(n)
    sq_dist = (idx[:, None] - idx[None, :]) ** 2
    w = np.exp(-sq_dist / (2 * (h ** 2)))
    y = (w @ src) / w.sum(axis=1)
    mae = np.mean(np.abs(src - y)) * mult

    df[f'{prefix}_y'] = y
    df[f'{prefix}_upper'] = y + mae
    df[f'{prefix}_lower'] = y - mae
    return df


def add_td_sequential(df):
    n = len(df)
    close = df['Close'].to_numpy()
    high = df['High'].to_numpy()
    low = df['Low'].to_numpy()

    prev_close = np.roll(close, 1)
    prev_close[0] = close[0]
    true_high = np.maximum(high, prev_close)
    true_low = np.minimum(low, prev_close)

    setup_label = np.zeros(n, dtype=np.int8)
    countdown = np.zeros(n, dtype=np.int8)
    tdst_support = np.full(n, np.nan)
    tdst_resistance = np.full(n, np.nan)
    perfected = np.zeros(n, dtype=np.int8)

    setup_type = setup_count = countdown_type = countdown_count = 0
    cur_support = cur_resistance = np.nan

    for i in range(4, n):
        c, c4 = close[i], close[i - 4]

        # 1. Setup Phase
        if c > c4:
            setup_count = setup_count + 1 if setup_type == 1 else 1
            setup_type = 1
        elif c < c4:
            setup_count = setup_count + 1 if setup_type == -1 else 1
            setup_type = -1
        else:
            setup_count = setup_type = 0

        if 1 <= setup_count <= 9:
            setup_label[i] = setup_count if setup_type == 1 else -setup_count

        if setup_count == 9:
            if setup_type == 1:  # Sell Setup
                if max(high[i - 1], high[i]) >= max(high[i - 3], high[i - 2]):
                    perfected[i] = 1
                cur_support = np.min(true_low[i - 8:i + 1])
                countdown_type, countdown_count = 1, 0
            elif setup_type == -1:  # Buy Setup
                if min(low[i - 1], low[i]) <= min(low[i - 3], low[i - 2]):
                    perfected[i] = -1
                cur_resistance = np.max(true_high[i - 8:i + 1])
                countdown_type, countdown_count = -1, 0

        # TDST Breakout & Countdown Invalidation
        if not np.isnan(cur_support) and c < cur_support:
            cur_support = np.nan
            if countdown_type == -1:
                countdown_type = countdown_count = 0

        if not np.isnan(cur_resistance) and c > cur_resistance:
            cur_resistance = np.nan
            if countdown_type == 1:
                countdown_type = countdown_count = 0

        tdst_support[i] = cur_support
        tdst_resistance[i] = cur_resistance

        # 2. Countdown Phase
        if countdown_type != 0 and i >= 2:
            if countdown_type == 1 and c >= high[i - 2]:
                countdown_count += 1
                countdown[i] = countdown_count
            elif countdown_type == -1 and c <= low[i - 2]:
                countdown_count += 1
                countdown[i] = -countdown_count

            if countdown_count == 13:
                countdown_type = countdown_count = 0

    df['Setup_Label'] = setup_label
    df['Countdown'] = countdown
    df['TDST_Support'] = tdst_support
    df['TDST_Resistance'] = tdst_resistance
    df['Perfected'] = perfected
    return df


def add_ft(df, window=8, lr_window=5, alpha=0.5, col_name='FT_Daily'):
    x = np.arange(1, lr_window + 1)

    def _linreg_endpoint(values):
        slope, intercept = np.polyfit(x, values, 1)
        return intercept + slope * lr_window

    close, high, low = df['Close'], df['High'], df['Low']
    low_min = low.rolling(window=window).min()
    high_max = high.rolling(window=window).max()
    diff1 = high_max - low_min
    fk1 = pd.Series(np.where(diff1 == 0, 50.0, 100.0 * (close - low_min) / diff1), index=df.index)
    ea1 = fk1.fillna(50.0).ewm(alpha=alpha, adjust=False).mean()

    ea1_min = ea1.rolling(window=window).min()
    ea1_max = ea1.rolling(window=window).max()
    diff2 = ea1_max - ea1_min
    fk2 = pd.Series(np.where(diff2 == 0, 50.0, 100.0 * (ea1 - ea1_min) / diff2), index=df.index)
    ea2 = fk2.fillna(50.0).ewm(alpha=alpha, adjust=False).mean()

    lr = ea2.rolling(window=lr_window).apply(_linreg_endpoint, raw=True)
    df[col_name] = lr.ewm(alpha=alpha, adjust=False).mean()
    return df


# ---------------------------------------------------------------------------
# Donchian Predictive Channel (port of Zeiierman's Pine v6 indicator)
#
#   hi = highest(high, len), lo = lowest(low, len), mid = (hi + lo) / 2
#   midSlope = linreg(mid, len, 0) - linreg(mid, len, 1)   -> OLS slope per bar
#   rngSlope = linreg(hi - lo, len, 0) - linreg(hi - lo, len, 1)
#
# Signals: a failed breakout (high crosses back inside the upper band while the
# close is still above the mid for the bearish one, mirrored for the bullish
# one), optionally filtered by a moving average, with a `len` bar cooldown.
# The forward projection is generated once at the last bar from the two slopes.
# ---------------------------------------------------------------------------

def _wma(src, length):
    w = np.arange(1, length + 1, dtype=float)
    return src.rolling(length).apply(lambda x: float(np.dot(x, w) / w.sum()), raw=True)


def _dpc_ma(src, length, kind='SMA'):
    kind = str(kind).upper()
    length = max(1, int(length))
    if kind == 'EMA':
        return src.ewm(span=length, adjust=False).mean()
    if kind == 'WMA':
        return _wma(src, length)
    if kind == 'HMA':
        half = max(1, length // 2)
        return _wma(2 * _wma(src, half) - _wma(src, length), max(1, int(np.sqrt(length))))
    return src.rolling(length).mean()


def _linreg_slope(series, length):
    """Per-bar slope of the OLS line fitted to the last `length` points
    (= Pine's ta.linreg(src, length, 0) - ta.linreg(src, length, 1))."""
    if length < 2:  # a single point has no slope
        return pd.Series(np.nan, index=series.index)
    x = np.arange(length, dtype=float)
    xc = x - x.mean()
    denom = float(np.dot(xc, xc))
    return series.rolling(length).apply(
        lambda y: float(np.dot(xc, y - y.mean()) / denom), raw=True)


def add_dpc(df, length=20, proj_len=30, ma_type='SMA', ma_len=100, signal_filter=True):
    """Adds the Donchian Predictive Channel bands and its two signal flags."""
    hi = df['High'].rolling(length).max()
    lo = df['Low'].rolling(length).min()
    md = (hi + lo) * 0.5
    rng = hi - lo

    mid_slope = _linreg_slope(md, length)
    rng_slope = _linreg_slope(rng, length)
    ma = _dpc_ma(df['Close'], ma_len, ma_type) if signal_filter else None

    high = df['High'].to_numpy()
    low = df['Low'].to_numpy()
    close = df['Close'].to_numpy()
    hi_a = hi.to_numpy()
    lo_a = lo.to_numpy()
    md_a = md.to_numpy()
    ma_a = ma.to_numpy() if ma is not None else None

    n = len(df)
    bull = np.zeros(n, dtype=np.int8)
    bear = np.zeros(n, dtype=np.int8)
    last_marker = 0  # Pine: var lastMarker = 0

    for i in range(1, n):
        if np.isnan(md_a[i]) or np.isnan(hi_a[i]) or np.isnan(hi_a[i - 1]):
            continue
        if i - last_marker < length:
            continue

        bear_cond = high[i] < hi_a[i] and high[i - 1] >= hi_a[i - 1] and close[i] > md_a[i]
        bull_cond = low[i] > lo_a[i] and low[i - 1] <= lo_a[i - 1] and close[i] < md_a[i]

        if ma_a is not None and not np.isnan(ma_a[i]):
            bear_cond = bear_cond and close[i] < ma_a[i]
            bull_cond = bull_cond and close[i] > ma_a[i]

        if bear_cond:
            last_marker = i
            bear[i] = 1
        if bull_cond:
            last_marker = i
            bull[i] = 1

    df['DPC_Upper'] = hi
    df['DPC_Mid'] = md
    df['DPC_Lower'] = lo
    df['DPC_MidSlope'] = mid_slope
    df['DPC_RngSlope'] = rng_slope
    df['DPC_Bull'] = bull
    df['DPC_Bear'] = bear
    return df


def dpc_project(hi0, md0, lo0, steps, mid_slope, rng_slope):
    """Forward projection of the channel (Zeiierman's f_generatePoints).

    Returns (upper, mid, lower) lists of length steps + 1, index 0 == last bar.
    """
    if any(v is None or not np.isfinite(v) for v in (hi0, md0, lo0, mid_slope, rng_slope)):
        return [], [], []

    up, md_out, dn = [], [], []
    cur_hi, cur_lo, cur_md = float(hi0), float(lo0), float(md0)
    seg = max(1, int(np.floor(steps / 3)))

    for b in range(steps + 1):
        md_proj = float(md0) + mid_slope * b
        prev_range = cur_hi - cur_lo
        rng_proj = prev_range + rng_slope * b

        if mid_slope >= 0:
            hi_t = max(cur_hi, md_proj + rng_proj * 0.5)
            lo_t = max(cur_lo, md_proj - rng_proj * 0.5)
        else:
            hi_t = min(cur_hi, md_proj + rng_proj * 0.5)
            lo_t = min(cur_lo, md_proj - rng_proj * 0.5)

        hi_proj = cur_hi if hi_t < md_proj else hi_t
        lo_proj = cur_lo if lo_t > md_proj else lo_t

        if b % seg == 0:
            cur_hi, cur_lo, cur_md = hi_proj, lo_proj, md_proj

        up.append(cur_hi)
        md_out.append(cur_md)
        dn.append(cur_lo)

    return up, md_out, dn


def add_rsi(df, window=14):
    delta = df['Close'].diff()
    gain = delta.clip(lower=0).ewm(alpha=1.0 / window, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1.0 / window, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    df['RSI'] = 100.0 - (100.0 / (1.0 + rs))
    return df


def add_macd(df, fast=12, slow=26, signal=9):
    ema_fast = df['Close'].ewm(span=fast, adjust=False).mean()
    ema_slow = df['Close'].ewm(span=slow, adjust=False).mean()
    macd = ema_fast - ema_slow
    sig = macd.ewm(span=signal, adjust=False).mean()
    df['MACD'] = macd
    df['MACD_Signal'] = sig
    df['MACD_Hist'] = macd - sig
    return df


def apply_daily_indicators(df, params):
    df = add_nw_envelope(df, h=params['h_dy'], mult=params['mult_dy'], prefix='NW_dy')
    df = add_td_sequential(df)
    df = add_ft(df, window=params['ft_window'], lr_window=params['ft_lr_window'],
                alpha=params['ft_alpha'], col_name='FT_Daily')
    df = add_dpc(df, length=params['dpc_length'], proj_len=params['dpc_proj'],
                 ma_type=params['dpc_ma_type'], ma_len=params['dpc_ma_len'],
                 signal_filter=params['dpc_filter'])
    df = add_rsi(df, window=params['rsi_window'])
    df = add_macd(df, fast=params['macd_fast'], slow=params['macd_slow'], signal=params['macd_signal'])
    return df


def apply_weekly_indicators(df, params):
    df = add_nw_envelope(df, h=params['h_wk'], mult=params['mult_wk'], prefix='NW_wk')
    df = add_ft(df, window=params['ft_window'], lr_window=params['ft_lr_window'],
                alpha=params['ft_alpha'], col_name='FT_Weekly')
    df['FT_Weekly_Slope'] = df['FT_Weekly'].diff()
    return df
