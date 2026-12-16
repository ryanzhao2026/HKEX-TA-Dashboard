"""Donchian Predictive Channel（Zeiierman 版 Pine v6 的 Python 移植）。

    hi = highest(high, len), lo = lowest(low, len), mid = (hi + lo) / 2
    midSlope = linreg(mid, len, 0) - linreg(mid, len, 1)   -> OLS 每根斜率
    rngSlope = linreg(hi - lo, len, 0) - linreg(hi - lo, len, 1)

信号：假突破回抽（上轨被收回轨道内、且收盘仍在 mid 之上为看跌，镜像为看涨），
可选均线过滤，带 `len` 根冷却。预测锥只在最后一根上由两条斜率生成，是机械外推，
不是概率预测。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from core.registry import Indicator, Rule, register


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


@register
class DonchianPredictive(Indicator):
    id = 'dpc'
    label = '唐奇安预测通道 DPC'
    order = 50
    timeframes = ('daily',)
    params = {
        'dpc_length': 20,      # Donchian lookback / cooldown
        'dpc_proj': 30,        # bars projected into the future
        'dpc_ma_type': 'SMA',  # SMA / EMA / WMA / HMA
        'dpc_ma_len': 100,     # signal filter MA length
        'dpc_filter': True,    # require close above/below the MA
    }
    outputs = (
        {'key': 'dpc_upper', 'col': 'DPC_Upper', 'nd': 3},
        {'key': 'dpc_mid', 'col': 'DPC_Mid', 'nd': 3},
        {'key': 'dpc_lower', 'col': 'DPC_Lower', 'nd': 3},
        {'key': 'dpc_bull', 'col': 'DPC_Bull', 'cast': 'int'},
        {'key': 'dpc_bear', 'col': 'DPC_Bear', 'cast': 'int'},
        {'key': 'dpc_mid_slope', 'col': 'DPC_MidSlope', 'nd': 5},
    )
    rules = (
        Rule(id='buy_dpc', name='Buy: DPC Bullish Signal', side='BUY', weight=1,
             dedupe=True, mask=lambda d: d['DPC_Bull'] == 1),
        Rule(id='sell_dpc', name='Sell: DPC Bearish Signal', side='SELL', weight=1,
             dedupe=True, mask=lambda d: d['DPC_Bear'] == 1),
    )
    ui = {
        'panel': 'main',
        'default': True,
        'renderer': 'dpc',
        'series': [
            {'payload_key': 'dpc_upper', 'type': 'line', 'color': '#3b82f6', 'width': 1},
            {'payload_key': 'dpc_mid', 'type': 'line', 'color': '#22c55e', 'width': 1, 'dash': True},
            {'payload_key': 'dpc_lower', 'type': 'line', 'color': '#3b82f6', 'width': 1},
            {'payload_key': 'dpc_bull', 'type': 'marker'},
            {'payload_key': 'dpc_bear', 'type': 'marker'},
        ],
        'projection': {'bars_key': 'dpc_proj_bars', 'key': 'dpc_proj'},
        'filters': [],
    }

    def compute(self, df, p, tf):
        return add_dpc(df, length=p['dpc_length'], proj_len=p['dpc_proj'],
                       ma_type=p['dpc_ma_type'], ma_len=p['dpc_ma_len'],
                       signal_filter=p['dpc_filter'])

    def art(self, df, payload, p):
        from core.export import _num  # 延迟导入，避免与 core.export 循环依赖

        last = df.iloc[-1]
        proj_len = int(p['dpc_proj'])
        p_up, p_mid, p_lo = dpc_project(
            last['DPC_Upper'], last['DPC_Mid'], last['DPC_Lower'],
            proj_len, last['DPC_MidSlope'], last['DPC_RngSlope'],
        )
        payload['dpc_proj_bars'] = proj_len
        payload['dpc_proj'] = {
            'upper': [_num(v, 3) for v in p_up],
            'mid': [_num(v, 3) for v in p_mid],
            'lower': [_num(v, 3) for v in p_lo],
        }
        return payload
