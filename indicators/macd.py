"""MACD（12/26/9，EMA）。"""

from __future__ import annotations

from core.registry import Indicator, Rule, register


def add_macd(df, fast=12, slow=26, signal=9):
    ema_fast = df['Close'].ewm(span=fast, adjust=False).mean()
    ema_slow = df['Close'].ewm(span=slow, adjust=False).mean()
    macd = ema_fast - ema_slow
    sig = macd.ewm(span=signal, adjust=False).mean()
    df['MACD'] = macd
    df['MACD_Signal'] = sig
    df['MACD_Hist'] = macd - sig
    return df


@register
class MACD(Indicator):
    id = 'macd'
    label = 'MACD'
    order = 40
    timeframes = ('daily',)
    params = {'macd_fast': 12, 'macd_slow': 26, 'macd_signal': 9}
    outputs = (
        {'key': 'macd', 'col': 'MACD', 'nd': 4},
        {'key': 'macd_signal', 'col': 'MACD_Signal', 'nd': 4},
        {'key': 'macd_hist', 'col': 'MACD_Hist', 'nd': 4},
    )
    rules = (
        Rule(id='buy_macd', name='Buy: MACD Bullish Cross', side='BUY', weight=1,
             dedupe=False,
             mask=lambda d: (d['MACD'] > d['MACD_Signal'])
             & (d['MACD'].shift(1) <= d['MACD_Signal'].shift(1))),
        Rule(id='sell_macd', name='Sell: MACD Bearish Cross', side='SELL', weight=1,
             dedupe=False,
             mask=lambda d: (d['MACD'] < d['MACD_Signal'])
             & (d['MACD'].shift(1) >= d['MACD_Signal'].shift(1))),
    )
    ui = {
        'panel': 'sub',
        'default': False,
        'domain': 'symmetric',
        'series': [
            {'payload_key': 'macd', 'type': 'line', 'color': '#60a5fa', 'width': 1},
            {'payload_key': 'macd_signal', 'type': 'line', 'color': '#f472b6', 'width': 1},
            {'payload_key': 'macd_hist', 'type': 'bar'},
        ],
        'filters': [],
    }

    def compute(self, df, p, tf):
        return add_macd(df, fast=p['macd_fast'], slow=p['macd_slow'], signal=p['macd_signal'])
