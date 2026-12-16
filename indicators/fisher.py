"""Fisher Transform（双平滑 + 滚动线性回归端点）。日线 ``FT_Daily`` / 周线 ``FT_Weekly``。"""

from __future__ import annotations

import numpy as np
import pandas as pd

from core.registry import Indicator, register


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


@register
class Fisher(Indicator):
    id = 'ft'
    label = 'Fisher Transform'
    order = 60
    timeframes = ('daily', 'weekly')
    params = {'ft_window': 8, 'ft_lr_window': 5, 'ft_alpha': 0.5}
    outputs = (
        {'key': 'ft_daily', 'col': 'FT_Daily', 'nd': 2},
        {'key': 'ft_weekly', 'col': 'FT_Weekly', 'nd': 2},
        {'key': 'ft_weekly_slope', 'col': 'FT_Weekly_Slope', 'nd': 3},
    )
    weekly_cols = ('FT_Weekly', 'FT_Weekly_Slope')
    rules = ()
    ui = {
        'panel': 'sub',
        'default': True,
        'domain': 'fixed',
        'range': [0, 100],
        'refs': [20, 50, 80],
        'series': [
            {'payload_key': 'ft_daily', 'type': 'line', 'color': '#f97316', 'width': 1},
            {'payload_key': 'ft_weekly', 'type': 'line', 'color': '#a855f7', 'width': 1},
        ],
        'filters': [('ft_os', 'FT 超卖（日 & 周 < 25）'), ('ft_ob', 'FT 超买（日 & 周 > 75）')],
    }

    def compute(self, df, p, tf):
        kw = dict(window=p['ft_window'], lr_window=p['ft_lr_window'], alpha=p['ft_alpha'])
        if tf == 'daily':
            return add_ft(df, col_name='FT_Daily', **kw)
        df = add_ft(df, col_name='FT_Weekly', **kw)
        df['FT_Weekly_Slope'] = df['FT_Weekly'].diff()
        return df
