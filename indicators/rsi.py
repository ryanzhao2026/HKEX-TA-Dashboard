"""RSI（Wilder 平滑）。既有行为：loss 全 0 的窗口 rs = gain/NaN = NaN。"""

from __future__ import annotations

import numpy as np

from core.registry import Indicator, Rule, register


def add_rsi(df, window=14):
    delta = df['Close'].diff()
    gain = delta.clip(lower=0).ewm(alpha=1.0 / window, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1.0 / window, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    df['RSI'] = 100.0 - (100.0 / (1.0 + rs))
    return df


@register
class RSI(Indicator):
    id = 'rsi'
    label = 'RSI'
    order = 30
    timeframes = ('daily',)
    params = {'rsi_window': 14}
    outputs = ({'key': 'rsi', 'col': 'RSI', 'nd': 2},)
    rules = (
        Rule(id='buy_rsi', name='Buy: RSI Oversold (<30)', side='BUY', weight=1,
             dedupe=True, mask=lambda d: d['RSI'] < 30),
        Rule(id='sell_rsi', name='Sell: RSI Overbought (>70)', side='SELL', weight=1,
             dedupe=True, mask=lambda d: d['RSI'] > 70),
    )
    ui = {
        'panel': 'sub',
        'default': True,
        'domain': 'fixed',
        'range': [0, 100],
        'refs': [30, 50, 70],
        'series': [{'payload_key': 'rsi', 'type': 'line', 'color': '#eab308', 'width': 1}],
        'filters': [('rsi', 'RSI 超卖 <30 / 超买 >70')],
    }

    def compute(self, df, p, tf):
        return add_rsi(df, window=p['rsi_window'])
