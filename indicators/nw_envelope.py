"""Nadaraya-Watson 包络：回归主线 ± mult × MAE。

日线用 ``NW_dy_*``，周线用 ``NW_wk_*`` 前缀；另在合并后派生
``Upper_Diff`` / ``Lower_Diff``（日线带宽相对周线带宽的位置）。
"""

from __future__ import annotations

import numpy as np

from core.registry import Indicator, Rule, register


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


@register
class NWEnvelope(Indicator):
    id = 'nw'
    label = 'Nadaraya-Watson 包络'
    order = 20
    timeframes = ('daily', 'weekly')
    params = {'h_dy': 8.0, 'mult_dy': 3.0, 'h_wk': 8.0, 'mult_wk': 3.0}
    outputs = (
        {'key': 'nw_dy_y', 'col': 'NW_dy_y', 'nd': 3},
        {'key': 'nw_dy_upper', 'col': 'NW_dy_upper', 'nd': 3},
        {'key': 'nw_dy_lower', 'col': 'NW_dy_lower', 'nd': 3},
        {'key': 'nw_wk_y', 'col': 'NW_wk_y', 'nd': 3},
        {'key': 'nw_wk_upper', 'col': 'NW_wk_upper', 'nd': 3},
        {'key': 'nw_wk_lower', 'col': 'NW_wk_lower', 'nd': 3},
        {'key': 'upper_diff', 'col': 'Upper_Diff', 'nd': 4},
        {'key': 'lower_diff', 'col': 'Lower_Diff', 'nd': 4},
    )
    weekly_cols = ('NW_wk_y', 'NW_wk_upper', 'NW_wk_lower')
    weekly_anchor = 'NW_wk_y'
    rules = (
        Rule(id='buy_nw', name='Buy: NW Daily < Weekly Extreme', side='BUY', weight=2,
             dedupe=True, mask=lambda d: d['NW_dy_lower'] < d['NW_wk_lower']),
        Rule(id='sell_nw', name='Sell: NW Daily > Weekly Extreme', side='SELL', weight=2,
             dedupe=True, mask=lambda d: d['NW_dy_upper'] > d['NW_wk_upper']),
    )
    ui = {
        'panel': 'main',
        'default': True,
        'filters': [('nw', 'NW 日线突破周线带')],
        'series': [
            {'payload_key': 'nw_dy_upper', 'type': 'line', 'color': '#38bdf8', 'width': 1},
            {'payload_key': 'nw_dy_lower', 'type': 'line', 'color': '#38bdf8', 'width': 1},
            {'payload_key': 'nw_wk_upper', 'type': 'line', 'color': '#a78bfa', 'width': 1, 'dash': True},
            {'payload_key': 'nw_wk_lower', 'type': 'line', 'color': '#a78bfa', 'width': 1, 'dash': True},
        ],
    }

    def compute(self, df, p, tf):
        if tf == 'daily':
            return add_nw_envelope(df, h=p['h_dy'], mult=p['mult_dy'], prefix='NW_dy')
        return add_nw_envelope(df, h=p['h_wk'], mult=p['mult_wk'], prefix='NW_wk')

    def post_merge(self, df, p):
        df['Upper_Diff'] = df['NW_dy_upper'] - df['NW_wk_upper']
        df['Lower_Diff'] = df['NW_dy_lower'] - df['NW_wk_lower']
        return df
