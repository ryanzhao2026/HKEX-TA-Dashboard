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


def add_boll(df, window=20, num_std=2.0):
    mid = df['Close'].rolling(window=window).mean()
    std = df['Close'].rolling(window=window).std()
    df['BOLL_Mid'] = mid
    df['BOLL_Upper'] = mid + num_std * std
    df['BOLL_Lower'] = mid - num_std * std
    return df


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
    df = add_boll(df, window=params['boll_window'], num_std=params['boll_std'])
    df = add_rsi(df, window=params['rsi_window'])
    df = add_macd(df, fast=params['macd_fast'], slow=params['macd_slow'], signal=params['macd_signal'])
    return df


def apply_weekly_indicators(df, params):
    df = add_nw_envelope(df, h=params['h_wk'], mult=params['mult_wk'], prefix='NW_wk')
    df = add_ft(df, window=params['ft_window'], lr_window=params['ft_lr_window'],
                alpha=params['ft_alpha'], col_name='FT_Weekly')
    df['FT_Weekly_Slope'] = df['FT_Weekly'].diff()
    return df
